from __future__ import annotations

from collections import deque
from itertools import chain
from random import randrange, shuffle
from typing import TYPE_CHECKING
import logging

import numpy as np

from snaketron.back.agents import PlayerSnakeAgent
from snaketron.back.direction import DOWN, LEFT, RIGHT, UP, toward_center
from snaketron.back.grid_graph import AbstractGridGraph
from snaketron.back.voronoi import furthest_voronoi_vertex
from snaketron.events.back2front_protocol import *

if TYPE_CHECKING:
    from typing import Iterator, Optional

    from snaketron.back.agents import AbstractSnakeAgent, AbstractAISnakeAgent
    from snaketron.back.type_hints import *


__all__ = ['SnakeWorld']

logger = logging.getLogger(__name__)


def copy_movement_event(event: SnakeMovement) -> SnakeMovement:
    return SnakeMovement(
        event.agent_id,
        event.movement_type,
        event.new_head_pos,
        event.new_dir,
        event.growth
    )


class SnakeWorld(AbstractGridGraph):
    """
    Startup sequence:
    1) SnakeWorld.__init__
    --> ArenaUpdateSize

    2) SnakeWorld.attach_agent
    --> SnakeConnectionUpdate(is_connecting=True)
    --> SnakeSpawn

    3) SnakeWorld.simulate
    --> SnakeMovement
    """
    def __init__(
        self,
        width: int,
        height: int,
        n_food: int,
        respawn_cooldown: Optional[int]=None
    ) -> None:
        assert width > 0 and height > 0
        assert n_food >= 0
        assert respawn_cooldown is None or respawn_cooldown >= 0

        self.width = width
        self.height = height
        self.initial_n_food = n_food
        if respawn_cooldown is None:
            self.initial_respawn_cooldown = float('+inf')
        else:
            self.initial_respawn_cooldown = respawn_cooldown

        # used to describe the world state between simulation steps
        self.obstacle_count = np.zeros((self.width, self.height), dtype=np.int8)
        self.food_pos: set[Position] = set()
        self.respawn_cooldown = self.initial_respawn_cooldown
        self.alive_agents: list[AbstractSnakeAgent] = []
        self.dead_agents: deque[AbstractSnakeAgent] = deque()
        self.player_agents: dict[int, PlayerSnakeAgent] = {}
        self.ai_agents: dict[int, AbstractAISnakeAgent] = {}

        # used to update the world state during simulation steps
        self.dir_buffer: list[Direction] = []
        self.len_buffer: list[int] = []
        self.deaths: list[AbstractSnakeAgent] = []  # agents which died during the current simulation steps
        self.agent_movement_events: list[SnakeMovement] = []

        # interface to communicate world state changes
        self.state_updates: list[BackendEvent] = []
        self.state_updates.append(ArenaUpdateSize(self.width, self.height))

    def __repr__(self) -> str:
        grid_repr_builder = [['  .  '  for x in range(self.width)] for y in range(self.height)]
        for y in range(self.height):
            for x in range(self.width):
                if self.obstacle_count[x, y] != 0:
                    grid_repr_builder[y][x] = f" {self.obstacle_count[x, y]:03d} "
                if (x, y) in self.food_pos:
                    grid_repr_builder[y][x] = "  *  "
        grid_repr = '\n'.join(''.join(row) for row in grid_repr_builder)
        return (
            f"alive agents: {self.alive_agents}\n"
            f"dead agents:  {self.dead_agents}\n"
            f"{grid_repr}"
        )

    # ---- private
    def _move_agents(self) -> None:
        # each snake decides in which direction it should move
        for agent in self.alive_agents:
            self.dir_buffer[agent.get_id()] = agent.decide_direction()

        # each snake moves at the same time
        for agent in self.alive_agents:
            agent_id = agent.get_id()
            movement_event = self.agent_movement_events[agent_id]

            if agent.move(self.dir_buffer[agent_id]):
                movement_event.movement_type = SnakeMovementType.WRAP
            else:
                movement_event.movement_type = SnakeMovementType.COMMON

            movement_event.new_head_pos = agent.get_head()
            movement_event.new_dir = agent.get_direction()

    def _eat_food(self, agent: AbstractSnakeAgent) -> int:
        """If there is food at the snage agent head position, and if no other
        snake head occupies this position, removes that food and returns the
        number of cells the snake agent should grows for eating it.
        Else, returns 0.
        """
        p = agent.get_head()
        if p in self.food_pos:
            head_count = sum((agent.get_head() == p) for agent in self.alive_agents)
            if head_count == 1:
                self.food_pos.remove(p)
                self.state_updates.append(FoodConsumed(p, agent.get_id()))
                return 1
        return 0

    def _grow_agents(self) -> None:
        # finds the snakes which eat a food
        for agent in self.alive_agents:
            self.len_buffer[agent.get_id()] = self._eat_food(agent)

        # grows at the same time each snake which eats a food
        for agent in self.alive_agents:
            agent_id = agent.get_id()
            growth = self.len_buffer[agent.get_id()]
            agent.grow(growth)
            self.agent_movement_events[agent_id].growth = growth

    def _resolve_self_collisions(self) -> None:
        # finds the snakes which eat their own tail
        for agent in self.alive_agents:
            self.len_buffer[agent.get_id()] = agent.check_self_collision()

        # cuts at the same time each snake which eats their own tail
        for agent in self.alive_agents:
            agent_id = agent.get_id()
            cut_length = self.len_buffer[agent_id]
            if cut_length > 0:
                agent.cut(cut_length)
                self.agent_movement_events[agent_id].growth = -cut_length

    def _resolve_cross_collisions(self) -> None:
        # finds the snakes which collide with others
        self.deaths.clear()
        for agent in self.alive_agents:
            if agent.collides_another() is not None:
                self.deaths.append(agent)

        # kills at the same time each snake which collides with another
        shuffle(self.deaths)
        for agent in self.deaths:
            agent.die()
            self.alive_agents.remove(agent)
            self.dead_agents.append(agent)
            self.state_updates.append(SnakeDie(agent.get_id()))

    def _find_available_food_pos(self, max_try: int=20) -> Optional[Position]:
        """Tries to find an available position to spawn a new food and returns
        it if found.
        """
        for _ in range(max_try):
            pos = (randrange(self.width), randrange(self.height))
            if self.obstacle_count[pos] == 0 and pos not in self.food_pos:
                return pos

    def _spawn_missing_food(self) -> None:
        # q, r = divmod(len(self.alive_agents), 2)
        # n_food = q + (r != 0)
        # for _ in range(n_food - len(self.food_pos)):
        for _ in range(self.initial_n_food - len(self.food_pos)):
            pos = self._find_available_food_pos()
            if pos is None:
                break
            self.food_pos.add(pos)
            self.state_updates.append(FoodCreated(pos))

    def _find_agent_spawn_pos(self) -> Optional[Position]:
        """Tries to find a position to spawn an agent and returns it if found."""
        repellent_pos = []
        for agent in self.alive_agents:
            repellent_pos.extend(agent.iter_cells())
        if len(self.alive_agents) <= 2:
            max_x, max_y = self.width - 1., self.height - 1.
            half_x, half_y = .5 * max_x, .5 * max_y
            repellent_pos.extend((
                (half_x, 0.), (half_x, max_y), (0., half_y), (max_x, half_y)
            ))

        vertex = furthest_voronoi_vertex(np.array(repellent_pos), self.width, self.height)
        if vertex is not None:
            x, y = vertex
            spawn_pos = (int(x), int(y))
            if self.obstacle_count[spawn_pos] == 0:
                return spawn_pos

    def _respawn_dead_agent(self) -> None:
        if len(self.dead_agents) == 0:
            return

        if self.respawn_cooldown > 0:
            self.respawn_cooldown -= 1
            return

        p = self._find_agent_spawn_pos()
        if p is None:
            return

        agent = self.dead_agents.popleft()
        spawn_length = agent.get_initial_length()
        spawn_pos = [p] * spawn_length
        spawn_dir = toward_center(*p, self.width, self.height)

        agent.reset(spawn_pos, spawn_dir)
        self.alive_agents.append(agent)
        self.obstacle_count[p] += spawn_length
        self.respawn_cooldown += self.initial_respawn_cooldown
        self.state_updates.append(SnakeSpawn(agent.get_id(), spawn_pos))

    def _send_agent_movement_events(self) -> None:
        for agent in chain(self.deaths, self.alive_agents):
            self.state_updates.append(copy_movement_event(self.agent_movement_events[agent.get_id()]))


    # ---- public graph interface
    def get_width(self) -> int:
        return self.width

    def get_height(self) -> int:
        return self.height

    def get_obstacle_count(self, p: Position) -> int:
        """Returns the number of obstacle on the position `p`. The position `p`
        is free iff its obstacle count is zero.
        """
        return self.obstacle_count[p]

    def get_neighbor(self, p: Position, d: Direction) -> Position:
        return int((p[0] + d[0]) % self.width), int((p[1] + d[1]) % self.height)

    def get_neighbor_and_wrap(self, p: Position, d: Direction) -> tuple[Position, tuple[int, int]]:
        wrap_x, neighbor_x = divmod(p[0] + d[0], self.width)
        wrap_y, neighbor_y = divmod(p[1] + d[1], self.height)
        return (neighbor_x, neighbor_y), (wrap_x, wrap_y)

    def iter_free_neighbors(self, p: Position) -> Iterator[tuple[Position, Direction]]:
        x, y = p
        up_neighbor = (x, (y-1) % self.height)
        down_neighbor = (x, (y+1) % self.height)
        left_neighbor = ((x-1) % self.width, y)
        right_neighbor = ((x+1) % self.width, y)

        if self.obstacle_count[up_neighbor] == 0:
            yield up_neighbor, UP
        if self.obstacle_count[down_neighbor] == 0:
            yield down_neighbor, DOWN
        if self.obstacle_count[left_neighbor] == 0:
            yield left_neighbor, LEFT
        if self.obstacle_count[right_neighbor] == 0:
            yield right_neighbor, RIGHT

    def incr_obstacle_count(self, p: Position, n: int) -> None:
        """Increments by `n` the obstacle count at position `p`."""
        self.obstacle_count[p] += n


    # ---- public state interface
    def iter_food(self) -> Iterator[Position]:
        """Iterates over each food position of the world."""
        return iter(self.food_pos)

    def iter_alive_agents(self) -> Iterator[AbstractSnakeAgent]:
        """Iterates over the agents of the world which are still alive."""
        return iter(self.alive_agents)

    def iter_dead_agents(self) -> Iterator[AbstractSnakeAgent]:
        """Iterates over the agents of the world which are dead."""
        return iter(self.dead_agents)

    def inspect_ai(self, agent_id: int) -> Iterator[Position]:
        """Iterates over the positions of the path the AI snake is following."""
        if (ai_agent := self.ai_agents.get(agent_id)) is not None:
            yield from ai_agent.inspect()

    def add_player_dir_request(self, agent_id: int, request: Direction) -> None:
        if (player_agent := self.player_agents.get(agent_id)) is not None:
            player_agent.add_dir_request(request)


    # ---- public builder interface
    def attach_agent(self, agent: AbstractSnakeAgent) -> None:
        """Adds a new agent in the world."""
        agent_id = len(self.alive_agents) + len(self.dead_agents)
        agent.set_id(agent_id)
        agent.reset()

        if (is_player := isinstance(agent, PlayerSnakeAgent)):
            self.player_agents[agent_id] = agent
        else:
            self.ai_agents[agent_id] = agent
        self.state_updates.append(SnakeConnectionUpdate(agent_id, is_player, True))

        if agent.is_alive():
            self.alive_agents.append(agent)
            agent_pos = list(agent.iter_cells())
            for pos in agent_pos:
                self.obstacle_count[pos] += 1
            self.state_updates.append(SnakeSpawn(agent_id, agent_pos))
        else:
            self.dead_agents.append(agent)

        agent_dir = agent.get_direction()
        agent_head = agent.get_head()
        self.dir_buffer.append(agent_dir)
        self.len_buffer.append(0)
        self.agent_movement_events.append(
            SnakeMovement(agent_id, SnakeMovementType.COMMON, agent_head, agent_dir, 0)
        )

    def reset(self) -> None:
        """Resets the world and all its agents to make them ready to start a new game."""
        self.obstacle_count.fill(0)

        self.food_pos.clear()
        self._spawn_missing_food()

        self.respawn_cooldown = self.initial_respawn_cooldown
        self.alive_agents.extend(self.dead_agents)
        self.dead_agents.clear()
        for agent in self.alive_agents:
            agent.reset()
            for pos in agent.iter_cells():
                self.obstacle_count[pos] += 1
            self.state_updates.append(SnakeSpawn(agent.get_id(), list(agent.iter_cells())))


    # ---- public event interface
    def simulate(self) -> None:
        """Evolves the world from one simulation step."""
        self._move_agents()                 # prepares SnakeMovement
        self._grow_agents()                 # prepares SnakeMovement; sends FoodConsumed
        self._resolve_self_collisions()     # prepares SnakeMovement
        self._send_agent_movement_events()  # sends SnakeMovement
        self._resolve_cross_collisions()    # sends SnakeDie
        self._spawn_missing_food()          # sends FoodCreated
        self._respawn_dead_agent()          # sends SnakeSpawn
        logger.debug("\nsimulated a step:\n%s\n", self)

    def flush_state_updates(self) -> list[BackendEvent]:
        """Returns the sequence of events which occured in the world during the
        simulation steps.
        """
        state_updates = self.state_updates
        self.state_updates = []
        return state_updates
