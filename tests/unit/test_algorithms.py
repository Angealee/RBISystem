"""The algorithms, checked against Python's built-ins on random and tricky data."""

import datetime
import random
import time

import pytest

from app.algorithms.benchmark import (
    QuickFindIndex, compare_searches, compare_sorts, coverage_levels, find_duplicates,
)
from app.algorithms.counters import OperationCount
from app.algorithms.duplicates import (
    exact_duplicates, identity_key, levenshtein, normalise, similar_names,
)
from app.algorithms.searching import (
    binary_search, linear_search, lower_bound, prefix_range,
)
from app.algorithms.sorting import merge_sort, quick_sort

ALGORITHMS = [merge_sort, quick_sort]


def _random_lists():
    rng = random.Random(2026)
    yield []
    yield [1]
    yield [2, 1]
    yield list(range(500))                                   # already sorted
    yield list(range(500, 0, -1))                            # reversed
    yield [7] * 400                                          # all equal
    yield [rng.randrange(10) for _ in range(1000)]           # many duplicates
    yield [rng.random() for _ in range(2000)]
    yield [rng.randrange(-10**9, 10**9) for _ in range(3000)]


@pytest.mark.parametrize("sort", ALGORITHMS)
def test_sorting_matches_sorted(sort):
    for numbers in _random_lists():
        original = list(numbers)
        assert sort(numbers) == sorted(numbers)
        assert numbers == original                           # the input is left alone


@pytest.mark.parametrize("sort", ALGORITHMS)
def test_sorting_by_key_and_descending_style_keys(sort):
    people = [("Cruz", "Ana", 30), ("Santos", "Jose", 25), ("Cruz", "Ben", 41),
              ("Reyes", "Eva", 25), ("Cruz", "Ana", 22)]
    def by_name(person):
        return (person[0], person[1])

    assert [by_name(p) for p in sort(people, key=by_name)] == \
        [by_name(p) for p in sorted(people, key=by_name)]
    assert [p[2] for p in sort(people, key=lambda p: p[2])] == sorted(p[2] for p in people)


def test_merge_sort_is_stable_and_quick_sort_need_not_be():
    rng = random.Random(8)
    records = [(rng.randrange(20), position) for position in range(2000)]
    stable = merge_sort(records, key=lambda record: record[0])
    assert stable == sorted(records, key=lambda record: record[0])   # sorted() is stable too
    quick = quick_sort(records, key=lambda record: record[0])
    assert [r[0] for r in quick] == [r[0] for r in stable]
    assert sorted(quick) == sorted(records)                          # same items, maybe other order


def test_sorting_counts_work_and_scales_like_n_log_n():
    rng = random.Random(1)
    for sort in ALGORITHMS:
        costs = {}
        for size in (1000, 4000):
            counter = OperationCount()
            sort([rng.random() for _ in range(size)], counter=counter)
            costs[size] = counter.comparisons
        assert costs[1000] > 1000
        # n log n grows a little faster than linearly: x4 data -> between x4 and x6.
        assert 3.8 < costs[4000] / costs[1000] < 6.5, (sort.__name__, costs)


def test_quick_sort_survives_the_inputs_that_break_a_naive_version():
    for numbers in (list(range(50000)), list(range(50000, 0, -1)), [3] * 50000):
        started = time.perf_counter()
        assert quick_sort(numbers) == sorted(numbers)
        assert time.perf_counter() - started < 5


# ------------------------------------------------------------
# Searching
# ------------------------------------------------------------
def test_linear_search_visits_everything():
    result = linear_search(["ana", "ben", "ann", "cy"], lambda name: name.startswith("an"))
    assert (result.positions, result.comparisons) == ((0, 2), 4)
    assert linear_search([], lambda _: True).comparisons == 0


def test_binary_search_matches_a_linear_search():
    rng = random.Random(4)
    keys = sorted(rng.choice("abcdef") + str(rng.randrange(300)) for _ in range(2000))
    for _ in range(300):
        target = rng.choice("abcdefg") + str(rng.randrange(320))
        counter = OperationCount()
        position = binary_search(keys, target, counter)
        if target in keys:
            assert keys[position] == target and position == keys.index(target)
        else:
            assert position is None
        assert counter.comparisons <= 13        # log2(2000) is about 11
        assert lower_bound(keys, target) == sum(1 for key in keys if key < target)


def test_prefix_range_finds_exactly_the_names_starting_with_the_text():
    rng = random.Random(9)
    names = sorted(
        "".join(rng.choice("abc") for _ in range(rng.randrange(1, 6))) for _ in range(1500))
    for prefix in ("", "a", "ab", "abc", "bca", "cc", "zzz", "abca"):
        counter = OperationCount()
        found = [names[i] for i in prefix_range(names, prefix, counter)]
        assert found == [name for name in names if name.startswith(prefix)]
        assert counter.comparisons <= 2 * 12


# ------------------------------------------------------------
# Duplicates
# ------------------------------------------------------------
def _reference_distance(a, b):
    table = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        table[i][0] = i
    for j in range(len(b) + 1):
        table[0][j] = j
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            table[i][j] = min(table[i - 1][j] + 1, table[i][j - 1] + 1,
                              table[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
    return table[-1][-1]


@pytest.mark.parametrize(("first", "second", "distance"), [
    ("", "", 0), ("", "abc", 3), ("garcia", "garcia", 0), ("garcia", "garsia", 1),
    ("kitten", "sitting", 3), ("santos", "santo", 1), ("cruz", "cruze", 1),
    ("reyes", "reys", 1), ("abc", "xyz", 3),
])
def test_levenshtein_known_values(first, second, distance):
    assert levenshtein(first, second) == distance == levenshtein(second, first)


def test_levenshtein_matches_a_reference_on_random_text_and_honours_the_limit():
    rng = random.Random(6)
    for _ in range(400):
        a = "".join(rng.choice("abc") for _ in range(rng.randrange(0, 9)))
        b = "".join(rng.choice("abc") for _ in range(rng.randrange(0, 9)))
        exact = _reference_distance(a, b)
        assert levenshtein(a, b) == exact
        for limit in (0, 1, 2, 3):
            assert levenshtein(a, b, limit) == (exact if exact <= limit else limit + 1)


def test_names_are_normalised_like_the_database_does():
    assert normalise("  Peña   DE la Cruz ") == "pena de la cruz"
    assert normalise(None) == ""
    born = datetime.date(1990, 5, 17)
    assert identity_key("PEÑA", " Maria ", None, "", born) == \
        identity_key("pena", "maria", "", None, born) == "pena|maria|||1990-05-17"


def test_exact_duplicates_with_a_set():
    people = [("Cruz", "Ana"), ("Reyes", "Eva"), ("cruz", "ana "), ("Cruz", "Ana"),
              ("Santos", "Jo")]
    scan = exact_duplicates(people, lambda p: normalise(p[0] + "|" + p[1]))
    assert scan.checked == 5 and len(scan.groups) == 1
    assert scan.groups[0] == (("Cruz", "Ana"), ("cruz", "ana "), ("Cruz", "Ana"))
    assert exact_duplicates([], lambda p: p).groups == ()


def test_similar_names_are_close_but_not_identical():
    candidates = ["Garsia Maria", "Garcia Maria", "Gomez Maria", "Garcia Mario", "Reyes Eva"]
    found = similar_names("Garcia Maria", candidates, lambda name: name)
    assert [(item.record, item.distance) for item in found] == [
        ("Garsia Maria", 1), ("Garcia Mario", 1)]
    again = similar_names("garcia maria", candidates, lambda name: name, include_identical=True)
    assert again[0].distance == 0 and again[0].record == "Garcia Maria"
    assert similar_names("Garcia", candidates, lambda name: name, maximum_distance=0) == []


# ------------------------------------------------------------
# Benchmarks
# ------------------------------------------------------------
def test_search_comparison_rows():
    rng = random.Random(12)
    surnames = [rng.choice(["Santos", "Reyes", "Cruz", "Garcia", "Santiago", "Sanchez"])
                for _ in range(4000)]
    rows = {row.algorithm: row for row in compare_searches(surnames, "san")}
    assert rows["Linear search (contains)"].comparisons == 4000
    assert rows["Binary search (prefix)"].comparisons <= 26
    expected = sum(1 for name in surnames if name.lower().startswith("san"))
    assert f"{expected:,} start with" in rows["Binary search (prefix)"].result
    exact = compare_searches(surnames, "Cruz")
    assert f"{surnames.count('Cruz'):,} named exactly" in exact[-1].result
    assert exact[-1].comparisons <= 4


def test_sort_comparison_rows_agree_with_sorted():
    rng = random.Random(13)
    rows = compare_sorts([rng.randrange(5000) for _ in range(3000)], lambda n: n, "number")
    assert [row.algorithm.split(" ")[0] for row in rows] == ["Merge", "Quick", "Python"]
    assert all("DIFFERS" not in row.result for row in rows)
    assert rows[0].comparisons > 3000 and rows[2].comparisons is None


def test_quick_find_index():
    index = QuickFindIndex([(number, f"record {number}") for number in range(1, 3001)])
    hit = index.lookup(2500)
    assert hit.found == "record 2500" and hit.scan_comparisons == 2500
    assert hit.hash_comparisons < 10
    miss = index.lookup(99999)
    assert miss.found is None and miss.scan_comparisons == 3000
    stats = index.statistics()
    assert stats.size == 3000 and stats.load_factor <= 0.75


def test_duplicate_report():
    born = datetime.date(1990, 1, 1)
    people = [("Garcia", "Maria", born), ("Garsia", "Maria", born), ("Reyes", "Eva", born),
              ("Garcia", "Maria", born), ("Garcia", "Mario", datetime.date(1991, 1, 1))]
    report = find_duplicates(
        people, lambda p: normalise(f"{p[0]}|{p[1]}|{p[2]}"), lambda p: p[2],
        lambda p: f"{p[0]} {p[1]}")
    assert (report.checked, report.exact_groups) == (5, 1)
    assert report.near_total == 2 and report.near_comparisons == 6
    assert {pair[2] for pair in report.near_pairs} == {1}


def test_coverage_levels():
    edges = [("zone 1", "street A"), ("zone 2", "street A"), ("zone 2", "street B"),
             ("zone 3", "street B"), ("zone 4", "street Z")]
    levels = coverage_levels(edges, "zone 1")
    assert levels == [["zone 1"], ["street A"], ["zone 2"], ["street B"], ["zone 3"]]
    assert coverage_levels(edges, "nowhere") == []
