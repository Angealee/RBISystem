"""Sorting: merge sort (stable) and quick sort (three-way partition).

Detailed:
    Both copy the input and return a new list. `key` works like the key of
    Python's sorted(): the value to compare is computed once per item, and a
    tuple compares field by field (last name, then first name, ...). Each
    comparison of two keys counts as one comparison.
"""

from collections.abc import Callable, Sequence
from typing import Any, TypeVar

from app.algorithms.counters import OperationCount

Item = TypeVar("Item")


def merge_sort(
    items: Sequence[Item],
    key: Callable[[Item], Any] | None = None,
    counter: OperationCount | None = None,
) -> list[Item]:
    """Summary: Sort by repeatedly splitting in half and merging. O(n log n), stable.

    Detailed:
        Equal keys keep the order they had in the input (stable), which is why
        it is used where a second sort must not disturb the first, for example
        sorting residents by name after they were already grouped by household.
        It needs O(n) extra memory.

    Args:
        items: What to sort. Not changed.
        key: Function giving the value to compare; the item itself when omitted.
        counter: Receives the comparisons and moves made.

    Returns:
        A new, sorted list.
    """
    counter = counter if counter is not None else OperationCount()
    pairs = [((key(item) if key else item), item) for item in items]
    return [item for _, item in _split_and_merge(pairs, counter)]


def _split_and_merge(pairs: list[tuple[Any, Item]], counter: OperationCount) -> list:
    if len(pairs) <= 1:
        return pairs
    middle = len(pairs) // 2
    left = _split_and_merge(pairs[:middle], counter)
    right = _split_and_merge(pairs[middle:], counter)

    merged: list = []
    i = j = 0
    while i < len(left) and j < len(right):
        counter.comparisons += 1
        if right[j][0] < left[i][0]:      # only strictly smaller goes first: keeps it stable
            merged.append(right[j])
            j += 1
        else:
            merged.append(left[i])
            i += 1
        counter.moves += 1
    counter.moves += (len(left) - i) + (len(right) - j)
    merged.extend(left[i:])
    merged.extend(right[j:])
    return merged


def quick_sort(
    items: Sequence[Item],
    key: Callable[[Item], Any] | None = None,
    counter: OperationCount | None = None,
) -> list[Item]:
    """Summary: Sort by partitioning around a pivot. O(n log n) on average, not stable.

    Detailed:
        The pivot is the median of the first, middle and last key, which avoids
        the worst case on lists that are already sorted. Items are split into
        smaller, equal and larger groups (three-way partition), so a list full
        of equal keys is also fast. It works in place on a copy and uses an
        explicit stack of ranges, always continuing with the smaller part, so
        the stack stays O(log n) deep.

    Args:
        items: What to sort. Not changed.
        key: Function giving the value to compare; the item itself when omitted.
        counter: Receives the comparisons and moves made.

    Returns:
        A new, sorted list. Equal keys may come out in a different order than they went in.
    """
    counter = counter if counter is not None else OperationCount()
    pairs = [((key(item) if key else item), item) for item in items]
    ranges = [(0, len(pairs) - 1)]
    while ranges:
        low, high = ranges.pop()
        while low < high:
            pivot = _median_of_three(pairs, low, high, counter)
            below, above = _partition(pairs, low, high, pivot, counter)
            # Sort the smaller part now and leave the larger one for later.
            if below - low < high - above:
                ranges.append((above + 1, high))
                high = below - 1
            else:
                ranges.append((low, below - 1))
                low = above + 1
    return [item for _, item in pairs]


def _median_of_three(pairs: list, low: int, high: int, counter: OperationCount) -> Any:
    first, middle, last = pairs[low][0], pairs[(low + high) // 2][0], pairs[high][0]
    counter.comparisons += 3
    if first < middle:
        if middle < last:
            return middle
        return last if first < last else first
    if first < last:
        return first
    return last if middle < last else middle


def _partition(
    pairs: list, low: int, high: int, pivot: Any, counter: OperationCount
) -> tuple[int, int]:
    """Rearrange pairs[low..high] into: smaller than pivot, equal, larger.

    Returns:
        (first index of the equal part, last index of the equal part).
    """
    below, scan, above = low, low, high
    while scan <= above:
        counter.comparisons += 1
        if pairs[scan][0] < pivot:
            pairs[below], pairs[scan] = pairs[scan], pairs[below]
            below, scan = below + 1, scan + 1
            counter.moves += 1
        else:
            counter.comparisons += 1
            if pivot < pairs[scan][0]:
                pairs[scan], pairs[above] = pairs[above], pairs[scan]
                above -= 1
                counter.moves += 1
            else:
                scan += 1
    return below, above
