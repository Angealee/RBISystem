"""One primary button and a "More" menu for everything else.

Detailed:
    A list screen shows only its main action. The other actions live in the
    "⋯ More" menu, which is also the right-click menu of a row. Destructive
    actions come last, after a line, in red. The first action in the list is the
    primary one.

    `handles` maps an action key to an object with isHidden(), isEnabled(),
    click() and text(), whether it is the button or a menu item, so controllers
    and tests treat every action the same way.
"""

from collections.abc import Sequence

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QAction, QKeyEvent
from PySide6.QtWidgets import (
    QHBoxLayout, QMenu, QPushButton, QWidget, QWidgetAction,
)


class DangerItem(QPushButton):
    """A red entry inside a menu."""

    def __init__(self, text: str, menu: QMenu, action: QAction) -> None:
        super().__init__(text)
        self.setObjectName("menuDanger")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAutoDefault(False)
        self._menu, self._action = menu, action
        self.clicked.connect(self._chosen)

    def _chosen(self) -> None:
        self._menu.close()
        self._action.trigger()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.click()
            return
        super().keyPressEvent(event)


class ActionHandle:
    """A menu action that answers like a button."""

    def __init__(self, action: QAction, text: str) -> None:
        self.action = action
        self._text = text

    def text(self) -> str:
        return self._text

    def isHidden(self) -> bool:  # noqa: N802 (the button's name)
        return not self.action.isVisible()

    def isEnabled(self) -> bool:  # noqa: N802
        return self.action.isEnabled()

    def click(self) -> None:
        if self.action.isVisible() and self.action.isEnabled():
            self.action.trigger()


class ActionBar(QWidget):
    """The "More" button followed by the primary button."""

    triggered = Signal(str)

    def __init__(self, actions: Sequence[tuple[str, str]], danger: Sequence[str] = ()) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.menu = QMenu(self)
        self.menu.setSeparatorsCollapsible(True)
        # A push button, so it is exactly as tall as its neighbours. The dots are
        # middle dots: the bundled font has no single "⋯" character.
        self.more = QPushButton("···  More")
        self.more.setAutoDefault(False)
        self.more.setMenu(self.menu)
        self.more.setToolTip("More actions (also on a row's right-click menu)")
        self.more.setAccessibleName("More actions")
        layout.addWidget(self.more)

        self.handles: dict[str, object] = {}
        self.labels: dict[str, str] = dict(actions)
        self.primary: QPushButton | None = None
        items = list(actions)
        if items:
            key, text = items.pop(0)
            self.primary = QPushButton(f"+ {text}" if key == "add" else text)
            self.primary.setObjectName("primary")
            self.primary.setProperty("action", key)
            if key == "add":
                self.primary.setToolTip(f"{text} (Ctrl+N)")
            self.primary.clicked.connect(self._primary_clicked)
            layout.addWidget(self.primary)
            self.handles[key] = self.primary

        ordinary = [item for item in items if item[0] not in danger]
        for key, text in ordinary:
            action = self.menu.addAction(text)
            self._register(key, text, action)
        self.danger_separator = self.menu.addSeparator()
        for key, text in (item for item in items if item[0] in danger):
            action = QWidgetAction(self.menu)
            action.setText(text)
            action.setDefaultWidget(DangerItem(text, self.menu, action))
            self.menu.addAction(action)
            self._register(key, text, action)
        self._update_more()

    def _register(self, key: str, text: str, action: QAction) -> None:
        action.setData(key)
        action.triggered.connect(self._menu_triggered)
        self.handles[key] = ActionHandle(action, text)

    def _primary_clicked(self) -> None:
        self.triggered.emit(self.primary.property("action"))

    def _menu_triggered(self) -> None:
        self.triggered.emit(self.sender().data())

    def set_action(self, key: str, visible: bool, enabled: bool = True) -> None:
        """Summary: Show or hide, enable or disable an action."""
        handle = self.handles[key]
        if isinstance(handle, ActionHandle):
            handle.action.setVisible(visible)
            handle.action.setEnabled(enabled)
        else:
            handle.setVisible(visible)
            handle.setEnabled(enabled)
        self._update_more()

    def add_submenu(self, submenu: QMenu) -> None:
        """Summary: Add a submenu (such as Columns) above the destructive actions."""
        self.menu.insertSeparator(self.danger_separator)
        self.menu.insertMenu(self.danger_separator, submenu)
        self._update_more()

    def popup_at(self, position: QPoint) -> bool:
        """Summary: Show the menu as a context menu, if it offers anything."""
        if self.more.isHidden():
            return False
        self.menu.popup(position)
        return True

    def _update_more(self) -> None:
        offered = any(a.isVisible() and not a.isSeparator() for a in self.menu.actions())
        self.more.setVisible(offered)
