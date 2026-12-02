"""A hash table with separate chaining.

Detailed:
    Keys are spread over buckets by a hash function. Keys that land in the same
    bucket form a short list (a chain), so a lookup hashes once and then scans
    only that chain: O(1) on average. When the average chain gets too long the
    table doubles its buckets and re-spreads every key.

    The hash functions are written here and are deterministic. Python's own
    hash() of a string changes between runs, which would make the statistics
    shown in Algorithm Insights differ every time.
"""

from collections.abc import Hashable, Iterator
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

Key = TypeVar("Key", bound=Hashable)
Value = TypeVar("Value")

INITIAL_BUCKETS = 16
MAXIMUM_LOAD_FACTOR = 0.75
_WORD = 0xFFFFFFFF
_GOLDEN = 2654435761  # Knuth's multiplicative constant for 32-bit hashes


def hash_key(key: Hashable) -> int:
    """Summary: A deterministic 32-bit hash of an integer or a string.

    Detailed:
        Integers use multiplicative hashing. Strings use a polynomial rolling
        hash (multiply by 31 and add each character). Anything else falls back
        to Python's hash().
    """
    if isinstance(key, bool):
        key = int(key)
    if isinstance(key, int):
        return (key * _GOLDEN) & _WORD
    if isinstance(key, str):
        value = 7
        for character in key:
            value = (value * 31 + ord(character)) & _WORD
        return value
    return hash(key) & _WORD


@dataclass(frozen=True)
class HashTableStatistics:
    """How well the keys are spread."""

    size: int
    buckets: int
    load_factor: float
    empty_buckets: int
    collisions: int        # keys that share a bucket with an earlier key
    longest_chain: int
    average_chain: float   # over the buckets that hold at least one key


class HashTable(Generic[Key, Value]):
    """A dictionary-like table with separate chaining.

    Detailed:
        put/get/remove take O(1) time on average and O(n) in the worst case
        (every key in one chain). `last_comparisons` tells how many keys the
        most recent operation had to compare, which the Insights screen shows.
    """

    def __init__(self, buckets: int = INITIAL_BUCKETS) -> None:
        self._buckets: list[list[tuple[Key, Value]]] = [[] for _ in range(max(1, buckets))]
        self._size = 0
        self.last_comparisons = 0
        self.resizes = 0

    # ------------------------------------------------------------
    # Operations
    # ------------------------------------------------------------
    def put(self, key: Key, value: Value) -> None:
        """Summary: Add a key, or replace its value."""
        chain = self._chain(key)
        comparisons = 0
        for position, (existing, _) in enumerate(chain):
            comparisons += 1
            if existing == key:
                chain[position] = (key, value)
                self.last_comparisons = comparisons
                return
        chain.append((key, value))
        self.last_comparisons = comparisons
        self._size += 1
        if self._size / len(self._buckets) > MAXIMUM_LOAD_FACTOR:
            self._grow()

    def get(self, key: Key, default: Any = None) -> Value | Any:
        """Summary: The value of a key, or the default."""
        comparisons = 0
        for existing, value in self._chain(key):
            comparisons += 1
            if existing == key:
                self.last_comparisons = comparisons
                return value
        self.last_comparisons = comparisons
        return default

    def remove(self, key: Key) -> bool:
        """Summary: Delete a key.

        Returns:
            True if the key was present.
        """
        chain = self._chain(key)
        comparisons = 0
        for position, (existing, _) in enumerate(chain):
            comparisons += 1
            if existing == key:
                del chain[position]
                self._size -= 1
                self.last_comparisons = comparisons
                return True
        self.last_comparisons = comparisons
        return False

    def __contains__(self, key: Key) -> bool:
        sentinel = object()
        return self.get(key, sentinel) is not sentinel

    def __len__(self) -> int:
        return self._size

    def items(self) -> Iterator[tuple[Key, Value]]:
        """Summary: Every (key, value) pair, in bucket order."""
        for chain in self._buckets:
            yield from chain

    # ------------------------------------------------------------
    # Internals and statistics
    # ------------------------------------------------------------
    def _chain(self, key: Key) -> list[tuple[Key, Value]]:
        return self._buckets[hash_key(key) % len(self._buckets)]

    def _grow(self) -> None:
        """Double the buckets and put every key where it now belongs."""
        old = self._buckets
        self._buckets = [[] for _ in range(len(old) * 2)]
        self.resizes += 1
        for chain in old:
            for key, value in chain:
                self._buckets[hash_key(key) % len(self._buckets)].append((key, value))

    def statistics(self) -> HashTableStatistics:
        """Summary: How the keys are spread over the buckets."""
        lengths = [len(chain) for chain in self._buckets]
        occupied = [length for length in lengths if length]
        return HashTableStatistics(
            size=self._size,
            buckets=len(self._buckets),
            load_factor=self._size / len(self._buckets),
            empty_buckets=len(lengths) - len(occupied),
            collisions=self._size - len(occupied),
            longest_chain=max(lengths, default=0),
            average_chain=(self._size / len(occupied)) if occupied else 0.0,
        )

    def longest_chains(self, limit: int = 3) -> list[list[Key]]:
        """Summary: The keys of the longest chains, for display."""
        ordered = sorted(self._buckets, key=len, reverse=True)[:limit]
        return [[key for key, _ in chain] for chain in ordered if len(chain) > 1]
