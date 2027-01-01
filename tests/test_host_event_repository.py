"""Tests for HostEventRepository."""

import json
import os
from datetime import datetime
from pathlib import Path

import pytest

from exceptions.errors import (
    ActivityError,
    HostEventNotFoundError,
    HostEventStorageError,
    InvalidHostEventFileError,
    InvalidHostEventIdError,
)
from models.activity import Activity, GuideTour
from models.host_event import HostEvent, HostEventCategory
from repositories.host_event_repository import HostEventRepository


START: datetime = datetime(2027, 3, 14, 10, 0)
END: datetime = datetime(2027, 3, 14, 12, 0)


@pytest.fixture
def repository(tmp_path: Path) -> HostEventRepository:
    return HostEventRepository(str(tmp_path / "host_events"))


def make_event(event_id: str = "event-1") -> HostEvent:
    return HostEvent(
        title="Historic Murcia Walk",
        description="A guided visit around Murcia.",
        city="Murcia",
        country="Spain",
        location="Plaza del Cardenal Belluga",
        category=HostEventCategory.GUIDED_CITY_AREA_TOUR,
        price="20.00",
        starts_at=START,
        ends_at=END,
        host_id="host-1",
        activity_id=event_id,
    )


# --- saving ---------------------------------------------------------------


def test_save_creates_the_folder_and_file(
    tmp_path: Path,
    repository: HostEventRepository,
) -> None:
    repository.save(make_event())

    assert [
        path.name for path in (tmp_path / "host_events").iterdir()
    ] == ["event-1.json"]


def test_each_event_occurrence_has_its_own_file(
    tmp_path: Path,
    repository: HostEventRepository,
) -> None:
    repository.save(make_event("event-a"))
    repository.save(make_event("event-b"))

    assert sorted(
        path.name for path in (tmp_path / "host_events").iterdir()
    ) == ["event-a.json", "event-b.json"]


def test_saving_again_replaces_the_previous_version(
    repository: HostEventRepository,
) -> None:
    event = make_event()
    repository.save(event)

    event.name = "Updated Murcia Walk"
    repository.save(event)

    loaded = repository.load("event-1")

    assert loaded.name == "Updated Murcia Walk"
    assert repository.list_ids() == ["event-1"]


def test_saved_event_is_plain_json_with_text_values(
    tmp_path: Path,
    repository: HostEventRepository,
) -> None:
    repository.save(make_event())

    saved = json.loads(
        (tmp_path / "host_events" / "event-1.json").read_text(
            encoding="utf-8"
        )
    )

    assert saved["activity_id"] == "event-1"
    assert saved["type"] == "HostEvent"
    assert saved["price"] == "20.00"
    assert saved["starts_at"] == "2027-03-14T10:00:00"
    assert saved["ends_at"] == "2027-03-14T12:00:00"


def test_accents_are_preserved_in_the_saved_json(
    tmp_path: Path,
    repository: HostEventRepository,
) -> None:
    event = make_event()
    event._description = "Visita guiada por el casco histórico de Málaga."

    repository.save(event)

    raw = (tmp_path / "host_events" / "event-1.json").read_text(
        encoding="utf-8"
    )

    assert "Málaga" in raw
    assert repository.load("event-1").description.endswith("Málaga.")


def test_save_rejects_objects_that_are_not_host_events(
    repository: HostEventRepository,
) -> None:
    activity = GuideTour(
        "Walk",
        "Murcia",
        "Square",
        "10.00",
        START,
        False,
    )

    with pytest.raises(InvalidHostEventFileError) as error:
        repository.save(activity)  # type: ignore[arg-type]

    assert error.value.field == "event"
    assert repository.list_ids() == []


# --- loading --------------------------------------------------------------


def test_load_returns_the_saved_host_event(
    repository: HostEventRepository,
) -> None:
    event = make_event()
    repository.save(event)

    loaded = repository.load("event-1")

    assert isinstance(loaded, HostEvent)
    assert loaded.to_dict() == event.to_dict()


@pytest.mark.parametrize(
    "category",
    [
        HostEventCategory.GUIDED_CITY_AREA_TOUR,
        HostEventCategory.MUSEUM_TOUR,
        HostEventCategory.NIGHT_PUB_CRAWL,
    ],
)
def test_all_event_categories_survive_a_round_trip(
    repository: HostEventRepository,
    category: HostEventCategory,
) -> None:
    event = HostEvent(
        title="Test event",
        description="Test description",
        city="Murcia",
        country="Spain",
        location="Centre",
        category=category,
        price="15.00",
        starts_at=START,
        ends_at=END,
        host_id="host-1",
        activity_id=f"event-{category.value}",
    )
    repository.save(event)

    loaded = repository.load(event.event_id)

    assert loaded.category is category
    assert loaded.to_dict() == event.to_dict()


def test_loading_an_unknown_event_raises_not_found(
    repository: HostEventRepository,
) -> None:
    with pytest.raises(HostEventNotFoundError) as error:
        repository.load("unknown")

    assert error.value.event_id == "unknown"


def test_loading_from_a_folder_that_does_not_exist_is_not_found(
    tmp_path: Path,
) -> None:
    repository = HostEventRepository(str(tmp_path / "missing"))

    with pytest.raises(HostEventNotFoundError):
        repository.load("event-1")


def test_a_file_that_belongs_to_another_event_is_rejected(
    tmp_path: Path,
    repository: HostEventRepository,
) -> None:
    repository.save(make_event("event-1"))

    (tmp_path / "host_events" / "event-1.json").rename(
        tmp_path / "host_events" / "event-2.json"
    )

    with pytest.raises(InvalidHostEventFileError) as error:
        repository.load("event-2")

    assert error.value.field == "event_id"


def test_a_file_that_is_not_json_is_rejected(
    tmp_path: Path,
    repository: HostEventRepository,
) -> None:
    (tmp_path / "host_events").mkdir()
    (tmp_path / "host_events" / "broken.json").write_text(
        "{ not valid json",
        encoding="utf-8",
    )

    with pytest.raises(InvalidHostEventFileError) as error:
        repository.load("broken")

    assert error.value.field == "file"


def test_a_file_with_incomplete_event_data_is_rejected(
    tmp_path: Path,
    repository: HostEventRepository,
) -> None:
    (tmp_path / "host_events").mkdir()
    (tmp_path / "host_events" / "incomplete.json").write_text(
        json.dumps({"type": "HostEvent"}),
        encoding="utf-8",
    )

    with pytest.raises(InvalidHostEventFileError):
        repository.load("incomplete")


def test_an_unknown_activity_type_is_rejected(
    tmp_path: Path,
    repository: HostEventRepository,
) -> None:
    (tmp_path / "host_events").mkdir()
    (tmp_path / "host_events" / "unknown.json").write_text(
        json.dumps({"type": "UnknownEvent"}),
        encoding="utf-8",
    )

    with pytest.raises(InvalidHostEventFileError):
        repository.load("unknown")


def test_a_saved_non_host_activity_is_rejected(
    tmp_path: Path,
    repository: HostEventRepository,
) -> None:
    activity = GuideTour(
        "Walk",
        "Murcia",
        "Square",
        "10.00",
        START,
        False,
        "ordinary-activity",
    )

    (tmp_path / "host_events").mkdir()
    (tmp_path / "host_events" / "ordinary-activity.json").write_text(
        json.dumps(activity.to_dict()),
        encoding="utf-8",
    )

    with pytest.raises(InvalidHostEventFileError) as error:
        repository.load("ordinary-activity")

    assert error.value.field == "type"


# --- IDs and paths --------------------------------------------------------


@pytest.mark.parametrize(
    "bad_id",
    ["../secret", "..\\secret", "a/b", "a b", "a.b", "", "abc\n"],
)
def test_load_rejects_unsafe_ids(
    repository: HostEventRepository,
    bad_id: str,
) -> None:
    with pytest.raises(InvalidHostEventIdError) as error:
        repository.load(bad_id)

    assert error.value.event_id == bad_id


def test_exists_rejects_unsafe_ids(
    repository: HostEventRepository,
) -> None:
    with pytest.raises(InvalidHostEventIdError):
        repository.exists("../secret")


def test_save_rejects_an_unsafe_event_id_without_creating_a_folder(
    tmp_path: Path,
    repository: HostEventRepository,
) -> None:
    event = make_event()
    event._activity_id = "../escape"

    with pytest.raises(InvalidHostEventIdError):
        repository.save(event)

    assert not (tmp_path / "host_events").exists()
    assert list(tmp_path.iterdir()) == []


def test_exists(
    repository: HostEventRepository,
) -> None:
    repository.save(make_event())

    assert repository.exists("event-1")
    assert not repository.exists("event-2")


# --- listing --------------------------------------------------------------


def test_list_ids_is_empty_before_any_event_is_saved(
    repository: HostEventRepository,
) -> None:
    assert repository.list_ids() == []


def test_list_ids_returns_event_ids_in_alphabetical_order(
    repository: HostEventRepository,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for event_id in ("event-b", "event-c", "event-a"):
        repository.save(make_event(event_id))

    monkeypatch.setattr(
        os,
        "listdir",
        lambda directory: [
            "event-c.json",
            "event-a.json",
            "event-b.json",
        ],
    )

    assert repository.list_ids() == [
        "event-a",
        "event-b",
        "event-c",
    ]


def test_list_ids_ignores_non_json_and_unsafe_files(
    tmp_path: Path,
    repository: HostEventRepository,
) -> None:
    repository.save(make_event("event-a"))

    (tmp_path / "host_events" / "notes.txt").write_text(
        "hello",
        encoding="utf-8",
    )
    (tmp_path / "host_events" / "bad name.json").write_text(
        "{}",
        encoding="utf-8",
    )

    assert repository.list_ids() == ["event-a"]


def test_load_all_reports_broken_files_without_hiding_valid_events(
    tmp_path: Path,
    repository: HostEventRepository,
) -> None:
    repository.save(make_event("event-good"))

    (tmp_path / "host_events" / "broken.json").write_text(
        "{ not valid json",
        encoding="utf-8",
    )
    (tmp_path / "host_events" / "incomplete.json").write_text(
        json.dumps({"type": "HostEvent"}),
        encoding="utf-8",
    )

    events, unreadable = repository.load_all()

    assert [event.event_id for event in events] == ["event-good"]
    assert unreadable == ["broken", "incomplete"]


def test_storage_errors_share_a_base_exception(
    repository: HostEventRepository,
) -> None:
    with pytest.raises(HostEventStorageError):
        repository.load("unknown")

    with pytest.raises(HostEventStorageError):
        repository.load("../unsafe")


def test_invalid_event_file_errors_keep_their_field_and_reason(
    tmp_path: Path,
    repository: HostEventRepository,
) -> None:
    (tmp_path / "host_events").mkdir()
    (tmp_path / "host_events" / "broken.json").write_text(
        "{}",
        encoding="utf-8",
    )

    with pytest.raises(HostEventStorageError):
        repository.load("broken")