"""The Address Explorer: the barangay as a tree.

Detailed:
    One join loads every active household with its members. The rows are
    turned into a Tree (barangay > zone > sitio > street > household >
    resident). Sorting uses the project's own algorithms: names with the stable
    merge sort, household numbers with quick sort. The screen then draws the
    tree in depth-first order, and the level counts come from a breadth-first
    walk.
"""

from app.algorithms.duplicates import normalise
from app.algorithms.sorting import merge_sort, quick_sort
from app.core.database import Database
from app.core.permissions import Permission
from app.models.listings import ExplorerResult, ExplorerRow
from app.models.reports import NO_ZONE
from app.repositories.barangay_repository import BarangayRepository
from app.repositories.insights_repository import InsightsRepository
from app.services.access_service import AccessService
from app.structures.tree import Tree, TreeNode

LEVEL_NAMES = ("Barangay", "Zone", "Sitio", "Street", "Household", "Resident")
NO_SITIO = "(no sitio)"
RESIDENT = "resident"
HOUSEHOLD = "household"


def _resident_label(row: ExplorerRow) -> str:
    name = f"{row.last_name}, {row.first_name}"
    if row.middle_name:
        name += f" {row.middle_name[0]}."
    return f"{name}  ·  {row.relationship_to_head}"


def build_tree(barangay: str, rows: tuple[ExplorerRow, ...]) -> Tree:
    """Summary: Build the address tree from the rows of one join.

    Detailed:
        A dictionary finds the node of each zone, sitio, street and household
        in O(1), so the whole tree takes O(n) to build. Afterwards each node's
        children are sorted and the resident counts are added to the labels.

    Args:
        barangay: Label of the root.
        rows: One row per household/resident pair.
    """
    root = TreeNode(barangay, "barangay")
    nodes: dict[tuple, TreeNode] = {}

    def child(parent: TreeNode, key: tuple, label: str, kind: str, payload=None) -> TreeNode:
        node = nodes.get(key)
        if node is None:
            node = nodes[key] = parent.add_child(label, kind, payload)
        return node

    for row in rows:
        zone = child(root, ("zone", row.zone_id), row.zone_name or NO_ZONE, "zone",
                     row.zone_id)
        sitio_key = row.sitio_id or 0
        sitio = child(zone, ("sitio", row.zone_id, sitio_key), row.sitio_name or NO_SITIO,
                      "sitio", row.sitio_id)
        street = child(sitio, ("street", row.zone_id, sitio_key, row.street_id),
                       row.street_name, "street", row.street_id)
        household = child(
            street, ("household", row.household_id),
            f"{row.household_number}  ·  {row.house_no}", HOUSEHOLD,
            (row.household_id, row.household_number))
        if row.inhabitant_id is not None:
            household.add_child(
                _resident_label(row), RESIDENT,
                (row.inhabitant_id,
                 (normalise(row.last_name), normalise(row.first_name),
                  normalise(row.middle_name))))

    tree = Tree(root)
    _sort_children(tree)
    _add_counts(tree)
    return tree


def _sort_children(tree: Tree) -> None:
    """Order every node's children: residents by name, households by number, the rest by label."""
    for node in tree.depth_first():
        if len(node.children) < 2:
            continue
        kind = node.children[0].kind
        if kind == RESIDENT:
            node.children = merge_sort(node.children, key=lambda c: c.payload[1])
        elif kind == HOUSEHOLD:
            node.children = quick_sort(node.children, key=lambda c: c.payload[1])
        else:
            node.children = merge_sort(node.children, key=lambda c: normalise(c.label))


def _add_counts(tree: Tree) -> None:
    """Append the number of residents below each zone, sitio, street and household."""
    counts: dict[int, int] = {}
    for node in reversed(list(tree.depth_first())):   # children before their parents
        total = 1 if node.kind == RESIDENT else sum(counts[id(c)] for c in node.children)
        counts[id(node)] = total
        if node.kind not in (RESIDENT, "barangay"):
            node.label = f"{node.label}  ({total:,})"


class ExplorerService:
    """Builds the address tree."""

    def __init__(self, database: Database, access: AccessService) -> None:
        self._access = access
        self._insights = InsightsRepository(database)
        self._barangays = BarangayRepository(database)

    def tree(self) -> ExplorerResult:
        """Summary: The whole address hierarchy with the number of nodes per level."""
        self._access.require(Permission.ADDRESS_VIEW)
        barangay = self._barangays.current()
        label = barangay.barangay if barangay else "Barangay"
        tree = build_tree(label, self._insights.explorer_rows())
        return ExplorerResult(tree, LEVEL_NAMES, tuple(tree.level_counts()))
