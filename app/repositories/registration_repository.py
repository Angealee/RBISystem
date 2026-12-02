"""SQL for the `inhabitant_registrations` table (the approval queue).

Detailed:
    Users who may not add residents directly file a registration; a reviewer
    approves it (creating the resident) or rejects it with remarks. The queue
    is read oldest first.
"""

from app.models.forms import ListQuery, ResidentForm
from app.models.inhabitant_registration import InhabitantRegistration
from app.models.listings import RegistrationListItem
from app.repositories.base_repository import BaseRepository, contains_pattern

SELECT_ITEMS = (
    "SELECT r.request_id, r.household_id, h.household_number, "
    "CONCAT(r.last_name, ', ', r.first_name, IFNULL(CONCAT(' ', r.middle_name), ''), "
    "IFNULL(CONCAT(' ', r.ext), '')) AS full_name, r.date_of_birth, r.sex, "
    "r.relationship_to_head, CONCAT(s.last_name, ', ', s.first_name) AS submitted_by_name, "
    "r.submitted_at, r.status, "
    "CASE WHEN v.user_id IS NULL THEN NULL "
    "ELSE CONCAT(v.last_name, ', ', v.first_name) END AS reviewed_by_name, "
    "r.reviewed_at, r.review_remarks "
    "FROM inhabitant_registrations r "
    "JOIN households h ON h.id = r.household_id "
    "JOIN users s ON s.user_id = r.submitted_by "
    "LEFT JOIN users v ON v.user_id = r.reviewed_by "
)
FILTERS = (
    "WHERE (%s IS NULL OR r.submitted_by = %s) "
    "AND (%s IS NULL OR r.status = %s) "
    "AND (%s = '' OR r.last_name LIKE %s OR r.first_name LIKE %s OR h.household_number LIKE %s)"
)
SEARCH_SQL = SELECT_ITEMS + FILTERS
COUNT_SQL = (
    "SELECT COUNT(*) AS total FROM inhabitant_registrations r "
    "JOIN households h ON h.id = r.household_id " + FILTERS
)

SORT_COLUMNS = {
    "submitted": ("r.submitted_at", "r.request_id"),
    "name": ("r.last_name", "r.first_name", "r.request_id"),
    "household": ("h.household_number", "r.request_id"),
    "status": ("r.status", "r.submitted_at", "r.request_id"),
}


class RegistrationRepository(BaseRepository):
    """Pending and reviewed resident registrations."""

    def find(self, request_id: int) -> InhabitantRegistration | None:
        """Summary: The registration with this id, or None."""
        return self._one(
            InhabitantRegistration,
            "SELECT * FROM inhabitant_registrations WHERE request_id = %s", (request_id,))

    def lock(self, request_id: int) -> InhabitantRegistration | None:
        """Summary: Read and lock a registration until the transaction ends."""
        return self._one(
            InhabitantRegistration,
            "SELECT * FROM inhabitant_registrations WHERE request_id = %s FOR UPDATE",
            (request_id,))

    def search(
        self, query: ListQuery, submitted_by: int | None = None
    ) -> tuple[RegistrationListItem, ...]:
        """Summary: One page of registrations, optionally only one user's."""
        offset = (query.page - 1) * query.page_size
        return self._many(
            RegistrationListItem,
            self._ordered_query(SEARCH_SQL, SORT_COLUMNS, query.sort, query.descending),
            (*self._filter_values(query, submitted_by), query.page_size, offset),
        )

    def count(self, query: ListQuery, submitted_by: int | None = None) -> int:
        """Summary: Number of registrations matching the filters."""
        return self._database.query_one(
            COUNT_SQL, self._filter_values(query, submitted_by))["total"]

    @staticmethod
    def _filter_values(query: ListQuery, submitted_by: int | None) -> tuple:
        pattern = contains_pattern(query.search)
        return (submitted_by, submitted_by, query.status, query.status,
                query.search, pattern, pattern, pattern)

    def insert(self, household_id: int, submitted_by: int, form: ResidentForm) -> int:
        """Summary: Put a registration in the queue and return its request id."""
        return self._database.execute(
            "INSERT INTO inhabitant_registrations (household_id, submitted_by, "
            "relationship_to_head, last_name, first_name, middle_name, ext, date_of_birth, "
            "place_of_birth, sex, marital_status, citizenship, occupation) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (household_id, submitted_by, form.relationship_to_head, form.last_name,
             form.first_name, form.middle_name, form.ext, form.date_of_birth,
             form.place_of_birth, form.sex, form.marital_status, form.citizenship,
             form.occupation),
        ).last_id

    def mark_approved(self, request_id: int, reviewer_id: int, inhabitant_id: int) -> None:
        """Summary: Record the approval and the resident it created."""
        self._database.execute(
            "UPDATE inhabitant_registrations SET status = 'Approved', reviewed_by = %s, "
            "reviewed_at = NOW(), approved_inhabitant_id = %s WHERE request_id = %s",
            (reviewer_id, inhabitant_id, request_id),
        )

    def mark_rejected(self, request_id: int, reviewer_id: int, remarks: str) -> None:
        """Summary: Record the rejection and its reason."""
        self._database.execute(
            "UPDATE inhabitant_registrations SET status = 'Rejected', reviewed_by = %s, "
            "reviewed_at = NOW(), review_remarks = %s WHERE request_id = %s",
            (reviewer_id, remarks, request_id),
        )

    def pending_exists(self, form: ResidentForm) -> bool:
        """Summary: Whether the same person is already waiting for approval."""
        return self._database.query_one(
            "SELECT request_id FROM inhabitant_registrations "
            "WHERE pending_identity_key = CONCAT_WS('|', LOWER(TRIM(%s)), LOWER(TRIM(%s)), "
            "LOWER(TRIM(%s)), LOWER(TRIM(%s)), %s)",
            (form.last_name, form.first_name, form.middle_name or "", form.ext or "",
             form.date_of_birth.isoformat()),
        ) is not None

    def pending_count(self, household_id: int) -> int:
        """Summary: Pending requests of one household."""
        return self._database.query_one(
            "SELECT COUNT(*) AS total FROM inhabitant_registrations "
            "WHERE household_id = %s AND status = 'Pending'",
            (household_id,),
        )["total"]

    def submitter_name(self, user_id: int) -> str:
        """Summary: "Last, First" of a user, or an empty text if unknown."""
        row = self._database.query_one(
            "SELECT CONCAT(last_name, ', ', first_name) AS name FROM users WHERE user_id = %s",
            (user_id,),
        )
        return row["name"] if row else ""

    def pending_total(self) -> int:
        """Summary: Pending requests of every household."""
        return self._database.query_one(
            "SELECT COUNT(*) AS total FROM inhabitant_registrations WHERE status = 'Pending'"
        )["total"]
