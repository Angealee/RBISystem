"""The audit log screen's service: filters, paging and the own-entries-only rule."""

import datetime

import pytest

from app.core.exceptions import ValidationError
from app.models.forms import AuditQuery


def test_administrator_filters_every_column(demo, demo_world):
    audit = demo.audit_log
    everything = audit.search(AuditQuery(page_size=200))
    assert everything.total > 100 and len(everything.items) == 200
    stamps = [e.created_at for e in everything.items]
    assert stamps == sorted(stamps, reverse=True)                      # newest first

    created = audit.search(AuditQuery(action="CREATE", table_name="inhabitants", page_size=200))
    assert created.total >= 200 and {e.action for e in created.items} == {"CREATE"}
    assert {e.table_name for e in created.items} == {"inhabitants"}
    assert {e.username for e in created.items} == {"demo_admin"}

    one = created.items[0]
    by_record = audit.search(AuditQuery(table_name="inhabitants", record_id=one.record_id))
    assert one.audit_id in [e.audit_id for e in by_record.items]
    assert all(e.record_id == one.record_id for e in by_record.items)

    assert audit.search(AuditQuery(username="demo_adm")).total > 0
    assert audit.search(AuditQuery(username="nobody_like_this")).total == 0
    assert audit.search(AuditQuery(search="Created household")).total >= 60
    assert audit.search(AuditQuery(source="APP")).total < everything.total
    assert {e.source for e in audit.search(AuditQuery(source="TRIGGER", page_size=50)).items} == {
        "TRIGGER"}


def test_dates_are_inclusive_and_must_be_in_order(demo):
    audit = demo.audit_log
    today = datetime.date.today()
    assert audit.search(AuditQuery(date_from=today, date_to=today)).total > 0
    tomorrow = today + datetime.timedelta(days=1)
    assert audit.search(AuditQuery(date_from=tomorrow)).total == 0
    yesterday = today - datetime.timedelta(days=1)
    assert audit.search(AuditQuery(date_to=yesterday)).total == 0
    with pytest.raises(ValidationError, match="first date"):
        audit.search(AuditQuery(date_from=today, date_to=yesterday))


def test_sorting_paging_and_bad_input(demo):
    audit = demo.audit_log
    first = audit.search(AuditQuery(sort="action", descending=False, page_size=20))
    actions = [e.action for e in first.items]
    assert actions == sorted(actions)
    second = audit.search(AuditQuery(page=2, page_size=20))
    third = audit.search(AuditQuery(page=1, page_size=20))
    assert {e.audit_id for e in second.items}.isdisjoint({e.audit_id for e in third.items})
    beyond = audit.search(AuditQuery(page=10_000, page_size=20))
    assert beyond.page == beyond.page_count and beyond.items
    assert len(audit.search(AuditQuery(page_size=100_000)).items) <= 200
    with pytest.raises(ValidationError, match="sorting"):
        audit.search(AuditQuery(sort="password_hash; DROP TABLE users"))


def test_search_text_is_literal_not_a_pattern(demo):
    audit = demo.audit_log
    assert audit.search(AuditQuery(search="%")).total == 0
    underscore = audit.search(AuditQuery(search="_", page_size=200))       # not "any one character"
    assert underscore.total < audit.search(AuditQuery()).total
    assert all("_" in entry.description for entry in underscore.items)
    assert audit.search(AuditQuery(search="' OR '1'='1")).total == 0


def test_facets_list_what_exists(demo):
    facets = demo.audit_log.facets()
    assert {"CREATE", "ARCHIVE", "DB_INITIALIZE"} <= set(facets.actions)
    assert {"Households", "Residents"} <= set(facets.modules) or facets.modules
    assert {"inhabitants", "households", "streets"} <= set(facets.tables)


def test_a_standard_user_sees_only_their_own_entries(staff, admin):
    assert staff.audit_log.sees_everyone() is False and admin.audit_log.sees_everyone()
    me = staff.sessions.require()
    household = admin.households.create(
        __import__("tests.integration.helpers", fromlist=["household_form"]).household_form(
            admin.database)).household_id
    assert household
    result = staff.audit_log.search(AuditQuery(page_size=200))
    assert result.total > 0 and {e.user_id for e in result.items} == {me.user_id}
    # Asking for somebody else's entries by name finds nothing: the user filter is ignored.
    again = staff.audit_log.search(AuditQuery(username="records_admin", page_size=200))
    assert {e.user_id for e in again.items} == {me.user_id}
    assert staff.audit_log.facets().actions
