"""The Users & Roles module: accounts and the permission matrix."""

from app.controllers.accounts_controller import AccountsController
from app.controllers.page_controller import PageController
from app.controllers.permissions_controller import PermissionsController
from app.core.permissions import Permission


class UsersController(PageController):
    """Owns the two tabs of the module."""

    def __init__(self, page, services, session) -> None:
        super().__init__(page, services, session)
        self.accounts = AccountsController(page.accounts, services, session)
        self.permissions = PermissionsController(page.permissions, services, session)
        self.accounts.sign_out_required.connect(self.sign_out_required)
        self.permissions.sign_out_required.connect(self.sign_out_required)
        self._manage_users = session.can(Permission.USER_MANAGE)
        self._manage_roles = session.can(Permission.ROLE_MANAGE)
        page.set_tabs_visible(self._manage_users, self._manage_roles)

    def activate(self) -> None:
        if self._manage_users:
            self.accounts.activate()
        if self._manage_roles:
            self.permissions.activate()
