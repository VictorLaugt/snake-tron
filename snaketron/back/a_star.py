from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from snaketron.back.direction import opposite_dir
from snaketron.back.grid_graph import AbstractHeuristic

if TYPE_CHECKING:
    from typing import Optional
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


def _minimizing_cost_position(
    positions: set[Position],
    dist_from_src: np.ndarray,
    heuristic: AbstractHeuristic
) -> Optional[Position]:
    x_min, y_min = None, None
    h_min = np.inf
    c_min = np.inf
    for x, y in positions:
        d = dist_from_src[x, y]
        h = heuristic(x, y)
        c = d + h
        if c < c_min:
            x_min, y_min = x, y
            c_min = c
            h_min = h
        elif c == c_min and h < h_min:
            x_min, y_min = x, y
            h_min = h

    if x_min is not None:
        return x_min, y_min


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
        (x, y) position of the source node

    dst:
        (x, y) position of the destination node

    heuristic(x, y)
        estimates the length of the shortest path from (x, y) to dst in the graph.

        It should be admissible: i.e for each (x, y) node,
        heuristic(x, y) underestimates the length of the real shortest path from (x, y) to dst

        It should be consistent: i.e for each (x, y) node, and each of its (x_n, y_n) neighbor,
        heuristic(x, y) <= heuristic(x_n, y_n) + 1

    max_iteration:
        Limits the number of times A* can select a new opened position. -1 means no limit.
        The length of the computed path is always less than or equal to max_iteration.
    """
    parents = np.empty((graph.get_width(), graph.get_height(), 2), dtype=np.int32)
    dist_from_src = np.full((graph.get_width(), graph.get_height()), np.inf, dtype=np.float64)

    current = src
    dist_from_src[src] = 0.

    opened_positions = {src}  # OPTIMIZE: opened_position should be a priority queue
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
                opened_positions.add(neighbor)  # TODO: O(log n) binary heap push

        opened_positions.remove(current)  # TODO: O(1) binary heap lazy deletion
        closed_positions.add(current)

        next_position = _minimizing_cost_position(opened_positions, dist_from_src, heuristic)  # TODO: O(log n) binary heap pop
        if next_position is None:
            break
        current = next_position
        iteration_count += 1

    return _get_path(graph, src, current, parents)
