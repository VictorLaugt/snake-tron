from __future__ import annotations

import heapq
from typing import TYPE_CHECKING

import numpy as np

from snaketron.back.direction import opposite_dir
from snaketron.back.grid_graph import AbstractHeuristic

if TYPE_CHECKING:
    from typing import Optional, Callable

    from snaketron.back.grid_graph import AbstractGridGraph
    from snaketron.back.type_hints import *

__all__ = ['shortest_path']



def _get_path(graph: AbstractGridGraph, src: Position, dst: Position, parents: np.ndarray) -> Path:
    x_src, y_src = src
    x_dst, y_dst = dst
    path_x = []
    path_y = []
    path_dir = []
    x, y = x_dst, y_dst
    while x != x_src or y != y_src:
        direction = parents[x, y]
        path_x.append(x)
        path_y.append(y)
        path_dir.append(direction)
        x, y = graph.get_neighbor((x, y), opposite_dir(direction))
    return path_x, path_y, path_dir


class LazyRemoveBinaryHeap[T]:
    """Implements a priority queue using a binary heap and a lazy deletion policy."""
    def __init__(self, cost_function: Callable[[T], float], initial_value: T) -> None:
        self.cost_function = cost_function
        self.stored: set[T] = {initial_value}
        self.heap: list[tuple[float, T]] = [(cost_function(initial_value), initial_value)]

    def push(self, value: T) -> None:
        self.stored.add(value)
        heapq.heappush(self.heap, (self.cost_function(value), value))

    def pop(self) -> Optional[T]:
        while self.heap:
            cost, value = heapq.heappop(self.heap)
            if value in self.stored:
                self.stored.remove(value)
                return value


def shortest_path(
    graph: AbstractGridGraph,
    src: Position,
    dst: Position,
    heuristic: AbstractHeuristic,
    max_iteraton: int=-1
) -> Path:
    """Searches for the shortest path from a source node to a destination node
    in a grid, using the A* algorithm.

    graph:
        A grid in which each node is labeled by a unique (x, y) position, and
        the distance from a node to any of its neighbors is always 1.

    src:
        (x, y) source position

    dst:
        (x, y) destination position

    heuristic(x, y)
        estimates the length of the shortest path from (x, y) to dst in the graph.

        It should be admissible: i.e for each (x, y) node,
        heuristic(x, y) underestimates the length of the real shortest path from (x, y) to dst

        It should be consistent: i.e for each (x, y) node, and each of its (xn, yn) neighbor,
        heuristic(x, y) <= heuristic(xn, yn) + 1

    max_iteration:
        Limits the number of times A* can select a new opened position. -1 means no limit.
        The length of the computed path is always less than or equal to max_iteration.
        The returned path is partial if the iteration limit is reached before the
        destination position is selected.
    """
    parents = np.empty((graph.get_width(), graph.get_height(), 2), dtype=np.int32)
    dist_from_src = np.full((graph.get_width(), graph.get_height()), np.inf, dtype=np.float64)

    current = src
    dist_from_src[src] = 0.

    cost_function = (lambda position: dist_from_src[position] + heuristic(*position))
    opened_positions = LazyRemoveBinaryHeap(cost_function, src)
    closed_positions = set()

    iteration_count = 0
    while current != dst and iteration_count != max_iteraton:
        for neighbor, direction in graph.iter_free_neighbors(current):
            if neighbor in closed_positions:
                continue

            current_path_length = dist_from_src[current] + 1.
            if current_path_length < dist_from_src[neighbor]:
                dist_from_src[neighbor] = current_path_length
                parents[neighbor] = direction
                opened_positions.push(neighbor)

        closed_positions.add(current)
        next_position = opened_positions.pop()
        if next_position is None:
            break

        current = next_position
        iteration_count += 1

    return _get_path(graph, src, current, parents)
