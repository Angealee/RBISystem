"""Input rules for address, household and resident records.

Detailed:
    This is the authoritative validation layer. The screens apply the same
    length limits as a convenience, and the database repeats the essential
    rules as constraints. Text is normalised before it is saved (one space
    between words, composed Unicode), which keeps duplicate detection and
    searching reliable.
"""

import re
import unicodedata
from dataclasses import replace
from datetime import date

from app.core.exceptions import ValidationError
from app.models.forms import HouseholdForm, ResidentForm
from app.models.inhabitant import MaritalStatus, Relationship, Sex

BIRTH_DATE_MINIMUM = date(1880, 1, 1)
SEARCH_LENGTH = 100

# Maximum lengths, matching the column sizes
LIMITS = {
    "last_name": 100,
    "first_name": 100,
    "middle_name": 100,
    "ext": 20,
    "place_of_birth": 255,
    "citizenship": 100,
    "occupation": 150,
    "household_number": 50,
    "email": 255,
    "username": 50,
    "house_no": 50,
    "street": 150,
    "zone": 100,
    "sitio": 150,
    "reason": 255,
}

# Starts with a letter (any alphabet, including ñ); then letters, space . ' -
NAME_PATTERN = re.compile(r"[^\W\d_](?:[^\W\d_]|[ .'\-])*")
EXTENSION_PATTERN = re.compile(r"[A-Za-z0-9. ]+")
USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_.]{3,50}")
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
HOUSEHOLD_NUMBER_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-/]*")

NAME_HINT = "use letters, spaces, periods, apostrophes or hyphens."


def clean_text(value: str | None) -> str:
    """Summary: Trim, collapse repeated spaces and compose accented letters."""
    return " ".join(unicodedata.normalize("NFC", value or "").split())


class _Checker:
    """Collects every problem of a form, so they can be shown together."""

    def __init__(self) -> None:
        self.problems: list[str] = []

    def text(
        self,
        value: str | None,
        label: str,
        limit: int,
        *,
        required: bool = True,
        pattern: re.Pattern | None = None,
        hint: str = "",
    ) -> str | None:
        """Summary: Check one text field.

        Returns:
            The cleaned text, or None for an empty optional field.
        """
        cleaned = clean_text(value)
        if not cleaned:
            if required:
                self.problems.append(f"{label} is required.")
                return ""
            return None
        if len(cleaned) > limit:
            self.problems.append(f"{label} can have at most {limit} characters.")
        elif any(unicodedata.category(c).startswith("C") for c in cleaned):
            self.problems.append(f"{label} contains characters that are not allowed.")
        elif pattern and not pattern.fullmatch(cleaned):
            self.problems.append(f"{label}: {hint}")
        return cleaned

    def choice(self, value: str, label: str, allowed: type) -> str:
        """Summary: Check that a value is one of an enumeration."""
        if value not in {member.value for member in allowed}:
            self.problems.append(f"Choose a value for {label}.")
        return value

    def finish(self) -> None:
        """Summary: Raise when anything was wrong.

        Raises:
            ValidationError: With every problem found.
        """
        if self.problems:
            raise ValidationError(self.problems)


def account_details_problems(
    username: str, email: str, first_name: str, last_name: str, middle_name: str | None
) -> tuple[tuple[str, str, str, str, str | None], list[str]]:
    """Summary: Check the details of a user account.

    Returns:
        The cleaned (username, email, first, last, middle) and every problem.
    """
    check = _Checker()
    username, email = username.strip(), email.strip()
    if not USERNAME_PATTERN.fullmatch(username):
        check.problems.append("Username: use 3-50 letters, numbers, dots or underscores.")
    if len(email) > LIMITS["email"] or not EMAIL_PATTERN.fullmatch(email):
        check.problems.append("Enter a valid e-mail address.")
    first = check.text(first_name, "First name", LIMITS["first_name"],
                       pattern=NAME_PATTERN, hint=NAME_HINT)
    last = check.text(last_name, "Last name", LIMITS["last_name"],
                      pattern=NAME_PATTERN, hint=NAME_HINT)
    middle = check.text(middle_name, "Middle name", LIMITS["middle_name"], required=False,
                        pattern=NAME_PATTERN, hint=NAME_HINT)
    return (username, email, first, last, middle), check.problems


def validate_account_details(
    username: str, email: str, first_name: str, last_name: str, middle_name: str | None
) -> tuple[str, str, str, str, str | None]:
    """Summary: Like account_details_problems, but raises when something is wrong.

    Raises:
        ValidationError: With every problem found.
    """
    details, problems = account_details_problems(
        username, email, first_name, last_name, middle_name)
    if problems:
        raise ValidationError(problems)
    return details


def validate_remarks(value: str) -> str:
    """Summary: A rejection must say why, so the submitter can correct it.

    Raises:
        ValidationError: Empty or too long.
    """
    check = _Checker()
    cleaned = check.text(value, "Remarks", LIMITS["reason"])
    check.finish()
    return cleaned


def validate_resident(form: ResidentForm) -> ResidentForm:
    """Summary: Check a resident form and return it cleaned.

    Raises:
        ValidationError: One or more fields are not acceptable.
    """
    check = _Checker()

    def name(value, label, key, required=True):
        return check.text(value, label, LIMITS[key], required=required,
                          pattern=NAME_PATTERN, hint=NAME_HINT)

    last_name = name(form.last_name, "Last name", "last_name")
    first_name = name(form.first_name, "First name", "first_name")
    middle_name = name(form.middle_name, "Middle name", "middle_name", required=False)
    extension = check.text(
        form.ext, "Name extension", LIMITS["ext"], required=False,
        pattern=EXTENSION_PATTERN, hint="use letters or numbers, for example Jr. or III.",
    )

    if form.date_of_birth is None:
        check.problems.append("Enter the date of birth as YYYY-MM-DD.")
    elif form.date_of_birth > date.today():
        check.problems.append("Date of birth cannot be in the future.")
    elif form.date_of_birth < BIRTH_DATE_MINIMUM:
        check.problems.append(f"Date of birth cannot be before {BIRTH_DATE_MINIMUM.year}.")

    cleaned = replace(
        form,
        last_name=last_name,
        first_name=first_name,
        middle_name=middle_name,
        ext=extension,
        place_of_birth=check.text(
            form.place_of_birth, "Place of birth", LIMITS["place_of_birth"]),
        sex=check.choice(form.sex, "sex", Sex),
        marital_status=check.choice(form.marital_status, "civil status", MaritalStatus),
        citizenship=check.text(form.citizenship, "Citizenship", LIMITS["citizenship"]),
        occupation=check.text(
            form.occupation, "Occupation", LIMITS["occupation"], required=False),
        relationship_to_head=check.choice(
            form.relationship_to_head, "relationship to head", Relationship),
    )
    check.finish()
    return cleaned


def validate_household(form: HouseholdForm) -> HouseholdForm:
    """Summary: Check a household form and return it cleaned.

    Raises:
        ValidationError: One or more fields are not acceptable.
    """
    check = _Checker()
    cleaned = replace(
        form,
        household_number=check.text(
            form.household_number, "Household number", LIMITS["household_number"],
            pattern=HOUSEHOLD_NUMBER_PATTERN,
            hint="use letters, numbers, hyphens or slashes without spaces.",
        ),
        house_no=check.text(form.house_no, "House number", LIMITS["house_no"]),
    )
    if form.street_id is None:
        check.problems.append("Choose a street.")
    if form.zone_id is None:
        check.problems.append("Choose a zone.")
    check.finish()
    return cleaned


def validate_lookup_name(value: str, label: str, limit: int) -> str:
    """Summary: Check the name of a street, zone or sitio.

    Raises:
        ValidationError: Empty or too long.
    """
    check = _Checker()
    cleaned = check.text(value, f"{label} name", limit)
    check.finish()
    return cleaned


def validate_reason(value: str) -> str:
    """Summary: An archive reason is mandatory, so the audit trail explains it.

    Raises:
        ValidationError: Empty or too long.
    """
    check = _Checker()
    cleaned = check.text(value, "Reason", LIMITS["reason"])
    check.finish()
    return cleaned


def validate_relationship(value: str) -> str:
    """Summary: Check a relationship-to-head value.

    Raises:
        ValidationError: Not one of the allowed values.
    """
    check = _Checker()
    check.choice(value, "relationship to head", Relationship)
    check.finish()
    return value
