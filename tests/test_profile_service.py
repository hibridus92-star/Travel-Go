"""Tests for the profile service: creating profiles, logging in and the host progress."""
import dataclasses
from datetime import date
from decimal import Decimal

import pytest

import config
from exceptions.errors import InvalidInputError
from models.user import User
from repositories.user_repository import UserRepository
from services.profile_service import HostProgress, create_profile, host_progress, log_in

TODAY: date = date(2026, 11, 30)


def make_profile(users: UserRepository, **changes: object) -> User:
    values: dict = {
        "name": "Ana", "surname": "Lopez", "birth_date": date(2000, 3, 10), "city": "Murcia",
        "country": "Spain", "languages": ["es", "en"], "today": TODAY,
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


# --- logging in -----------------------------------------------------------

def test_logging_in_on_the_birthday_gives_the_points_and_saves_the_user(users_repo: UserRepository) -> None:
    user: User = make_profile(users_repo, birth_date=date(2000, 3, 10), today=date(2026, 1, 1))

    points: int = log_in(users_repo, user, date(2026, 3, 10))

    assert points == config.POINTS_PER_BIRTHDAY
    assert users_repo.load(user.user_id).travel_points == config.POINTS_PER_BIRTHDAY


def test_logging_in_on_a_normal_day_gives_nothing_and_does_not_need_saving(users_repo: UserRepository) -> None:
    user: User = make_profile(users_repo)
    users_repo.load(user.user_id)  # exists on disk
    assert log_in(users_repo, user, date(2026, 12, 1)) == 0
    assert user.travel_points == 0


def test_the_birthday_is_given_once_even_if_the_user_logs_in_twice(users_repo: UserRepository) -> None:
    user: User = make_profile(users_repo, birth_date=date(2000, 3, 10), today=date(2026, 1, 1))
    log_in(users_repo, user, date(2026, 3, 10))
    assert log_in(users_repo, users_repo.load(user.user_id), date(2026, 3, 10)) == 0
    assert users_repo.load(user.user_id).travel_points == config.POINTS_PER_BIRTHDAY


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
