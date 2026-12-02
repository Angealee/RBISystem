"""SQL for the `zone` table."""

from app.repositories.lookup_repository import LookupRepository


class ZoneRepository(LookupRepository):
    """Barangay zones or puroks."""

    LIST_SQL = (
        "SELECT z.id, z.name, COUNT(h.id) AS household_count FROM zone z "
        "LEFT JOIN households h ON h.zone_id = z.id GROUP BY z.id, z.name ORDER BY z.name"
    )
    INSERT_SQL = "INSERT INTO zone (name) VALUES (%s)"
    RENAME_SQL = "UPDATE zone SET name = %s WHERE id = %s"
    EXISTS_SQL = "SELECT id FROM zone WHERE id = %s FOR UPDATE"
    DELETE_SQL = "DELETE FROM zone WHERE id = %s"
