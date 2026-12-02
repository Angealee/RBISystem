"""First-in, first-out queue built from linked nodes."""

from collections.abc import Iterable, Iterator
from typing import Generic, TypeVar

Item = TypeVar("Item")


class _Node(Generic[Item]):
    """One link of the chain."""

    __slots__ = ("value", "next")

    def __init__(self, value: Item) -> None:
        self.value = value
        self.next: _Node[Item] | None = None


class LinkedQueue(Generic[Item]):
    """A queue: items leave in the order they arrived.

    Detailed:
        A singly linked list that remembers both ends, so enqueue (at the tail)
        and dequeue (at the head) each take O(1) time. The application uses it
        for the registration approval queue: the oldest request is at the front.
    """

    def __init__(self, items: Iterable[Item] = ()) -> None:
        """Summary: Create a queue, optionally filled front to back.

        Args:
            items: Initial items; the first one ends up at the front.
        """
        self._head: _Node[Item] | None = None
        self._tail: _Node[Item] | None = None
        self._size = 0
        for item in items:
            self.enqueue(item)

    def enqueue(self, item: Item) -> None:
        """Summary: Add an item at the back. O(1)."""
        node = _Node(item)
        if self._tail is None:
            self._head = self._tail = node
        else:
            self._tail.next = node
            self._tail = node
        self._size += 1

    def dequeue(self) -> Item:
        """Summary: Remove and return the item at the front. O(1).

        Raises:
            IndexError: The queue is empty.
        """
        if self._head is None:
            raise IndexError("dequeue from an empty queue")
        node = self._head
        self._head = node.next
        if self._head is None:
            self._tail = None
        self._size -= 1
        return node.value

    def peek(self) -> Item:
        """Summary: Return the front item without removing it. O(1).

        Raises:
            IndexError: The queue is empty.
        """
        if self._head is None:
            raise IndexError("peek at an empty queue")
        return self._head.value

    def is_empty(self) -> bool:
        """Summary: Whether the queue holds nothing."""
        return self._size == 0

    def clear(self) -> None:
        """Summary: Remove every item."""
        self._head = self._tail = None
        self._size = 0

    def __len__(self) -> int:
        return self._size

    def __bool__(self) -> bool:
        return self._size > 0

    def __iter__(self) -> Iterator[Item]:
        """Summary: Visit the items from the front to the back without removing them."""
        node = self._head
        while node is not None:
            yield node.value
            node = node.next
