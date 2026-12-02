"""Last-in, first-out stack, and the Back/Forward history built from two of them."""

from collections.abc import Iterator
from typing import Generic, TypeVar

Item = TypeVar("Item")


class _Node(Generic[Item]):
    __slots__ = ("value", "below")

    def __init__(self, value: Item, below: "_Node[Item] | None") -> None:
        self.value = value
        self.below = below


class Stack(Generic[Item]):
    """A stack: the item pushed last is the first to come off.

    Detailed:
        A singly linked list whose head is the top, so push and pop are O(1).
        Used by the depth-first traversal and by NavigationHistory.
    """

    def __init__(self) -> None:
        self._top: _Node[Item] | None = None
        self._size = 0

    def push(self, item: Item) -> None:
        """Summary: Put an item on top. O(1)."""
        self._top = _Node(item, self._top)
        self._size += 1

    def pop(self) -> Item:
        """Summary: Remove and return the top item. O(1).

        Raises:
            IndexError: The stack is empty.
        """
        if self._top is None:
            raise IndexError("pop from an empty stack")
        node = self._top
        self._top = node.below
        self._size -= 1
        return node.value

    def peek(self) -> Item:
        """Summary: Return the top item without removing it. O(1).

        Raises:
            IndexError: The stack is empty.
        """
        if self._top is None:
            raise IndexError("peek at an empty stack")
        return self._top.value

    def is_empty(self) -> bool:
        """Summary: Whether the stack holds nothing."""
        return self._size == 0

    def clear(self) -> None:
        """Summary: Remove every item."""
        self._top = None
        self._size = 0

    def __len__(self) -> int:
        return self._size

    def __bool__(self) -> bool:
        return self._size > 0

    def __iter__(self) -> Iterator[Item]:
        """Summary: Visit the items from the top to the bottom without removing them."""
        node = self._top
        while node is not None:
            yield node.value
            node = node.below


class NavigationHistory(Generic[Item]):
    """Back and Forward, like a web browser, with two stacks.

    Detailed:
        `current` is where you are. Visiting a new place pushes the old one on
        the back stack and empties the forward stack. Going back pushes the
        current place on the forward stack and pops the back stack; going
        forward does the opposite.
    """

    def __init__(self) -> None:
        self._back: Stack[Item] = Stack()
        self._forward: Stack[Item] = Stack()
        self._current: Item | None = None

    @property
    def current(self) -> Item | None:
        """The place being shown, or None before the first visit."""
        return self._current

    def visit(self, place: Item) -> None:
        """Summary: Go to a new place. Visiting the current place again does nothing."""
        if place == self._current:
            return
        if self._current is not None:
            self._back.push(self._current)
        self._current = place
        self._forward.clear()

    def can_go_back(self) -> bool:
        """Summary: Whether Back has somewhere to go."""
        return not self._back.is_empty()

    def can_go_forward(self) -> bool:
        """Summary: Whether Forward has somewhere to go."""
        return not self._forward.is_empty()

    def back(self) -> Item | None:
        """Summary: Step back.

        Returns:
            The place now shown, or None if there is no earlier place.
        """
        if self._back.is_empty():
            return None
        self._forward.push(self._current)
        self._current = self._back.pop()
        return self._current

    def forward(self) -> Item | None:
        """Summary: Step forward again after going back.

        Returns:
            The place now shown, or None if there is no later place.
        """
        if self._forward.is_empty():
            return None
        self._back.push(self._current)
        self._current = self._forward.pop()
        return self._current

    def snapshot(self) -> tuple[list[Item], Item | None, list[Item]]:
        """Summary: The back stack (top first), the current place and the forward stack."""
        return list(self._back), self._current, list(self._forward)
