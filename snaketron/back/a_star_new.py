from __future__ import annotations

import heapq
from typing import TYPE_CHECKING

import numpy as np
import abc

from snaketron.back.direction import opposite_dir
from snaketron.back.grid_graph import AbstractHeuristic

if TYPE_CHECKING:
    from typing import Optional, Iterator, Callable

    from snaketron.back.grid_graph import AbstractGridGraph
    from snaketron.back.type_hints import *

__all__ = ['shortest_path']


class AbstractAStarGraph[N](abc.ABC):
    @abc.abstractmethod
    def init_search(self) -> None:
        pass

    @abc.abstractmethod
    def get_g_cost(self, node: N) -> float:
        pass

    @abc.abstractmethod
    def set_g_cost(self, node: N, cost: float) -> None:
        pass

    @abc.abstractmethod
    def get_h_cost(self, node: N) -> float:
        pass

    @abc.abstractmethod
    def set_h_cost(self, node: N, cost: float) -> None:
        pass

    @abc.abstractmethod
    def get_parent(self, node: N) -> Optional[N]:
        pass

    def iter_path(self, dst: N) -> Iterator[N]:
        current = dst
        while current is not None:
            yield current
            current = self.get_parent(current)


def shortest_path[N](
    graph: AbstractAStarGraph[N],
    src: N,
    dst: N,
    heuristic: Callable[[N, N], float],
    max_iteration: int=-1
) -> list[N]:
    graph.init_search()
    ...
