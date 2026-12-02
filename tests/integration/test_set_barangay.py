"""scripts/set_barangay.py: replacing the sample barangay name."""

import pytest

from app.core.database import Database
from app.repositories.barangay_repository import BarangayRepository
from scripts.set_barangay import clean, set_barangay
from tests.integration.helpers import run


@pytest.fixture
def dba_database(dba_settings, demo_world):
    database = Database.open(dba_settings.user, dba_settings.password, demo_world.database_name,
                             dba_settings.host, dba_settings.port)
    original = BarangayRepository(database).current()
    yield database
    set_barangay(database, original.region, original.province, original.city, original.barangay)
    database.close()


def test_the_name_is_changed_and_audited(dba_database, demo_world, demo_db):
    set_barangay(dba_database, "Region III", "Bulacan", "  Malolos  City ", "Sumapang Matanda")
    current = BarangayRepository(dba_database).current()
    assert (current.region, current.province, current.city, current.barangay) == (
        "Region III", "Bulacan", "Malolos City", "Sumapang Matanda")   # spaces tidied
    row = run(demo_db, "SELECT username, action FROM audit_trails WHERE table_name = "
                       "'barangay_name' ORDER BY audit_id DESC LIMIT 1")[0]
    assert row["username"] == "DIRECT_SQL" and row["action"] == "UPDATE"


def test_the_change_can_be_attributed_to_an_account(dba_database, demo_world, demo_db):
    set_barangay(dba_database, "Region IV-A", "Laguna", "Calamba", "Real Barangay",
                 as_user=demo_world.admin.username)
    row = run(demo_db, "SELECT username FROM audit_trails WHERE table_name = 'barangay_name' "
                       "ORDER BY audit_id DESC LIMIT 1")[0]
    assert row["username"] == demo_world.admin.username


def test_bad_values_are_refused(dba_database):
    before = BarangayRepository(dba_database).current()
    for values in (("", "P", "C", "B"), ("R", "  ", "C", "B"), ("R", "P", "C", "B" * 151)):
        with pytest.raises(ValueError):
            set_barangay(dba_database, *values)
    with pytest.raises(ValueError, match="no account named"):
        set_barangay(dba_database, "R", "P", "C", "B", as_user="nobody_here")
    assert BarangayRepository(dba_database).current() == before
    assert clean("  a   b ", "X") == "a b"


def test_reports_show_the_new_name(dba_database, demo, tmp_path):
    set_barangay(dba_database, "Region III", "Bulacan", "Malolos", "Sumapang Matanda")
    header = demo.reports._header("Title", demo.sessions.require())
    assert header.location == "Sumapang Matanda, Malolos, Bulacan"
