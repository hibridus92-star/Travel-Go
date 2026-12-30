"""Tests for the HostProfile model."""

import json

import pytest

from exceptions.errors import HostProfileError, InvalidHostProfileError
from models.host_profile import HostProfile


def make_profile(**changes: object) -> HostProfile:
    """Build a valid host profile, allowing individual values to be replaced."""
    values: dict[str, object] = {
        "user_id": "host-1",
        "public_name": "Ana Lopez",
        "nickname": "AnaTravels",
        "city": "Málaga",
        "country": "Spain",
        "languages": ["es", "en"],
        "positive_reference_count": 0,
        "negative_reference_count": 0,
    }
    values.update(changes)

    return HostProfile(
        user_id=values["user_id"],
        public_name=values["public_name"],
        nickname=values["nickname"],
        city=values["city"],
        country=values["country"],
        languages=values["languages"],
        positive_reference_count=values["positive_reference_count"],
        negative_reference_count=values["negative_reference_count"],
    )


# --- profile data --------------------------------------------------------


def test_profile_stores_its_public_identity_and_location() -> None:
    profile: HostProfile = make_profile(
        public_name="  Ana Lopez ",
        nickname="  AnaTravels ",
        city="  Málaga ",
        country=" Spain ",
    )

    assert profile.user_id == "host-1"
    assert profile.public_name == "Ana Lopez"
    assert profile.nickname == "AnaTravels"
    assert profile.city == "Málaga"
    assert profile.country == "Spain"


def test_languages_are_normalised_and_duplicates_are_removed() -> None:
    profile: HostProfile = make_profile(
        languages=[" EN ", "es", "en", " FR "]
    )

    assert profile.languages == ["en", "es", "fr"]


def test_languages_are_copied_on_the_way_in_and_out() -> None:
    languages: list[str] = ["en", "es"]
    profile: HostProfile = make_profile(languages=languages)

    languages.append("fr")
    assert profile.languages == ["en", "es"]

    returned_languages: list[str] = profile.languages
    returned_languages.append("de")
    assert profile.languages == ["en", "es"]


def test_nickname_can_be_changed() -> None:
    profile: HostProfile = make_profile()

    profile.nickname = "NewNickname"

    assert profile.nickname == "NewNickname"


def test_languages_can_be_changed() -> None:
    profile: HostProfile = make_profile()

    profile.languages = [" EN ", "fr", "en"]

    assert profile.languages == ["en", "fr"]


def test_location_and_registered_identity_cannot_be_changed() -> None:
    profile: HostProfile = make_profile()

    with pytest.raises(AttributeError):
        profile.user_id = "another-user"  # type: ignore[misc]

    with pytest.raises(AttributeError):
        profile.public_name = "Another Name"  # type: ignore[misc]

    with pytest.raises(AttributeError):
        profile.city = "Madrid"  # type: ignore[misc]

    with pytest.raises(AttributeError):
        profile.country = "France"  # type: ignore[misc]


# --- validation ----------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("public_name", ""),
        ("public_name", "   "),
        ("public_name", None),
        ("nickname", ""),
        ("nickname", "  "),
        ("nickname", 5),
        ("city", ""),
        ("city", "\t\n"),
        ("city", None),
        ("country", ""),
        ("country", "   "),
        ("country", 5),
    ],
)
def test_required_text_fields_reject_invalid_values(
    field: str, bad_value: object
) -> None:
    with pytest.raises(InvalidHostProfileError) as error:
        make_profile(**{field: bad_value})

    assert error.value.field == field
    assert error.value.value is bad_value


@pytest.mark.parametrize(
    "bad_user_id",
    ["", "a b", "../host", "a/b", "a.b", None, 5],
)
def test_an_unsafe_user_id_is_rejected(bad_user_id: object) -> None:
    with pytest.raises(InvalidHostProfileError) as error:
        make_profile(user_id=bad_user_id)

    assert error.value.field == "user_id"
    assert error.value.value is bad_user_id


@pytest.mark.parametrize(
    "bad_languages",
    [
        None,
        "en",
        ["en", ""],
        ["en", "   "],
        ["en", None],
        ["en", 5],
    ],
)
def test_invalid_languages_are_rejected(bad_languages: object) -> None:
    with pytest.raises(InvalidHostProfileError) as error:
        make_profile(languages=bad_languages)

    assert error.value.field.startswith("languages")


def test_a_profile_can_have_an_empty_language_list() -> None:
    profile: HostProfile = make_profile(languages=[])

    assert profile.languages == []


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("positive_reference_count", -1),
        ("positive_reference_count", True),
        ("positive_reference_count", 1.5),
        ("positive_reference_count", "10"),
        ("negative_reference_count", -1),
        ("negative_reference_count", False),
        ("negative_reference_count", 1.5),
        ("negative_reference_count", "5"),
    ],
)
def test_reference_counters_must_be_non_negative_integers(
    field: str, bad_value: object
) -> None:
    with pytest.raises(InvalidHostProfileError) as error:
        make_profile(**{field: bad_value})

    assert error.value.field == field
    assert error.value.value is bad_value


# --- calculated star rating ----------------------------------------------


@pytest.mark.parametrize(
    ("positive", "negative", "expected_stars"),
    [
        (0, 0, 0),
        (9, 0, 0),
        (10, 0, 1),
        (20, 0, 2),
        (50, 0, 5),
        (100, 0, 5),
        (20, 5, 1),
        (50, 10, 3),
        (0, 5, 0),
        (10, 10, 0),
    ],
)
def test_stars_are_calculated_from_positive_and_negative_references(
    positive: int, negative: int, expected_stars: int
) -> None:
    profile: HostProfile = make_profile(
        positive_reference_count=positive,
        negative_reference_count=negative,
    )

    assert profile.stars == expected_stars


def test_recording_a_positive_reference_updates_the_rating() -> None:
    profile: HostProfile = make_profile(positive_reference_count=9)

    profile.record_positive_reference()

    assert profile.positive_reference_count == 10
    assert profile.stars == 1


def test_recording_a_negative_reference_updates_the_rating() -> None:
    profile: HostProfile = make_profile(
        positive_reference_count=10,
        negative_reference_count=4,
    )

    profile.record_negative_reference()

    assert profile.negative_reference_count == 5
    assert profile.stars == 0


# --- dictionary conversion -----------------------------------------------


def test_to_dict_contains_all_profile_data() -> None:
    profile: HostProfile = make_profile(
        positive_reference_count=20,
        negative_reference_count=5,
    )

    data: dict = profile.to_dict()

    assert data == {
        "user_id": "host-1",
        "public_name": "Ana Lopez",
        "nickname": "AnaTravels",
        "city": "Málaga",
        "country": "Spain",
        "languages": ["es", "en"],
        "positive_reference_count": 20,
        "negative_reference_count": 5,
    }


def test_to_dict_returns_independent_language_data() -> None:
    profile: HostProfile = make_profile()

    data: dict = profile.to_dict()
    data["languages"].append("fr")

    assert profile.languages == ["es", "en"]


def test_profile_dictionary_can_be_serialised_as_json() -> None:
    profile: HostProfile = make_profile(
        positive_reference_count=20,
        negative_reference_count=5,
    )

    data: dict = profile.to_dict()

    assert json.loads(json.dumps(data, ensure_ascii=False)) == data


def test_profile_round_trip() -> None:
    profile: HostProfile = make_profile(
        positive_reference_count=20,
        negative_reference_count=5,
    )

    rebuilt: HostProfile = HostProfile.from_dict(profile.to_dict())

    assert rebuilt.to_dict() == profile.to_dict()
    assert rebuilt.stars == 1


def test_missing_reference_counters_default_to_zero_when_loading() -> None:
    data: dict = make_profile().to_dict()
    del data["positive_reference_count"]
    del data["negative_reference_count"]

    rebuilt: HostProfile = HostProfile.from_dict(data)

    assert rebuilt.positive_reference_count == 0
    assert rebuilt.negative_reference_count == 0
    assert rebuilt.stars == 0


@pytest.mark.parametrize("bad_data", [None, [], "profile", 5])
def test_from_dict_rejects_data_that_is_not_a_dictionary(
    bad_data: object,
) -> None:
    with pytest.raises(InvalidHostProfileError) as error:
        HostProfile.from_dict(bad_data)

    assert error.value.field == "profile"
    assert error.value.value is bad_data


# --- exception hierarchy --------------------------------------------------


def test_invalid_host_profile_errors_share_a_base_exception() -> None:
    with pytest.raises(HostProfileError):
        make_profile(nickname="")