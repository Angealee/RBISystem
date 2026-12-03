"""The Capas, Tarlac demo set: the right size, local, and valid under today's rules."""

from app.models.forms import ResidentForm
from app.repositories.barangay_repository import BarangayRepository
from app.repositories.inhabitant_repository import InhabitantRepository
from app.services.account_setup_service import AccountSetupService
from app.utils.validators import age_order_wrong, validate_resident
from scripts.seed_demo import generate_capas_data, name_capas
from scripts.setup_database import build_database
from tests.integration.conftest import _open_database
from tests.integration.helpers import temporary_password

CAPAS_DATABASE = "rbi_db_capas_test"


def test_fifty_made_up_residents_of_capas(dba_settings):
    build_database(dba_settings, CAPAS_DATABASE, rebuild=True, take_backup=False,
                   report=lambda message: None)
    database = _open_database(dba_settings, CAPAS_DATABASE)
    try:
        admin_id = AccountSetupService(database).create_first_administrator(
            username="capas_admin", email="capas@example.test", first_name="Cara",
            last_name="Admin", middle_name=None, password=temporary_password(),
            require_password_change=False)
        name_capas(dba_settings, CAPAS_DATABASE, "Cristo Rey")
        summary = generate_capas_data(database, admin_id)

        place = BarangayRepository(database).current()
        assert (place.barangay, place.city, place.province) == ("Cristo Rey", "Capas", "Tarlac")
        assert summary.residents == 50 and summary.households > 5
        assert not database.query_all("SELECT 1 FROM streets WHERE name LIKE 'Sample %%'")

        repository = InhabitantRepository(database)
        households = database.query_all("SELECT id FROM households")
        everyone = [m for row in households for m in repository.members(row["id"])]
        assert len(everyone) == 50
        for member in everyone:
            validate_resident(ResidentForm(
                last_name=member.last_name, first_name=member.first_name,
                middle_name=member.middle_name, ext=member.ext,
                date_of_birth=member.date_of_birth, place_of_birth=member.place_of_birth,
                sex=member.sex.value, marital_status=member.marital_status.value,
                citizenship=member.citizenship, occupation=member.occupation,
                relationship_to_head=member.relationship_to_head.value))
            head = repository.active_head(member.household_id)
            assert not age_order_wrong(
                member.relationship_to_head.value, member.date_of_birth, head.date_of_birth)
    finally:
        database.close()
