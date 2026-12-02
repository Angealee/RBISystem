"""Password policy, password hashing and sign-in limits.

Detailed:
    Passwords are hashed with bcrypt (cost 12). Only the hash is stored in
    users.password_hash. bcrypt reads at most 72 bytes, so the policy
    rejects longer passwords instead of silently ignoring the extra text.
    This module has no database or user-interface code, which keeps it easy
    to unit test.
"""

import secrets
from functools import lru_cache

import bcrypt

BCRYPT_ROUNDS = 12
MINIMUM_PASSWORD_LENGTH = 12
MAXIMUM_PASSWORD_BYTES = 72
STRONG_PASSWORD_LENGTH = 16

# Sign-in limits
MAX_FAILED_SIGN_INS = 5
LOCKOUT_MINUTES = 15
PASSWORD_HISTORY_DEPTH = 3


def password_rule_results(password: str, username: str = "") -> tuple[tuple[str, bool], ...]:
    """Summary: Evaluate every password rule.

    Detailed:
        Used by the live checklist on the password screens as well as by
        password_policy_violations(). The upper length limit is listed only
        when it is broken, because it is not something to aim for.

    Args:
        password: The candidate password.
        username: The account name, which the password must not contain.

    Returns:
        Pairs of (rule text, whether the password satisfies it).
    """
    results = [
        (f"Use at least {MINIMUM_PASSWORD_LENGTH} characters.",
         len(password) >= MINIMUM_PASSWORD_LENGTH),
        ("Add an uppercase letter.", any(c.isupper() for c in password)),
        ("Add a lowercase letter.", any(c.islower() for c in password)),
        ("Add a number.", any(c.isdigit() for c in password)),
        ("Add a symbol, for example ! @ # or ?.",
         any(not c.isalnum() and not c.isspace() for c in password)),
        ("Do not include your username.",
         not (username and username.casefold() in password.casefold())),
    ]
    if len(password.encode("utf-8")) > MAXIMUM_PASSWORD_BYTES:
        results.append(
            (f"Use at most {MAXIMUM_PASSWORD_BYTES} bytes (about 72 characters).", False)
        )
    return tuple(results)


def password_policy_violations(password: str, username: str = "") -> list[str]:
    """Summary: List every password policy rule that a password breaks.

    Detailed:
        All rules are checked, so the user interface can show the complete
        list at once. An empty list means the password is acceptable.
        Reuse of old passwords needs the database and is checked by the
        authentication service.

    Args:
        password: The candidate password.
        username: The account name, which the password must not contain.

    Returns:
        Human-readable messages, one per broken rule.
    """
    return [rule for rule, passed in password_rule_results(password, username) if not passed]


def password_strength(password: str, username: str = "") -> int:
    """Summary: Score a password for the strength meter.

    Args:
        password: The candidate password.
        username: The account name.

    Returns:
        0 empty, 1 weak, 2 almost acceptable, 3 acceptable, 4 strong.
    """
    if not password:
        return 0
    broken = len(password_policy_violations(password, username))
    if broken:
        return 1 if broken > 2 else 2
    return 4 if len(password) >= STRONG_PASSWORD_LENGTH else 3


def hash_password(password: str) -> str:
    """Summary: Create a salted bcrypt hash of a password.

    Args:
        password: Plain-text password of at most 72 bytes.

    Returns:
        A 60-character bcrypt hash that is safe to store.

    Raises:
        ValueError: The password is longer than 72 bytes.
    """
    encoded = password.encode("utf-8")
    if len(encoded) > MAXIMUM_PASSWORD_BYTES:
        raise ValueError("Password is too long for bcrypt.")
    return bcrypt.hashpw(encoded, bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    """Summary: Check a password against a stored bcrypt hash.

    Detailed:
        Never raises for bad input: an over-long password or a damaged hash
        simply does not match.

    Args:
        password: Plain-text password typed by the user.
        password_hash: Value of users.password_hash.

    Returns:
        True only when the password matches the hash.
    """
    encoded = password.encode("utf-8")
    if len(encoded) > MAXIMUM_PASSWORD_BYTES:
        return False
    try:
        return bcrypt.checkpw(encoded, password_hash.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        return False


TEMPORARY_PASSWORD_LENGTH = 14
# No look-alike characters (0/O, 1/l/I), so a password read aloud or copied by hand survives.
_UPPER, _LOWER = "ABCDEFGHJKLMNPQRSTUVWXYZ", "abcdefghijkmnpqrstuvwxyz"
_DIGITS, _SYMBOLS = "23456789", "!@#$%&*?"


def generate_temporary_password(username: str = "") -> str:
    """Summary: Create a random password that satisfies the policy.

    Detailed:
        For new accounts and administrator resets. It contains each kind of
        character, never the username, and must be changed at first sign-in.

    Args:
        username: The account the password is for.

    Returns:
        A new password of TEMPORARY_PASSWORD_LENGTH characters.
    """
    everything = _UPPER + _LOWER + _DIGITS + _SYMBOLS
    while True:
        characters = [secrets.choice(group) for group in (_UPPER, _LOWER, _DIGITS, _SYMBOLS)]
        characters += [
            secrets.choice(everything)
            for _ in range(TEMPORARY_PASSWORD_LENGTH - len(characters))
        ]
        secrets.SystemRandom().shuffle(characters)
        password = "".join(characters)
        if not password_policy_violations(password, username):
            return password


@lru_cache(maxsize=1)
def dummy_password_hash() -> str:
    """Summary: A hash of a random password, for unknown usernames.

    Detailed:
        Sign-in verifies against it when the account does not exist, so the
        response takes about as long as for a real account and does not
        reveal which usernames are registered.
    """
    return hash_password(secrets.token_urlsafe(32))
