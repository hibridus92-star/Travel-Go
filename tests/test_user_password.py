"""Tests for the password of a User."""
from datetime import date

import pytest

from exceptions.errors import InvalidPasswordError, InvalidUserFileError
from models.user import User


def make_user(password: str | None = "pass-1234") -> User:
    return User("Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es"], user_id="ana",
                registered_on=date(2026, 1, 1), password=password)


def test_a_user_created_with_a_password_is_protected_by_it() -> None:
    user: User = make_user()
    assert user.has_password
    assert user.check_password("pass-1234")
    assert not user.check_password("pass-12345")


def test_a_user_created_without_a_password_has_none_and_nothing_matches() -> None:
    user: User = make_user(password=None)
    assert not user.has_password
    assert not user.check_password("pass-1234")
    assert not user.check_password("")


def test_a_password_that_breaks_the_rules_cannot_create_the_user() -> None:
    with pytest.raises(InvalidPasswordError):
        make_user(password="short")


def test_the_password_can_be_changed_and_the_old_one_stops_working() -> None:
    user: User = make_user()
    user.set_password("another-pass-9")
    assert user.check_password("another-pass-9")
    assert not user.check_password("pass-1234")


def test_a_rejected_new_password_keeps_the_old_one() -> None:
    user: User = make_user()
    with pytest.raises(InvalidPasswordError):
        user.set_password("short")
    assert user.check_password("pass-1234")


def test_the_password_is_not_a_readable_attribute() -> None:
    user: User = make_user()
    assert not hasattr(user, "password")
    assert "pass-1234" not in str(user.to_dict())
    assert "pass-1234" not in repr(vars(user))


def test_the_password_survives_a_round_trip() -> None:
    loaded: User = User.from_dict(make_user().to_dict())
    assert loaded.has_password
    assert loaded.check_password("pass-1234")
    assert not loaded.check_password("nope-12345")


def test_a_user_without_a_password_stays_without_one_after_a_round_trip() -> None:
    saved: dict = make_user(password=None).to_dict()
    assert saved["password"] is None
    assert not User.from_dict(saved).has_password


def test_a_file_saved_before_passwords_existed_still_loads_without_one() -> None:
    saved: dict = make_user().to_dict()
    del saved["password"]
    loaded: User = User.from_dict(saved)
    assert not loaded.has_password
    assert loaded.name == "Ana"


@pytest.mark.parametrize("bad", ["not a dict", 5, {}, {"algorithm": "md5"}, {"algorithm": "scrypt", "n": 16}, ["scrypt"]])
def test_a_saved_password_that_cannot_be_read_is_rejected_and_names_the_field(bad: object) -> None:
    saved: dict = make_user().to_dict()
    saved["password"] = bad
    with pytest.raises(InvalidUserFileError) as error:
        User.from_dict(saved)
    assert error.value.field == "password"
