"""Creates every service for one database connection."""

from dataclasses import dataclass

from app.core.database import Database
from app.core.session import SessionManager
from app.repositories.audit_repository import AuditRepository
from app.services.access_service import AccessService
from app.services.account_setup_service import AccountSetupService
from app.services.address_service import AddressService
from app.services.auth_service import AuthService
from app.services.dashboard_service import DashboardService
from app.services.explorer_service import ExplorerService
from app.services.history_service import HistoryService
from app.services.household_service import HouseholdService
from app.services.inhabitant_service import InhabitantService
from app.services.insights_service import InsightsService
from app.services.registration_service import RegistrationService
from app.services.report_service import ReportService
from app.services.role_service import RoleService
from app.services.user_service import UserService


@dataclass(frozen=True)
class Services:
    """The application's services, wired together."""

    database: Database
    sessions: SessionManager
    setup: AccountSetupService
    auth: AuthService
    access: AccessService
    address: AddressService
    households: HouseholdService
    inhabitants: InhabitantService
    registrations: RegistrationService
    users: UserService
    roles: RoleService
    explorer: ExplorerService
    insights: InsightsService
    history: HistoryService
    dashboard: DashboardService
    reports: ReportService


def build_services(database: Database, sessions: SessionManager) -> Services:
    """Summary: Wire the services to a database and session holder."""
    auth = AuthService(database, sessions)
    access = AccessService(database, sessions)
    registrations = RegistrationService(database, access)
    return Services(
        database=database,
        sessions=sessions,
        setup=AccountSetupService(database),
        auth=auth,
        access=access,
        address=AddressService(database, access),
        households=HouseholdService(database, access, auth),
        inhabitants=InhabitantService(database, access, auth),
        registrations=registrations,
        users=UserService(database, access, auth),
        roles=RoleService(database, access, auth),
        explorer=ExplorerService(database, access),
        insights=InsightsService(database, access, registrations),
        history=HistoryService(AuditRepository(database), access),
        dashboard=DashboardService(database, access),
        reports=ReportService(database, access),
    )
