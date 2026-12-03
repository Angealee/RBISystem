"""SQL for the Algorithm Insights screen and the Address Explorer.

Detailed:
    These queries load the active records into memory in one go, as plain rows.
    Insights then runs the project's own algorithms on that copy.
"""

from app.models.listings import ExplorerRow, InsightHousehold, InsightResident, ZoneStreetLink
from app.repositories.base_repository import BaseRepository


class InsightsRepository(BaseRepository):
    """Bulk reads of active households and residents."""

    def residents(self) -> tuple[InsightResident, ...]:
        """Summary: Every active resident of an active household."""
        return self._many(
            InsightResident,
            "SELECT i.id, i.last_name, i.first_name, i.middle_name, i.ext, i.date_of_birth, "
            "h.household_number FROM inhabitants i JOIN households h ON h.id = i.household_id "
            "WHERE i.archived_at IS NULL AND h.archived_at IS NULL ORDER BY i.id",
        )

    def households(self) -> tuple[InsightHousehold, ...]:
        """Summary: Every active household with its number of active members."""
        return self._many(
            InsightHousehold,
            "SELECT h.id, h.household_number, h.zone_id, "
            "(SELECT COUNT(*) FROM inhabitants i WHERE i.household_id = h.id "
            " AND i.archived_at IS NULL) AS member_count "
            "FROM households h WHERE h.archived_at IS NULL ORDER BY h.id",
        )

    def zone_street_links(self) -> tuple[ZoneStreetLink, ...]:
        """Summary: Each zone/street pair that an active household shares."""
        return self._many(
            ZoneStreetLink,
            "SELECT DISTINCT z.id AS zone_id, z.name AS zone_name, s.id AS street_id, "
            "s.name AS street_name FROM households h JOIN zone z ON z.id = h.zone_id "
            "JOIN streets s ON s.id = h.street_id WHERE h.archived_at IS NULL "
            "ORDER BY z.name, s.name",
        )

    def explorer_rows(self) -> tuple[ExplorerRow, ...]:
        """Summary: The whole address hierarchy in one join (households without members included)."""
        return self._many(
            ExplorerRow,
            "SELECT z.id AS zone_id, z.name AS zone_name, st.id AS sitio_id, "
            "st.name AS sitio_name, s.id AS street_id, s.name AS street_name, "
            "h.id AS household_id, h.household_number, h.house_no, "
            "i.id AS inhabitant_id, i.last_name, i.first_name, i.middle_name, "
            "i.relationship_to_head "
            "FROM households h "
            "LEFT JOIN zone z ON z.id = h.zone_id "
            "JOIN streets s ON s.id = h.street_id "
            "LEFT JOIN sitio st ON st.id = h.sitio_id "
            "LEFT JOIN inhabitants i ON i.household_id = h.id AND i.archived_at IS NULL "
            "WHERE h.archived_at IS NULL",
        )
