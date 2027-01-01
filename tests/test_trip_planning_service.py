"""Tests for the trip planning service."""
import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from exceptions.errors import InvalidTripDatesError
from models.activity import GuideTour
from models.trip import Trip
from models.user import User
from repositories.activity_catalog import ActivityCatalog
from repositories.trip_repository import TripRepository
from services.trip_planning_service import (
    available_activities,
    candidate_participants,
    catalog_dates,
    find_trips_of,
    start_trip,
)

START: date = date(2027, 3, 12)
END: date = date(2027, 3, 16)


def make_user(user_id: str, name: str = "Ana") -> User:
    return User(name, "Test", date(1990, 1, 3), "Madrid", "Spain", ["es"], user_id=user_id)


# --- catalog_dates --------------------------------------------------------

def test_catalog_dates_gives_the_first_and_last_day_of_a_city(catalog: ActivityCatalog) -> None:
    assert catalog_dates(catalog, "La Valleta") == (date(2027, 3, 13), date(2027, 3, 15))
    assert catalog_dates(catalog, " rome ") == (date(2027, 4, 10), date(2027, 4, 11))


def test_catalog_dates_is_none_for_a_city_without_activities(catalog: ActivityCatalog) -> None:
    assert catalog_dates(catalog, "Atlantis") is None


# --- start_trip -----------------------------------------------------------

def test_a_started_trip_is_a_saved_draft_owned_by_the_user(trips_repo: TripRepository) -> None:
    ana: User = make_user("ana")

    trip: Trip = start_trip(ana, "La Valleta", START, END, trips_repo)

    assert trip.owner_id == "ana"
    assert trip.participant_ids == ["ana"]
    assert trip.status.value == "draft"
    assert trips_repo.load(trip.trip_id).to_dict() == trip.to_dict()


def test_a_started_trip_saves_its_optional_destination_country(
    trips_repo: TripRepository,
) -> None:
    trip: Trip = start_trip(
        make_user("ana"),
        "La Valleta",
        START,
        END,
        trips_repo,
        destination_country="Malta",
    )

    saved: Trip = trips_repo.load(trip.trip_id)
    assert trip.destination_country == "Malta"
    assert saved.destination_country == "Malta"


def test_invalid_dates_raise_a_trip_error_and_save_nothing(trips_repo: TripRepository) -> None:
    with pytest.raises(InvalidTripDatesError):
        start_trip(make_user("ana"), "La Valleta", END, START, trips_repo)
    assert trips_repo.list_ids() == []


# --- available_activities -------------------------------------------------

def test_only_activities_of_the_destination_that_fit_the_dates_are_offered(trips_repo: TripRepository,
                                                                           catalog: ActivityCatalog) -> None:
    trip: Trip = start_trip(make_user("ana"), "La Valleta", date(2027, 3, 14), date(2027, 3, 14), trips_repo)

    offered: list = available_activities(trip, catalog)

    assert [a.activity_id for a in offered] == ["valletta-historic-walk", "valletta-drinkers-night"]


def test_the_activities_are_offered_in_order_of_start(trips_repo: TripRepository, catalog: ActivityCatalog) -> None:
    trip: Trip = start_trip(make_user("ana"), "La Valleta", START, END, trips_repo)
    starts: list = [a.starts_at for a in available_activities(trip, catalog)]
    assert starts == sorted(starts)
    assert len(starts) == 4


def test_the_destination_is_matched_without_capitals(catalog: ActivityCatalog) -> None:
    trip: Trip = Trip("ana", "la valleta", START, END, [])
    assert len(available_activities(trip, catalog)) == 4


def test_an_activity_already_in_the_trip_is_not_offered_again(trips_repo: TripRepository, catalog: ActivityCatalog) -> None:
    trip: Trip = start_trip(make_user("ana"), "La Valleta", START, END, trips_repo)
    trip.add_activity(catalog.get("valletta-historic-walk"))

    offered: list = [a.activity_id for a in available_activities(trip, catalog)]

    assert "valletta-historic-walk" not in offered
    assert len(offered) == 3


def test_nothing_is_offered_when_no_activity_fits(catalog: ActivityCatalog) -> None:
    assert available_activities(Trip("ana", "La Valleta", date(2028, 1, 1), date(2028, 1, 5), []), catalog) == []
    assert available_activities(Trip("ana", "Atlantis", START, END, []), catalog) == []


def test_asking_what_is_available_does_not_change_the_trip(catalog: ActivityCatalog) -> None:
    trip: Trip = Trip("ana", "La Valleta", START, END, [])
    available_activities(trip, catalog)
    assert trip.activities == []


# --- candidate_participants -----------------------------------------------

def test_the_candidates_are_the_profiles_that_are_not_in_the_trip_yet() -> None:
    ana, luis, eva = make_user("ana"), make_user("luis", "Luis"), make_user("eva", "Eva")
    trip: Trip = Trip("ana", "La Valleta", START, END, [], ["luis"])

    assert candidate_participants(trip, [ana, luis, eva]) == [eva]


def test_there_may_be_no_candidates() -> None:
    ana: User = make_user("ana")
    assert candidate_participants(Trip("ana", "La Valleta", START, END, []), [ana]) == []
    assert candidate_participants(Trip("ana", "La Valleta", START, END, []), []) == []


# --- find_trips_of --------------------------------------------------------

def test_a_user_finds_the_trips_they_own_and_the_ones_they_take_part_in(trips_repo: TripRepository) -> None:
    trips_repo.save(Trip("ana", "Rome", START, END, [], trip_id="owned"))
    trips_repo.save(Trip("luis", "Lisbon", START, END, [], ["ana"], trip_id="joined"))
    trips_repo.save(Trip("luis", "Madrid", START, END, [], trip_id="not-hers"))

    found, unreadable = find_trips_of("ana", trips_repo)

    assert sorted(t.trip_id for t in found) == ["joined", "owned"]
    assert unreadable == []


def test_the_trips_come_soonest_first(trips_repo: TripRepository) -> None:
    # The IDs are in the opposite alphabetical order to the dates, so only sorting by date gives this result.
    trips_repo.save(Trip("ana", "Rome", date(2027, 5, 1), date(2027, 5, 3), [], trip_id="a-may"))
    trips_repo.save(Trip("ana", "Rome", date(2027, 3, 1), date(2027, 3, 3), [], trip_id="z-march"))
    trips_repo.save(Trip("ana", "Rome", date(2027, 4, 1), date(2027, 4, 3), [], trip_id="m-april"))

    found, _ = find_trips_of("ana", trips_repo)

    assert [t.trip_id for t in found] == ["z-march", "m-april", "a-may"]


def test_a_user_without_trips_gets_an_empty_list(trips_repo: TripRepository) -> None:
    trips_repo.save(Trip("luis", "Rome", START, END, [], trip_id="x"))
    assert find_trips_of("ana", trips_repo) == ([], [])
    assert find_trips_of("ana", TripRepository("/does/not/exist")) == ([], [])


def test_a_damaged_trip_file_is_reported_and_the_others_are_still_found(tmp_path: Path, trips_repo: TripRepository) -> None:
    trips_repo.save(Trip("ana", "Rome", START, END, [], trip_id="good"))
    folder: Path = tmp_path / "trips"
    (folder / "broken.json").write_text("{ not json", encoding="utf-8")
    (folder / "nodates.json").write_text(
        json.dumps({"trip_id": "nodates", "owner_id": "ana", "destination": "Rome", "activities": []}), encoding="utf-8"
    )
    (folder / "mismatch.json").write_text(json.dumps(Trip("ana", "Rome", START, END, [], trip_id="other").to_dict()),
                                          encoding="utf-8")

    found, unreadable = find_trips_of("ana", trips_repo)

    assert [t.trip_id for t in found] == ["good"]
    assert sorted(unreadable) == ["broken", "mismatch", "nodates"]


def test_finding_trips_does_not_depend_on_an_activity_being_in_the_catalogue(tmp_path: Path, trips_repo: TripRepository) -> None:
    # A saved trip keeps its own copy of its activities, so it still opens if the catalogue changes.
    walk: GuideTour = GuideTour("Gone Walk", "Rome", "Square", Decimal("9.00"), datetime(2027, 3, 14, 10, 0), False, "gone-walk")
    trips_repo.save(Trip("ana", "Rome", START, END, [walk], trip_id="t"))
    found, _ = find_trips_of("ana", trips_repo)
    assert found[0].activities[0].name == "Gone Walk"
