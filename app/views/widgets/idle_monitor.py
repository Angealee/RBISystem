"""Detects that nobody has used the application for a while."""

import time

from PySide6.QtCore import QEvent, QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

ACTIVITY_EVENTS = {
    QEvent.Type.KeyPress,
    QEvent.Type.MouseButtonPress,
    QEvent.Type.MouseButtonRelease,
    QEvent.Type.MouseMove,
    QEvent.Type.Wheel,
    QEvent.Type.TouchBegin,
}
CHECK_INTERVAL_MS = 1000


class IdleMonitor(QObject):
    """Emits idle_timeout once after a period without keyboard or mouse input.

    Detailed:
        Watches every event of the application. Elapsed time is measured with
        a monotonic clock and checked periodically, so the timeout is still
        detected after the computer wakes from sleep.
    """

    idle_timeout = Signal()

    def __init__(self, timeout_ms: int, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._timeout_seconds = timeout_ms / 1000
        self._last_activity = time.monotonic()
        self._running = False
        self._timer = QTimer(self)
        self._timer.setInterval(max(50, min(CHECK_INTERVAL_MS, timeout_ms // 4)))
        self._timer.timeout.connect(self.check)

    @property
    def running(self) -> bool:
        """Whether the monitor is watching."""
        return self._running

    def start(self) -> None:
        """Summary: Begin watching, counting from now."""
        self._last_activity = time.monotonic()
        if not self._running:
            QApplication.instance().installEventFilter(self)
            self._running = True
        self._timer.start()

    def stop(self) -> None:
        """Summary: Stop watching."""
        self._timer.stop()
        if self._running:
            QApplication.instance().removeEventFilter(self)
            self._running = False

    def check(self) -> None:
        """Summary: Emit idle_timeout if the allowed idle time has passed."""
        if self._running and time.monotonic() - self._last_activity >= self._timeout_seconds:
            self.stop()
            self.idle_timeout.emit()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() in ACTIVITY_EVENTS:
            # Check first: input arriving after the deadline must not revive the session.
            if time.monotonic() - self._last_activity >= self._timeout_seconds:
                self.check()
                return True
            self._last_activity = time.monotonic()
        return False
