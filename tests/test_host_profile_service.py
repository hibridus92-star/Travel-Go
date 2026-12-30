"""Tests for creating host profiles."""

from datetime import date
from decimal import Decimal

import pytest

import config
from exceptions.errors import (
    HostNotEligibleError,
    HostProfileAlreadySetError,
    InvalidHostProfileError,
)
from models.host_profile import HostProfile
from models.user import User
from repositories.user_repository import UserRepository
from services.host_profile_service import create_host_profile
from services.profile_service import HostProgress


def make_user(
    user_id: str = "host-1",
    languages: list[str] | None = None,
) -> User:
    """Build a user with a fixed identity."""
    return User(
        name="Ana",
        surname="Lopez",
        birth_date=date(2000, 3, 10),
        city="Murcia",
        country="Spain",
        languages=["es", "en"] if languages is None else languages,
        user_id=user_id,
        registered_on=date(2026, 1, 1),
    )


def make_eligible_user(
    user_id: str = "host-1",
    languages: list[str] | None = None,
) -> User:
    """Build a user who meets all host requirements."""
    user = make_user(user_id, languages)

    for _ in range(config.HOST_MIN_TRIPS):
        user.record_purchase("40.00")

    return user


# --- successful creation -------------------------------------------------


def test_an_eligible_user_can_create_a_host_profile(
    users_repo: UserRepository,
) -> None:
    user = make_eligible_user()

    profile = create_host_profile(users_repo, user, "AnaTravels")

    assert isinstance(profile, HostProfile)
    assert user.host_profile is profile


def test_the_public_name_is_copied_from_the_registered_name(
    users_repo: UserRepository,
) -> None:
    user = make_eligible_user()

    profile = create_host_profile(users_repo, user, "AnaTravels")

    assert profile.public_name == "Ana Lopez"


def test_the_nickname_is_independent_from_the_public_name(
    users_repo: UserRepository,
) -> None:
    user = make_eligible_user()

    profile = create_host_profile(users_repo, user, "MurciaExplorer")

    assert profile.public_name == "Ana Lopez"
    assert profile.nickname == "MurciaExplorer"


def test_the_city_and_country_are_copied_when_the_profile_is_created(
    users_repo: UserRepository,
) -> None:
    user = make_eligible_user()

    profile = create_host_profile(users_repo, user, "AnaTravels")

    assert profile.city == "Murcia"
    assert profile.country == "Spain"


def test_the_registered_languages_are_copied(
    users_repo: UserRepository,
) -> None:
    user = make_eligible_user(languages=["es", "en", "fr"])

    profile = create_host_profile(users_repo, user, "AnaTravels")

    assert profile.languages == ["es", "en", "fr"]


def test_the_new_profile_starts_without_references(
    users_repo: UserRepository,
) -> None:
    user = make_eligible_user()

    profile = create_host_profile(users_repo, user, "AnaTravels")

    assert profile.positive_reference_count == 0
    assert profile.negative_reference_count == 0
    assert profile.stars == 0


def test_profile_creation_is_saved_to_the_user_repository(
    users_repo: UserRepository,
) -> None:
    user = make_eligible_user()

    profile = create_host_profile(users_repo, user, "AnaTravels")
    loaded = users_repo.load(user.user_id)

    assert loaded.host_profile is not None
    assert loaded.host_profile.to_dict() == profile.to_dict()


def test_profile_creation_does_not_change_purchase_data(
    users_repo: UserRepository,
) -> None:
    user = make_eligible_user()
    original_trips = user.trips_purchased
    original_total_paid = user.total_paid

    create_host_profile(users_repo, user, "AnaTravels")

    assert user.trips_purchased == original_trips
    assert user.total_paid == original_total_paid


# --- eligibility ---------------------------------------------------------


@pytest.mark.parametrize(
    ("trips", "amount", "languages"),
    [
        (config.HOST_MIN_TRIPS - 1, Decimal("500.00"), ["en"]),
        (config.HOST_MIN_TRIPS, Decimal("199.99"), ["en"]),
        (config.HOST_MIN_TRIPS, Decimal("500.00"), ["es"]),
        (0, Decimal("0.00"), ["es"]),
    ],
)
def test_an_ineligible_user_cannot_create_a_host_profile(
    users_repo: UserRepository,
    trips: int,
    amount: Decimal,
    languages: list[str],
) -> None:
    user = make_user(languages=languages)

    for _ in range(trips):
        user.record_purchase("0.00")

    if trips:
        # Adjust the actual paid amount without changing the trip count.
        user._total_paid = amount

    with pytest.raises(HostNotEligibleError) as error:
        create_host_profile(users_repo, user, "AnaTravels")

    assert error.value.user_id == user.user_id
    assert isinstance(error.value.progress, HostProgress)
    assert user.host_profile is None
    assert users_repo.list_ids() == []


def test_exact_minimum_requirements_are_sufficient(
    users_repo: UserRepository,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "HOST_MIN_TRIPS", 5)
    monkeypatch.setattr(config, "HOST_MIN_TOTAL_PAID", Decimal("200.00"))

    user = make_user()
    for _ in range(4):
        user.record_purchase("0.00")
    user.record_purchase("200.00")

    profile = create_host_profile(users_repo, user, "AnaTravels")

    assert profile.user_id == user.user_id
    assert users_repo.load(user.user_id).host_profile is not None


def test_eligibility_is_checked_again_at_creation_time(
    users_repo: UserRepository,
) -> None:
    user = make_eligible_user()
    user.languages = ["es"]

    with pytest.raises(HostNotEligibleError):
        create_host_profile(users_repo, user, "AnaTravels")

    assert user.host_profile is None
    assert users_repo.list_ids() == []


# --- invalid and duplicate profiles -------------------------------------


def test_an_existing_host_profile_cannot_be_replaced(
    users_repo: UserRepository,
) -> None:
    user = make_eligible_user()
    original = create_host_profile(users_repo, user, "AnaTravels")

    with pytest.raises(HostProfileAlreadySetError):
        create_host_profile(users_repo, user, "AnotherNickname")

    assert user.host_profile is original
    assert users_repo.load(user.user_id).host_profile is not None
    assert users_repo.load(user.user_id).host_profile.nickname == "AnaTravels"


@pytest.mark.parametrize("nickname", ["", "   "])
def test_an_invalid_nickname_is_rejected_without_saving(
    users_repo: UserRepository,
    nickname: str,
) -> None:
    user = make_eligible_user()

    with pytest.raises(InvalidHostProfileError):
        create_host_profile(users_repo, user, nickname)

    assert user.host_profile is None
    assert users_repo.list_ids() == []


def test_an_ineligible_user_with_an_invalid_nickname_is_rejected_as_ineligible(
    users_repo: UserRepository,
) -> None:
    user = make_user()

    with pytest.raises(HostNotEligibleError):
        create_host_profile(users_repo, user, "")

    assert user.host_profile is None
    assert users_repo.list_ids() == []