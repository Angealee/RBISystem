"""Creates the page and controller of every module that is built."""

from app.controllers.address_controller import AddressController
from app.controllers.audit_controller import AuditController
from app.controllers.backup_controller import BackupController
from app.controllers.dashboard_controller import DashboardController
from app.controllers.households_controller import HouseholdsController
from app.controllers.inhabitants_controller import InhabitantsController
from app.controllers.insights_controller import InsightsController
from app.controllers.page_controller import PageController
from app.controllers.registrations_controller import RegistrationsController
from app.controllers.reports_controller import ReportsController
from app.controllers.users_controller import UsersController
from app.core.session import Session
from app.services.container import Services
from app.views.address_page import AddressPage
from app.views.audit_page import AuditPage
from app.views.backup_page import BackupPage
from app.views.dashboard_page import DashboardPage
from app.views.households_page import HouseholdsPage
from app.views.inhabitants_page import InhabitantsPage
from app.views.insights_page import InsightsPage
from app.views.main_window import MainWindow
from app.views.registrations_page import RegistrationsPage
from app.views.reports_page import ReportsPage
from app.views.users_page import UsersPage

# Sidebar key -> (page, controller). Other modules keep their placeholder.
BUILT_MODULES = {
    "dashboard": (DashboardPage, DashboardController),
    "reports": (ReportsPage, ReportsController),
    "audit": (AuditPage, AuditController),
    "backup": (BackupPage, BackupController),
    "inhabitants": (InhabitantsPage, InhabitantsController),
    "households": (HouseholdsPage, HouseholdsController),
    "registrations": (RegistrationsPage, RegistrationsController),
    "address": (AddressPage, AddressController),
    "users": (UsersPage, UsersController),
    "insights": (InsightsPage, InsightsController),
}


def build_page_controllers(
    services: Services, window: MainWindow, session: Session, history=None,
    theme: str = "light",
    backup_folder: str = "",
    save_backup_folder=None,
    columns: dict | None = None,
    save_columns=None,
) -> dict[str, PageController]:
    """Summary: Put real pages into the window for the modules the user can see.

    Args:
        services: The application's services.
        window: The main window.
        session: The signed-in user.
        history: The NavigationHistory, which Algorithm Insights displays.
        theme: The current theme, which the dashboard charts follow.
        backup_folder: The saved backup folder (empty: the default).
        save_backup_folder: Called with a newly chosen backup folder.
        columns: The saved column choices, by list name.
        save_columns: Called with (list name, headings) when the user changes them.
    """
    controllers = {}
    for key, (page_class, controller_class) in BUILT_MODULES.items():
        if key not in window.nav_buttons:
            continue
        page = page_class()
        window.set_page(key, page)
        # Lists with a Columns menu (the accounts list sits inside the Users page).
        for listing in (page, getattr(page, "accounts", None)):
            if hasattr(listing, "restore_columns"):
                listing.restore_columns(columns or {})
                if save_columns is not None:
                    listing.columns_changed.connect(save_columns)
        controllers[key] = controller_class(page, services, session)
        controllers[key].history = history
        controllers[key].theme = theme
        if key == "backup":
            controllers[key].configure(backup_folder, save_backup_folder)
    return controllers
