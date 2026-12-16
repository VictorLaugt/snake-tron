from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from snaketron.events.back2front_protocol import *

if TYPE_CHECKING:
    from typing import Iterable

__all__ = ['EventConsistencyChecker']

logger = logging.getLogger(__name__)


class EventConsistencyChecker:
    def __init__(self) -> None:
        self.alive_agents: set[int] = set()

    def check_event(self, event: BackendEvent) -> None:
        match event:
            case SnakeSpawn(snake_id):
                if snake_id not in self.alive_agents:
                    self.alive_agents.add(snake_id)
                else:
                    logger.warning("Should not spawn already alive agent: %s", event)

            case SnakeDie(snake_id):
                if snake_id in self.alive_agents:
                    self.alive_agents.remove(snake_id)
                else:
                    logger.warning("Should not kill already dead agent: %s", event)

            case SnakeMovement(snake_id):
                if snake_id in self.alive_agents:
                    pass
                else:
                    logger.warning("Should not move dead agent: %s", event)

    def check_event_seq(self, events: Iterable[BackendEvent]) -> None:
        for e in events:
            self.check_event(e)
