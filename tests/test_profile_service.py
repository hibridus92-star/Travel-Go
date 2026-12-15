"""Tests for the profile service: creating profiles, logging in and the host progress."""
import dataclasses
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

import config
from exceptions.errors import InvalidInputError, InvalidPasswordError, PasswordAlreadySetError, WrongPasswordError
from models.user import User
from repositories.user_repository import UserRepository
from services.profile_service import HostProgress, create_profile, host_progress, log_in, set_first_password

TODAY: date = date(2026, 11, 30)


def make_profile(users: UserRepository, **changes: object) -> User:
    values: dict = {
        "name": "Ana", "surname": "Lopez", "birth_date": date(2000, 3, 10), "city": "Murcia",
        "country": "Spain", "languages": ["es", "en"], "password": "pass-1234", "today": TODAY,
    }
    values.update(changes)
    return create_profile(users, **values)  # type: ignore[arg-type]


# --- creating a profile ---------------------------------------------------

def test_a_profile_is_created_and_saved(users_repo: UserRepository) -> None:
    user: User = make_profile(users_repo)

    assert users_repo.load(user.user_id).to_dict() == user.to_dict()
    assert user.travel_points == 0
    assert user.trips_purchased == 0


def test_a_new_profile_registers_on_the_day_given_and_not_on_the_real_day(users_repo: UserRepository) -> None:
    assert make_profile(users_repo).registered_on == TODAY


def test_the_text_is_cleaned_before_saving(users_repo: UserRepository) -> None:
    user: User = make_profile(users_repo, name="  Ana ", surname=" Lopez  ", city=" Murcia ", country=" Spain ")
    assert (user.name, user.surname, user.city, user.country) == ("Ana", "Lopez", "Murcia", "Spain")


def test_the_languages_given_are_copied(users_repo: UserRepository) -> None:
    languages: list = ["es"]
    user: User = make_profile(users_repo, languages=languages)
    languages.append("en")
    assert user.languages == ["es"]


@pytest.mark.parametrize(
    ("field", "changes"),
    [
        ("Name", {"name": "  "}),
        ("Surname", {"surname": ""}),
        ("City", {"city": " "}),
        ("Country", {"country": ""}),
        ("Languages", {"languages": []}),
        ("Birth date", {"birth_date": TODAY}),
        ("Birth date", {"birth_date": date(2030, 1, 1)}),
    ],
)
def test_invalid_values_are_rejected_and_nothing_is_saved(users_repo: UserRepository, field: str, changes: dict) -> None:
    with pytest.raises(InvalidInputError) as error:
        make_profile(users_repo, **changes)
    assert error.value.field == field
    assert users_repo.list_ids() == []


# --- passwords ------------------------------------------------------------

def test_a_new_profile_is_protected_by_its_password(users_repo: UserRepository) -> None:
    user: User = make_profile(users_repo, password="pass-1234")
    assert user.has_password
    assert user.check_password("pass-1234")
    assert not user.check_password("pass-12345")


def test_the_saved_file_never_contains_the_password(users_repo: UserRepository, tmp_path: Path) -> None:
    user: User = make_profile(users_repo, password="correct horse battery")
    saved: str = (tmp_path / "users" / f"{user.user_id}.json").read_text(encoding="utf-8")
    assert "correct horse" not in saved
    assert "scrypt" in saved


def test_the_password_still_works_after_loading_the_profile(users_repo: UserRepository) -> None:
    user: User = make_profile(users_repo, password="pass-1234")
    assert users_repo.load(user.user_id).check_password("pass-1234")


@pytest.mark.parametrize("bad_password", ["", "short", "       ", "x" * 129])
def test_a_password_that_breaks_the_rules_is_rejected_and_nothing_is_saved(users_repo: UserRepository, bad_password: str) -> None:
    with pytest.raises(InvalidPasswordError):
        make_profile(users_repo, password=bad_password)
    assert users_repo.list_ids() == []


def test_logging_in_with_the_right_password_does_not_raise(users_repo: UserRepository) -> None:
    log_in(make_profile(users_repo), "pass-1234")


@pytest.mark.parametrize("wrong", ["", "pass-12345", "PASS-1234", " pass-1234", "pass-1234 "])
def test_a_wrong_password_is_rejected(users_repo: UserRepository, wrong: str) -> None:
    user: User = make_profile(users_repo)
    with pytest.raises(WrongPasswordError) as error:
        log_in(user, wrong)
    assert error.value.user_id == user.user_id


def test_an_old_profile_without_a_password_can_be_given_one_once(users_repo: UserRepository) -> None:
    old: User = User("Eva", "Ruiz", date(1990, 1, 1), "Lima", "Peru", ["es"], user_id="eva", registered_on=date(2026, 1, 1))
    users_repo.save(old)
    assert not users_repo.load("eva").has_password

    set_first_password(users_repo, old, "new-pass-99")

    assert users_repo.load("eva").check_password("new-pass-99")
    with pytest.raises(PasswordAlreadySetError):
        set_first_password(users_repo, old, "another-pass-1")
    assert users_repo.load("eva").check_password("new-pass-99")  # the first one stays


def test_an_old_profile_given_a_weak_password_stays_without_one(users_repo: UserRepository) -> None:
    old: User = User("Eva", "Ruiz", date(1990, 1, 1), "Lima", "Peru", ["es"], user_id="eva")
    users_repo.save(old)
    with pytest.raises(InvalidPasswordError):
        set_first_password(users_repo, old, "short")
    assert not users_repo.load("eva").has_password


# --- host progress --------------------------------------------------------

def test_the_progress_of_a_new_user(users_repo: UserRepository) -> None:
    progress: HostProgress = host_progress(make_profile(users_repo))

    assert progress == HostProgress(0, config.HOST_MIN_TRIPS, Decimal("0.00"), config.HOST_MIN_TOTAL_PAID, True)
    assert not progress.meets_requirements


def test_a_user_who_does_not_speak_english_is_not_ready(users_repo: UserRepository) -> None:
    user: User = make_profile(users_repo, languages=["es"])
    for _ in range(config.HOST_MIN_TRIPS):
        user.record_purchase(config.HOST_MIN_TOTAL_PAID)
    progress: HostProgress = host_progress(user)
    assert not progress.speaks_english
    assert not progress.meets_requirements


@pytest.mark.parametrize(
    ("trips", "paid", "expected"),
    [
        (5, "200.00", True),  # exactly the minimum
        (5, "199.99", False),
        (4, "500.00", False),
        (6, "250.00", True),
    ],
)
def test_the_requirements_are_met_at_the_minimum_trips_and_amount(
    users_repo: UserRepository, trips: int, paid: str, expected: bool
) -> None:
    user: User = make_profile(users_repo)
    for _ in range(trips - 1):
        user.record_purchase("0.00")
    user.record_purchase(paid)
    assert host_progress(user).meets_requirements is expected


def test_the_requirements_come_from_the_configuration(users_repo: UserRepository, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "HOST_MIN_TRIPS", 1)
    monkeypatch.setattr(config, "HOST_MIN_TOTAL_PAID", Decimal("10.00"))
    user: User = make_profile(users_repo)
    user.record_purchase("10.00")
    assert host_progress(user).meets_requirements


def test_the_progress_cannot_be_changed(users_repo: UserRepository) -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        host_progress(make_profile(users_repo)).trips_purchased = 9  # type: ignore[misc]
