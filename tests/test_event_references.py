"""Tests for activity and host reference models."""

import json
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone

import pytest

from exceptions.errors import InvalidEventReferenceError
from models.activity_reference import ActivityReference
from models.host_reference import HostReference


PUBLISHED_AT = datetime(2027, 3, 14, 14, 0)


def make_activity_reference(**changes: object) -> ActivityReference:
    values: dict[str, object] = {
        "reference_id": "activity-ref-1",
        "trip_id": "trip-1",
        "event_id": "event-1",
        "author_id": "participant-1",
        "stars": 5,
        "opinion": "Excellent guided tour.",
        "published_at": PUBLISHED_AT,
    }
    values.update(changes)
    return ActivityReference(**values)  # type: ignore[arg-type]


def make_host_reference(**changes: object) -> HostReference:
    values: dict[str, object] = {
        "reference_id": "host-ref-1",
        "trip_id": "trip-1",
        "event_id": "event-1",
        "author_id": "participant-1",
        "host_id": "host-1",
        "is_positive": True,
        "opinion": "The host was very welcoming.",
        "published_at": PUBLISHED_AT,
    }
    values.update(changes)
    return HostReference(**values)  # type: ignore[arg-type]


# --- activity references -------------------------------------------------


def test_activity_reference_stores_its_data() -> None:
    reference = make_activity_reference()

    assert reference.reference_id == "activity-ref-1"
    assert reference.trip_id == "trip-1"
    assert reference.event_id == "event-1"
    assert reference.author_id == "participant-1"
    assert reference.stars == 5
    assert reference.opinion == "Excellent guided tour."
    assert reference.published_at == PUBLISHED_AT


@pytest.mark.parametrize("stars", [0, 6, -1, 1.5, True, "5", None])
def test_activity_reference_rejects_invalid_star_ratings(stars: object) -> None:
    with pytest.raises(InvalidEventReferenceError) as error:
        make_activity_reference(stars=stars)

    assert error.value.field == "stars"


@pytest.mark.parametrize("opinion", ["", "   ", None, 5])
def test_activity_reference_rejects_empty_or_invalid_opinions(
    opinion: object,
) -> None:
    with pytest.raises(InvalidEventReferenceError) as error:
        make_activity_reference(opinion=opinion)

    assert error.value.field == "opinion"


def test_activity_reference_strips_opinion_whitespace() -> None:
    reference = make_activity_reference(opinion="  Great experience.  ")

    assert reference.opinion == "Great experience."


def test_activity_reference_is_immutable() -> None:
    reference = make_activity_reference()

    with pytest.raises(FrozenInstanceError):
        reference.stars = 1  # type: ignore[misc]


def test_activity_reference_rejects_timezone_aware_publication_dates() -> None:
    aware_datetime = datetime(
        2027, 3, 14, 14, 0, tzinfo=timezone.utc
    )

    with pytest.raises(InvalidEventReferenceError) as error:
        make_activity_reference(published_at=aware_datetime)

    assert error.value.field == "published_at"


def test_activity_reference_private_dictionary_contains_author_id() -> None:
    reference = make_activity_reference()

    data = reference.to_dict()

    assert data["author_id"] == "participant-1"
    assert data["type"] == "ActivityReference"


def test_activity_reference_public_dictionary_hides_author_identity() -> None:
    reference = make_activity_reference()

    public_data = reference.to_public_dict()

    assert public_data == {
        "reference_id": "activity-ref-1",
        "event_id": "event-1",
        "stars": 5,
        "opinion": "Excellent guided tour.",
        "published_at": PUBLISHED_AT.isoformat(),
    }
    assert "author_id" not in public_data
    assert "trip_id" not in public_data


def test_activity_reference_round_trips_through_its_dictionary() -> None:
    reference = make_activity_reference()

    rebuilt = ActivityReference.from_dict(reference.to_dict())

    assert rebuilt == reference


def test_activity_reference_dictionary_is_json_compatible() -> None:
    reference = make_activity_reference()

    encoded = json.dumps(reference.to_dict(), ensure_ascii=False)
    decoded = json.loads(encoded)

    assert ActivityReference.from_dict(decoded) == reference


# --- host references -----------------------------------------------------


def test_host_reference_stores_its_data() -> None:
    reference = make_host_reference()

    assert reference.reference_id == "host-ref-1"
    assert reference.trip_id == "trip-1"
    assert reference.event_id == "event-1"
    assert reference.author_id == "participant-1"
    assert reference.host_id == "host-1"
    assert reference.is_positive is True
    assert reference.opinion == "The host was very welcoming."
    assert reference.published_at == PUBLISHED_AT


@pytest.mark.parametrize("is_positive", [0, 1, "true", None, 1.0])
def test_host_reference_requires_a_boolean_sentiment(
    is_positive: object,
) -> None:
    with pytest.raises(InvalidEventReferenceError) as error:
        make_host_reference(is_positive=is_positive)

    assert error.value.field == "is_positive"


def test_host_reference_accepts_a_negative_reference() -> None:
    reference = make_host_reference(
        is_positive=False,
        opinion="The event was poorly organised.",
    )

    assert reference.is_positive is False
    assert reference.opinion == "The event was poorly organised."


def test_host_reference_forbids_self_reference() -> None:
    with pytest.raises(InvalidEventReferenceError) as error:
        make_host_reference(author_id="host-1")

    assert error.value.field == "author_id"


def test_host_reference_is_immutable() -> None:
    reference = make_host_reference()

    with pytest.raises(FrozenInstanceError):
        reference.is_positive = False  # type: ignore[misc]


def test_host_reference_private_dictionary_contains_author_id() -> None:
    reference = make_host_reference()

    data = reference.to_dict()

    assert data["author_id"] == "participant-1"
    assert data["host_id"] == "host-1"
    assert data["type"] == "HostReference"


def test_host_reference_public_dictionary_hides_author_identity() -> None:
    reference = make_host_reference()

    public_data = reference.to_public_dict()

    assert public_data == {
        "reference_id": "host-ref-1",
        "event_id": "event-1",
        "is_positive": True,
        "opinion": "The host was very welcoming.",
        "published_at": PUBLISHED_AT.isoformat(),
    }
    assert "author_id" not in public_data
    assert "trip_id" not in public_data
    assert "host_id" not in public_data


def test_host_reference_round_trips_through_its_dictionary() -> None:
    reference = make_host_reference()

    rebuilt = HostReference.from_dict(reference.to_dict())

    assert rebuilt == reference


def test_host_reference_dictionary_is_json_compatible() -> None:
    reference = make_host_reference()

    encoded = json.dumps(reference.to_dict(), ensure_ascii=False)
    decoded = json.loads(encoded)

    assert HostReference.from_dict(decoded) == reference


# --- identifier and deserialisation validation ---------------------------


@pytest.mark.parametrize(
    "bad_id",
    ["", "a b", "../id", "a/b", "a.b", None, 5],
)
def test_activity_reference_rejects_unsafe_ids(bad_id: object) -> None:
    with pytest.raises(InvalidEventReferenceError):
        make_activity_reference(reference_id=bad_id)


@pytest.mark.parametrize(
    "bad_id",
    ["", "a b", "../id", "a/b", "a.b", None, 5],
)
def test_host_reference_rejects_unsafe_ids(bad_id: object) -> None:
    with pytest.raises(InvalidEventReferenceError):
        make_host_reference(event_id=bad_id)


@pytest.mark.parametrize("bad_data", [None, [], "reference", 5])
def test_activity_reference_from_dict_requires_a_dictionary(
    bad_data: object,
) -> None:
    with pytest.raises(InvalidEventReferenceError):
        ActivityReference.from_dict(bad_data)  # type: ignore[arg-type]


@pytest.mark.parametrize("bad_data", [None, [], "reference", 5])
def test_host_reference_from_dict_requires_a_dictionary(
    bad_data: object,
) -> None:
    with pytest.raises(InvalidEventReferenceError):
        HostReference.from_dict(bad_data)  # type: ignore[arg-type]


def test_activity_reference_from_dict_rejects_wrong_record_type() -> None:
    data = make_activity_reference().to_dict()
    data["type"] = "HostReference"

    with pytest.raises(InvalidEventReferenceError) as error:
        ActivityReference.from_dict(data)

    assert error.value.field == "type"


def test_host_reference_from_dict_rejects_wrong_record_type() -> None:
    data = make_host_reference().to_dict()
    data["type"] = "ActivityReference"

    with pytest.raises(InvalidEventReferenceError) as error:
        HostReference.from_dict(data)

    assert error.value.field == "type"


def test_activity_reference_from_dict_rejects_missing_fields() -> None:
    data = make_activity_reference().to_dict()
    del data["author_id"]

    with pytest.raises(InvalidEventReferenceError):
        ActivityReference.from_dict(data)


def test_host_reference_from_dict_rejects_missing_fields() -> None:
    data = make_host_reference().to_dict()
    del data["host_id"]

    with pytest.raises(InvalidEventReferenceError):
        HostReference.from_dict(data)