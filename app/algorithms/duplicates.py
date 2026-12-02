"""Finding duplicate people: exact with a Set, similar with Levenshtein distance."""

import unicodedata
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import TypeVar

Record = TypeVar("Record")
DEFAULT_MAXIMUM_DISTANCE = 2


def normalise(text: str | None) -> str:
    """Summary: Lower-case, remove accents and collapse spaces.

    Detailed:
        The same idea as the database's identity key, which ignores letter case
        and accents (Peña = pena), so "the same person" means the same here
        and there.
    """
    decomposed = unicodedata.normalize("NFKD", text or "")
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(stripped.casefold().split())


def identity_key(
    last_name: str, first_name: str, middle_name: str | None, ext: str | None, born: date
) -> str:
    """Summary: A text that is equal for two records of the same person.

    Returns:
        last|first|middle|ext|date of birth, each part normalised.
    """
    return "|".join((
        normalise(last_name), normalise(first_name), normalise(middle_name),
        normalise(ext), born.isoformat(),
    ))


@dataclass(frozen=True)
class DuplicateScan:
    """Groups of records that share an identity key."""

    groups: tuple[tuple[Record, ...], ...]
    checked: int


def exact_duplicates(
    records: Iterable[Record], key: Callable[[Record], str]
) -> DuplicateScan:
    """Summary: Find records that have the same key. O(n).

    Detailed:
        A Python set remembers the keys seen so far, so each record is checked
        with one membership test instead of being compared with all the others
        (which would be O(n squared)). Only the second and later records with a
        key start or join a group.

    Args:
        records: The records to check.
        key: Function giving a record's identity key.

    Returns:
        The groups with two or more records, and how many records were checked.
    """
    seen: set[str] = set()
    first_of: dict[str, Record] = {}
    grouped: dict[str, list[Record]] = {}
    checked = 0
    for record in records:
        checked += 1
        record_key = key(record)
        if record_key in seen:
            grouped.setdefault(record_key, [first_of[record_key]]).append(record)
        else:
            seen.add(record_key)
            first_of[record_key] = record
    return DuplicateScan(tuple(tuple(group) for group in grouped.values()), checked)


def levenshtein(first: str, second: str, limit: int | None = None) -> int:
    """Summary: The number of single-letter edits that turn one text into the other.

    Detailed:
        An edit is an insertion, a deletion or a substitution. Dynamic
        programming keeps only two rows, so it takes O(len(first) * len(second))
        time and O(min length) memory. With a limit it stops as soon as the
        answer must exceed the limit, which makes scanning many names cheap.

    Args:
        first: One text.
        second: The other text.
        limit: Stop early and return limit + 1 once the distance is above this.

    Returns:
        The distance, or limit + 1 when it is larger than the limit.
    """
    if first == second:
        return 0
    if len(first) < len(second):
        first, second = second, first
    if limit is not None and len(first) - len(second) > limit:
        return limit + 1
    previous = list(range(len(second) + 1))
    for row, letter in enumerate(first, start=1):
        current = [row]
        for column, other in enumerate(second, start=1):
            current.append(min(
                previous[column] + 1,                       # delete from the longer text
                current[column - 1] + 1,                    # insert
                previous[column - 1] + (letter != other),   # substitute
            ))
        if limit is not None and min(current) > limit:
            return limit + 1
        previous = current
    return previous[-1]


@dataclass(frozen=True)
class SimilarName:
    """A candidate whose name is close to the one searched for."""

    record: object
    distance: int


def similar_names(
    name: str,
    candidates: Sequence[Record],
    name_of: Callable[[Record], str],
    maximum_distance: int = DEFAULT_MAXIMUM_DISTANCE,
    include_identical: bool = False,
) -> list[SimilarName]:
    """Summary: Candidates whose name differs from this one by at most a few letters.

    Args:
        name: The name to compare (any case or accents).
        candidates: Records to compare with; callers pass people with the same
            birth date, so a handful of comparisons suffices.
        name_of: Function giving a candidate's name.
        maximum_distance: Largest number of letter edits still counted as similar.
        include_identical: Also return candidates whose name is identical.

    Returns:
        The close candidates, nearest first.
    """
    target = normalise(name)
    found = []
    for candidate in candidates:
        distance = levenshtein(target, normalise(name_of(candidate)), maximum_distance)
        if distance <= maximum_distance and (distance > 0 or include_identical):
            found.append(SimilarName(candidate, distance))
    return sorted(found, key=lambda item: item.distance)
