"""Toasts, field marks and empty lists."""

from PySide6.QtWidgets import QLineEdit, QWidget

from app.models.listings import Page
from app.views.inhabitants_page import InhabitantsPage
from app.views.widgets.field_marks import mark_problems
from app.views.widgets.form_dialog import FormDialog, choice_box, field_row
from app.views.widgets.password_field import PasswordField
from app.views.widgets.toast import (
    ERROR, INFO, MAXIMUM_VISIBLE, SUCCESS, ToastManager, duration_for,
)


def _settle(gui):
    for _ in range(3):
        gui.processEvents()


def _host(gui):
    host = QWidget()
    host.resize(900, 600)
    host.show()
    _settle(gui)
    return host


# ------------------------------------------------------------ toasts
def test_errors_stay_and_the_rest_fade(gui):
    assert duration_for(ERROR, "x") is None
    assert duration_for(SUCCESS, "short") == 4000
    assert duration_for("warning", "short") == 7000
    assert duration_for(INFO, "y" * 500) == 10_000       # long text stays longer, but not forever
    manager = ToastManager(_host(gui))
    assert manager.show("Saved.").timer.isActive()
    assert manager.show("Broken.", ERROR).timer is None


def test_at_most_three_and_errors_are_not_pushed_out(gui):
    manager = ToastManager(_host(gui))
    error = manager.show("Failed", ERROR)
    for number in range(5):
        manager.show(f"Message {number}")
    assert len(manager.toasts) == MAXIMUM_VISIBLE and error in manager.toasts
    assert [t.text for t in manager.toasts if t.kind != ERROR] == ["Message 3", "Message 4"]


def test_the_same_message_is_not_stacked(gui):
    manager = ToastManager(_host(gui))
    manager.show("Saved.")
    manager.show("Saved.")
    assert len(manager.toasts) == 1


def test_toasts_stack_from_the_bottom_right(gui):
    host = _host(gui)
    manager = ToastManager(host)
    first = manager.show("First")
    second = manager.show("Second")
    _settle(gui)
    assert second.geometry().bottom() <= host.height()
    assert first.geometry().bottom() < second.geometry().top()      # newest nearest the corner
    assert second.geometry().right() <= host.width()


def test_closing_and_the_action(gui):
    manager = ToastManager(_host(gui))
    calls = []
    toast = manager.show("Archived.", SUCCESS, "Undo", lambda: calls.append("undone"))
    assert toast.action_button.text() == "Undo" and toast.accessibleName() == "success: Archived."
    assert toast.close_button.accessibleName()
    toast.action_button.click()
    assert calls == ["undone"] and manager.toasts == []


def test_clearing_removes_only_that_sources_errors(gui):
    manager = ToastManager(_host(gui))
    here, there = object(), object()
    manager.show("a", ERROR, source=here)
    manager.show("b", ERROR, source=there)
    manager.show("c", SUCCESS, source=here)
    manager.dismiss_errors(source=here)
    assert sorted(t.text for t in manager.toasts) == ["b", "c"]


def test_a_page_message_becomes_a_toast_in_the_main_window(gui):
    from app.views.main_window import MainWindow
    window = MainWindow("Ana Admin", "Administrator", [("inhabitants", "Residents", 3)])
    page = InhabitantsPage()
    window.set_page("inhabitants", page)
    window.show()
    page.show_info("The resident was added.")
    assert [(t.kind, t.text) for t in window.toasts.toasts] == [("success", "The resident was added.")]
    assert page.message_line.isHidden() and page.message_line.text() == "The resident was added."
    page.show_error("No.")
    assert window.toasts.toasts[-1].kind == "error"
    page.clear_message()                                    # a new attempt removes the old error
    assert [t.kind for t in window.toasts.toasts] == ["success"]


# ------------------------------------------------------------ field marks
def test_the_field_a_problem_names_is_outlined(gui):
    dialog = FormDialog("Form", "Save")
    last, first = QLineEdit(), QLineEdit()
    sex = choice_box(["Female", "Male"])
    password = PasswordField()
    dialog.add_row(("Last name", last), ("First name", first))
    dialog.add_row(("Sex", sex))
    dialog.add_row(("Your password", password))
    dialog.show()
    dialog.show_error("Last name is required.\nChoose a value for Sex.\nSomething unrelated.")
    assert last.property("invalid") and sex.property("invalid")
    assert not first.property("invalid")
    assert last.field_note.text() == "Last name is required." and not last.field_note.isHidden()

    last.setText("Santos")                                    # editing clears the mark
    assert not last.property("invalid") and last.field_note.isHidden()
    assert sex.property("invalid")
    sex.setCurrentIndex(1)
    assert not sex.property("invalid")
    assert mark_problems(dialog, "Your password is wrong.") == 1 and password.input.property("invalid")


def test_a_label_does_not_match_a_longer_word(gui):
    dialog = FormDialog("Form", "Save")
    name, house = QLineEdit(), QLineEdit()
    dialog.add_row(("Name", name))
    dialog.add_row(("House", house))
    assert mark_problems(dialog, "Namespace error.\nHouse number is required.") == 1
    assert house.property("invalid") and not name.property("invalid")


def test_the_form_banner_sits_above_the_fields(gui):
    dialog = FormDialog("Form", "Save")
    box = QLineEdit()
    dialog.add_row(("Name", box))
    dialog.show()
    dialog.show_error("Name is required.")
    _settle(gui)
    assert dialog.message_label.property("banner")
    assert dialog.message_label.geometry().bottom() <= box.mapTo(dialog, box.rect().topLeft()).y()
    dialog.clear_message()
    assert dialog.message_label.isHidden()


def test_field_row_still_lays_labels_above_inputs(gui):
    box = QLineEdit()
    row = field_row(("Name", box))
    assert row.count() == 1 and box.field_label == "Name"


# ------------------------------------------------------------ empty lists
def test_an_empty_list_says_why_and_offers_the_next_step(gui):
    page = InhabitantsPage()
    page.show()
    page.resize(900, 600)
    page.set_action("add", True)
    page.set_result(Page((), 0, 1, 50))
    state = page.table.empty
    assert not state.isHidden() and state.title.text() == "No residents yet"
    assert state.button.text() == "Add resident" and not state.button.isHidden()
    asked = []
    page.action_requested.connect(asked.append)
    state.button.click()
    assert asked == ["add"]


def test_a_search_with_no_result_offers_to_clear_it(gui):
    page = InhabitantsPage()
    page.show()
    page.search_input.setText("zzzz")
    page.set_result(Page((), 0, 1, 50))
    assert page.table.empty.title.text() == "No matches"
    assert page.table.empty.button.text() == "Clear filters"
    page.table.empty.button.click()
    assert page.search_input.text() == ""


def test_the_empty_message_disappears_when_there_are_rows(gui):
    page = InhabitantsPage()
    page.show()
    page.set_result(Page((), 0, 1, 50))
    assert not page.table.empty.isHidden()
    page.table.set_rows([type("Row", (), {
        "id": 1, "full_name": "A", "household_number": "H", "age": 1, "sex": "Male",
        "relationship_to_head": "Head", "marital_status": "Single", "address": "x",
        "archived_at": None})()])
    assert page.table.empty.isHidden()
