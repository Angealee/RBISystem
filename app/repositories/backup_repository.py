"""SQL for backing up and restoring the business data.

Detailed:
    Only the tables of residents and addresses are backed up and restored:
    streets, zones, sitios, households, residents and registrations. Accounts,
    roles, permissions, the barangay and the audit trail are not part of a
    backup and a restore never touches them (the audit trail is append-only).

    Every statement is written out in full, in constants, so that no SQL is ever
    built from text. Columns that the database calculates (identity keys, the
    one-head-per-household key) are never read or written. Backup reads with the
    read-only rbi_backup account; restore writes with the administrator account
    typed in at restore time. Triggers stay active during a restore: every
    restored row is recorded in the audit trail under the administrator who
    restored it.
"""

from app.repositories.base_repository import BaseRepository

# Parents before children. A restore deletes in the reverse order.
TABLES = (
    "streets",
    "zone",
    "sitio",
    "households",
    "inhabitants",
    "inhabitant_registrations",
)

COLUMNS = {
    "streets": (
        "id", "name", "created_at", "updated_at",
    ),
    "zone": (
        "id", "name", "created_at", "updated_at",
    ),
    "sitio": (
        "id", "name", "created_at", "updated_at",
    ),
    "households": (
        "id", "barangay_id", "household_number", "house_no", "street_id", "zone_id", "sitio_id", "archived_at", "archived_by", "archive_reason", "created_at", "updated_at",
    ),
    "inhabitants": (
        "id", "household_id", "member_number", "relationship_to_head", "last_name", "first_name", "middle_name", "ext", "date_of_birth", "place_of_birth", "sex", "marital_status", "citizenship", "occupation", "archived_at", "archived_by", "archive_reason", "created_at", "updated_at",
    ),
    "inhabitant_registrations": (
        "request_id", "household_id", "relationship_to_head", "last_name", "first_name", "middle_name", "ext", "date_of_birth", "place_of_birth", "sex", "marital_status", "citizenship", "occupation", "status", "submitted_by", "submitted_at", "reviewed_by", "reviewed_at", "review_remarks", "approved_inhabitant_id", "updated_at",
    ),
}

BACKUP_READ_SQL = {
    "streets": (
        "SELECT id, name, created_at, updated_at FROM streets ORDER BY id"
    ),
    "zone": (
        "SELECT id, name, created_at, updated_at FROM zone ORDER BY id"
    ),
    "sitio": (
        "SELECT id, name, created_at, updated_at FROM sitio ORDER BY id"
    ),
    "households": (
        "SELECT id, barangay_id, household_number, house_no, street_id, "
        "zone_id, sitio_id, archived_at, archived_by, archive_reason, "
        "created_at, updated_at FROM households ORDER BY id"
    ),
    "inhabitants": (
        "SELECT id, household_id, member_number, relationship_to_head, "
        "last_name, first_name, middle_name, ext, date_of_birth, "
        "place_of_birth, sex, marital_status, citizenship, occupation, "
        "archived_at, archived_by, archive_reason, created_at, updated_at FROM "
        "inhabitants ORDER BY id"
    ),
    "inhabitant_registrations": (
        "SELECT request_id, household_id, relationship_to_head, last_name, "
        "first_name, middle_name, ext, date_of_birth, place_of_birth, sex, "
        "marital_status, citizenship, occupation, status, submitted_by, "
        "submitted_at, reviewed_by, reviewed_at, review_remarks, "
        "approved_inhabitant_id, updated_at FROM inhabitant_registrations ORDER "
        "BY request_id"
    ),
}

BACKUP_COUNT_SQL = {
    "streets": "SELECT COUNT(*) AS total FROM streets",
    "zone": "SELECT COUNT(*) AS total FROM zone",
    "sitio": "SELECT COUNT(*) AS total FROM sitio",
    "households": "SELECT COUNT(*) AS total FROM households",
    "inhabitants": "SELECT COUNT(*) AS total FROM inhabitants",
    "inhabitant_registrations": "SELECT COUNT(*) AS total FROM inhabitant_registrations",
}

BACKUP_INSERT_SQL = {
    "streets": (
        "INSERT INTO streets (id, name, created_at, updated_at) VALUES (%s, %s, "
        "%s, %s)"
    ),
    "zone": (
        "INSERT INTO zone (id, name, created_at, updated_at) VALUES (%s, %s, "
        "%s, %s)"
    ),
    "sitio": (
        "INSERT INTO sitio (id, name, created_at, updated_at) VALUES (%s, %s, "
        "%s, %s)"
    ),
    "households": (
        "INSERT INTO households (id, barangay_id, household_number, house_no, "
        "street_id, zone_id, sitio_id, archived_at, archived_by, "
        "archive_reason, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, "
        "%s, %s, %s, %s, %s, %s, %s)"
    ),
    "inhabitants": (
        "INSERT INTO inhabitants (id, household_id, member_number, "
        "relationship_to_head, last_name, first_name, middle_name, ext, "
        "date_of_birth, place_of_birth, sex, marital_status, citizenship, "
        "occupation, archived_at, archived_by, archive_reason, created_at, "
        "updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
        "%s, %s, %s, %s, %s, %s, %s)"
    ),
}

# A registration is first stored as Pending and then decided, because the database's
# triggers only accept new registrations in that state.
REGISTRATION_INSERT = (
    "INSERT INTO inhabitant_registrations (request_id, household_id, "
    "relationship_to_head, last_name, first_name, middle_name, ext, "
    "date_of_birth, place_of_birth, sex, marital_status, citizenship, "
    "occupation, status, submitted_by, submitted_at, updated_at) VALUES "
    "(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Pending', %s, "
    "%s, %s)"
)
REGISTRATION_PENDING_COLUMNS = ("request_id", "household_id", "relationship_to_head", "last_name", "first_name", "middle_name", "ext", "date_of_birth", "place_of_birth", "sex", "marital_status", "citizenship", "occupation", "submitted_by", "submitted_at", "updated_at",)
REGISTRATION_DECIDE = (
    "UPDATE inhabitant_registrations SET status = %s, reviewed_by = %s, "
    "reviewed_at = %s, review_remarks = %s, approved_inhabitant_id = %s, "
    "updated_at = %s WHERE request_id = %s"
)



class BackupRepository(BaseRepository):
    """Reads the business tables for a backup and writes them back for a restore."""

    def read(self, table: str) -> list[dict]:
        """Summary: Every row of one table, oldest id first."""
        return list(self._database.query_all(BACKUP_READ_SQL[table]))

    def count(self, table: str) -> int:
        """Summary: How many rows a table holds."""
        return int(self._database.query_one(BACKUP_COUNT_SQL[table])["total"])

    def wipe(self) -> None:
        """Summary: Delete every row of the business tables (children first)."""
        self._database.execute("DELETE FROM inhabitant_registrations")
        self._database.execute("DELETE FROM inhabitants")
        self._database.execute("DELETE FROM households")
        self._database.execute("DELETE FROM sitio")
        self._database.execute("DELETE FROM zone")
        self._database.execute("DELETE FROM streets")

    def insert(self, table: str, row: dict) -> None:
        """Summary: Write one backed-up row.

        Detailed:
            A decided registration is stored Pending and then decided, so the
            triggers see the same two steps as in normal use.
        """
        if table != "inhabitant_registrations":
            self._database.execute(
                BACKUP_INSERT_SQL[table], tuple(row[column] for column in COLUMNS[table]))
            return
        self._database.execute(
            REGISTRATION_INSERT,
            tuple(row[column] for column in REGISTRATION_PENDING_COLUMNS))
        if row["status"] != "Pending":
            self._database.execute(REGISTRATION_DECIDE, (
                row["status"], row["reviewed_by"], row["reviewed_at"], row["review_remarks"],
                row["approved_inhabitant_id"], row["updated_at"], row["request_id"]))
