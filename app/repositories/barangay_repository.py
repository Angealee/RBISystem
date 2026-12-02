"""SQL for the `barangay_name` table."""

from app.models.barangay import Barangay
from app.repositories.base_repository import BaseRepository


class BarangayRepository(BaseRepository):
    """Read access to the configured barangay."""

    def current(self) -> Barangay | None:
        """Summary: The barangay this installation serves."""
        return self._one(Barangay, "SELECT * FROM barangay_name ORDER BY id LIMIT 1")

    def update(self, barangay_id: int, region: str, province: str, city: str,
               barangay: str) -> None:
        """Summary: Change the barangay's location (the database administrator only)."""
        self._database.execute(
            "UPDATE barangay_name SET region = %s, province = %s, city = %s, barangay = %s "
            "WHERE id = %s",
            (region, province, city, barangay, barangay_id),
        )
