"""Tests for the lifecycle of a trip: draft and purchased."""
import dataclasses
from datetime import datetime
from decimal import Decimal

import pytest

from exceptions.errors import (
    EmptyTripError,
    InconsistentPaymentError,
    InvalidPriceError,
    InvalidTripFileError,
    TripError,
    TripLockedError,
)
from models.payment import Payment
from models.activity import GuideTour, Pubcrawl
from models.trip import Trip, TripStatus


@pytest.fixture
def purchased_trip(empty_trip: Trip, walk: GuideTour) -> Trip:
    """A trip with one activity and one participant that has already been purchased."""
    empty_trip.add_activity(walk)
    empty_trip.add_participant("a")
    empty_trip.mark_purchased("20.00")
    return empty_trip


def test_a_new_trip_is_a_draft(empty_trip: Trip) -> None:
    assert empty_trip.status is TripStatus.DRAFT


def test_a_draft_can_be_purchased(empty_trip: Trip, walk: GuideTour) -> None:
    empty_trip.add_activity(walk)
    empty_trip.mark_purchased("10.00")
    assert empty_trip.status is TripStatus.PURCHASED


def test_the_status_cannot_be_assigned_directly(empty_trip: Trip) -> None:
    with pytest.raises(AttributeError):
        empty_trip.status = TripStatus.PURCHASED  # type: ignore[misc]


# --- a purchased trip is locked -------------------------------------------

def test_a_purchased_trip_rejects_new_activities(purchased_trip: Trip, pub_night: Pubcrawl) -> None:
    with pytest.raises(TripLockedError) as error:
        purchased_trip.add_activity(pub_night)
    assert error.value.trip_id == "trip-1"
    assert len(purchased_trip.activities) == 1


def test_a_purchased_trip_rejects_removing_activities(purchased_trip: Trip, walk: GuideTour) -> None:
    with pytest.raises(TripLockedError):
        purchased_trip.remove_activity(walk)
    assert purchased_trip.activities == [walk]


def test_a_purchased_trip_rejects_new_participants(purchased_trip: Trip) -> None:
    with pytest.raises(TripLockedError):
        purchased_trip.add_participant("b")
    assert purchased_trip.participant_ids == ["owner-1", "a"]


def test_a_purchased_trip_rejects_removing_participants(purchased_trip: Trip) -> None:
    with pytest.raises(TripLockedError):
        purchased_trip.remove_participant("a")
    assert purchased_trip.participant_ids == ["owner-1", "a"]


def test_a_trip_cannot_be_purchased_twice(purchased_trip: Trip) -> None:
    with pytest.raises(TripLockedError):
        purchased_trip.mark_purchased("5.00")
    assert purchased_trip.status is TripStatus.PURCHASED
    assert purchased_trip.amount_paid == Decimal("20.00")  # the first payment is the one on record


def test_a_locked_trip_can_still_be_read(purchased_trip: Trip) -> None:
    assert "Historic Walk" in purchased_trip.describe()
    assert str(purchased_trip.price_per_person()) == "10.00"
    assert str(purchased_trip.total_price()) == "20.00"  # 10.00 x 2 participants


def test_the_lock_error_belongs_to_the_trip_error_family(purchased_trip: Trip) -> None:
    with pytest.raises(TripError):
        purchased_trip.add_participant("b")


# --- the status survives saving -------------------------------------------

def test_the_status_survives_a_round_trip(purchased_trip: Trip) -> None:
    loaded: Trip = Trip.from_dict(purchased_trip.to_dict())

    assert loaded.status is TripStatus.PURCHASED
    with pytest.raises(TripLockedError):
        loaded.add_participant("b")


def test_a_draft_stays_a_draft_after_a_round_trip(empty_trip: Trip) -> None:
    assert Trip.from_dict(empty_trip.to_dict()).status is TripStatus.DRAFT


def test_a_saved_status_that_does_not_exist_is_rejected(empty_trip: Trip) -> None:
    data: dict = empty_trip.to_dict()
    data["status"] = "cancelled"
    with pytest.raises(InvalidTripFileError) as error:
        Trip.from_dict(data)
    assert error.value.field == "status"


# --- the amount paid ------------------------------------------------------

def test_a_draft_has_no_amount_paid(empty_trip: Trip) -> None:
    assert empty_trip.amount_paid is None


def test_the_purchase_records_the_amount_paid(purchased_trip: Trip) -> None:
    assert purchased_trip.amount_paid == Decimal("20.00")


def test_the_amount_paid_is_a_record_and_does_not_follow_later_price_changes(
    purchased_trip: Trip, walk: GuideTour
) -> None:
    walk.price = "99.00"  # the activity is shared, so its price can change after the purchase
    assert purchased_trip.total_price() == Decimal("198.00")  # the current price moves...
    assert purchased_trip.amount_paid == Decimal("20.00")  # ...what was paid does not


def test_the_amount_paid_cannot_be_assigned_directly(purchased_trip: Trip) -> None:
    with pytest.raises(AttributeError):
        purchased_trip.amount_paid = Decimal("1.00")  # type: ignore[misc]


@pytest.mark.parametrize("bad_amount", [-1, "12.345", 9.99, "abc", None])
def test_an_invalid_amount_is_rejected_and_the_trip_stays_a_draft(
    empty_trip: Trip, walk: GuideTour, bad_amount: object
) -> None:
    empty_trip.add_activity(walk)
    with pytest.raises(InvalidPriceError):
        empty_trip.mark_purchased(bad_amount)  # type: ignore[arg-type]
    assert empty_trip.status is TripStatus.DRAFT
    assert empty_trip.amount_paid is None


def test_a_trip_without_activities_cannot_be_purchased(empty_trip: Trip) -> None:
    with pytest.raises(EmptyTripError) as error:
        empty_trip.mark_purchased("0.00")
    assert error.value.trip_id == "trip-1"
    assert empty_trip.status is TripStatus.DRAFT


def test_a_free_trip_with_activities_can_be_purchased(empty_trip: Trip) -> None:
    empty_trip.add_activity(GuideTour("Free Walk", "La Valleta", "Square", 0, datetime(2027, 3, 13, 10, 0), False))
    empty_trip.mark_purchased(0)
    assert empty_trip.amount_paid == Decimal("0.00")


def test_describe_shows_what_was_paid(purchased_trip: Trip) -> None:
    assert "(purchased, paid 20.00)" in purchased_trip.describe()


def test_the_payment_survives_a_round_trip(purchased_trip: Trip) -> None:
    saved: dict = purchased_trip.to_dict()
    assert saved["payment"]["amount_paid"] == "20.00"
    assert "amount_paid" not in saved  # the amount is part of the payment, not repeated beside it
    loaded: Trip = Trip.from_dict(saved)
    assert loaded.amount_paid == Decimal("20.00")
    assert loaded.payment == purchased_trip.payment


def test_a_draft_is_saved_without_a_payment(empty_trip: Trip) -> None:
    assert empty_trip.to_dict()["payment"] is None


def test_a_trip_saved_with_only_the_amount_paid_still_loads(purchased_trip: Trip) -> None:
    # The older format kept just 'amount_paid'. The rest of the payment takes neutral values.
    saved: dict = purchased_trip.to_dict()
    del saved["payment"]
    saved["amount_paid"] = "20.00"

    loaded: Trip = Trip.from_dict(saved)

    assert loaded.amount_paid == Decimal("20.00")
    assert (loaded.payment.points_redeemed, loaded.payment.voucher_code, loaded.payment.points_earned) == (0, None, 0)


def test_a_purchased_trip_saved_before_any_amount_existed_takes_its_current_price(purchased_trip: Trip) -> None:
    saved: dict = purchased_trip.to_dict()
    del saved["payment"]
    assert Trip.from_dict(saved).amount_paid == Decimal("20.00")


def test_a_draft_that_claims_a_payment_is_rejected(purchased_trip: Trip) -> None:
    saved: dict = purchased_trip.to_dict()
    saved["status"] = "draft"  # a purchased trip's file, but claiming to be a draft
    with pytest.raises(InvalidTripFileError) as error:
        Trip.from_dict(saved)
    assert error.value.field == "payment"


def test_a_draft_that_claims_an_amount_paid_is_rejected(empty_trip: Trip) -> None:
    saved: dict = empty_trip.to_dict()
    saved["amount_paid"] = "10.00"
    with pytest.raises(InvalidTripFileError) as error:
        Trip.from_dict(saved)
    assert error.value.field == "amount_paid"


def test_a_saved_amount_that_is_not_money_is_rejected(purchased_trip: Trip) -> None:
    saved: dict = purchased_trip.to_dict()
    del saved["payment"]
    saved["amount_paid"] = "lots"
    with pytest.raises(InvalidTripFileError) as error:
        Trip.from_dict(saved)
    assert error.value.field == "amount_paid"


@pytest.mark.parametrize(
    "damage",
    [
        {"amount_paid": "lots"},
        {"points_redeemed": -1},
        {"points_earned": 1.5},
        {"voucher_points": True},
        {"voucher_code": 5},
        {"price": "-3.00"},
    ],
)
def test_a_saved_payment_that_makes_no_sense_is_rejected_and_names_the_field(purchased_trip: Trip, damage: dict) -> None:
    saved: dict = purchased_trip.to_dict()
    saved["payment"].update(damage)
    with pytest.raises(InvalidTripFileError) as error:
        Trip.from_dict(saved)
    assert error.value.field == "payment"


def test_a_saved_payment_with_a_missing_field_is_rejected(purchased_trip: Trip) -> None:
    saved: dict = purchased_trip.to_dict()
    del saved["payment"]["points_earned"]
    with pytest.raises(InvalidTripFileError) as error:
        Trip.from_dict(saved)
    assert error.value.field == "payment"


# --- how it was paid ------------------------------------------------------

def test_the_payment_keeps_the_price_the_discounts_and_the_points(empty_trip: Trip, walk: GuideTour) -> None:
    empty_trip.add_activity(walk)
    empty_trip.add_participant("a")  # 2 people x 10.00 = 20.00

    empty_trip.mark_purchased("18.00", points_redeemed=20, voucher_code="ABC123", voucher_points=20, points_earned=40)

    payment: Payment = empty_trip.payment
    assert payment.price == Decimal("20.00")
    assert payment.amount_paid == Decimal("18.00")
    assert payment.discount == Decimal("2.00")  # 40 points x 0.05
    assert (payment.points_redeemed, payment.voucher_code, payment.voucher_points, payment.points_earned) == (20, "ABC123", 20, 40)


def test_the_amount_paid_must_be_the_price_minus_the_discounts(empty_trip: Trip, walk: GuideTour) -> None:
    empty_trip.add_activity(walk)
    with pytest.raises(InconsistentPaymentError) as error:
        empty_trip.mark_purchased("9.00", points_redeemed=0)  # nothing was discounted, so it must be 10.00
    assert error.value.expected == Decimal("10.00")
    assert error.value.amount_paid == Decimal("9.00")
    assert empty_trip.status is TripStatus.DRAFT
    assert empty_trip.payment is None


def test_the_discounts_must_match_the_amount_paid(empty_trip: Trip, walk: GuideTour) -> None:
    empty_trip.add_activity(walk)
    with pytest.raises(InconsistentPaymentError):
        empty_trip.mark_purchased("10.00", points_redeemed=20)  # 20 points are 1.00, so it would be 9.00


def test_a_payment_cannot_be_changed(purchased_trip: Trip) -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        purchased_trip.payment.amount_paid = Decimal("0.00")  # type: ignore[misc]
