"""Permission codes used in the application.

Detailed:
    The values must match permissions.code in the database (an integration
    test checks this). Code asks "does the user hold this permission?" and
    never compares role names, so the matrix can be edited in the database.
"""


class Permission:
    """Constants for every permission code."""

    DASHBOARD_VIEW = "dashboard.view"
    DASHBOARD_VIEW_ADMIN = "dashboard.view_admin"

    INHABITANT_VIEW = "inhabitant.view"
    INHABITANT_CREATE = "inhabitant.create"
    INHABITANT_UPDATE = "inhabitant.update"
    INHABITANT_ARCHIVE = "inhabitant.archive"
    INHABITANT_RESTORE = "inhabitant.restore"
    INHABITANT_PURGE = "inhabitant.purge"

    HOUSEHOLD_VIEW = "household.view"
    HOUSEHOLD_CREATE = "household.create"
    HOUSEHOLD_UPDATE = "household.update"
    HOUSEHOLD_ARCHIVE = "household.archive"
    HOUSEHOLD_RESTORE = "household.restore"
    HOUSEHOLD_PURGE = "household.purge"

    REGISTRATION_SUBMIT = "registration.submit"
    REGISTRATION_REVIEW = "registration.review"

    ADDRESS_VIEW = "address.view"
    ADDRESS_MANAGE = "address.manage"

    REPORT_PDF = "report.pdf"
    REPORT_EXCEL = "report.excel"

    USER_MANAGE = "user.manage"
    ROLE_MANAGE = "role.manage"

    AUDIT_VIEW_ALL = "audit.view_all"
    AUDIT_VIEW_OWN = "audit.view_own"

    BACKUP_CREATE = "backup.create"
    BACKUP_RESTORE = "backup.restore"

    INSIGHTS_VIEW = "insights.view"

    @classmethod
    def all_codes(cls) -> frozenset[str]:
        """Summary: Every permission code defined above."""
        return frozenset(
            value for name, value in vars(cls).items() if name.isupper()
        )
