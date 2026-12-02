"""Searching a list: linear, binary and prefix search."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TypeVar

from app.algorithms.counters import OperationCount

Item = TypeVar("Item")
HIGHEST_CHARACTER = "\U0010ffff"


@dataclass(frozen=True)
class SearchResult:
    """Where matches were found and how much work it took."""

    positions: tuple[int, ...]
    comparisons: int


def linear_search(items: Sequence[Item], matches: Callable[[Item], bool]) -> SearchResult:
    """Summary: Look at every item in turn. O(n).

    Detailed:
        Works on any list, sorted or not, and with any condition (for example
        "contains this text in any field"). The cost grows in step with the list.

    Args:
        items: The list to scan.
        matches: Returns True for an item that should be found.

    Returns:
        The positions of every match and the number of items examined (all of them).
    """
    found = tuple(position for position, item in enumerate(items) if matches(item))
    return SearchResult(found, len(items))


def lower_bound(
    keys: Sequence[str], target: str, counter: OperationCount | None = None
) -> int:
    """Summary: The first position whose key is not less than the target. O(log n).

    Detailed:
        Repeatedly halves the range that can still contain the answer. The
        list must be sorted ascending.

    Args:
        keys: Sorted keys.
        target: Value to look for.
        counter: Receives one comparison for each key examined.

    Returns:
        A position from 0 to len(keys); len(keys) means every key is smaller.
    """
    low, high = 0, len(keys)
    while low < high:
        middle = (low + high) // 2
        if counter is not None:
            counter.comparisons += 1
        if keys[middle] < target:
            low = middle + 1
        else:
            high = middle
    return low


def binary_search(
    keys: Sequence[str], target: str, counter: OperationCount | None = None
) -> int | None:
    """Summary: Find one key in a sorted list. O(log n).

    Returns:
        The position of the first equal key, or None.
    """
    position = lower_bound(keys, target, counter)
    if counter is not None:
        counter.comparisons += 1
    if position < len(keys) and keys[position] == target:
        return position
    return None


def prefix_range(
    keys: Sequence[str], prefix: str, counter: OperationCount | None = None
) -> range:
    """Summary: Every key that starts with the prefix, in a sorted list. O(log n + k).

    Detailed:
        Two binary searches find where the prefix would start and where it
        would end; everything between starts with it. k is the number found.

    Returns:
        The positions as a range (empty when nothing starts with the prefix).
    """
    start = lower_bound(keys, prefix, counter)
    stop = lower_bound(keys, prefix + HIGHEST_CHARACTER, counter)
    return range(start, stop)
