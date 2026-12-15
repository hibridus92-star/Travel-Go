"""Tests for the password rules and for PasswordHash."""
import hashlib

import pytest

import config
from exceptions.errors import InvalidPasswordError
from models.password import PasswordHash, check_password_rules


# --- the rules ------------------------------------------------------------

@pytest.mark.parametrize("good", ["abcdefgh", "pass-1234", "a b c d e f", "x" * 128, "contrase\u00f1a-secreta"])
def test_a_password_that_follows_the_rules_is_accepted(good: str) -> None:
    assert check_password_rules(good) == good


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        ("", "at least 8"),
        ("1234567", "at least 8"),
        ("x" * 129, "more than 128"),
        ("        ", "only spaces"),
        (12345678, "text"),
        (None, "text"),
    ],
)
def test_a_password_that_breaks_the_rules_is_rejected_and_says_why(bad: object, reason: str) -> None:
    with pytest.raises(InvalidPasswordError) as error:
        check_password_rules(bad)  # type: ignore[arg-type]
    assert reason in error.value.reason


def test_the_length_limits_come_from_the_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "PASSWORD_MIN_LENGTH", 12)
    with pytest.raises(InvalidPasswordError):
        check_password_rules("pass-1234")
    assert check_password_rules("pass-1234-longer") == "pass-1234-longer"


def test_the_spaces_of_a_password_are_part_of_it() -> None:
    hashed: PasswordHash = PasswordHash.create("  spaced out  ")
    assert hashed.matches("  spaced out  ")
    assert not hashed.matches("spaced out")


# --- the hash -------------------------------------------------------------

def test_the_right_password_matches_and_a_wrong_one_does_not() -> None:
    hashed: PasswordHash = PasswordHash.create("pass-1234")
    assert hashed.matches("pass-1234")
    for wrong in ("pass-12345", "Pass-1234", "", "pass-123"):
        assert not hashed.matches(wrong)


def test_something_that_is_not_text_never_matches() -> None:
    assert not PasswordHash.create("pass-1234").matches(None)  # type: ignore[arg-type]


def test_a_password_that_breaks_the_rules_cannot_be_hashed() -> None:
    with pytest.raises(InvalidPasswordError):
        PasswordHash.create("short")


def test_the_same_password_gives_a_different_hash_each_time_because_of_the_salt() -> None:
    first, second = PasswordHash.create("pass-1234"), PasswordHash.create("pass-1234")
    assert first.to_dict()["salt"] != second.to_dict()["salt"]
    assert first.to_dict()["hash"] != second.to_dict()["hash"]
    assert first.matches("pass-1234") and second.matches("pass-1234")


def test_the_saved_data_does_not_contain_the_password() -> None:
    saved: str = str(PasswordHash.create("correct horse battery").to_dict())
    assert "correct horse battery" not in saved
    assert "horse" not in saved


def test_accents_written_in_two_forms_are_the_same_password() -> None:
    composed: str = "contrase\u00f1a-secreta"  # n with a tilde as one character
    decomposed: str = "contrasen\u0303a-secreta"  # n followed by a combining tilde
    assert composed != decomposed
    assert PasswordHash.create(composed).matches(decomposed)


def test_it_is_scrypt_with_the_parameters_of_the_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "PASSWORD_SCRYPT_N", 32)
    saved: dict = PasswordHash.create("pass-1234").to_dict()
    assert (saved["algorithm"], saved["n"], saved["r"], saved["p"]) == ("scrypt", 32, config.PASSWORD_SCRYPT_R, config.PASSWORD_SCRYPT_P)
    assert len(bytes.fromhex(saved["salt"])) == 16
    assert len(bytes.fromhex(saved["hash"])) == 32


def test_the_real_cost_is_high_enough(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()  # the tests lower the cost on purpose, and this one wants the real values
    assert config.PASSWORD_SCRYPT_N >= 2 ** 14
    assert config.PASSWORD_SCRYPT_R >= 8
    assert PasswordHash.create("pass-1234").to_dict()["n"] == config.PASSWORD_SCRYPT_N


def test_the_hash_is_what_scrypt_gives_for_those_parameters() -> None:
    saved: dict = PasswordHash.create("pass-1234").to_dict()
    expected: bytes = hashlib.scrypt(b"pass-1234", salt=bytes.fromhex(saved["salt"]), n=saved["n"], r=saved["r"], p=saved["p"], dklen=32)
    assert bytes.fromhex(saved["hash"]) == expected


def test_an_old_hash_still_works_after_the_cost_is_raised(monkeypatch: pytest.MonkeyPatch) -> None:
    old: PasswordHash = PasswordHash.create("pass-1234")  # made with the cheap cost of the tests
    monkeypatch.setattr(config, "PASSWORD_SCRYPT_N", 64)
    assert PasswordHash.from_dict(old.to_dict()).matches("pass-1234")  # it remembers its own parameters


# --- saving ---------------------------------------------------------------

def test_the_hash_survives_a_round_trip() -> None:
    hashed: PasswordHash = PasswordHash.create("pass-1234")
    loaded: PasswordHash = PasswordHash.from_dict(hashed.to_dict())
    assert loaded.to_dict() == hashed.to_dict()
    assert loaded.matches("pass-1234")
    assert not loaded.matches("pass-12345")


def valid() -> dict:
    return PasswordHash.create("pass-1234").to_dict()


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("algorithm", "md5"),
        ("n", 15),  # not a power of two
        ("n", 1),
        ("n", 2 ** 20),  # too expensive: a damaged or malicious file must not use up the memory
        ("n", 16.0),
        ("n", True),
        ("r", True),  # a bool is an int in Python, but it is not a cost
        ("p", True),
        ("r", 0),
        ("r", -8),
        ("p", "1"),
        ("salt", "xyz"),
        ("salt", "ab"),  # too short
        ("hash", "ab" * 16 + "cd"),  # wrong size
        ("hash", ""),
    ],
)
def test_a_saved_hash_that_cannot_be_trusted_is_rejected(field: str, bad_value: object) -> None:
    saved: dict = valid()
    saved[field] = bad_value
    with pytest.raises(ValueError):
        PasswordHash.from_dict(saved)


@pytest.mark.parametrize("missing", ["algorithm", "n", "r", "p", "salt", "hash"])
def test_a_missing_field_is_reported(missing: str) -> None:
    saved: dict = valid()
    del saved[missing]
    with pytest.raises(KeyError):
        PasswordHash.from_dict(saved)
