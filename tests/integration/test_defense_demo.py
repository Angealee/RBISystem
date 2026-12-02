"""scripts/defense_demo.py: every forbidden action is refused and nothing is changed."""

from app.core.credentials import get_database_password
from app.core.database import connect_database
from scripts.defense_demo import ATTEMPTS, run_attempts
from tests.integration.helpers import run


def test_every_hostile_statement_is_refused_and_nothing_changes(dba_settings, demo_world, demo_db):
    before = {t: run(demo_db, f"SELECT COUNT(*) AS n FROM {t}")[0]["n"]
              for t in ("inhabitants", "households", "users", "audit_trails", "zone", "streets")}
    connection = connect_database(
        "rbi_app", get_database_password("rbi_app"), demo_world.database_name,
        dba_settings.host, dba_settings.port, autocommit=False)
    try:
        results = run_attempts(connection)
    finally:
        connection.rollback()
        connection.close()
    assert len(results) == len(ATTEMPTS) >= 15
    assert [title for title, refused, _ in results if not refused] == []
    after = {t: run(demo_db, f"SELECT COUNT(*) AS n FROM {t}")[0]["n"] for t in before}
    assert after == before
    assert all(answer for _, _, answer in results)
