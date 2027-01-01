"""Tests for associating HostProfile with User and persisting it."""

import json
from datetime import date
from pathlib import Path

import pytest

from exceptions.errors import (
    HostProfileAlreadySetError,
    InvalidHostProfileError,
    InvalidUserFileError,
)
from models.host_profile import HostProfile
from models.user import User


def make_user(user_id: str = "host-1") -> User:
    """Build a user with a fixed identity."""
    return User(
        "Ana",
        "Lopez",
        date(2000, 3, 10),
        "Murcia",
        "Spain",
        ["es", "en"],
        user_id=user_id,
    )


def make_host_profile(user_id: str = "host-1") -> HostProfile:
    """Build a host profile belonging to the given user."""
    return HostProfile(
        user_id=user_id,
        public_name="Ana Lopez",
        nickname="AnaTravels",
        city="Murcia",
        country="Spain",
        languages=["es", "en"],
    )


# --- association ---------------------------------------------------------


def test_a_new_user_has_no_host_profile() -> None:
    assert make_user().host_profile is None


def test_a_user_can_attach_a_host_profile_with_the_same_id() -> None:
    user: User = make_user()
    profile: HostProfile = make_host_profile()

    user.attach_host_profile(profile)

    assert user.host_profile is profile


def test_a_profile_for_another_user_is_rejected() -> None:
    user: User = make_user("host-1")
    profile: HostProfile = make_host_profile("host-2")

    with pytest.raises(InvalidHostProfileError) as error:
        user.attach_host_profile(profile)

    assert error.value.field == "user_id"
    assert user.host_profile is None


def test_an_object_that_is_not_a_host_profile_is_rejected() -> None:
    user: User = make_user()

    with pytest.raises(InvalidHostProfileError) as error:
        user.attach_host_profile(object())  # type: ignore[arg-type]

    assert error.value.field == "profile"
    assert user.host_profile is None


def test_an_existing_host_profile_cannot_be_replaced() -> None:
    user: User = make_user()
    original: HostProfile = make_host_profile()
    replacement: HostProfile = HostProfile(
        user_id="host-1",
        public_name="Ana Lopez",
        nickname="AnotherName",
        city="Murcia",
        country="Spain",
        languages=["es"],
    )
    user.attach_host_profile(original)

    with pytest.raises(HostProfileAlreadySetError) as error:
        user.attach_host_profile(replacement)

    assert error.value.user_id == user.user_id
    assert user.host_profile is original


def test_the_host_location_remains_unchanged_when_the_user_moves() -> None:
    user: User = make_user()
    profile: HostProfile = make_host_profile()
    user.attach_host_profile(profile)

    user.city = "Madrid"
    user.country = "France"

    assert user.city == "Madrid"
    assert user.country == "France"
    assert user.host_profile is not None
    assert user.host_profile.city == "Murcia"
    assert user.host_profile.country == "Spain"


def test_host_profile_nickname_and_languages_can_be_updated() -> None:
    user: User = make_user()
    profile: HostProfile = make_host_profile()
    user.attach_host_profile(profile)

    profile.nickname = "NewNickname"
    profile.languages = ["en", "fr"]

    assert user.host_profile is not None
    assert user.host_profile.nickname == "NewNickname"
    assert user.host_profile.languages == ["en", "fr"]


# --- dictionary conversion -----------------------------------------------


def test_a_user_without_a_host_profile_saves_null() -> None:
    user: User = make_user()

    assert user.to_dict()["host_profile"] is None


def test_a_user_dictionary_contains_the_attached_host_profile() -> None:
    user: User = make_user()
    profile: HostProfile = make_host_profile()
    user.attach_host_profile(profile)

    data: dict = user.to_dict()

    assert data["host_profile"] == profile.to_dict()


def test_user_round_trip_restores_the_host_profile() -> None:
    user: User = make_user()
    profile: HostProfile = make_host_profile()
    profile.record_positive_reference()
    profile.record_negative_reference()
    user.attach_host_profile(profile)

    rebuilt: User = User.from_dict(
        json.loads(json.dumps(user.to_dict(), ensure_ascii=False))
    )

    assert rebuilt.host_profile is not None
    assert rebuilt.host_profile.to_dict() == profile.to_dict()
    assert rebuilt.host_profile.stars == 0


def test_an_old_user_dictionary_without_host_profile_still_loads() -> None:
    data: dict = make_user().to_dict()
    del data["host_profile"]

    rebuilt: User = User.from_dict(data)

    assert rebuilt.host_profile is None


def test_a_user_dictionary_with_null_host_profile_still_loads() -> None:
    data: dict = make_user().to_dict()
    data["host_profile"] = None

    rebuilt: User = User.from_dict(data)

    assert rebuilt.host_profile is None


def test_an_invalid_saved_host_profile_is_reported_as_a_user_file_error() -> None:
    data: dict = make_user().to_dict()
    data["host_profile"] = {
        "user_id": "host-1",
        "public_name": "Ana Lopez",
        "nickname": "",
        "city": "Murcia",
        "country": "Spain",
        "languages": ["es"],
    }

    with pytest.raises(InvalidUserFileError) as error:
        User.from_dict(data)

    assert error.value.field == "host_profile"


def test_a_saved_host_profile_for_another_user_is_rejected() -> None:
    data: dict = make_user("host-1").to_dict()
    data["host_profile"] = make_host_profile("host-2").to_dict()

    with pytest.raises(InvalidUserFileError) as error:
        User.from_dict(data)

    assert error.value.field == "host_profile"


# --- file storage ---------------------------------------------------------


def test_saving_and_loading_a_user_preserves_the_host_profile(
    tmp_path: Path,
) -> None:
    user: User = make_user()
    profile: HostProfile = make_host_profile()
    profile.record_positive_reference()
    user.attach_host_profile(profile)

    user.save(str(tmp_path))
    loaded: User = User.load(user.user_id, str(tmp_path))

    assert loaded.host_profile is not None
    assert loaded.host_profile.to_dict() == profile.to_dict()
    assert loaded.host_profile.stars == 0