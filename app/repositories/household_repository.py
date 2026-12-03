"""SQL for the `households` table."""

from app.models.forms import HouseholdForm, ListQuery
from app.models.household import Household
from app.models.listings import HouseholdListItem, HouseholdOption
from app.repositories.base_repository import BaseRepository, contains_pattern

SELECT_ITEMS = (
    "SELECT h.id, h.household_number, h.house_no, s.name AS street_name, "
    "z.name AS zone_name, st.name AS sitio_name, "
    "(SELECT CONCAT(i.last_name, ', ', i.first_name) FROM inhabitants i "
    " WHERE i.head_household_id = h.id) AS head_name, "
    "(SELECT COUNT(*) FROM inhabitants i "
    " WHERE i.household_id = h.id AND i.archived_at IS NULL) AS member_count, "
    "h.archived_at, h.updated_at "
    "FROM households h "
    "JOIN streets s ON s.id = h.street_id "
    "LEFT JOIN zone z ON z.id = h.zone_id "
    "LEFT JOIN sitio st ON st.id = h.sitio_id "
)
# Optional filters are written so that the statement never changes.
FILTERS = (
    "WHERE (h.archived_at IS NOT NULL) = %s "
    "AND (%s IS NULL OR h.zone_id = %s) "
    "AND (%s = '' OR h.household_number LIKE %s OR h.house_no LIKE %s OR s.name LIKE %s "
    " OR EXISTS (SELECT 1 FROM inhabitants m WHERE m.household_id = h.id "
    "            AND m.archived_at IS NULL AND m.last_name LIKE %s))"
)
SEARCH_SQL = SELECT_ITEMS + FILTERS
COUNT_SQL = (
    "SELECT COUNT(*) AS total FROM households h JOIN streets s ON s.id = h.street_id "
    + FILTERS
)
ITEM_SQL = SELECT_ITEMS + "WHERE h.id = %s"

SORT_COLUMNS = {
    "number": ("h.household_number", "h.id"),
    "street": ("s.name", "h.house_no", "h.id"),
    "zone": ("z.name", "h.household_number", "h.id"),
    "head": ("head_name", "h.id"),
    "members": ("member_count", "h.id"),
}


class HouseholdRepository(BaseRepository):
    """Households are archived, and purged only through a procedure."""

    def find(self, household_id: int) -> Household | None:
        """Summary: The household with this id, or None."""
        return self._one(Household, "SELECT * FROM households WHERE id = %s", (household_id,))

    def lock(self, household_id: int) -> Household | None:
        """Summary: Read and lock a household until the transaction ends.

        Detailed:
            Every change to a household's members takes this lock first, so two
            users cannot allocate the same member number.
        """
        return self._one(
            Household, "SELECT * FROM households WHERE id = %s FOR UPDATE", (household_id,)
        )

    def list_item(self, household_id: int) -> HouseholdListItem | None:
        """Summary: One household with its address names, head and member count."""
        return self._one(HouseholdListItem, ITEM_SQL, (household_id,))

    def search(self, query: ListQuery) -> tuple[HouseholdListItem, ...]:
        """Summary: One page of households matching the filters."""
        offset = (query.page - 1) * query.page_size
        return self._many(
            HouseholdListItem,
            self._ordered_query(SEARCH_SQL, SORT_COLUMNS, query.sort, query.descending),
            (*self._filter_values(query), query.page_size, offset),
        )

    def count(self, query: ListQuery) -> int:
        """Summary: Number of households matching the filters."""
        return self._database.query_one(COUNT_SQL, self._filter_values(query))["total"]

    @staticmethod
    def _filter_values(query: ListQuery) -> tuple:
        pattern = contains_pattern(query.search)
        return (query.archived, query.zone_id, query.zone_id, query.search,
                pattern, pattern, pattern, pattern)

    def options(self) -> tuple[HouseholdOption, ...]:
        """Summary: Active households for drop-downs."""
        return self._many(
            HouseholdOption,
            "SELECT h.id, h.household_number, "
            "CONCAT_WS(', ', CONCAT(h.house_no, ' ', s.name), z.name) AS address "
            "FROM households h JOIN streets s ON s.id = h.street_id "
            "LEFT JOIN zone z ON z.id = h.zone_id "
            "WHERE h.archived_at IS NULL ORDER BY h.household_number",
        )

    def number_taken(self, barangay_id: int, number: str, exclude_id: int = 0) -> bool:
        """Summary: Whether another household already uses the number."""
        return self._database.query_one(
            "SELECT id FROM households "
            "WHERE barangay_id = %s AND household_number = %s AND id <> %s",
            (barangay_id, number, exclude_id),
        ) is not None

    def highest_id(self) -> int:
        """Summary: The largest household id, or 0."""
        # MariaDB can return this expression as a decimal.
        return int(self._database.query_one(
            "SELECT IFNULL(MAX(id), 0) AS highest FROM households"
        )["highest"])

    def insert(self, barangay_id: int, form: HouseholdForm) -> int:
        """Summary: Register a household and return its id."""
        return self._database.execute(
            "INSERT INTO households (barangay_id, household_number, house_no, street_id, "
            "zone_id, sitio_id) VALUES (%s, %s, %s, %s, %s, %s)",
            (barangay_id, form.household_number, form.house_no, form.street_id,
             form.zone_id, form.sitio_id),
        ).last_id

    def update(self, household_id: int, form: HouseholdForm) -> None:
        """Summary: Save edited household details."""
        self._database.execute(
            "UPDATE households SET household_number = %s, house_no = %s, street_id = %s, "
            "zone_id = %s, sitio_id = %s WHERE id = %s",
            (form.household_number, form.house_no, form.street_id, form.zone_id,
             form.sitio_id, household_id),
        )

    def archive(self, household_id: int, user_id: int, reason: str) -> None:
        """Summary: Soft delete a household."""
        self._database.execute(
            "UPDATE households SET archived_at = NOW(), archived_by = %s, archive_reason = %s "
            "WHERE id = %s",
            (user_id, reason, household_id),
        )

    def restore(self, household_id: int) -> None:
        """Summary: Undo an archive."""
        self._database.execute(
            "UPDATE households SET archived_at = NULL, archived_by = NULL, "
            "archive_reason = NULL WHERE id = %s",
            (household_id,),
        )

    def purge(self, household_id: int, acting_user_id: int) -> None:
        """Summary: Permanently delete an archived household (database checks apply)."""
        self._database.execute_outside_transaction(
            "CALL sp_purge_household(%s, %s)", (household_id, acting_user_id)
        )
