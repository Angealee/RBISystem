"""Runs the algorithms side by side, for the Algorithm Insights screen.

Detailed:
    Every function takes plain lists and returns plain results, so it can be
    tested without a database or a window. Times are wall-clock microseconds
    on the machine running the program; comparison counts are exact and do not
    depend on the machine. Setup work (sorting a list before a binary search,
    filling a hash table) is reported on its own row, because the fast search
    only pays off when it can be repeated.

    The honest summary for the defense: the database's indexes do all of this
    in production. These functions run on a copy of the records in memory.
"""

import time
from collections.abc import Callable, Hashable, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar

from app.algorithms.counters import OperationCount
from app.algorithms.duplicates import exact_duplicates, levenshtein, normalise
from app.algorithms.searching import linear_search, prefix_range
from app.algorithms.sorting import merge_sort, quick_sort
from app.structures.graph import Graph
from app.structures.hash_table import HashTable, HashTableStatistics

Item = TypeVar("Item")
NEAR_DUPLICATE_LIMIT = 2
MAXIMUM_PAIRS_SHOWN = 25


@dataclass(frozen=True)
class BenchmarkRow:
    """One line of a result table."""

    algorithm: str
    complexity: str
    comparisons: int | None   # None when it cannot be counted (a built-in)
    microseconds: float
    result: str


def _microseconds(started: int) -> float:
    return (time.perf_counter_ns() - started) / 1000


def compare_searches(surnames: Sequence[str], query: str) -> list[BenchmarkRow]:
    """Summary: Find a surname with linear search, binary search and a hash table.

    Detailed:
        The three methods answer slightly different questions, which the result
        column says: linear search can look for text anywhere in the name,
        binary search finds names that start with the text (the list must be
        sorted first), and the hash table finds an exact surname.

    Args:
        surnames: One surname per resident.
        query: What the user typed.

    Returns:
        Setup rows and one row per search.
    """
    needle = normalise(query)
    rows: list[BenchmarkRow] = []

    started = time.perf_counter_ns()
    outcome = linear_search(surnames, lambda name: needle in normalise(name))
    rows.append(BenchmarkRow(
        "Linear search (contains)", "O(n)", outcome.comparisons, _microseconds(started),
        f"{len(outcome.positions):,} contain “{query}”"))

    setup = OperationCount()
    started = time.perf_counter_ns()
    keys = merge_sort([normalise(name) for name in surnames], counter=setup)
    rows.append(BenchmarkRow(
        "Setup: merge sort the surnames", "O(n log n)", setup.comparisons,
        _microseconds(started), f"{len(keys):,} sorted once"))
    counter = OperationCount()
    started = time.perf_counter_ns()
    found = prefix_range(keys, needle, counter)
    rows.append(BenchmarkRow(
        "Binary search (prefix)", "O(log n)", counter.comparisons, _microseconds(started),
        f"{len(found):,} start with “{query}”"))

    started = time.perf_counter_ns()
    table: HashTable[str, int] = HashTable()
    for name in surnames:
        key = normalise(name)
        table.put(key, table.get(key, 0) + 1)
    rows.append(BenchmarkRow(
        "Setup: fill the hash table", "O(n)", None, _microseconds(started),
        f"{len(table):,} distinct surnames"))
    started = time.perf_counter_ns()
    count = table.get(needle, 0)
    rows.append(BenchmarkRow(
        "Hash lookup (exact)", "O(1) average", table.last_comparisons, _microseconds(started),
        f"{count:,} named exactly “{query}”"))
    return rows


def compare_sorts(
    items: Sequence[Item], key: Callable[[Item], Any], label: str
) -> list[BenchmarkRow]:
    """Summary: Sort the same list with merge sort, quick sort and Python's sorted().

    Args:
        items: What to sort.
        key: The value to sort by.
        label: Describes the key, for the result column.

    Returns:
        One row per algorithm; each result says whether the order matches sorted().
    """
    reference_started = time.perf_counter_ns()
    reference = sorted(items, key=key)
    reference_us = _microseconds(reference_started)
    wanted = [key(item) for item in reference]
    rows = []

    for name, function, complexity in (
        ("Merge sort (stable)", merge_sort, "O(n log n)"),
        ("Quick sort (three-way)", quick_sort, "O(n log n) average"),
    ):
        counter = OperationCount()
        started = time.perf_counter_ns()
        ordered = function(items, key=key, counter=counter)
        elapsed = _microseconds(started)
        same = [key(item) for item in ordered] == wanted
        rows.append(BenchmarkRow(
            name, complexity, counter.comparisons, elapsed,
            f"{len(ordered):,} by {label}; " + ("same order as sorted()" if same else "DIFFERS")))
    rows.append(BenchmarkRow(
        "Python sorted() (Timsort)", "O(n log n)", None, reference_us,
        f"{len(reference):,} by {label}; the built-in, written in C"))
    return rows


@dataclass(frozen=True)
class LookupResult:
    """Outcome of finding one key with a hash table and with a plain scan."""

    found: object | None
    hash_comparisons: int
    hash_microseconds: float
    scan_comparisons: int
    scan_microseconds: float


class QuickFindIndex:
    """Finds a record by a key (a resident id, a household number).

    Detailed:
        Keeps the records in a list (for the plain scan) and in a hash table
        (for the lookup) and reports what each cost.
    """

    def __init__(self, entries: Sequence[tuple[Hashable, object]]) -> None:
        self._entries = list(entries)
        self._table: HashTable[Hashable, object] = HashTable()
        for key, record in self._entries:
            self._table.put(key, record)

    def statistics(self) -> HashTableStatistics:
        """Summary: How well the keys are spread."""
        return self._table.statistics()

    def longest_chains(self) -> list[list[Hashable]]:
        """Summary: The keys that share a bucket, longest chains first."""
        return self._table.longest_chains()

    def lookup(self, key: Hashable) -> LookupResult:
        """Summary: Find a key both ways and report the cost of each."""
        started = time.perf_counter_ns()
        record = self._table.get(key)
        hash_us, hash_comparisons = _microseconds(started), self._table.last_comparisons

        started = time.perf_counter_ns()
        scanned, found = 0, None
        for candidate_key, candidate in self._entries:
            scanned += 1
            if candidate_key == key:
                found = candidate
                break
        scan_us = _microseconds(started)
        return LookupResult(record if record is not None else found,
                            hash_comparisons, hash_us, scanned, scan_us)


@dataclass(frozen=True)
class DuplicateReport:
    """What the duplicate checks found in a set of records."""

    checked: int
    exact_groups: int
    exact_microseconds: float
    near_pairs: tuple[tuple[object, object, int], ...]   # (record, record, distance)
    near_total: int
    near_comparisons: int
    near_microseconds: float


def find_duplicates(
    records: Sequence[Item],
    identity: Callable[[Item], str],
    born: Callable[[Item], Hashable],
    name: Callable[[Item], str],
) -> DuplicateReport:
    """Summary: Look for exact duplicates (Set) and near duplicates (Levenshtein).

    Detailed:
        Exact: a Set of identity keys, one pass. Near: people born on the same
        date are grouped with a hash table, then every pair inside a group has
        its names compared with Levenshtein distance. Only pairs within a group
        are compared, so the cost stays far below comparing everyone with
        everyone.

    Args:
        records: The people to check.
        identity: Identity key of a record (name parts and birth date).
        born: Birth date of a record.
        name: The name to compare, for example "last first".
    """
    started = time.perf_counter_ns()
    exact = exact_duplicates(records, identity)
    exact_us = _microseconds(started)

    started = time.perf_counter_ns()
    by_birth: HashTable[Hashable, list[Item]] = HashTable()
    for record in records:
        group = by_birth.get(born(record))
        if group is None:
            group = []
            by_birth.put(born(record), group)
        group.append(record)

    pairs: list[tuple[object, object, int]] = []
    comparisons = 0
    for _, group in by_birth.items():
        for position, first in enumerate(group):
            for second in group[position + 1:]:
                comparisons += 1
                distance = levenshtein(
                    normalise(name(first)), normalise(name(second)), NEAR_DUPLICATE_LIMIT)
                if 0 < distance <= NEAR_DUPLICATE_LIMIT:
                    pairs.append((first, second, distance))
    pairs.sort(key=lambda pair: pair[2])
    return DuplicateReport(
        checked=exact.checked, exact_groups=len(exact.groups), exact_microseconds=exact_us,
        near_pairs=tuple(pairs[:MAXIMUM_PAIRS_SHOWN]), near_total=len(pairs),
        near_comparisons=comparisons, near_microseconds=_microseconds(started),
    )


def coverage_levels(
    edges: Sequence[tuple[Hashable, Hashable]], start: Hashable
) -> list[list[Hashable]]:
    """Summary: From one node, the nodes reached after 0, 1, 2 ... steps (breadth-first).

    Args:
        edges: Pairs of joined nodes.
        start: The node to begin at.

    Returns:
        Levels of nodes; empty when the start is not in the graph.
    """
    graph: Graph[Hashable] = Graph()
    for first, second in edges:
        graph.add_edge(first, second)
    return graph.breadth_first(start) if start in graph else []
