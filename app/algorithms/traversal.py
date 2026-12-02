"""Breadth-first and depth-first traversal of any tree or graph.

Detailed:
    Both take a `neighbors` function instead of a particular data structure, so
    the same code walks the address tree and the zone-street graph. Both are
    iterative: breadth-first uses a LinkedQueue and depth-first uses a Stack,
    so very deep structures cannot overflow Python's call stack. A visited set
    makes them safe on graphs with cycles; on trees it never triggers.
"""

from collections.abc import Callable, Hashable, Iterable, Iterator
from typing import TypeVar

from app.structures.linked_queue import LinkedQueue
from app.structures.stack import Stack

Node = TypeVar("Node", bound=Hashable)


def bfs_levels(start: Node, neighbors: Callable[[Node], Iterable[Node]]) -> list[list[Node]]:
    """Summary: Visit nodes in rings of increasing distance from the start. O(V + E).

    Detailed:
        A queue holds the nodes waiting to be visited. Each node is put in the
        queue the first time it is seen, so every node and edge is handled once.

    Args:
        start: Where to begin.
        neighbors: Function returning the nodes next to a node.

    Returns:
        Level 0 is [start]; level k holds the nodes k steps away.
    """
    seen = {start}
    queue: LinkedQueue[tuple[Node, int]] = LinkedQueue([(start, 0)])
    levels: list[list[Node]] = []
    while queue:
        node, distance = queue.dequeue()
        if distance == len(levels):
            levels.append([])
        levels[distance].append(node)
        for neighbour in neighbors(node):
            if neighbour not in seen:
                seen.add(neighbour)
                queue.enqueue((neighbour, distance + 1))
    return levels


def dfs_preorder(start: Node, neighbors: Callable[[Node], Iterable[Node]]) -> Iterator[Node]:
    """Summary: Visit a node, then everything below it, before moving on. O(V + E).

    Detailed:
        A stack holds the nodes still to visit. A node is marked visited when
        it is taken off the stack, which makes the order the same as the
        textbook recursive version, also on graphs. Neighbours are pushed in
        reverse, so the first neighbour is visited first: the natural
        left-to-right order for a tree.

    Args:
        start: Where to begin.
        neighbors: Function returning the nodes next to a node.

    Yields:
        Each reachable node once, parents before children.
    """
    seen: set[Node] = set()
    pending: Stack[Node] = Stack()
    pending.push(start)
    while pending:
        node = pending.pop()
        if node in seen:
            continue
        seen.add(node)
        yield node
        for neighbour in reversed(list(neighbors(node))):
            if neighbour not in seen:
                pending.push(neighbour)
