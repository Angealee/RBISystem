"""Unit tests for the password policy and bcrypt hashing."""

import pytest

from app.core.security import (
    dummy_password_hash, hash_password, password_policy_violations, password_rule_results,
    password_strength, verify_password,
)

# Made-up value used only by these tests.
SAMPLE = "Sample-Passphrase-42!"


def test_strong_password_has_no_violations():
    assert password_policy_violations(SAMPLE, "clerk") == []


@pytest.mark.parametrize(
    ("password", "expected_fragment"),
    [
        ("Ab1!short", "at least 12"),
        ("alllowercase-1234", "uppercase"),
        ("ALLUPPERCASE-1234", "lowercase"),
        ("NoNumbersHere-!!", "number"),
        ("NoSymbolsHere1234", "symbol"),
        ("Spaces Are Not 12 Symbols", "symbol"),
        ("My-Clerk-Passphrase-1", "username"),
        ("Aa1!" + "x" * 80, "at most"),
    ],
)
def test_each_rule_is_reported(password, expected_fragment):
    messages = " ".join(password_policy_violations(password, "clerk"))
    assert expected_fragment in messages


def test_hash_verifies_only_the_right_password():
    stored = hash_password(SAMPLE)
    assert len(stored) == 60
    assert stored.startswith("$2b$12$")
    assert SAMPLE not in stored
    assert verify_password(SAMPLE, stored)
    assert not verify_password(SAMPLE + "x", stored)


def test_same_password_gets_a_different_salt():
    assert hash_password(SAMPLE) != hash_password(SAMPLE)


def test_bad_input_never_raises_on_verify():
    assert not verify_password(SAMPLE, "not-a-hash")
    assert not verify_password("x" * 100, hash_password(SAMPLE))


def test_hashing_an_over_long_password_is_refused():
    with pytest.raises(ValueError):
        hash_password("x" * 73)


@pytest.mark.parametrize(("password", "score"), [
    ("", 0), ("abc", 1), ("Abcdefghijk1", 2), ("Abcdefghij1!", 3), (SAMPLE, 4),
])
def test_strength_score(password, score):
    assert password_strength(password, "clerk") == score


def test_rule_results_list_every_rule_once():
    results = password_rule_results(SAMPLE, "clerk")
    assert len(results) == 6
    assert all(passed for _, passed in results)


def test_dummy_hash_is_a_real_hash_that_matches_nothing_typed():
    assert len(dummy_password_hash()) == 60
    assert dummy_password_hash() == dummy_password_hash()
    assert not verify_password(SAMPLE, dummy_password_hash())
