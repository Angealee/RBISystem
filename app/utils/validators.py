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
ADULT_AGE = 18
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
# with no two punctuation marks together and no hyphen or apostrophe at the end.
NAME_PATTERN = re.compile(r"(?!.*[.'\-]{2})(?!.*['\-]$)[^\W\d_](?:[^\W\d_]|[ .'\-])*")
# Letters, with what dual citizenship needs: "Filipino/American".
CITIZENSHIP_PATTERN = re.compile(r"[^\W\d_](?:[^\W\d_]|[ .,'\-/()])*")
USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_.]{3,50}")
EMAIL_PATTERN = re.compile(
    r"(?!.*\.\.)[A-Za-z0-9._%+'\-]+@(?:[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,}")
HOUSEHOLD_NUMBER_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-/]*")
HAS_LETTER = re.compile(r".*[^\W\d_].*")
HAS_LETTER_OR_NUMBER = re.compile(r".*[^\W_].*")

NAME_HINT = "use letters, spaces, periods, apostrophes or hyphens."
EXTENSION_HINT = "use Jr., Sr. or a Roman numeral such as III."
ROMAN_EXTENSIONS = ("II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X")
# Phones and word processors type these in place of the plain characters.
TYPED_VARIANTS = str.maketrans({"\u2018": "'", "\u2019": "'", "\u2010": "-", "\u2013": "-"})

# Relationships that only fit one sex.
MALE_RELATIONSHIPS = ("Son", "Father", "Brother")
FEMALE_RELATIONSHIPS = ("Daughter", "Mother", "Sister")
# Relationships that say who must have been born first.
CHILD_RELATIONSHIPS = ("Son", "Daughter")
PARENT_RELATIONSHIPS = ("Father", "Mother")


def clean_text(value: str | None) -> str:
    """Summary: Trim, collapse repeated spaces, compose accented letters and
    replace curly apostrophes and typed dashes with the plain ones."""
    text = unicodedata.normalize("NFC", value or "").translate(TYPED_VARIANTS)
    return " ".join(text.split())


def normalise_extension(value: str | None) -> str:
    """Summary: One spelling per name extension, so "jr" and "Jr." are the same person."""
    cleaned = clean_text(value)
    key = cleaned.rstrip(".").casefold()
    if key in ("jr", "junior"):
        return "Jr."
    if key in ("sr", "senior"):
        return "Sr."
    return key.upper() if key.upper() in ROMAN_EXTENSIONS else cleaned


def relationship_problem(relationship: str, sex: str) -> str | None:
    """Summary: Why a person of this sex cannot have this relationship, or None."""
    if (relationship in MALE_RELATIONSHIPS and sex == Sex.FEMALE.value) or (
            relationship in FEMALE_RELATIONSHIPS and sex == Sex.MALE.value):
        return (f"Relationship to household head: a {sex.casefold()} member cannot be "
                f"recorded as {relationship}.")
    return None


def age_on(born: date, day: date) -> int:
    """Summary: Completed years of age on a day."""
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


def marital_status_problem(status: str, born: date | None) -> str | None:
    """Summary: Why someone this young cannot have this civil status, or None."""
    if (born is not None and status != MaritalStatus.SINGLE.value
            and age_on(born, date.today()) < ADULT_AGE):
        return f"Civil status: a person under {ADULT_AGE} can only be recorded as Single."
    return None


def age_order_wrong(relationship: str, born: date, head_born: date) -> bool:
    """Summary: Whether a child is not younger, or a parent not older, than the head."""
    return ((relationship in CHILD_RELATIONSHIPS and born <= head_born)
            or (relationship in PARENT_RELATIONSHIPS and born >= head_born))


def birth_date_problem(born: date | None) -> str | None:
    """Summary: Why the date of birth is not acceptable, or None."""
    if born is None:
        return "Date of birth: enter a real date as YYYY-MM-DD."
    if born > date.today():
        return "Date of birth cannot be in the future."
    if born < BIRTH_DATE_MINIMUM:
        return f"Date of birth cannot be before {BIRTH_DATE_MINIMUM.year}."
    return None


# field: (label, required, pattern, hint). Used when a form is saved and when a
# field is left, so both always say the same thing.
FIELD_RULES = {
    "last_name": ("Last name", True, NAME_PATTERN, NAME_HINT),
    "first_name": ("First name", True, NAME_PATTERN, NAME_HINT),
    "middle_name": ("Middle name", False, NAME_PATTERN, NAME_HINT),
    "ext": ("Name extension", False,
            re.compile("|".join((r"Jr\.", r"Sr\.", *ROMAN_EXTENSIONS))), EXTENSION_HINT),
    "place_of_birth": ("Place of birth", True, HAS_LETTER, "include the name of the place."),
    "citizenship": ("Citizenship", True, CITIZENSHIP_PATTERN, "use letters, for example Filipino."),
    "occupation": ("Occupation", False, HAS_LETTER, "describe the work in words."),
    "household_number": ("Household number", True, HOUSEHOLD_NUMBER_PATTERN,
                         "use letters, numbers, hyphens or slashes without spaces."),
    "house_no": ("House number", True, HAS_LETTER_OR_NUMBER,
                 "use a number or letters, for example 12-B."),
}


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

    def field(self, key: str, value: str | None) -> str | None:
        """Summary: Check a text field by its rule in FIELD_RULES."""
        label, required, pattern, hint = FIELD_RULES[key]
        if key == "ext":
            value = normalise_extension(value)
        return self.text(
            value, label, LIMITS[key], required=required, pattern=pattern, hint=hint)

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


def field_problem(key: str, value: str) -> str | None:
    """Summary: What is wrong with one filled-in field, or None.

    Detailed:
        Used when the cursor leaves a field. An empty field is not reported
        here: that waits until the form is saved.
    """
    if not clean_text(value):
        return None
    if key == "date_of_birth":
        try:
            born = date.fromisoformat(value.strip())
        except ValueError:
            born = None
        return birth_date_problem(born)
    check = _Checker()
    check.field(key, value)
    return check.problems[0] if check.problems else None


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
    cleaned = check.text(value, "Remarks", LIMITS["reason"],
                         pattern=HAS_LETTER, hint="explain in words.")
    check.finish()
    return cleaned


def validate_resident(form: ResidentForm) -> ResidentForm:
    """Summary: Check a resident form and return it cleaned.

    Raises:
        ValidationError: One or more fields are not acceptable.
    """
    check = _Checker()

    last_name = check.field("last_name", form.last_name)
    first_name = check.field("first_name", form.first_name)
    middle_name = check.field("middle_name", form.middle_name)
    extension = check.field("ext", form.ext)

    problem = birth_date_problem(form.date_of_birth)
    if problem:
        check.problems.append(problem)

    cleaned = replace(
        form,
        last_name=last_name,
        first_name=first_name,
        middle_name=middle_name,
        ext=extension,
        place_of_birth=check.field("place_of_birth", form.place_of_birth),
        sex=check.choice(form.sex, "sex", Sex),
        marital_status=check.choice(form.marital_status, "civil status", MaritalStatus),
        citizenship=check.field("citizenship", form.citizenship),
        occupation=check.field("occupation", form.occupation),
        relationship_to_head=check.choice(
            form.relationship_to_head, "relationship to head", Relationship),
    )
    check.problems.extend(problem for problem in (
        relationship_problem(form.relationship_to_head, form.sex),
        marital_status_problem(form.marital_status, form.date_of_birth),
    ) if problem)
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
        household_number=check.field("household_number", form.household_number),
        house_no=check.field("house_no", form.house_no),
    )
    if form.street_id is None:
        check.problems.append("Choose a street.")
    check.finish()
    return cleaned


def validate_lookup_name(value: str, label: str, limit: int) -> str:
    """Summary: Check the name of a street, zone or sitio.

    Raises:
        ValidationError: Empty or too long.
    """
    check = _Checker()
    cleaned = check.text(value, f"{label} name", limit,
                         pattern=HAS_LETTER_OR_NUMBER, hint="include letters or numbers.")
    check.finish()
    return cleaned


def validate_reason(value: str) -> str:
    """Summary: An archive reason is mandatory, so the audit trail explains it.

    Raises:
        ValidationError: Empty or too long.
    """
    check = _Checker()
    cleaned = check.text(value, "Reason", LIMITS["reason"],
                         pattern=HAS_LETTER, hint="explain in words.")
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
