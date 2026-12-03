"""Fill a separate database with made-up households and residents.

Detailed:
    Creates (or rebuilds) a database, by default `rbi_db_demo`, with one
    Administrator named demo_admin and several hundred households of made-up
    people, so that lists, the Address Explorer and Algorithm Insights have
    something to show. Your real database is never touched. The Administrator's
    password is asked for in the terminal (hidden) and is never stored in a file.

    The records are fictional: common Filipino names combined at random, with
    ages and family relationships that make sense (a head, usually a spouse,
    children, sometimes a parent or a boarder). About 2% are archived, and a few
    people are added twice with a one-letter spelling difference, so the
    near-duplicate check in Insights has something to find.

Usage:
    .venv\\Scripts\\python.exe scripts\\seed_demo.py
    .venv\\Scripts\\python.exe scripts\\seed_demo.py --households 1200 --rebuild
    .venv\\Scripts\\python.exe scripts\\seed_demo.py --capas --rebuild
        (50 made-up residents with addresses in Capas, Tarlac; see --residents and --barangay)
    Then set  name = rbi_db_demo  under [database] in %APPDATA%\\RBI System\\config.ini,
    or type the database name on the connection screen.
"""

import argparse
import getpass
import random
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.algorithms.duplicates import identity_key  # noqa: E402
from app.core.config import APP_DATABASE_ACCOUNT  # noqa: E402
from app.core.credentials import get_database_password  # noqa: E402
from app.core.exceptions import ValidationError  # noqa: E402
from app.core.database import Database  # noqa: E402
from app.models.forms import HouseholdForm, ResidentForm  # noqa: E402
from app.repositories.barangay_repository import BarangayRepository  # noqa: E402
from app.repositories.household_repository import HouseholdRepository  # noqa: E402
from app.repositories.inhabitant_repository import InhabitantRepository  # noqa: E402
from app.repositories.sitio_repository import SitioRepository  # noqa: E402
from app.repositories.street_repository import StreetRepository  # noqa: E402
from app.repositories.zone_repository import ZoneRepository  # noqa: E402
from app.services.account_setup_service import AccountSetupService  # noqa: E402
from scripts.set_barangay import set_barangay  # noqa: E402
from scripts.setup_database import build_database, load_dba_settings  # noqa: E402

DEMO_ADMIN = "demo_admin"
BATCH_SIZE = 40

SURNAMES = tuple((
    "Santos Reyes Cruz Bautista Ocampo Garcia Mendoza Torres Tomas Andrada Castillo Flores "
    "Villanueva Ramos Aquino Castro Rivera Gonzales Navarro Salazar Dizon Soriano Pascual "
    "Manalo Domingo Aguilar Corpuz Valdez Lopez Fernandez Mercado Lim Tan Pangilinan Evangelista "
    "Salvador Padilla Cabrera Magno Ignacio Rosales Enriquez Velasco "
    "Macaraeg Panganiban Buenaventura Alcantara Marquez Agustin Esguerra Lacson Sison Yap "
    "Robles Carandang Sarmiento Villarin Dumalagan Pineda Hernandez Perez Guevarra Alonzo"
).split()) + ("Del Rosario", "De Leon", "Dela Cruz", "San Jose")
FEMALE_NAMES = (
    "Maria Ana Rosario Luz Teresita Josefina Lourdes Grace Angelica Joy Marites Liza Cristina "
    "Jennifer Remedios Corazon Imelda Gloria Carmelita Nenita Elena Rowena Maricel Jocelyn "
    "Aileen Bernadette Cecilia Divina Evelyn Flordeliza Gemma Haidee Irene Jasmine Kristine "
    "Lea Mylene Norma Ofelia Perla Rhea Shirley Tessa Ursula Vilma Wilma Yolanda Zenaida"
).split()
MALE_NAMES = (
    "Jose Juan Pedro Ramon Antonio Roberto Eduardo Ricardo Mark Jayson Rodel Allan Noel "
    "Fernando Manuel Rolando Danilo Edgardo Alfredo Benjamin Carlos Dante Ernesto Felipe "
    "Gilbert Herminio Isidro Jaime Kenneth Leonardo Marlon Nestor Oscar Prudencio Quirino "
    "Rene Salvador Teodoro Ulysses Vicente Wilfredo Xavier Yves Zaldy Arnel Bong Cesar Dennis"
).split()
PLACES = ("Sample City", "Sample Town", "Sample Province Hospital", "Barangay Lying-in Clinic",
          "Municipal Hospital", "At home, Sample Barangay")
JOBS = ("Vendor", "Driver", "Teacher", "Farmer", "Fisherman", "Carpenter", "Nurse",
        "Barangay Tanod", "Government Employee", "Electrician", "Tricycle Driver", "Seamstress",
        "Store Owner", "Laborer", "Security Guard", "Cook", "Housekeeper", "OFW")
EXTRA_STREETS = (
    "Rizal Street", "Mabini Street", "Bonifacio Street", "Luna Street", "Del Pilar Street",
    "Quezon Avenue", "Roxas Street", "Aguinaldo Street", "Burgos Street", "Jacinto Street",
    "Magsaysay Street", "Osmeña Street", "Laurel Street", "Recto Avenue", "Katipunan Road",
    "Sampaguita Street", "Narra Street", "Acacia Street", "Mahogany Street", "Molave Street",
)
EXTRA_ZONES = ("Sample Zone 6", "Sample Zone 7", "Sample Zone 8")
EXTRA_SITIOS = ("Sample Sitio D", "Sample Sitio E", "Sample Sitio F")

# The Capas, Tarlac set. The barangay is a real one; the people, house numbers,
# puroks and sitios are made up.
CAPAS_REGION, CAPAS_PROVINCE, CAPAS_CITY = "Region III", "Tarlac", "Capas"
CAPAS_BARANGAY = "Cristo Rey"
CAPAS_RESIDENTS = 50
CAPAS_STREETS = (
    "Capas-Botolan Road", "MacArthur Highway", "Rizal Street", "Mabini Street",
    "Bonifacio Street", "Luna Street",
)
CAPAS_ZONES = ("Purok 1", "Purok 2", "Purok 3", "Purok 4")
CAPAS_SITIOS = ("Sitio Maligaya", "Sitio Masagana", "Sitio Bagong Silang")
CAPAS_PLACES = (
    "Capas, Tarlac", "Capas, Tarlac", "Capas, Tarlac", "Tarlac City, Tarlac",
    "Concepcion, Tarlac", "Bamban, Tarlac", "Angeles City, Pampanga",
)
CAPAS_JOBS = tuple(job for job in JOBS if job != "Fisherman")


@dataclass(frozen=True)
class DemoSummary:
    """What was created."""

    households: int
    residents: int
    archived: int
    near_duplicates: int
    streets: int
    zones: int
    sitios: int


class _Maker:
    """Generates plausible people with the random generator it was given."""

    def __init__(self, rng: random.Random, today: date, places=PLACES, jobs=JOBS) -> None:
        self.places, self.jobs = places, jobs
        self.rng = rng
        self.today = today
        self.keys: set[str] = set()

    def born(self, age: int) -> date:
        """A birth date that makes someone `age` years old."""
        # Whole years including leap days, so an adult is never a few days under age.
        start = self.today - timedelta(days=int(age * 365.25) + 1 + self.rng.randrange(364))
        return max(start, date(1905, 1, 1))

    def person(self, last: str, age: int, sex: str, relationship: str,
               marital: str, middle: str | None = None) -> ResidentForm:
        first = self.rng.choice(FEMALE_NAMES if sex == "Female" else MALE_NAMES)
        middle = middle or self.rng.choice(SURNAMES)
        for _ in range(60):
            born = self.born(age)
            key = identity_key(last, first, middle, None, born)
            if key not in self.keys:
                self.keys.add(key)
                return ResidentForm(
                    last_name=last, first_name=first, middle_name=middle, ext=None,
                    date_of_birth=born, place_of_birth=self.rng.choice(self.places), sex=sex,
                    marital_status=marital, citizenship="Filipino",
                    occupation=self._occupation(age), relationship_to_head=relationship)
            first = self.rng.choice(FEMALE_NAMES if sex == "Female" else MALE_NAMES)
        raise RuntimeError("could not find an unused name")

    def _occupation(self, age: int) -> str | None:
        if age < 6:
            return None
        if age < 23:
            return "Student"
        if age > 68:
            return self.rng.choice(("Retired", "Retired", "Store Owner", None))
        return self.rng.choice(self.jobs)

    def family(self) -> list[ResidentForm]:
        """One household's members: the head first."""
        rng = self.rng
        head_sex = rng.choice(("Male", "Female"))
        head_age = rng.randrange(22, 86)
        married = rng.random() < 0.7
        surname = rng.choice(SURNAMES)
        marital = "Married" if married else rng.choice(
            ("Single", "Widow/er", "Separated", "Single"))
        members = [self.person(surname, head_age, head_sex, "Head", marital)]

        father_surname = surname if head_sex == "Male" else None
        if married:
            spouse_sex = "Female" if head_sex == "Male" else "Male"
            spouse_age = max(18, head_age + rng.randrange(-6, 7))
            spouse_surname = surname if head_sex == "Male" else rng.choice(SURNAMES)
            members.append(self.person(spouse_surname, spouse_age, spouse_sex, "Spouse",
                                       "Married"))
            father_surname = father_surname or spouse_surname
        if head_age >= 28 and (married or rng.random() < 0.4):
            for _ in range(rng.choice((0, 1, 1, 2, 2, 3, 4))):
                age = rng.randrange(0, min(head_age - 17, 34))
                sex = rng.choice(("Male", "Female"))
                members.append(self.person(
                    father_surname or surname, age, sex,
                    "Son" if sex == "Male" else "Daughter", "Single"))
        if rng.random() < 0.12 and head_age < 62:
            parent_sex = rng.choice(("Male", "Female"))
            members.append(self.person(
                surname if parent_sex == "Male" else rng.choice(SURNAMES),
                min(94, head_age + rng.randrange(20, 34)), parent_sex,
                "Father" if parent_sex == "Male" else "Mother",
                rng.choice(("Married", "Widow/er"))))
        if rng.random() < 0.06:
            members.append(self.person(rng.choice(SURNAMES), rng.randrange(20, 45),
                                       rng.choice(("Male", "Female")), "Non-relative", "Single"))
        return members

    def near_twin(self, original: ResidentForm) -> ResidentForm | None:
        """The same birth date with one letter of the surname changed."""
        letters = "aeiou"
        surname = original.last_name
        for position in range(len(surname) - 1, 0, -1):
            if surname[position].lower() in letters:
                replacement = next(c for c in letters if c != surname[position].lower())
                twin = surname[:position] + replacement + surname[position + 1:]
                key = identity_key(twin, original.first_name, original.middle_name, None,
                                   original.date_of_birth)
                if key not in self.keys:
                    self.keys.add(key)
                    return ResidentForm(
                        last_name=twin, first_name=original.first_name,
                        middle_name=original.middle_name, ext=None,
                        date_of_birth=original.date_of_birth,
                        place_of_birth=original.place_of_birth, sex=original.sex,
                        marital_status=original.marital_status,
                        citizenship=original.citizenship, occupation=original.occupation,
                        relationship_to_head="Non-relative")
        return None


def generate_demo_data(
    database: Database,
    acting_user_id: int,
    households: int = 800,
    seed: int = 2026,
    near_duplicates: int = 5,
    archive_share: float = 0.02,
    report=print,
) -> DemoSummary:
    """Summary: Create address rows, households and residents.

    Detailed:
        Uses the repositories inside transactions of BATCH_SIZE households, with
        the audit context set to the given Administrator, so every row is
        recorded in the audit trail as that user's work.

    Args:
        database: Connection of the application account.
        acting_user_id: An existing Administrator the changes are attributed to.
        households: How many households to create.
        seed: Random seed; the same seed gives the same people.
        near_duplicates: How many one-letter-different twins to add.
        archive_share: Share of residents to archive afterwards.
        report: Receives progress messages.
    """
    rng = random.Random(seed)
    maker = _Maker(rng, date.today())
    database.set_audit_user(acting_user_id)
    barangay = BarangayRepository(database).current()
    if barangay is None:
        raise RuntimeError("The database has no barangay. Run setup_database.py first.")

    lookups = {
        "streets": StreetRepository(database), "zones": ZoneRepository(database),
        "sitios": SitioRepository(database),
    }
    with database.transaction():
        for repository, names in ((lookups["streets"], EXTRA_STREETS),
                                  (lookups["zones"], EXTRA_ZONES),
                                  (lookups["sitios"], EXTRA_SITIOS)):
            existing = {item.name for item in repository.list_with_usage()}
            for name in names:
                if name not in existing:
                    repository.insert(name)
    street_ids = [item.id for item in lookups["streets"].list_with_usage()]
    zone_ids = [item.id for item in lookups["zones"].list_with_usage()]
    sitio_ids = [item.id for item in lookups["sitios"].list_with_usage()]

    household_repository = HouseholdRepository(database)
    resident_repository = InhabitantRepository(database)
    created_residents: list[tuple[int, int, ResidentForm]] = []  # id, household, form
    created_households: list[int] = []

    for start in range(1, households + 1, BATCH_SIZE):
        with database.transaction():
            for number in range(start, min(start + BATCH_SIZE, households + 1)):
                household_id = household_repository.insert(barangay.id, HouseholdForm(
                    household_number=f"HH-{number:04d}",
                    house_no=str(rng.randrange(1, 300)) + rng.choice(("", "", "", "A", "B")),
                    street_id=rng.choice(street_ids), zone_id=rng.choice(zone_ids),
                    sitio_id=rng.choice(sitio_ids + [None, None, None]),
                ))
                created_households.append(household_id)
                for member_number, form in enumerate(maker.family(), start=1):
                    resident_id = resident_repository.insert(household_id, member_number, form)
                    created_residents.append((resident_id, household_id, form))
        report(f"  {min(start + BATCH_SIZE - 1, households):,} of {households:,} households")

    twins = 0
    with database.transaction():
        for resident_id, household_id, form in rng.sample(
                created_residents, min(near_duplicates * 3, len(created_residents))):
            if twins >= near_duplicates:
                break
            twin = maker.near_twin(form)
            other = rng.choice(created_households)
            if twin is None or other == household_id:
                continue
            number = resident_repository.next_member_number(other)
            resident_repository.insert(other, number, twin)
            twins += 1

    archived = 0
    with database.transaction():
        for resident_id, _, form in rng.sample(
                created_residents, int(len(created_residents) * archive_share)):
            if form.relationship_to_head != "Head":
                resident_repository.archive(resident_id, acting_user_id, "Moved away (demo)")
                archived += 1

    total = len(created_residents) + twins
    database.set_audit_user(None)
    return DemoSummary(
        households=len(created_households), residents=total, archived=archived,
        near_duplicates=twins, streets=len(street_ids), zones=len(zone_ids),
        sitios=len(sitio_ids))


def name_capas(dba, database_name: str, barangay: str) -> None:
    """Summary: Set the demo database's location (only the DBA may change it)."""
    connection = Database.open(dba.user, dba.password, database_name, dba.host, dba.port)
    try:
        set_barangay(connection, CAPAS_REGION, CAPAS_PROVINCE, CAPAS_CITY, barangay)
    finally:
        connection.close()


def generate_capas_data(
    database: Database, acting_user_id: int, residents: int = CAPAS_RESIDENTS,
    seed: int = 2026,
) -> DemoSummary:
    """Summary: Replace the sample addresses with Capas ones and add made-up residents.

    Detailed:
        Families are added until there are exactly `residents` people; the last
        family is cut short if needed (its head is always kept). Some households
        have no zone or no sitio, as in real places. Meant for a fresh database.

    Args:
        database: Connection of the application account.
        acting_user_id: An existing Administrator the changes are attributed to.
        residents: How many people to create.
        seed: Random seed; the same seed gives the same people.
    """
    rng = random.Random(seed)
    maker = _Maker(rng, date.today(), CAPAS_PLACES, CAPAS_JOBS)
    database.set_audit_user(acting_user_id)
    barangay = BarangayRepository(database).current()
    if barangay is None:
        raise RuntimeError("The database has no barangay. Run setup_database.py first.")

    ids = []
    with database.transaction():
        for repository, names in ((StreetRepository(database), CAPAS_STREETS),
                                  (ZoneRepository(database), CAPAS_ZONES),
                                  (SitioRepository(database), CAPAS_SITIOS)):
            for item in repository.list_with_usage():
                if item.name.startswith("Sample ") and not item.household_count:
                    repository.delete(item.id)
            existing = {item.name: item.id for item in repository.list_with_usage()}
            ids.append([existing.get(name) or repository.insert(name) for name in names])
    street_ids, zone_ids, sitio_ids = ids

    households = HouseholdRepository(database)
    people = InhabitantRepository(database)
    created = number = 0
    with database.transaction():
        while created < residents:
            number += 1
            household_id = households.insert(barangay.id, HouseholdForm(
                household_number=f"HH-{number:04d}",
                house_no=str(rng.randrange(1, 300)) + rng.choice(("", "", "", "A", "B")),
                street_id=rng.choice(street_ids),
                zone_id=rng.choice(zone_ids + [None]),
                sitio_id=rng.choice(sitio_ids + [None, None, None]),
            ))
            for member_number, form in enumerate(
                    maker.family()[:residents - created], start=1):
                people.insert(household_id, member_number, form)
                created += 1

    database.set_audit_user(None)
    return DemoSummary(
        households=number, residents=created, archived=0, near_duplicates=0,
        streets=len(street_ids), zones=len(zone_ids), sitios=len(sitio_ids))


def main() -> int:
    """Summary: Build the demo database and fill it.

    Returns:
        Process exit code: 0 on success.
    """
    parser = argparse.ArgumentParser(description="Create a database of made-up residents.")
    parser.add_argument("--database", default="rbi_db_demo")
    parser.add_argument("--households", type=int, default=800)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--rebuild", action="store_true", help="replace an existing demo database")
    parser.add_argument("--capas", action="store_true",
                        help="a small set with addresses in Capas, Tarlac")
    parser.add_argument("--residents", type=int, default=CAPAS_RESIDENTS,
                        help="with --capas: how many residents")
    parser.add_argument("--barangay", default=CAPAS_BARANGAY,
                        help="with --capas: the Capas barangay to name")
    arguments = parser.parse_args()
    if arguments.database == "rbi_db" or not arguments.database.endswith(("_demo", "_test")):
        print("The demo database name must end in _demo (your real database is never touched).")
        return 1

    print(f"Create the {DEMO_ADMIN} Administrator for {arguments.database}.")
    password = getpass.getpass("Password for demo_admin (12+ characters, hidden): ")
    if password != getpass.getpass("Repeat password: "):
        print("The passwords do not match. Nothing was created.")
        return 1

    dba = load_dba_settings()
    print("Building the database...")
    build_database(dba, arguments.database, rebuild=arguments.rebuild,
                   take_backup=not arguments.database.endswith("_test"),
                   report=lambda message: None)
    app_password = get_database_password(APP_DATABASE_ACCOUNT)
    database = Database.open(
        APP_DATABASE_ACCOUNT, app_password, arguments.database, dba.host, dba.port)
    try:
        try:
            admin_id = AccountSetupService(database).create_first_administrator(
                username=DEMO_ADMIN, email="demo@example.test", first_name="Demo",
                last_name="Admin", middle_name=None, password=password,
                require_password_change=False)
        except ValidationError as error:
            print(f"The password was not accepted: {error}")
            return 1
        print("Creating households and residents...")
        if arguments.capas:
            name_capas(dba, arguments.database, arguments.barangay)
            summary = generate_capas_data(
                database, admin_id, residents=arguments.residents, seed=arguments.seed)
        else:
            summary = generate_demo_data(
                database, admin_id, households=arguments.households, seed=arguments.seed)
    finally:
        database.close()

    print(f"Done: {summary.households:,} households, {summary.residents:,} residents "
          f"({summary.archived:,} archived, {summary.near_duplicates} near-duplicate pairs).")
    print(f"Sign in as {DEMO_ADMIN} after setting  name = {arguments.database}  under "
          "[database] in %APPDATA%\\RBI System\\config.ini.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
