"""The Explorer explains itself while there is no household to draw."""

from app.models.listings import ExplorerResult
from app.services.explorer_service import LEVEL_NAMES, build_tree
from app.views.address_page import ExplorerTab


def _result(rows) -> ExplorerResult:
    tree = build_tree("Sample Barangay", rows)
    return ExplorerResult(tree, LEVEL_NAMES, tuple(tree.level_counts()))


def test_an_empty_tree_says_why(gui):
    tab = ExplorerTab()
    tab.set_result(_result(()))
    assert not tab.empty.isHidden()
    assert tab.empty.title.text() == "No households yet"
