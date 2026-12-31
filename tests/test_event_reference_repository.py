"""Tests for independent activity and host reference persistence."""

import json
from datetime import datetime

import pytest

from exceptions.errors import (
    DuplicateEventReferenceError,
    EventReferenceNotFoundError,
    InvalidEventReferenceFileError,
    InvalidEventReferenceIdError,
)
from models.activity_reference import ActivityReference
from models.host_reference import HostReference
from repositories.event_reference_repository import EventReferenceRepository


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
        "opinion": "A very welcoming host.",
        "published_at": PUBLISHED_AT,
    }
    values.update(changes)
    return HostReference(**values)  # type: ignore[arg-type]


@pytest.fixture
def references_repo(tmp_path) -> EventReferenceRepository:
    return EventReferenceRepository(str(tmp_path / "references"))


def test_saves_and_loads_an_activity_reference(
    references_repo: EventReferenceRepository,
) -> None:
    reference = make_activity_reference()

    references_repo.save(reference)

    loaded = references_repo.load(reference.reference_id)

    assert isinstance(loaded, ActivityReference)
    assert loaded == reference


def test_saves_and_loads_a_host_reference(
    references_repo: EventReferenceRepository,
) -> None:
    reference = make_host_reference()

    references_repo.save(reference)

    loaded = references_repo.load(reference.reference_id)

    assert isinstance(loaded, HostReference)
    assert loaded == reference


def test_reference_types_are_reconstructed_automatically(
    references_repo: EventReferenceRepository,
) -> None:
    activity_reference = make_activity_reference()
    host_reference = make_host_reference()

    references_repo.save(activity_reference)
    references_repo.save(host_reference)

    loaded_activity = references_repo.load("activity-ref-1")
    loaded_host = references_repo.load("host-ref-1")

    assert type(loaded_activity) is ActivityReference
    assert type(loaded_host) is HostReference


def test_references_have_independent_json_files(
    references_repo: EventReferenceRepository,
) -> None:
    references_repo.save(make_activity_reference())
    references_repo.save(make_host_reference())

    assert references_repo.list_ids() == [
        "activity-ref-1",
        "host-ref-1",
    ]
    assert references_repo.exists("activity-ref-1")
    assert references_repo.exists("host-ref-1")


def test_saving_an_identical_reference_again_is_safe(
    references_repo: EventReferenceRepository,
) -> None:
    reference = make_activity_reference()

    references_repo.save(reference)
    references_repo.save(reference)

    assert references_repo.list_ids() == ["activity-ref-1"]


def test_reusing_an_id_for_different_reference_data_is_rejected(
    references_repo: EventReferenceRepository,
) -> None:
    references_repo.save(make_activity_reference())

    conflicting = make_activity_reference(
        stars=3,
        opinion="Not what I expected.",
    )

    with pytest.raises(DuplicateEventReferenceError):
        references_repo.save(conflicting)


def test_load_reports_a_missing_reference(
    references_repo: EventReferenceRepository,
) -> None:
    with pytest.raises(EventReferenceNotFoundError):
        references_repo.load("missing-reference")


def test_unsafe_reference_ids_are_rejected(
    references_repo: EventReferenceRepository,
) -> None:
    with pytest.raises(InvalidEventReferenceIdError):
        references_repo.load("../outside")


def test_load_rejects_invalid_json(
    references_repo: EventReferenceRepository,
) -> None:
    references_repo._directory_path = None if False else references_repo.directory
    references_repo = EventReferenceRepository(references_repo.directory)

    import os
    os.makedirs(references_repo.directory, exist_ok=True)

    path = os.path.join(references_repo.directory, "broken.json")
    with open(path, "w", encoding="utf-8") as file:
        file.write("{ invalid json")

    with pytest.raises(InvalidEventReferenceFileError):
        references_repo.load("broken")


def test_load_rejects_an_unknown_reference_type(
    references_repo: EventReferenceRepository,
) -> None:
    import os

    os.makedirs(references_repo.directory, exist_ok=True)
    path = os.path.join(references_repo.directory, "unknown.json")

    with open(path, "w", encoding="utf-8") as file:
        json.dump({"type": "UnknownReference"}, file)

    with pytest.raises(InvalidEventReferenceFileError):
        references_repo.load("unknown")


def test_load_all_reports_unreadable_files(
    references_repo: EventReferenceRepository,
) -> None:
    reference = make_activity_reference()
    references_repo.save(reference)

    import os
    path = os.path.join(references_repo.directory, "broken.json")
    with open(path, "w", encoding="utf-8") as file:
        file.write("{ invalid json")

    references, unreadable = references_repo.load_all()

    assert references == [reference]
    assert unreadable == ["broken"]


def test_list_for_event_returns_both_reference_types(
    references_repo: EventReferenceRepository,
) -> None:
    activity_reference = make_activity_reference()
    host_reference = make_host_reference()

    references_repo.save(activity_reference)
    references_repo.save(host_reference)

    references = references_repo.list_for_event("event-1")

    assert references == [activity_reference, host_reference]


def test_list_for_author_returns_private_records(
    references_repo: EventReferenceRepository,
) -> None:
    activity_reference = make_activity_reference()
    host_reference = make_host_reference()

    references_repo.save(activity_reference)
    references_repo.save(host_reference)

    references = references_repo.list_for_author("participant-1")

    assert references == [activity_reference, host_reference]
    assert all(reference.author_id == "participant-1" for reference in references)


def test_list_for_host_returns_only_host_references(
    references_repo: EventReferenceRepository,
) -> None:
    activity_reference = make_activity_reference()
    host_reference = make_host_reference()

    references_repo.save(activity_reference)
    references_repo.save(host_reference)

    assert references_repo.list_for_host("host-1") == [host_reference]


def test_public_event_references_do_not_expose_author_or_trip_ids(
    references_repo: EventReferenceRepository,
) -> None:
    references_repo.save(make_activity_reference())
    references_repo.save(make_host_reference())

    public_references = references_repo.public_for_event("event-1")

    assert len(public_references) == 2

    for reference in public_references:
        assert "author_id" not in reference
        assert "trip_id" not in reference
        assert "host_id" not in reference


def test_public_host_references_do_not_expose_author_identity(
    references_repo: EventReferenceRepository,
) -> None:
    references_repo.save(make_host_reference())

    public_references = references_repo.public_for_host("host-1")

    assert len(public_references) == 1
    assert public_references[0]["is_positive"] is True
    assert "author_id" not in public_references[0]
    assert "host_id" not in public_references[0]
    assert "trip_id" not in public_references[0]


def test_public_queries_fail_when_a_reference_file_is_unreadable(
    references_repo: EventReferenceRepository,
) -> None:
    import os

    os.makedirs(references_repo.directory, exist_ok=True)
    path = os.path.join(references_repo.directory, "broken.json")

    with open(path, "w", encoding="utf-8") as file:
        file.write("{ invalid json")

    with pytest.raises(InvalidEventReferenceFileError):
        references_repo.public_for_event("event-1")