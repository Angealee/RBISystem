"""Streets, zones and sitios."""

import pytest

from app.core.exceptions import (
    DuplicateRecordError, PermissionDeniedError, RecordInUseError, RecordNotFoundError,
    ValidationError,
)
from app.models.listings import LookupKind
from tests.integration.helpers import events, household_form, letters

KINDS = list(LookupKind)
COLUMN = {LookupKind.STREET: "street_id", LookupKind.ZONE: "zone_id",
          LookupKind.SITIO: "sitio_id"}


def _item(services, kind, record_id):
    return next((i for i in services.address.items(kind) if i.id == record_id), None)


@pytest.mark.parametrize("kind", KINDS)
def test_create_read_update_delete(admin, kind):
    name = f"New {letters()}"
    record_id = admin.address.create(kind, f"   {name.replace(' ', '    ')}  ")
    assert (_item(admin, kind, record_id).name, _item(admin, kind, record_id).household_count) \
        == (name, 0)
    admin.address.rename(kind, record_id, name + " Extension")
    assert _item(admin, kind, record_id).name == name + " Extension"
    admin.address.delete(kind, record_id)
    assert _item(admin, kind, record_id) is None


@pytest.mark.parametrize("kind", KINDS)
def test_a_row_in_use_cannot_be_deleted(admin, kind):
    record_id = admin.address.create(kind, f"Used {letters()}")
    admin.households.create(household_form(admin.database, **{COLUMN[kind]: record_id}))
    assert _item(admin, kind, record_id).household_count == 1
    with pytest.raises(RecordInUseError, match="cannot be deleted"):
        admin.address.delete(kind, record_id)
    assert _item(admin, kind, record_id) is not None


def test_duplicate_names_ignore_letter_case(admin):
    name = f"Twin {letters()}"
    admin.address.create(LookupKind.ZONE, name)
    other = admin.address.create(LookupKind.ZONE, f"Other {letters()}")
    with pytest.raises(DuplicateRecordError, match="already exists"):
        admin.address.create(LookupKind.ZONE, name.upper())
    with pytest.raises(DuplicateRecordError):
        admin.address.rename(LookupKind.ZONE, other, name)


@pytest.mark.parametrize("name", ["", "    ", "x" * 101])
def test_invalid_names(admin, name):
    with pytest.raises(ValidationError):
        admin.address.create(LookupKind.ZONE, name)


def test_missing_rows_are_reported(admin):
    with pytest.raises(RecordNotFoundError):
        admin.address.delete(LookupKind.STREET, 999999)
    with pytest.raises(RecordNotFoundError):
        admin.address.rename(LookupKind.STREET, 999999, "Anything")


def test_standard_user_can_only_read(staff):
    assert staff.address.choices().zones
    for action in (
        lambda: staff.address.create(LookupKind.STREET, "Nope"),
        lambda: staff.address.rename(LookupKind.STREET, 1, "Nope"),
        lambda: staff.address.delete(LookupKind.STREET, 1),
    ):
        with pytest.raises(PermissionDeniedError):
            action()
    session = staff.sessions.require()
    assert events(staff.database, session.user_id)[-1] == "ACCESS_DENIED"


def test_changes_are_audited_with_the_user(admin):
    record_id = admin.address.create(LookupKind.SITIO, f"Audit {letters()}")
    admin.address.delete(LookupKind.SITIO, record_id)
    rows = admin.database.query_all(
        "SELECT action, username FROM audit_trails WHERE table_name = 'sitio' "
        "AND record_id = %s ORDER BY audit_id", (record_id,))
    assert [(r["action"], r["username"]) for r in rows] == [
        ("CREATE", "records_admin"), ("DELETE", "records_admin")]
