"""Transactions, audit context and connection handling of the Database class."""

import pytest

from app.core.credentials import get_database_password
from app.core.database import Database
from app.core.exceptions import DatabaseUnavailableError, TransactionAbortedError
from tests.integration.helpers import run, unique

INSERT_STREET = "INSERT INTO streets (name) VALUES (%s)"
FIND_STREET = "SELECT id FROM streets WHERE name = %s"


def _kill(root_db, database):
    connection_id = database.query_one("SELECT CONNECTION_ID() AS id")["id"]
    run(root_db, "KILL %s", (connection_id,))
    return connection_id


def test_transaction_commits_all_changes(db, root_db):
    first, second = unique("Street"), unique("Street")
    with db.transaction():
        db.execute(INSERT_STREET, (first,))
        db.execute(INSERT_STREET, (second,))
    assert run(root_db, FIND_STREET, (first,)) and run(root_db, FIND_STREET, (second,))


def test_error_rolls_everything_back(db):
    name = unique("Street")
    with pytest.raises(ZeroDivisionError):
        with db.transaction():
            db.execute(INSERT_STREET, (name,))
            1 / 0
    assert db.query_one(FIND_STREET, (name,)) is None
    assert not db.in_transaction


def test_nested_block_joins_the_outer_transaction(db):
    name = unique("Street")
    with pytest.raises(ZeroDivisionError):
        with db.transaction():
            with db.transaction():
                db.execute(INSERT_STREET, (name,))
            1 / 0
    assert db.query_one(FIND_STREET, (name,)) is None


def test_swallowed_inner_failure_still_rolls_back(db):
    name = unique("Street")
    with pytest.raises(TransactionAbortedError):
        with db.transaction():
            db.execute(INSERT_STREET, (name,))
            try:
                with db.transaction():
                    raise ValueError("inner step failed")
            except ValueError:
                pass
    assert db.query_one(FIND_STREET, (name,)) is None


def test_purge_style_calls_are_refused_inside_a_transaction(db):
    with db.transaction():
        with pytest.raises(RuntimeError):
            db.execute_outside_transaction("CALL sp_purge_inhabitant(%s, %s)", (0, 0))


def test_reads_see_changes_committed_by_others(db, root_db):
    name = unique("Street")
    assert db.query_one(FIND_STREET, (name,)) is None
    run(root_db, INSERT_STREET, (name,))
    root_db.commit()
    assert db.query_one(FIND_STREET, (name,)) is not None


def test_values_are_never_executed_as_sql(db):
    hostile = unique("x'); DROP TABLE streets; --")
    db.execute(INSERT_STREET, (hostile,))
    assert db.query_one(FIND_STREET, (hostile,)) is not None
    assert db.query_all(FIND_STREET, ("' OR '1'='1",)) == ()


def test_audit_context_survives_a_lost_connection(db, root_db, accounts):
    db.set_audit_user(accounts.staff_id)
    old_id = _kill(root_db, db)
    row = db.query_one(
        "SELECT CONNECTION_ID() AS id, @app_user_id AS user_id, @app_workstation AS pc"
    )
    assert row["id"] != old_id
    assert (row["user_id"], row["pc"]) == (accounts.staff_id, "TEST-PC")


def test_connection_lost_during_a_transaction_saves_nothing(db, root_db):
    name = unique("Street")
    with pytest.raises(DatabaseUnavailableError):
        with db.transaction():
            db.execute(INSERT_STREET, (name,))
            _kill(root_db, db)
            db.execute(INSERT_STREET, (unique("Street"),))
    assert db.query_one(FIND_STREET, (name,)) is None


@pytest.mark.parametrize(("password", "port_offset"), [("wrong-password", 0), (None, 1)])
def test_unreachable_database_gives_a_clear_error(
    dba_settings, database_name, password, port_offset
):
    password = password or get_database_password("rbi_app")
    with pytest.raises(DatabaseUnavailableError, match="Cannot connect"):
        Database.open(
            "rbi_app", password, database_name, dba_settings.host,
            dba_settings.port + port_offset,
        )
