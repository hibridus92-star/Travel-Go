"""Tests for TripRepository: one JSON file per trip, loaded by ID."""
import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from exceptions.errors import (
    InvalidTripFileError,
    InvalidTripIdError,
    TripNotFoundError,
    TripStorageError,
)
from models.activity import GuideTour, Pubcrawl
from models.trip import Trip, TripStatus
from repositories.trip_repository import TripRepository

START: date = date(2027, 3, 12)
END: date = date(2027, 3, 16)


@pytest.fixture
def repository(tmp_path: Path) -> TripRepository:
    return TripRepository(str(tmp_path / "trips"))  # the folder does not exist yet


def make_trip(trip_id: str, destination: str = "La Valleta") -> Trip:
    return Trip("owner-1", destination, START, END, [], trip_id=trip_id)


# --- saving ---------------------------------------------------------------

def test_save_creates_the_folder_and_one_file_named_after_the_id(tmp_path: Path, repository: TripRepository) -> None:
    repository.save(make_trip("malta-2027"))
    assert [p.name for p in (tmp_path / "trips").iterdir()] == ["malta-2027.json"]


def test_each_trip_gets_its_own_file(tmp_path: Path, repository: TripRepository) -> None:
    repository.save(make_trip("a"))
    repository.save(make_trip("b"))
    assert sorted(p.name for p in (tmp_path / "trips").iterdir()) == ["a.json", "b.json"]


def test_saving_again_replaces_the_previous_version(repository: TripRepository) -> None:
    trip: Trip = make_trip("a")
    repository.save(trip)
    trip.add_participant("ana")
    repository.save(trip)

    assert repository.load("a").participant_ids == ["owner-1", "ana"]
    assert repository.list_ids() == ["a"]


def test_the_file_is_plain_json_with_text_values(tmp_path: Path, repository: TripRepository,
                                                   walk: GuideTour, pub_night: Pubcrawl) -> None:
    repository.save(Trip("owner-1", "La Valleta", START, END, [walk, pub_night], trip_id="a"))

    saved: dict = json.loads((tmp_path / "trips" / "a.json").read_text(encoding="utf-8"))

    assert saved["trip_id"] == "a"
    assert saved["start_date"] == "2027-03-12"
    assert saved["activities"][0]["price"] == "10.00"
    assert saved["activities"][0]["activity_id"] == "valletta-historic-walk"


def test_accents_survive_a_round_trip(repository: TripRepository) -> None:
    repository.save(make_trip("a", destination="M\u00e1laga"))
    assert repository.load("a").destination == "M\u00e1laga"


def test_a_file_written_by_hand_in_utf8_with_accents_loads(tmp_path: Path, repository: TripRepository) -> None:
    # json.dump escapes accents, but an editor saves them as they are. On Windows the default
    # encoding is not UTF-8, so the repository must say which one it reads.
    (tmp_path / "trips").mkdir()
    data: dict = make_trip("a", destination="M\u00e1laga").to_dict()
    (tmp_path / "trips" / "a.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    assert repository.load("a").destination == "M\u00e1laga"


# --- loading --------------------------------------------------------------

def test_load_returns_the_saved_trip(repository: TripRepository, walk: GuideTour, pub_night: Pubcrawl) -> None:
    trip: Trip = Trip("owner-1", "La Valleta", START, END, [walk, pub_night], trip_id="malta-2027")
    trip.add_participant("a")
    trip.add_participant("b")
    trip.mark_purchased("107.70")
    repository.save(trip)

    loaded: Trip = repository.load("malta-2027")

    assert loaded.to_dict() == trip.to_dict()
    assert loaded.owner_id == "owner-1"
    assert loaded.participant_ids == ["owner-1", "a", "b"]
    assert loaded.amount_paid == Decimal("107.70")
    assert loaded.status is TripStatus.PURCHASED
    assert isinstance(loaded.activities[0], GuideTour)
    assert isinstance(loaded.activities[1], Pubcrawl)
    assert loaded.price_per_person() == Decimal("35.90")


def test_loading_an_unknown_id_raises_instead_of_returning_an_empty_trip(repository: TripRepository) -> None:
    with pytest.raises(TripNotFoundError) as error:
        repository.load("nobody")
    assert error.value.trip_id == "nobody"


def test_loading_from_a_folder_that_does_not_exist_is_also_not_found(tmp_path: Path) -> None:
    with pytest.raises(TripNotFoundError):
        TripRepository(str(tmp_path / "never_created")).load("a")


def test_a_file_that_belongs_to_another_trip_is_rejected(tmp_path: Path, repository: TripRepository) -> None:
    repository.save(make_trip("a"))
    (tmp_path / "trips" / "a.json").rename(tmp_path / "trips" / "b.json")

    with pytest.raises(InvalidTripFileError) as error:
        repository.load("b")

    assert error.value.field == "trip_id"


def test_a_file_that_is_not_json_is_rejected_with_a_clear_error(tmp_path: Path, repository: TripRepository) -> None:
    (tmp_path / "trips").mkdir()
    (tmp_path / "trips" / "broken.json").write_text("{ this is not json", encoding="utf-8")

    with pytest.raises(InvalidTripFileError):
        repository.load("broken")


# --- files saved by earlier versions --------------------------------------

def test_a_file_from_the_previous_version_still_loads(tmp_path: Path, repository: TripRepository) -> None:
    # Saved with a numeric 'id_number' and with activities that had no city and no ID.
    (tmp_path / "trips").mkdir()
    (tmp_path / "trips" / "2334.json").write_text(json.dumps({
        "id_number": 2334,
        "destination": "La Valleta",
        "start_date": "2027-03-12",
        "end_date": "2027-03-16",
        "status": "draft",
        "participant_ids": ["a"],
        "activities": [
            {"type": "GuideTour", "name": "Historic Walk", "location": "Central Square",
             "price": "10.00", "starts_at": "2027-03-14T10:00:00", "tips_included": True},
        ],
    }), encoding="utf-8")

    loaded: Trip = repository.load("2334")

    assert loaded.trip_id == "2334"
    assert loaded.participant_ids == ["a"]
    assert loaded.activities[0].city == "La Valleta"


# --- unsafe IDs -----------------------------------------------------------

@pytest.mark.parametrize("bad_id", ["../secret", "..\\secret", "a/b", "a b", "a.b", "", "abc\n"])
def test_load_rejects_ids_that_are_not_safe_file_names(repository: TripRepository, bad_id: str) -> None:
    with pytest.raises(InvalidTripIdError) as error:
        repository.load(bad_id)
    assert error.value.trip_id == bad_id


def test_save_rejects_an_unsafe_id_and_writes_nothing(tmp_path: Path, repository: TripRepository) -> None:
    with pytest.raises(InvalidTripIdError):
        repository.save(make_trip("../escape"))

    assert not (tmp_path / "trips").exists()  # not even the folder is created
    assert list(tmp_path.iterdir()) == []


def test_exists_and_unsafe_ids(repository: TripRepository) -> None:
    repository.save(make_trip("a"))
    assert repository.exists("a")
    assert not repository.exists("b")
    with pytest.raises(InvalidTripIdError):
        repository.exists("../a")


# --- listing --------------------------------------------------------------

def test_list_ids_is_empty_when_nothing_was_saved(repository: TripRepository) -> None:
    assert repository.list_ids() == []


def test_list_ids_returns_the_saved_ids_in_order(repository: TripRepository, monkeypatch: pytest.MonkeyPatch) -> None:
    for trip_id in ("b", "c", "a"):
        repository.save(make_trip(trip_id))
    # The operating system lists files in any order, so force a jumbled one.
    monkeypatch.setattr(os, "listdir", lambda directory: ["c.json", "a.json", "b.json"])
    assert repository.list_ids() == ["a", "b", "c"]


def test_list_ids_ignores_files_that_are_not_trips(tmp_path: Path, repository: TripRepository) -> None:
    repository.save(make_trip("a"))
    (tmp_path / "trips" / "notes.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "trips" / "bad name.json").write_text("{}", encoding="utf-8")
    assert repository.list_ids() == ["a"]


def test_storage_errors_share_a_base_exception(repository: TripRepository) -> None:
    with pytest.raises(TripStorageError):
        repository.load("nobody")
    with pytest.raises(TripStorageError):
        repository.load("../x")
