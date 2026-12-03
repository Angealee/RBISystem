"""Errors that the application raises and shows to the user.

Detailed:
    Services raise these; controllers catch them and display the message.
    Every message is safe to show on screen: it never contains SQL, a
    password or server internals.
"""


class RbiError(Exception):
    """Base class of all expected application errors."""


class DatabaseUnavailableError(RbiError):
    """The database server cannot be reached, refused the login, or dropped us."""


class TransactionAbortedError(RbiError):
    """A step inside a transaction failed, so nothing was saved."""


class AuthenticationError(RbiError):
    """The username or password was not accepted."""


class AccountUnavailableError(AuthenticationError):
    """The signed-in account has been locked or deactivated and must sign out."""


class NotSignedInError(RbiError):
    """An action needs a signed-in user."""


class PermissionDeniedError(RbiError):
    """The signed-in user's role does not allow the action."""


class PasswordChangeRequiredError(PermissionDeniedError):
    """The user must change their temporary password before doing anything else."""


class SetupNotAllowedError(RbiError):
    """First-run setup was requested although an Administrator already exists."""


class ValidationError(RbiError):
    """Input broke one or more rules.

    Detailed:
        Keeps every broken rule in `problems`, so a form can list them all.
    """

    def __init__(self, problems: list[str] | str):
        self.problems = [problems] if isinstance(problems, str) else list(problems)
        super().__init__(" ".join(self.problems))


class DuplicateRecordError(ValidationError):
    """The record, name or number already exists."""


class ConfirmationNeededError(ValidationError):
    """Something looks wrong but may be right.

    Detailed:
        Not final: the user may check the details and submit the same entries
        again to save them.
    """


class SimilarRecordError(ConfirmationNeededError):
    """A resident with a very similar name and the same birth date already exists.

    Detailed:
        Not final: the user may confirm that this is a different person and
        submit again. `matches` holds the similar residents, for display.
    """

    def __init__(self, problems: list[str] | str, matches: tuple = ()) -> None:
        super().__init__(problems)
        self.matches = matches


class RecordInUseError(ValidationError):
    """Other records depend on this one, so it cannot be removed."""


class RecordNotFoundError(RbiError):
    """The record no longer exists."""


class ConflictError(RbiError):
    """Someone else changed the record at the same time."""
