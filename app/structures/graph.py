"""An undirected graph stored as adjacency lists."""

from collections.abc import Hashable, Iterator
from typing import Generic, TypeVar

from app.algorithms.traversal import bfs_levels, dfs_preorder

Node = TypeVar("Node", bound=Hashable)


class Graph(Generic[Node]):
    """Nodes joined by undirected edges.

    Detailed:
        Each node maps to the list of its neighbours, so adding an edge is O(1)
        and visiting a node's neighbours costs O(degree). The application uses
        it for the zone-street graph: a zone and a street are joined when a
        household lives in that zone on that street, so two zones are linked
        through a street they share.
    """

    def __init__(self) -> None:
        self._adjacent: dict[Node, list[Node]] = {}

    def add_node(self, node: Node) -> None:
        """Summary: Add a node with no edges (does nothing if it exists). O(1)."""
        self._adjacent.setdefault(node, [])

    def add_edge(self, first: Node, second: Node) -> None:
        """Summary: Join two nodes (adds them if needed; a repeated edge is ignored). O(degree)."""
        self.add_node(first)
        self.add_node(second)
        if second not in self._adjacent[first]:
            self._adjacent[first].append(second)
            self._adjacent[second].append(first)

    def neighbors(self, node: Node) -> list[Node]:
        """Summary: The nodes joined to this one, in the order the edges were added."""
        return self._adjacent.get(node, [])

    def nodes(self) -> Iterator[Node]:
        """Summary: Every node, in the order it was added."""
        return iter(self._adjacent)

    def __len__(self) -> int:
        return len(self._adjacent)

    def __contains__(self, node: Node) -> bool:
        return node in self._adjacent

    def edge_count(self) -> int:
        """Summary: Number of edges."""
        return sum(len(neighbours) for neighbours in self._adjacent.values()) // 2

    def breadth_first(self, start: Node) -> list[list[Node]]:
        """Summary: Nodes grouped by the number of edges from the start. O(V + E).

        Returns:
            Level 0 is [start], level 1 its neighbours, level 2 theirs, and so on.
        """
        return bfs_levels(start, self.neighbors)

    def depth_first(self, start: Node) -> list[Node]:
        """Summary: Nodes in depth-first order from the start. O(V + E)."""
        return list(dfs_preorder(start, self.neighbors))
