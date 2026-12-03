"""SQL for the `inhabitants` table."""

from datetime import date

from app.models.forms import ListQuery, ResidentForm
from app.models.inhabitant import Inhabitant
from app.models.listings import NameCandidate, PossibleMatch, ResidentListItem
from app.repositories.base_repository import BaseRepository, contains_pattern

JOINS = (
    "FROM inhabitants i "
    "JOIN households h ON h.id = i.household_id "
    "JOIN streets s ON s.id = h.street_id "
    "LEFT JOIN zone z ON z.id = h.zone_id "
    "LEFT JOIN sitio st ON st.id = h.sitio_id "
)
FILTERS = (
    "WHERE (i.archived_at IS NOT NULL) = %s "
    "AND (%s IS NULL OR h.zone_id = %s) "
    "AND (%s IS NULL OR i.sex = %s) "
    "AND (%s = '' OR i.last_name LIKE %s OR i.first_name LIKE %s OR i.middle_name LIKE %s "
    " OR CONCAT(i.last_name, ', ', i.first_name) LIKE %s "
    " OR CONCAT(i.first_name, ' ', i.last_name) LIKE %s "
    " OR h.household_number LIKE %s)"
)
SEARCH_SQL = (
    "SELECT i.id, i.household_id, h.household_number, i.member_number, "
    "CONCAT(i.last_name, ', ', i.first_name, IFNULL(CONCAT(' ', i.middle_name), ''), "
    "IFNULL(CONCAT(' ', i.ext), '')) AS full_name, "
    "i.relationship_to_head, i.sex, "
    "TIMESTAMPDIFF(YEAR, i.date_of_birth, CURDATE()) AS age, i.marital_status, "
    "CONCAT_WS(', ', CONCAT(h.house_no, ' ', s.name), st.name, z.name) AS address, "
    "i.archived_at " + JOINS + FILTERS
)
COUNT_SQL = "SELECT COUNT(*) AS total " + JOINS + FILTERS

SORT_COLUMNS = {
    "name": ("i.last_name", "i.first_name", "i.middle_name", "i.id"),
    "household": ("h.household_number", "i.member_number", "i.id"),
    "relationship": ("i.relationship_to_head", "i.last_name", "i.id"),
    "sex": ("i.sex", "i.last_name", "i.id"),
    "age": ("age", "i.last_name", "i.id"),
}


class InhabitantRepository(BaseRepository):
    """Residents are archived, and purged only through a procedure."""

    def find(self, inhabitant_id: int) -> Inhabitant | None:
        """Summary: The resident with this id, or None."""
        return self._one(Inhabitant, "SELECT * FROM inhabitants WHERE id = %s", (inhabitant_id,))

    def lock(self, inhabitant_id: int) -> Inhabitant | None:
        """Summary: Read and lock a resident until the transaction ends."""
        return self._one(
            Inhabitant, "SELECT * FROM inhabitants WHERE id = %s FOR UPDATE", (inhabitant_id,)
        )

    def members(self, household_id: int) -> tuple[Inhabitant, ...]:
        """Summary: Active members of a household, in member-number order."""
        return self._many(
            Inhabitant,
            "SELECT * FROM inhabitants WHERE household_id = %s AND archived_at IS NULL "
            "ORDER BY member_number",
            (household_id,),
        )

    def active_count(self, household_id: int) -> int:
        """Summary: Number of active members."""
        return self._database.query_one(
            "SELECT COUNT(*) AS total FROM inhabitants "
            "WHERE household_id = %s AND archived_at IS NULL",
            (household_id,),
        )["total"]

    def next_member_number(self, household_id: int) -> int:
        """Summary: The next free number in a household.

        Detailed:
            Lock the household first. FOR UPDATE makes this read the latest
            committed rows. Archived members keep their numbers.
        """
        return int(self._database.query_one(
            "SELECT IFNULL(MAX(member_number), 0) + 1 AS next_number FROM inhabitants "
            "WHERE household_id = %s FOR UPDATE",
            (household_id,),
        )["next_number"])

    def active_head(self, household_id: int, exclude_id: int = 0) -> Inhabitant | None:
        """Summary: The household's active head, ignoring one resident if asked."""
        return self._one(
            Inhabitant,
            "SELECT * FROM inhabitants WHERE head_household_id = %s AND id <> %s",
            (household_id, exclude_id),
        )

    def find_same_person(self, form: ResidentForm, exclude_id: int = 0) -> Inhabitant | None:
        """Summary: A record with the same name and birth date, active or archived.

        Detailed:
            Builds the same normalised key as the generated identity_key column,
            so letter case, accents and extra spaces make no difference.
        """
        return self._one(
            Inhabitant,
            "SELECT * FROM inhabitants WHERE identity_key = CONCAT_WS('|', "
            "LOWER(TRIM(%s)), LOWER(TRIM(%s)), LOWER(TRIM(%s)), LOWER(TRIM(%s)), %s) "
            "AND id <> %s",
            (form.last_name, form.first_name, form.middle_name or "", form.ext or "",
             form.date_of_birth.isoformat(), exclude_id),
        )

    def same_birth_date(self, born: date, exclude_id: int = 0) -> tuple[NameCandidate, ...]:
        """Summary: Residents (active or archived) born on a date, for a similar-name check."""
        return self._many(
            NameCandidate,
            "SELECT i.id, i.last_name, i.first_name, i.middle_name, h.household_number, "
            "(i.archived_at IS NOT NULL) AS archived FROM inhabitants i "
            "JOIN households h ON h.id = i.household_id "
            "WHERE i.date_of_birth = %s AND i.id <> %s ORDER BY i.last_name, i.first_name",
            (born, exclude_id),
        )

    def possible_matches(self, form: ResidentForm) -> tuple[PossibleMatch, ...]:
        """Summary: Residents who may be the same person as a registration.

        Detailed:
            Same name and birth date, same surname and birth date, or same
            first and last name. The reviewer decides; nothing is blocked here.
        """
        key = (form.last_name, form.first_name, form.middle_name or "", form.ext or "",
               form.date_of_birth.isoformat())
        return self._many(
            PossibleMatch,
            "SELECT i.id, CONCAT(i.last_name, ', ', i.first_name, "
            "IFNULL(CONCAT(' ', i.middle_name), '')) AS full_name, i.date_of_birth, "
            "h.household_number, (i.archived_at IS NOT NULL) AS archived, "
            "CASE WHEN i.identity_key = CONCAT_WS('|', LOWER(TRIM(%s)), LOWER(TRIM(%s)), "
            "LOWER(TRIM(%s)), LOWER(TRIM(%s)), %s) THEN 'Same name and birth date' "
            "WHEN i.date_of_birth = %s AND i.last_name = %s THEN 'Same surname and birth date' "
            "ELSE 'Same first and last name' END AS reason "
            "FROM inhabitants i JOIN households h ON h.id = i.household_id "
            "WHERE i.identity_key = CONCAT_WS('|', LOWER(TRIM(%s)), LOWER(TRIM(%s)), "
            "LOWER(TRIM(%s)), LOWER(TRIM(%s)), %s) "
            "OR (i.date_of_birth = %s AND i.last_name = %s) "
            "OR (i.last_name = %s AND i.first_name = %s) "
            "ORDER BY i.last_name, i.first_name LIMIT 10",
            (*key, form.date_of_birth, form.last_name,
             *key, form.date_of_birth, form.last_name, form.last_name, form.first_name),
        )

    def search(self, query: ListQuery) -> tuple[ResidentListItem, ...]:
        """Summary: One page of residents matching the filters."""
        offset = (query.page - 1) * query.page_size
        return self._many(
            ResidentListItem,
            self._ordered_query(SEARCH_SQL, SORT_COLUMNS, query.sort, query.descending),
            (*self._filter_values(query), query.page_size, offset),
        )

    def count(self, query: ListQuery) -> int:
        """Summary: Number of residents matching the filters."""
        return self._database.query_one(COUNT_SQL, self._filter_values(query))["total"]

    @staticmethod
    def _filter_values(query: ListQuery) -> tuple:
        pattern = contains_pattern(query.search)
        return (query.archived, query.zone_id, query.zone_id, query.sex, query.sex,
                query.search, pattern, pattern, pattern, pattern, pattern, pattern)

    def insert(self, household_id: int, member_number: int, form: ResidentForm) -> int:
        """Summary: Add a resident to a household and return the new id."""
        return self._database.execute(
            "INSERT INTO inhabitants (household_id, member_number, relationship_to_head, "
            "last_name, first_name, middle_name, ext, date_of_birth, place_of_birth, sex, "
            "marital_status, citizenship, occupation) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (household_id, member_number, form.relationship_to_head, form.last_name,
             form.first_name, form.middle_name, form.ext, form.date_of_birth,
             form.place_of_birth, form.sex, form.marital_status, form.citizenship,
             form.occupation),
        ).last_id

    def update(self, inhabitant_id: int, form: ResidentForm) -> None:
        """Summary: Save edited personal details (the household does not change)."""
        self._database.execute(
            "UPDATE inhabitants SET relationship_to_head = %s, last_name = %s, "
            "first_name = %s, middle_name = %s, ext = %s, date_of_birth = %s, "
            "place_of_birth = %s, sex = %s, marital_status = %s, citizenship = %s, "
            "occupation = %s WHERE id = %s",
            (form.relationship_to_head, form.last_name, form.first_name, form.middle_name,
             form.ext, form.date_of_birth, form.place_of_birth, form.sex,
             form.marital_status, form.citizenship, form.occupation, inhabitant_id),
        )

    def set_relationship(self, inhabitant_id: int, relationship: str) -> None:
        """Summary: Change only the relationship to the household head."""
        self._database.execute(
            "UPDATE inhabitants SET relationship_to_head = %s WHERE id = %s",
            (relationship, inhabitant_id),
        )

    def move(
        self, inhabitant_id: int, household_id: int, member_number: int, relationship: str
    ) -> None:
        """Summary: Transfer a resident to another household."""
        self._database.execute(
            "UPDATE inhabitants SET household_id = %s, member_number = %s, "
            "relationship_to_head = %s WHERE id = %s",
            (household_id, member_number, relationship, inhabitant_id),
        )

    def archive(self, inhabitant_id: int, user_id: int, reason: str) -> None:
        """Summary: Soft delete a resident record."""
        self._database.execute(
            "UPDATE inhabitants SET archived_at = NOW(), archived_by = %s, archive_reason = %s "
            "WHERE id = %s",
            (user_id, reason, inhabitant_id),
        )

    def restore(self, inhabitant_id: int) -> None:
        """Summary: Undo an archive."""
        self._database.execute(
            "UPDATE inhabitants SET archived_at = NULL, archived_by = NULL, "
            "archive_reason = NULL WHERE id = %s",
            (inhabitant_id,),
        )

    def purge(self, inhabitant_id: int, acting_user_id: int) -> None:
        """Summary: Permanently delete an archived record (database checks apply)."""
        self._database.execute_outside_transaction(
            "CALL sp_purge_inhabitant(%s, %s)", (inhabitant_id, acting_user_id)
        )
