"""Session rules and which sidebar entries appear."""

import pytest

from app.controllers.navigation import visible_items
from app.core.exceptions import NotSignedInError
from app.core.permissions import Permission
from app.core.session import Session, SessionManager


def _session(permissions, must_change=False):
    return Session(1, "clerk", "Cora Clerk", "Standard User", frozenset(permissions), must_change)


def test_forced_change_hides_every_action():
    session = _session(Permission.all_codes(), must_change=True)
    assert not session.can(Permission.DASHBOARD_VIEW)
    assert visible_items(session) == ()


def test_sidebar_follows_permissions():
    keys = [item.key for item in visible_items(_session({Permission.REGISTRATION_REVIEW}))]
    assert keys == ["registrations"]
    assert len(visible_items(_session(Permission.all_codes()))) == 10


def test_session_manager():
    manager = SessionManager()
    with pytest.raises(NotSignedInError):
        manager.require()
    manager.start(_session((), must_change=True))
    assert not manager.mark_password_changed().must_change_password
    manager.end()
    assert manager.current is None
