"""Toasts: short messages that float over the bottom right of a window.

Detailed:
    Success and information toasts fade away on their own (longer for longer
    text), warnings stay a little longer, and errors stay until closed. At most
    three are shown; the oldest non-error one makes room. A toast may carry one
    action, for example "Undo". The text is also set as the toast's accessible
    name so screen readers can announce it.
"""

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from app.views.widgets.elevation import apply_elevation

SUCCESS, INFO, WARNING, ERROR = "success", "info", "warning", "error"
MAXIMUM_VISIBLE = 3
MARGIN, GAP = 16, 8
MAXIMUM_WIDTH = 420


def duration_for(kind: str, text: str) -> int | None:
    """Summary: How long a toast stays, in milliseconds (None: until closed)."""
    if kind == ERROR:
        return None
    base = 7000 if kind == WARNING else 4000
    return min(max(base, len(text) * 55), 10_000)


class Toast(QFrame):
    """One message with an optional action and a close button."""

    dismissed = Signal(object)

    def __init__(
        self, parent: QWidget, text: str, kind: str, action_text: str | None = None,
        on_action: Callable[[], object] | None = None, source: object = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("toast")
        self.setProperty("kind", kind)
        self.kind, self.text, self.source = kind, text, source
        self._on_action = on_action
        self.setAccessibleName(f"{kind}: {text}")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 8, 10)
        layout.setSpacing(10)
        self.label = QLabel(text)
        self.label.setObjectName("toastText")
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setWordWrap(True)
        layout.addWidget(self.label, 1)
        self.action_button: QPushButton | None = None
        if action_text and on_action is not None:
            self.action_button = QPushButton(action_text)
            self.action_button.setObjectName("link")
            self.action_button.clicked.connect(self._run_action)
            layout.addWidget(self.action_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.close_button = QPushButton("×")
        self.close_button.setObjectName("toastClose")
        self.close_button.setToolTip("Dismiss")
        self.close_button.setAccessibleName("Dismiss message")
        self.close_button.clicked.connect(self.dismiss)
        layout.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)
        apply_elevation(self, 2)
        self.timer: QTimer | None = None
        wait = duration_for(kind, text)
        if wait is not None:
            self.timer = QTimer(self)
            self.timer.setSingleShot(True)
            self.timer.timeout.connect(self.dismiss)
            self.timer.start(wait)

    def dismiss(self) -> None:
        if self.timer is not None:
            self.timer.stop()
        self.dismissed.emit(self)

    def _run_action(self) -> None:
        action, self._on_action = self._on_action, None
        self.dismiss()
        if action is not None:
            action()


class ToastManager(QObject):
    """Stacks toasts at the bottom right of one widget."""

    def __init__(self, host: QWidget) -> None:
        super().__init__(host)
        self.host = host
        self.toasts: list[Toast] = []
        host.installEventFilter(self)

    def show(
        self, text: str, kind: str = SUCCESS, action_text: str | None = None,
        on_action: Callable[[], object] | None = None, source: object = None,
    ) -> Toast:
        """Summary: Add a toast; a repeated identical message replaces the old one."""
        for toast in [t for t in self.toasts if t.text == text and t.kind == kind]:
            self._remove(toast)
        toast = Toast(self.host, text, kind, action_text, on_action, source)
        toast.dismissed.connect(self._remove)
        self.toasts.append(toast)
        while len(self.toasts) > MAXIMUM_VISIBLE:
            oldest = next((t for t in self.toasts if t.kind != ERROR), self.toasts[0])
            self._remove(oldest)
        toast.show()
        self._place()
        return toast

    def dismiss_errors(self, source: object = None) -> None:
        """Summary: Close error toasts (all of them, or those from one source)."""
        for toast in [t for t in self.toasts
                      if t.kind == ERROR and (source is None or t.source is source)]:
            self._remove(toast)

    def _remove(self, toast: Toast) -> None:
        if toast in self.toasts:
            self.toasts.remove(toast)
            if toast.timer is not None:
                toast.timer.stop()
            toast.hide()
            toast.deleteLater()
            self._place()

    def _place(self) -> None:
        width = min(MAXIMUM_WIDTH, max(self.host.width() - 2 * MARGIN, 160))
        bottom = self.host.height() - MARGIN
        for toast in reversed(self.toasts):
            toast.setFixedWidth(width)
            height = toast.layout().totalHeightForWidth(width)
            if height <= 0:
                height = toast.sizeHint().height()
            toast.setFixedHeight(height)
            toast.move(self.host.width() - width - MARGIN, bottom - height)
            toast.raise_()
            bottom -= height + GAP

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.host and event.type() == QEvent.Type.Resize:
            self._place()
        return False
