"""Data for the Algorithm Insights screen.

Detailed:
    Loads a copy of the active records into memory and hands it to the
    benchmark functions. The screen exists to show how the project's own data
    structures and algorithms behave; in production the database's indexes do
    this work.
"""

import time
from dataclasses import dataclass

from app.algorithms.benchmark import (
    BenchmarkRow, DuplicateReport, LookupResult, QuickFindIndex, compare_searches,
    compare_sorts, coverage_levels, find_duplicates,
)
from app.algorithms.duplicates import identity_key, normalise
from app.core.database import Database
from app.core.exceptions import ValidationError
from app.core.permissions import Permission
from app.models.forms import ListQuery
from app.models.listings import (
    InsightHousehold, InsightResident, RegistrationListItem, ZoneStreetLink,
)
from app.repositories.insights_repository import InsightsRepository
from app.services.access_service import AccessService
from app.services.registration_service import RegistrationService
from app.structures.linked_queue import LinkedQueue

SORT_CHOICES = {
    "residents_name": "Residents by name",
    "households_number": "Households by number",
    "households_members": "Households by member count",
}
SIZE_CHOICES = (1_000, 5_000, 20_000, 0)   # 0 means "everything loaded"
QUEUE_LIMIT = 200


@dataclass(frozen=True)
class InsightsDataset:
    """The in-memory copy the algorithms run on."""

    residents: tuple[InsightResident, ...]
    households: tuple[InsightHousehold, ...]
    links: tuple[ZoneStreetLink, ...]
    load_milliseconds: float


@dataclass(frozen=True)
class QuickFindOutcome:
    """What a quick-find lookup returned."""

    kind: str               # "resident" or "household"
    key: object
    result: LookupResult


class QuickFinder:
    """Finds a resident by id or a household by number, with a hash table."""

    def __init__(self, dataset: InsightsDataset) -> None:
        started = time.perf_counter_ns()
        self.residents = QuickFindIndex([(r.id, r) for r in dataset.residents])
        self.households = QuickFindIndex(
            [(normalise(h.household_number), h) for h in dataset.households])
        self.build_microseconds = (time.perf_counter_ns() - started) / 1000

    def find(self, text: str) -> QuickFindOutcome:
        """Summary: A resident id (digits, or #123) or a household number (HH-0001).

        Raises:
            ValidationError: Nothing was typed.
        """
        text = text.strip()
        if not text:
            raise ValidationError("Type a resident id (for example 42) or a household number.")
        digits = text.lstrip("#")
        if digits.isdigit():
            return QuickFindOutcome("resident", int(digits), self.residents.lookup(int(digits)))
        return QuickFindOutcome("household", text, self.households.lookup(normalise(text)))


class InsightsService:
    """Loads the data and runs the benchmarks."""

    def __init__(
        self, database: Database, access: AccessService, registrations: RegistrationService
    ) -> None:
        self._access = access
        self._registrations = registrations
        self._repository = InsightsRepository(database)

    def load(self) -> InsightsDataset:
        """Summary: Read every active resident, household and zone-street link."""
        self._access.require(Permission.INSIGHTS_VIEW)
        started = time.perf_counter()
        residents = self._repository.residents()
        households = self._repository.households()
        links = self._repository.zone_street_links()
        return InsightsDataset(
            residents, households, links, (time.perf_counter() - started) * 1000)

    @staticmethod
    def quick_finder(dataset: InsightsDataset) -> QuickFinder:
        """Summary: Build the hash-table indexes for Quick find."""
        return QuickFinder(dataset)

    @staticmethod
    def search_lab(dataset: InsightsDataset, text: str) -> list[BenchmarkRow]:
        """Summary: Linear search, binary search and a hash lookup of a surname."""
        if not text.strip():
            raise ValidationError("Type a surname, or the start of one.")
        return compare_searches([r.last_name for r in dataset.residents], text.strip())

    @staticmethod
    def sort_lab(dataset: InsightsDataset, which: str, size: int) -> list[BenchmarkRow]:
        """Summary: Merge sort, quick sort and sorted() on the same list.

        Args:
            dataset: The loaded data.
            which: A key of SORT_CHOICES.
            size: How many items to sort (0 for all of them).
        """
        if which == "residents_name":
            items = dataset.residents
            key = lambda r: (normalise(r.last_name), normalise(r.first_name),  # noqa: E731
                             normalise(r.middle_name))
        elif which == "households_number":
            items, key = dataset.households, lambda h: h.household_number  # noqa: E731
        elif which == "households_members":
            items = dataset.households
            key = lambda h: (h.member_count, h.household_number)  # noqa: E731
        else:
            raise ValidationError("Choose what to sort.")
        chosen = items[:size] if size else items
        if not chosen:
            raise ValidationError("There is nothing to sort yet.")
        return compare_sorts(chosen, key, SORT_CHOICES[which].lower())

    @staticmethod
    def duplicate_lab(dataset: InsightsDataset) -> DuplicateReport:
        """Summary: Exact duplicates with a Set, near duplicates with Levenshtein distance."""
        return find_duplicates(
            dataset.residents,
            identity=lambda r: identity_key(
                r.last_name, r.first_name, r.middle_name, r.ext, r.date_of_birth),
            born=lambda r: r.date_of_birth,
            name=lambda r: f"{r.last_name} {r.first_name}",
        )

    @staticmethod
    def coverage_zones(dataset: InsightsDataset) -> list[tuple[int, str]]:
        """Summary: The zones that can be chosen as a starting point."""
        return sorted({(link.zone_id, link.zone_name) for link in dataset.links},
                      key=lambda zone: zone[1])

    @staticmethod
    def coverage(dataset: InsightsDataset, zone_id: int) -> list[list[str]]:
        """Summary: Starting at a zone, the zones and streets reached after 0, 1, 2 ... steps.

        Detailed:
            A zone and a street are joined when a household lives in that zone
            on that street, so two zones are connected through a shared street.
            Breadth-first search returns the nodes by distance.
        """
        names = {}
        edges = []
        for link in dataset.links:
            zone, street = ("zone", link.zone_id), ("street", link.street_id)
            names[zone] = f"Zone: {link.zone_name}"
            names[street] = f"Street: {link.street_name}"
            edges.append((zone, street))
        levels = coverage_levels(edges, ("zone", zone_id))
        return [[names[node] for node in level] for level in levels]

    def registration_queue(self) -> LinkedQueue[RegistrationListItem]:
        """Summary: The pending registrations as a queue, oldest at the front.

        Detailed:
            Reviewers see everyone's; other users see their own.
        """
        self._access.require(Permission.INSIGHTS_VIEW)
        page = self._registrations.queue(
            ListQuery(status="Pending", sort="submitted", page_size=QUEUE_LIMIT))
        return LinkedQueue(page.items)
