"""A general tree: every node has any number of children."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from app.algorithms.traversal import bfs_levels, dfs_preorder


@dataclass(eq=False)
class TreeNode:
    """One node: a label, what kind of thing it is, and any payload.

    Detailed:
        Nodes compare by identity (eq=False), so two nodes with the same label
        are still different nodes.
    """

    label: str
    kind: str = ""
    payload: Any = None
    children: list["TreeNode"] = field(default_factory=list)
    parent: "TreeNode | None" = field(default=None, repr=False)

    def add_child(self, label: str, kind: str = "", payload: Any = None) -> "TreeNode":
        """Summary: Create a child below this node and return it. O(1)."""
        child = TreeNode(label, kind, payload, parent=self)
        self.children.append(child)
        return child

    @property
    def depth(self) -> int:
        """Number of steps up to the root (the root has depth 0)."""
        steps, node = 0, self.parent
        while node is not None:
            steps, node = steps + 1, node.parent
        return steps


class Tree:
    """A tree with a root; traversals are iterative, so depth cannot overflow the stack."""

    def __init__(self, root: TreeNode) -> None:
        self.root = root

    def depth_first(self) -> Iterator[TreeNode]:
        """Summary: Pre-order depth-first walk: a parent before its children, left to right.

        Detailed:
            This is the order the Address Explorer is drawn in and the order a
            printed masterlist would follow. O(n) time.
        """
        return dfs_preorder(self.root, lambda node: node.children)

    def levels(self) -> list[list[TreeNode]]:
        """Summary: Breadth-first walk, grouped by depth. O(n) time.

        Returns:
            One list per level: the root, then its children, and so on.
        """
        return bfs_levels(self.root, lambda node: node.children)

    def level_counts(self) -> list[int]:
        """Summary: How many nodes each level holds."""
        return [len(level) for level in self.levels()]

    def __len__(self) -> int:
        return sum(self.level_counts())
