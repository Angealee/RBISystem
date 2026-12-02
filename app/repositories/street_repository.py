"""SQL for the `streets` table."""

from app.repositories.lookup_repository import LookupRepository


class StreetRepository(LookupRepository):
    """Registered street names."""

    LIST_SQL = (
        "SELECT s.id, s.name, COUNT(h.id) AS household_count FROM streets s "
        "LEFT JOIN households h ON h.street_id = s.id GROUP BY s.id, s.name ORDER BY s.name"
    )
    INSERT_SQL = "INSERT INTO streets (name) VALUES (%s)"
    RENAME_SQL = "UPDATE streets SET name = %s WHERE id = %s"
    EXISTS_SQL = "SELECT id FROM streets WHERE id = %s FOR UPDATE"
    DELETE_SQL = "DELETE FROM streets WHERE id = %s"
