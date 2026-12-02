"""Phase 5 on a database of made-up households: Explorer, Insights, similar-name warnings."""

import datetime

import pytest

from app.core.exceptions import SimilarRecordError, ValidationError
from app.services.explorer_service import LEVEL_NAMES
from app.structures.linked_queue import LinkedQueue
from tests.integration.helpers import household_form, letters, resident_form, run


# ------------------------------------------------------------
# The demo data itself
# ------------------------------------------------------------
def test_demo_data_is_complete_and_follows_the_rules(demo_world, demo_db):
    summary = demo_world.summary
    counts = run(demo_db, "SELECT (SELECT COUNT(*) FROM households) AS households, "
                          "(SELECT COUNT(*) FROM inhabitants) AS residents, "
                          "(SELECT COUNT(*) FROM inhabitants WHERE archived_at IS NOT NULL) AS gone")[0]
    assert counts["households"] == summary.households == 60
    assert counts["residents"] == summary.residents
    assert counts["gone"] == summary.archived
    assert summary.near_duplicates >= 1

    # Exactly one active head in every household.
    heads = run(demo_db, "SELECT household_id, COUNT(*) AS n FROM inhabitants "
                         "WHERE relationship_to_head = 'Head' AND archived_at IS NULL "
                         "GROUP BY household_id")
    assert len(heads) == 60 and {row["n"] for row in heads} == {1}

    # The audit trail attributes every insert to the Administrator, not to DIRECT_SQL.
    audited = run(demo_db, "SELECT COUNT(*) AS n FROM audit_trails WHERE table_name = 'inhabitants' "
                           "AND action = 'CREATE' AND user_id = %s", (demo_world.admin.user_id,))[0]
    assert audited["n"] == summary.residents


def test_demo_data_is_repeatable_with_the_same_seed(dba_settings, demo_world):
    """The generator is deterministic, so a defense demo looks the same every time."""
    from scripts.seed_demo import _Maker
    import random

    first = _Maker(random.Random(11), datetime.date(2026, 12, 1))
    second = _Maker(random.Random(11), datetime.date(2026, 12, 1))
    assert [m.last_name for m in first.family()] == [m.last_name for m in second.family()]


# ------------------------------------------------------------
# Address Explorer
# ------------------------------------------------------------
def test_explorer_tree_matches_the_database(demo, demo_db):
    result = demo.explorer.tree()
    assert result.level_names == LEVEL_NAMES
    active_residents = run(demo_db, "SELECT COUNT(*) AS n FROM inhabitants i "
                                    "JOIN households h ON h.id = i.household_id "
                                    "WHERE i.archived_at IS NULL AND h.archived_at IS NULL")[0]["n"]
    active_households = run(demo_db, "SELECT COUNT(*) AS n FROM households "
                                     "WHERE archived_at IS NULL")[0]["n"]
    counts = result.level_counts
    assert counts[0] == 1                       # the barangay
    assert counts[4] == active_households       # households
    assert counts[5] == active_residents        # residents
    assert result.tree.depth_first().__next__() is result.tree.root


def test_explorer_children_are_sorted_with_the_projects_own_algorithms(demo):
    tree = demo.explorer.tree().tree
    checked_households = checked_residents = 0
    for node in tree.depth_first():
        kinds = {child.kind for child in node.children}
        if kinds == {"household"}:
            numbers = [child.payload[1] for child in node.children]
            assert numbers == sorted(numbers)
            checked_households += 1
        elif kinds == {"resident"}:
            keys = [child.payload[1] for child in node.children]
            assert keys == sorted(keys)
            checked_residents += 1
    assert checked_households and checked_residents


def test_explorer_totals_are_in_the_labels(demo):
    tree = demo.explorer.tree().tree
    for zone in tree.root.children:
        shown = int(zone.label.rsplit("(", 1)[1].rstrip(")").replace(",", ""))
        below = sum(1 for node in _walk(zone) if node.kind == "resident")
        assert shown == below


def _walk(node):
    yield node
    for child in node.children:
        yield from _walk(child)


def test_explorer_needs_the_address_permission(sign_in):
    staff = sign_in("staff")
    assert staff.explorer.tree().level_counts[0] == 1  # Standard Users may read the address tree


# ------------------------------------------------------------
# Algorithm Insights
# ------------------------------------------------------------
def test_insights_loads_and_every_lab_runs(demo, demo_world):
    insights = demo.insights
    data = insights.load()
    assert len(data.households) <= 60 and len(data.residents) > 100

    surname = data.residents[0].last_name
    rows = {row.algorithm: row for row in insights.search_lab(data, surname)}
    names = " ".join(rows).lower()
    assert "linear" in names and "binary" in names and "hash" in names
    assert all(row.microseconds >= 0 for row in rows.values())

    for which in ("residents_name", "households_number", "households_members"):
        sorts = insights.sort_lab(data, which, 0)
        assert len(sorts) >= 3
        custom = [row for row in sorts if "built-in" not in row.result]
        assert len(custom) >= 2 and all("same order as sorted()" in row.result for row in custom)
    with pytest.raises(ValidationError):
        insights.sort_lab(data, "password", 0)
    with pytest.raises(ValidationError):
        insights.search_lab(data, "  ")


def test_quick_find_uses_a_hash_table_and_agrees_with_a_scan(demo):
    data = demo.insights.load()
    finder = demo.insights.quick_finder(data)
    person = data.residents[len(data.residents) // 2]
    outcome = finder.find(f"#{person.id}")
    assert outcome.kind == "resident" and outcome.result.found.id == person.id
    assert outcome.result.hash_comparisons < outcome.result.scan_comparisons

    household = data.households[0]
    found = finder.find(household.household_number.lower())   # case does not matter
    assert found.kind == "household" and found.result.found.id == household.id
    assert finder.find("999999").result.found is None
    assert finder.find("HH-NOPE").result.found is None
    with pytest.raises(ValidationError):
        finder.find("   ")


def test_duplicate_lab_finds_the_planted_near_duplicates(demo, demo_world):
    report = demo.insights.duplicate_lab(demo.insights.load())
    assert report.exact_groups == 0               # the database refuses exact duplicates
    assert report.near_total >= demo_world.summary.near_duplicates
    assert all(distance <= 2 for _, _, distance in report.near_pairs)


def test_coverage_walks_from_a_zone_outwards(demo):
    data = demo.insights.load()
    zones = demo.insights.coverage_zones(data)
    assert zones
    levels = demo.insights.coverage(data, zones[0][0])
    assert levels[0] == [f"Zone: {zones[0][1]}"]
    assert len(levels) >= 2 and all(level for level in levels)


def test_insights_queue_is_first_in_first_out(admin, staff):
    household_id = admin.households.create(household_form(admin.database)).household_id
    marker = "Q" + letters(6)
    for suffix in "abc":
        staff.inhabitants.add(household_id, resident_form(
            last_name=marker + suffix, date_of_birth=datetime.date(1985, 1, ord(suffix) - 96)))
    queue = admin.insights.registration_queue()
    assert isinstance(queue, LinkedQueue)
    names = [item.full_name for item in queue if marker in item.full_name]
    assert [name.split(",")[0] for name in names] == [marker + suffix for suffix in "abc"]
    assert queue.peek().submitted_at <= list(queue)[-1].submitted_at


# ------------------------------------------------------------
# Similar-name warnings
# ------------------------------------------------------------
def test_adding_a_very_similar_person_asks_for_confirmation(admin):
    household_id = admin.households.create(household_form(admin.database)).household_id
    surname = "Garcia" + letters(5)
    born = datetime.date(1979, 3, 9)
    first = admin.inhabitants.add(household_id, resident_form(
        last_name=surname, first_name="Maricel", date_of_birth=born,
        relationship_to_head="Head"))
    assert not first.queued

    twin = resident_form(last_name=surname.replace("Garcia", "Garsia"), first_name="Maricel",
                         date_of_birth=born, relationship_to_head="Spouse")
    with pytest.raises(SimilarRecordError) as warning:
        admin.inhabitants.add(household_id, twin)
    assert "press the button again" in str(warning.value)
    assert [match.id for match in warning.value.matches] == [first.record_id]
    assert admin.inhabitants.add(household_id, twin, confirm_similar=True).record_id


def test_a_different_birth_date_is_not_a_warning(admin):
    household_id = admin.households.create(household_form(admin.database)).household_id
    surname = "Reyes" + letters(5)
    admin.inhabitants.add(household_id, resident_form(
        last_name=surname, date_of_birth=datetime.date(1970, 1, 1), relationship_to_head="Head"))
    other = resident_form(last_name=surname.replace("Reyes", "Reyez"),
                          date_of_birth=datetime.date(1970, 1, 2))
    assert admin.inhabitants.add(household_id, other).record_id


def test_a_similar_household_head_is_warned_about_too(admin):
    household_id = admin.households.create(household_form(admin.database)).household_id
    surname = "Bautista" + letters(3) + "a"
    born = datetime.date(1966, 6, 6)
    admin.inhabitants.add(household_id, resident_form(
        last_name=surname, first_name="Rodel", date_of_birth=born, relationship_to_head="Head"))
    head = resident_form(last_name=surname[:-1] + "x", first_name="Rodel", date_of_birth=born)
    form = household_form(admin.database)
    with pytest.raises(SimilarRecordError):
        admin.households.create(form, head)
    assert admin.households.create(form, head, confirm_similar=True).household_id


def test_reviewer_sees_similar_names_in_the_registration_details(admin, staff):
    household_id = admin.households.create(household_form(admin.database)).household_id
    surname = "Navarro" + letters(4) + "a"
    born = datetime.date(1988, 8, 8)
    existing = admin.inhabitants.add(household_id, resident_form(
        last_name=surname, first_name="Jocelyn", date_of_birth=born,
        relationship_to_head="Head")).record_id
    request = staff.inhabitants.add(household_id, resident_form(
        last_name=surname[:-1] + "q", first_name="Jocelyn", date_of_birth=born),
        confirm_similar=True)
    assert request.queued
    details = admin.registrations.details(request.record_id)
    assert existing in [match.id for match in details.matches]
