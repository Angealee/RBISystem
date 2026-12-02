"""Connects the Algorithm Insights screen to its service."""

from app.algorithms.benchmark import BenchmarkRow
from app.controllers.page_controller import PageController
from app.services.insights_service import SIZE_CHOICES, SORT_CHOICES, InsightsDataset

HISTORY_TITLES = ("Back stack (top first)", "Current place", "Forward stack (top first)")


class InsightsController(PageController):
    """Loads the data once and runs the labs on request."""

    def __init__(self, page, services, session) -> None:
        super().__init__(page, services, session)
        self._dataset: InsightsDataset | None = None
        self._finder = None
        page.set_sort_choices(SORT_CHOICES, SIZE_CHOICES)
        page.reload_requested.connect(self.load)
        page.search_requested.connect(self.search)
        page.sort_requested.connect(self.sort)
        page.find_requested.connect(self.find)
        page.coverage_requested.connect(self.coverage)
        page.duplicates_requested.connect(self.duplicates)
        page.queue_requested.connect(self.show_queue)

    def activate(self) -> None:
        if self._dataset is None:
            self.load()
        else:
            self.show_queue()

    def load(self) -> None:
        """Summary: Copy the active records into memory and build the Quick find index."""
        def work() -> None:
            self._dataset = self.services.insights.load()
            self._finder = self.services.insights.quick_finder(self._dataset)
            data = self._dataset
            self.page.set_zones(self.services.insights.coverage_zones(data))
            self.page.set_summary(
                f"{len(data.residents):,} residents and {len(data.households):,} households "
                f"loaded in {data.load_milliseconds:,.0f} ms.  Quick find index built in "
                f"{self._finder.build_microseconds / 1000:,.1f} ms.")

        if self.attempt(work):
            self.show_queue()

    def _run(self, work) -> None:
        if self._dataset is None:
            self.page.show_error("The data is not loaded yet.")
            return
        self.attempt(work)

    def search(self, text: str) -> None:
        self._run(lambda: self.page.show_search(
            self.services.insights.search_lab(self._dataset, text)))

    def sort(self, which: str, size: int) -> None:
        self._run(lambda: self.page.show_sort(
            self.services.insights.sort_lab(self._dataset, which, size)))

    def find(self, text: str) -> None:
        def work() -> None:
            outcome = self._finder.find(text)
            result = outcome.result
            if result.found is None:
                description = f"Nothing found for “{text.strip()}”."
            elif outcome.kind == "resident":
                r = result.found
                description = (f"Resident #{r.id}: {r.last_name}, {r.first_name} · born "
                               f"{r.date_of_birth} · household {r.household_number}")
            else:
                h = result.found
                description = (f"Household {h.household_number} · {h.member_count} "
                               f"member(s) · id {h.id}")
            rows = [
                BenchmarkRow("Hash table lookup", "O(1) average", result.hash_comparisons,
                             result.hash_microseconds, "found" if result.found else "not found"),
                BenchmarkRow("Plain scan from the start", "O(n)", result.scan_comparisons,
                             result.scan_microseconds, "found" if result.found else "not found"),
            ]
            index = (self._finder.residents if outcome.kind == "resident"
                     else self._finder.households)
            stats = index.statistics()
            chains = "; ".join(", ".join(map(str, chain)) for chain in index.longest_chains())
            self.page.show_find(
                description, rows,
                f"Hash table of {outcome.kind}s: {stats.size:,} keys in {stats.buckets:,} buckets "
                f"(load factor {stats.load_factor:.2f}).\n"
                f"Empty buckets: {stats.empty_buckets:,}. Keys sharing a bucket (collisions): "
                f"{stats.collisions:,}. Longest chain: {stats.longest_chain}. "
                f"Average chain: {stats.average_chain:.2f}.\n"
                + (f"Longest chains: {chains}" if chains else "No two keys share a bucket."))

        self._run(work)

    def coverage(self, zone_id: int) -> None:
        self._run(lambda: self.page.show_coverage(
            self.services.insights.coverage(self._dataset, zone_id)))

    def duplicates(self) -> None:
        self._run(lambda: self.page.show_duplicates(
            self.services.insights.duplicate_lab(self._dataset)))

    def show_queue(self) -> None:
        """Summary: Show the registration queue (FIFO) and the navigation stacks."""
        def work() -> None:
            queue = self.services.insights.registration_queue()
            lines = [
                f"{position}.  {item.full_name}  —  household {item.household_number}, "
                f"submitted {item.submitted_at:%Y-%m-%d %H:%M}"
                + ("   ← front" if position == 1 else "")
                for position, item in enumerate(queue, start=1)
            ]
            history = []
            if self.history is not None:
                back, current, forward = self.history.snapshot()
                for title, places in zip(
                    HISTORY_TITLES, (back, [current] if current else [], forward)
                ):
                    history.append(title)
                    history.extend(f"    {place}" for place in places)
                    if not places:
                        history.append("    (empty)")
            self.page.show_queue(lines, history)

        self.attempt(work)
