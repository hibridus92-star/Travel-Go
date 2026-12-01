"""Tests for Trip: ID, prices, description, participants and dictionary conversion."""
from datetime import date, datetime
from decimal import Decimal

import pytest

from exceptions.errors import (
    DuplicateParticipantError,
    InvalidTripFileError,
    ParticipantError,
    ParticipantNotFoundError,
)
from models.activity import GuideTour, Pubcrawl
from models.trip import Trip

START: date = date(2027, 3, 12)
END: date = date(2027, 3, 16)


def datetime_at(hour: int) -> datetime:
    return datetime(2027, 3, 14, hour, 0)


def make_trip(activities: list, participant_ids: list | None = None) -> Trip:
    """A trip owned by 'owner-1'. The owner is added to the participants by the trip itself."""
    return Trip("owner-1", "La Valleta", START, END, activities, participant_ids, "trip-1")


# --- trip ID --------------------------------------------------------------

def test_a_new_trip_gets_a_unique_id() -> None:
    first: Trip = Trip("owner-1", "Rome", START, END, [])
    second: Trip = Trip("owner-1", "Rome", START, END, [])
    assert first.trip_id != second.trip_id


def test_a_given_id_is_kept() -> None:
    assert make_trip([]).trip_id == "trip-1"


def test_the_id_cannot_be_reassigned() -> None:
    with pytest.raises(AttributeError):
        make_trip([]).trip_id = "another-id"  # type: ignore[misc]


# --- prices and description -----------------------------------------------

def test_price_per_person_is_the_sum_of_the_activity_prices(walk: GuideTour, pub_night: Pubcrawl) -> None:
    assert make_trip([walk, pub_night]).price_per_person() == Decimal("35.90")


def test_price_per_person_is_a_decimal_and_has_no_rounding_errors() -> None:
    cheap: list = [
        GuideTour("A", "La Valleta", "Somewhere", "0.10", datetime_at(10), False),
        GuideTour("B", "La Valleta", "Somewhere", "0.20", datetime_at(11), False),
    ]
    price: Decimal = make_trip(cheap).price_per_person()
    assert isinstance(price, Decimal)
    assert price == Decimal("0.30")  # with floats, 0.1 + 0.2 is 0.30000000000000004


def test_price_per_person_of_a_trip_without_activities_is_zero() -> None:
    price: Decimal = make_trip([]).price_per_person()
    assert isinstance(price, Decimal)
    assert price == Decimal("0.00")


def test_total_price_is_the_price_per_person_times_the_participants(walk: GuideTour, pub_night: Pubcrawl) -> None:
    trip: Trip = make_trip([walk, pub_night], ["b", "c"])  # the owner and two more people
    assert trip.total_price() == Decimal("107.70")  # 35.90 x 3


def test_total_price_follows_the_number_of_participants(walk: GuideTour) -> None:
    trip: Trip = make_trip([walk])
    assert trip.total_price() == Decimal("10.00")  # the owner alone
    trip.add_participant("a")
    assert trip.total_price() == Decimal("20.00")
    trip.add_participant("b")
    assert trip.total_price() == Decimal("30.00")
    trip.remove_participant("a")
    assert trip.total_price() == Decimal("20.00")


def test_a_trip_without_activities_costs_nothing_whoever_joins() -> None:
    trip: Trip = make_trip([], ["a", "b"])
    assert trip.total_price() == Decimal("0.00")


def test_alcoholic_events_counts_only_pubcrawls(walk: GuideTour, pub_night: Pubcrawl) -> None:
    assert make_trip([walk, pub_night, pub_night]).alcoholic_events() == 2


def test_describe_shows_the_trip_and_all_its_activities(walk: GuideTour, pub_night: Pubcrawl) -> None:
    text: str = make_trip([walk, pub_night]).describe()
    assert "Trip to La Valleta, 2027-03-12 to 2027-03-16 (draft)" in text
    assert "Historic Walk" in text
    assert "Drinkers Night" in text


def test_describe_shows_the_participant_names_when_they_are_given() -> None:
    text: str = make_trip([], ["id-1", "id-2"]).describe(["Ana Lopez", "Luis Gil"])
    assert "Participants: Ana Lopez, Luis Gil" in text
    assert "id-1" not in text


def test_describe_falls_back_to_the_ids_when_no_names_are_given() -> None:
    assert "Participants: owner-1, id-1, id-2" in make_trip([], ["id-1", "id-2"]).describe()


# --- participants ---------------------------------------------------------

def test_a_new_trip_has_only_its_owner_as_a_participant(walk: GuideTour) -> None:
    assert make_trip([walk]).participant_ids == ["owner-1"]


def test_participants_are_not_shared_between_trips() -> None:
    first: Trip = make_trip([])
    second: Trip = Trip("owner-1", "Paris", START, END, [])
    first.add_participant("a")
    assert second.participant_ids == ["owner-1"]


def test_participants_keep_their_order() -> None:
    trip: Trip = make_trip([])
    trip.add_participant("a")
    trip.add_participant("b")
    assert trip.participant_ids == ["owner-1", "a", "b"]


def test_duplicate_participant_is_rejected_and_the_list_is_unchanged() -> None:
    trip: Trip = make_trip([])
    trip.add_participant("a")
    with pytest.raises(DuplicateParticipantError) as error:
        trip.add_participant("a")
    assert error.value.user_id == "a"
    assert trip.participant_ids == ["owner-1", "a"]


def test_removing_a_participant() -> None:
    trip: Trip = make_trip([])
    trip.add_participant("a")
    trip.add_participant("b")
    trip.remove_participant("a")
    assert trip.participant_ids == ["owner-1", "b"]


def test_removing_someone_who_is_not_there_is_rejected() -> None:
    trip: Trip = make_trip([])
    trip.add_participant("a")
    with pytest.raises(ParticipantNotFoundError) as error:
        trip.remove_participant("z")
    assert error.value.user_id == "z"
    assert trip.participant_ids == ["owner-1", "a"]


def test_participant_errors_share_a_base_exception() -> None:
    trip: Trip = make_trip([])
    trip.add_participant("a")
    with pytest.raises(ParticipantError):
        trip.add_participant("a")
    with pytest.raises(ParticipantError):
        trip.remove_participant("z")


def test_participant_ids_returns_a_copy() -> None:
    trip: Trip = make_trip([])
    trip.add_participant("a")
    trip.participant_ids.append("x")
    assert trip.participant_ids == ["owner-1", "a"]


def test_constructor_copies_the_list_it_receives() -> None:
    ids: list[str] = ["a", "b"]
    trip: Trip = Trip("owner-1", "Lima", START, END, [], ids)
    ids.append("c")
    assert trip.participant_ids == ["owner-1", "a", "b"]
    assert ids == ["a", "b", "c"]  # the owner was added to the trip's copy, not to the caller's list


# --- dictionary conversion ------------------------------------------------

def test_round_trip_keeps_every_field(walk: GuideTour, pub_night: Pubcrawl) -> None:
    trip: Trip = Trip("owner-1", "La Valleta", START, END, [walk, pub_night], trip_id="malta-2027")
    trip.add_participant("a")
    trip.add_participant("b")

    loaded: Trip = Trip.from_dict(trip.to_dict())

    assert loaded.trip_id == "malta-2027"
    assert loaded.destination == "La Valleta"
    assert loaded.start_date == START
    assert loaded.end_date == END
    assert loaded.owner_id == "owner-1"
    assert loaded.participant_ids == ["owner-1", "a", "b"]
    assert loaded.to_dict() == trip.to_dict()


def test_activities_keep_their_ids_and_classes_through_a_round_trip(walk: GuideTour, pub_night: Pubcrawl) -> None:
    loaded: Trip = Trip.from_dict(make_trip([walk, pub_night]).to_dict())

    assert isinstance(loaded.activities[0], GuideTour)
    assert isinstance(loaded.activities[1], Pubcrawl)
    assert [a.activity_id for a in loaded.activities] == ["valletta-historic-walk", "valletta-drinkers-night"]


def test_the_dictionary_uses_text_for_dates_prices_and_the_id(walk: GuideTour) -> None:
    saved: dict = make_trip([walk]).to_dict()

    assert saved["trip_id"] == "trip-1"
    assert "id_number" not in saved
    assert saved["start_date"] == "2027-03-12"
    assert saved["end_date"] == "2027-03-16"
    assert saved["status"] == "draft"
    assert saved["activities"][0]["price"] == "10.00"
    assert saved["activities"][0]["starts_at"] == "2027-03-14T10:00:00"


def test_validation_still_works_after_loading() -> None:
    trip: Trip = make_trip([])
    trip.add_participant("a")

    loaded: Trip = Trip.from_dict(trip.to_dict())

    with pytest.raises(DuplicateParticipantError):
        loaded.add_participant("a")


# --- files saved by earlier versions --------------------------------------

def test_a_file_with_a_numeric_id_number_becomes_a_text_id() -> None:
    data: dict = {
        "id_number": 2334, "owner_id": "ana", "destination": "La Valleta",
        "start_date": "2027-03-12", "end_date": "2027-03-16", "activities": [],
    }
    assert Trip.from_dict(data).trip_id == "2334"


def test_files_without_participant_ids_or_status_still_load() -> None:
    data: dict = {
        "trip_id": "t", "owner_id": "ana", "destination": "La Valleta",
        "start_date": "2027-03-12", "end_date": "2027-03-16", "activities": [],
    }
    loaded: Trip = Trip.from_dict(data)
    assert loaded.participant_ids == ["ana"]
    assert loaded.status.value == "draft"
    assert loaded.amount_paid is None


def test_activities_saved_without_a_city_take_the_destination_of_the_trip() -> None:
    data: dict = {
        "id_number": 1, "owner_id": "ana", "destination": "La Valleta",
        "start_date": "2027-03-12", "end_date": "2027-03-16",
        "activities": [
            {"type": "GuideTour", "name": "Historic Walk", "location": "Central Square",
             "price": 10.0, "starts_at": "2027-03-14T10:00:00", "tips_included": True},
            {"type": "Pubcrawl", "name": "Drinkers Night", "city": "Sliema", "location": "The Dolphin Shire",
             "price": 25.9, "starts_at": "2027-03-14T21:00:00", "drinks_included": 2},
        ],
    }

    loaded: Trip = Trip.from_dict(data)

    assert [a.city for a in loaded.activities] == ["La Valleta", "Sliema"]  # a saved city is never replaced
    assert loaded.price_per_person() == Decimal("35.90")


def test_a_file_without_any_id_is_rejected() -> None:
    data: dict = {"destination": "La Valleta", "start_date": "2027-03-12", "end_date": "2027-03-16", "activities": []}
    with pytest.raises(InvalidTripFileError) as error:
        Trip.from_dict(data)
    assert error.value.field == "trip_id"


def test_a_file_saved_before_trips_had_dates_is_rejected_with_a_clear_error() -> None:
    # Dates are mandatory now, and nothing sensible can be invented for old files.
    with pytest.raises(InvalidTripFileError) as error:
        Trip.from_dict({"id_number": 2334, "owner_id": "ana", "destination": "La Valleta", "activities": []})
    assert error.value.field == "start_date"


@pytest.mark.parametrize("bad_date", ["next week", "2027-13-45", 20270312, None])
def test_a_saved_date_that_is_not_valid_is_rejected(empty_trip: Trip, bad_date: object) -> None:
    data: dict = empty_trip.to_dict()
    data["end_date"] = bad_date
    with pytest.raises(InvalidTripFileError) as error:
        Trip.from_dict(data)
    assert error.value.field == "end_date"


def test_an_activity_without_a_start_in_a_saved_trip_is_rejected(empty_trip: Trip) -> None:
    data: dict = empty_trip.to_dict()
    data["activities"] = [
        {"type": "GuideTour", "name": "Walk", "location": "Square", "price": "1.00", "tips_included": True}
    ]
    with pytest.raises(InvalidTripFileError) as error:
        Trip.from_dict(data)
    assert error.value.field == "starts_at"
