"""Streets, zones and sitios.

Detailed:
    Everyone with address.view may read them; address.manage may add, rename
    and permanently delete them. A row used by any household, even an archived
    one, cannot be deleted (foreign key).
"""

from app.core.database import Database
from app.core.exceptions import RecordNotFoundError
from app.core.permissions import Permission
from app.models.listings import AddressChoices, LookupItem, LookupKind
from app.repositories.lookup_repository import LookupRepository
from app.repositories.sitio_repository import SitioRepository
from app.repositories.street_repository import StreetRepository
from app.repositories.zone_repository import ZoneRepository
from app.services.access_service import AccessService
from app.services.db_errors import translated_errors
from app.utils.validators import LIMITS, validate_lookup_name


class AddressService:
    """CRUD for the address classifications."""

    def __init__(self, database: Database, access: AccessService) -> None:
        self._database = database
        self._access = access
        self._repositories: dict[LookupKind, LookupRepository] = {
            LookupKind.STREET: StreetRepository(database),
            LookupKind.ZONE: ZoneRepository(database),
            LookupKind.SITIO: SitioRepository(database),
        }

    def items(self, kind: LookupKind) -> tuple[LookupItem, ...]:
        """Summary: All rows of one kind with their usage counts."""
        self._access.require(Permission.ADDRESS_VIEW)
        return self._repositories[kind].list_with_usage()

    def choices(self) -> AddressChoices:
        """Summary: Everything the address drop-downs need."""
        self._access.require(Permission.ADDRESS_VIEW)
        return AddressChoices(
            streets=self._repositories[LookupKind.STREET].list_with_usage(),
            zones=self._repositories[LookupKind.ZONE].list_with_usage(),
            sitios=self._repositories[LookupKind.SITIO].list_with_usage(),
        )

    def create(self, kind: LookupKind, name: str) -> int:
        """Summary: Add a street, zone or sitio.

        Returns:
            The new id.

        Raises:
            ValidationError: Empty or too long.
            DuplicateRecordError: The name is taken.
        """
        self._access.require(Permission.ADDRESS_MANAGE)
        name = self._valid_name(kind, name)
        with translated_errors(duplicate=f"A {kind.lower()} named “{name}” already exists."):
            with self._database.transaction():
                return self._repositories[kind].insert(name)

    def rename(self, kind: LookupKind, record_id: int, name: str) -> None:
        """Summary: Change the name of a street, zone or sitio."""
        self._access.require(Permission.ADDRESS_MANAGE)
        name = self._valid_name(kind, name)
        repository = self._repositories[kind]
        with translated_errors(duplicate=f"A {kind.lower()} named “{name}” already exists."):
            with self._database.transaction():
                self._ensure_exists(kind, record_id)
                repository.rename(record_id, name)

    def delete(self, kind: LookupKind, record_id: int) -> None:
        """Summary: Permanently delete an unused street, zone or sitio.

        Raises:
            RecordInUseError: Households still use it.
        """
        self._access.require(Permission.ADDRESS_MANAGE)
        in_use = (f"This {kind.lower()} is used by one or more households, "
                  "so it cannot be deleted.")
        with translated_errors(in_use=in_use):
            with self._database.transaction():
                self._ensure_exists(kind, record_id)
                self._repositories[kind].delete(record_id)

    def _ensure_exists(self, kind: LookupKind, record_id: int) -> None:
        if not self._repositories[kind].exists(record_id):
            raise RecordNotFoundError(f"That {kind.lower()} no longer exists.")

    @staticmethod
    def _valid_name(kind: LookupKind, name: str) -> str:
        return validate_lookup_name(name, kind.value, LIMITS[kind.value.lower()])
