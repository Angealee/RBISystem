"""SQL for the `sitio` table."""

from app.repositories.lookup_repository import LookupRepository


class SitioRepository(LookupRepository):
    """Sitio classifications."""

    LIST_SQL = (
        "SELECT s.id, s.name, COUNT(h.id) AS household_count FROM sitio s "
        "LEFT JOIN households h ON h.sitio_id = s.id GROUP BY s.id, s.name ORDER BY s.name"
    )
    INSERT_SQL = "INSERT INTO sitio (name) VALUES (%s)"
    RENAME_SQL = "UPDATE sitio SET name = %s WHERE id = %s"
    EXISTS_SQL = "SELECT id FROM sitio WHERE id = %s FOR UPDATE"
    DELETE_SQL = "DELETE FROM sitio WHERE id = %s"
