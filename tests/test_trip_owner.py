"""Tests for the owner of a trip: the user who books it."""
from datetime import date

import pytest

from exceptions.errors import (
    InvalidTripFileError,
    InvalidUserIdError,
    OwnerRemovalError,
    ParticipantError,
    TripLockedError,
)
from models.activity import GuideTour
from models.trip import Trip

START: date = date(2027, 3, 12)
END: date = date(2027, 3, 16)


def make_trip(owner_id: str = "ana", participant_ids: list | None = None) -> Trip:
    return Trip(owner_id, "La Valleta", START, END, [], participant_ids, "trip-1")


# --- the owner is the first participant -----------------------------------

def test_the_owner_is_stored_and_read_only() -> None:
    trip: Trip = make_trip("ana")
    assert trip.owner_id == "ana"
    with pytest.raises(AttributeError):
        trip.owner_id = "luis"  # type: ignore[misc]


def test_the_owner_is_added_as_the_first_participant() -> None:
    assert make_trip("ana").participant_ids == ["ana"]


def test_the_owner_goes_first_even_if_the_list_given_did_not_have_them() -> None:
    assert make_trip("ana", ["luis", "eva"]).participant_ids == ["ana", "luis", "eva"]


def test_an_owner_who_is_already_in_the_list_is_not_added_twice() -> None:
    assert make_trip("ana", ["luis", "ana"]).participant_ids == ["luis", "ana"]


@pytest.mark.parametrize("bad_owner", ["", "a b", "../x", None, 5])
def test_an_owner_that_is_not_a_valid_user_id_is_rejected(bad_owner: object) -> None:
    with pytest.raises(InvalidUserIdError) as error:
        Trip(bad_owner, "Rome", START, END, [])  # type: ignore[arg-type]
    assert error.value.user_id == bad_owner


# --- the owner cannot leave -----------------------------------------------

def test_the_owner_cannot_be_removed_from_the_participants() -> None:
    trip: Trip = make_trip("ana", ["luis"])
    with pytest.raises(OwnerRemovalError) as error:
        trip.remove_participant("ana")
    assert error.value.user_id == "ana"
    assert trip.participant_ids == ["ana", "luis"]


def test_other_participants_can_still_leave() -> None:
    trip: Trip = make_trip("ana", ["luis"])
    trip.remove_participant("luis")
    assert trip.participant_ids == ["ana"]


def test_the_owner_error_belongs_to_the_participant_error_family() -> None:
    with pytest.raises(ParticipantError):
        make_trip("ana").remove_participant("ana")


def test_on_a_purchased_trip_the_lock_is_reported_before_the_owner_rule(walk: GuideTour) -> None:
    trip: Trip = make_trip("ana")
    trip.add_activity(walk)
    trip.mark_purchased("10.00")
    with pytest.raises(TripLockedError):
        trip.remove_participant("ana")


# --- saving and files from earlier versions -------------------------------

def test_the_owner_survives_a_round_trip() -> None:
    trip: Trip = make_trip("ana", ["luis"])
    loaded: Trip = Trip.from_dict(trip.to_dict())
    assert loaded.owner_id == "ana"
    assert loaded.participant_ids == ["ana", "luis"]


def test_the_dictionary_keeps_the_owner_apart_from_the_participants() -> None:
    assert make_trip("ana").to_dict()["owner_id"] == "ana"


def old_file(**changes: object) -> dict:
    data: dict = {
        "trip_id": "t", "destination": "La Valleta",
        "start_date": "2027-03-12", "end_date": "2027-03-16", "activities": [],
    }
    data.update(changes)
    return data


def test_a_file_without_an_owner_takes_the_first_participant() -> None:
    loaded: Trip = Trip.from_dict(old_file(participant_ids=["luis", "eva"]))
    assert loaded.owner_id == "luis"
    assert loaded.participant_ids == ["luis", "eva"]


def test_a_saved_owner_wins_over_the_first_participant() -> None:
    loaded: Trip = Trip.from_dict(old_file(owner_id="eva", participant_ids=["luis", "eva"]))
    assert loaded.owner_id == "eva"


def test_a_file_without_an_owner_and_without_participants_is_rejected_with_a_clear_error() -> None:
    with pytest.raises(InvalidTripFileError) as error:
        Trip.from_dict(old_file(participant_ids=[]))
    assert error.value.field == "owner_id"
    with pytest.raises(InvalidTripFileError):
        Trip.from_dict(old_file())
