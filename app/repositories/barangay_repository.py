"""SQL for the `barangay_name` table."""

from app.models.barangay import Barangay
from app.repositories.base_repository import BaseRepository


class BarangayRepository(BaseRepository):
    """Read access to the configured barangay."""

    def current(self) -> Barangay | None:
        """Summary: The barangay this installation serves."""
        return self._one(Barangay, "SELECT * FROM barangay_name ORDER BY id LIMIT 1")
