"""Tests for the purchase service: buying a trip changes the trip and its owner together."""
import dataclasses
from datetime import date, datetime
from decimal import Decimal

import pytest

import config
from exceptions.errors import EmptyTripError, NotTripOwnerError, TripLockedError, UnderageParticipantError
from models.activity import GuideTour, Pubcrawl
from models.trip import Trip, TripStatus
from models.user import User
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from services.purchase_service import PurchaseReceipt, purchase_and_save, purchase_trip


@pytest.fixture
def ana() -> User:
    return User("Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es"], user_id="ana")


def make_trip(owner: str = "ana", activities: list | None = None, others: list | None = None) -> Trip:
    return Trip(owner, "La Valleta", date(2027, 3, 12), date(2027, 3, 16), activities or [], others, "trip-1")


def cheap_activity(price: str) -> GuideTour:
    return GuideTour("Cheap Walk", "La Valleta", "Square", price, datetime(2027, 3, 14, 10, 0), False)


# --- a successful purchase ------------------------------------------------

def test_the_owner_pays_the_total_price_and_the_trip_is_locked(ana: User, walk: GuideTour, pub_night: Pubcrawl) -> None:
    trip: Trip = make_trip(activities=[walk, pub_night], others=["luis", "eva"])  # 3 people x 35.90

    receipt: PurchaseReceipt = purchase_trip(trip, ana)

    assert receipt.amount_paid == Decimal("107.70")
    assert trip.status is TripStatus.PURCHASED
    assert trip.amount_paid == Decimal("107.70")


def test_the_purchase_is_counted_and_the_points_are_earned(ana: User, walk: GuideTour, pub_night: Pubcrawl) -> None:
    receipt: PurchaseReceipt = purchase_trip(make_trip(activities=[walk, pub_night]), ana)

    assert receipt.points_earned == config.POINTS_PER_TRIP
    assert ana.trips_purchased == 1
    assert ana.total_paid == Decimal("35.90")
    assert ana.travel_points == config.POINTS_PER_TRIP


def test_the_receipt_describes_the_purchase(ana: User, walk: GuideTour, pub_night: Pubcrawl) -> None:
    receipt: PurchaseReceipt = purchase_trip(make_trip(activities=[walk, pub_night]), ana)
    assert receipt == PurchaseReceipt("trip-1", Decimal("35.90"), config.POINTS_PER_TRIP)


def test_the_receipt_cannot_be_changed(ana: User, walk: GuideTour, pub_night: Pubcrawl) -> None:
    receipt: PurchaseReceipt = purchase_trip(make_trip(activities=[walk, pub_night]), ana)
    with pytest.raises(dataclasses.FrozenInstanceError):
        receipt.points_earned = 1000  # type: ignore[misc]


def test_only_the_owner_is_affected_not_the_other_participants(walk: GuideTour, pub_night: Pubcrawl) -> None:
    ana: User = User("Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es"], user_id="ana")
    luis: User = User("Luis", "Gil", date(1990, 1, 3), "Madrid", "Spain", ["es"], user_id="luis")

    purchase_trip(make_trip(activities=[walk, pub_night], others=["luis"]), ana)

    assert luis.trips_purchased == 0
    assert luis.travel_points == 0


def test_several_purchases_add_up(ana: User, walk: GuideTour, pub_night: Pubcrawl) -> None:
    purchase_trip(make_trip(activities=[walk, pub_night]), ana)
    second: Trip = Trip("ana", "Rome", date(2027, 3, 12), date(2027, 3, 16), [walk, pub_night], trip_id="trip-2")
    purchase_trip(second, ana)

    assert ana.trips_purchased == 2
    assert ana.total_paid == Decimal("71.80")
    assert ana.travel_points == 2 * config.POINTS_PER_TRIP


# --- the minimum price to earn points -------------------------------------

def test_a_trip_below_the_minimum_price_gives_no_points_but_still_counts(ana: User) -> None:
    receipt: PurchaseReceipt = purchase_trip(make_trip(activities=[cheap_activity("24.99")]), ana)

    assert receipt.points_earned == 0
    assert ana.travel_points == 0
    assert ana.trips_purchased == 1
    assert ana.total_paid == Decimal("24.99")


def test_a_trip_exactly_at_the_minimum_price_gives_points(ana: User) -> None:
    receipt: PurchaseReceipt = purchase_trip(make_trip(activities=[cheap_activity("25.00")]), ana)
    assert receipt.points_earned == config.POINTS_PER_TRIP


def test_the_price_that_counts_is_the_total_for_everyone(ana: User) -> None:
    # 15.00 per person is below the minimum, but with two people the trip costs 30.00.
    receipt: PurchaseReceipt = purchase_trip(make_trip(activities=[cheap_activity("15.00")], others=["luis"]), ana)
    assert receipt.amount_paid == Decimal("30.00")
    assert receipt.points_earned == config.POINTS_PER_TRIP


def test_the_rules_come_from_the_configuration(ana: User, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "POINTS_PER_TRIP", 100)
    monkeypatch.setattr(config, "MIN_TRIP_PRICE_FOR_POINTS", Decimal("5.00"))

    receipt: PurchaseReceipt = purchase_trip(make_trip(activities=[cheap_activity("6.00")]), ana)

    assert receipt.points_earned == 100
    assert ana.travel_points == 100


# --- rejected purchases change nothing ------------------------------------

def test_someone_who_is_not_the_owner_cannot_purchase(walk: GuideTour, pub_night: Pubcrawl) -> None:
    luis: User = User("Luis", "Gil", date(1990, 1, 3), "Madrid", "Spain", ["es"], user_id="luis")
    trip: Trip = make_trip(activities=[walk, pub_night], others=["luis"])  # luis takes part but ana owns it

    with pytest.raises(NotTripOwnerError) as error:
        purchase_trip(trip, luis)

    assert error.value.trip_id == "trip-1"
    assert error.value.user_id == "luis"
    assert trip.status is TripStatus.DRAFT
    assert trip.amount_paid is None
    assert (luis.trips_purchased, luis.total_paid, luis.travel_points) == (0, Decimal("0.00"), 0)


def test_a_trip_cannot_be_purchased_twice(ana: User, walk: GuideTour, pub_night: Pubcrawl) -> None:
    trip: Trip = make_trip(activities=[walk, pub_night])
    purchase_trip(trip, ana)

    with pytest.raises(TripLockedError):
        purchase_trip(trip, ana)

    assert ana.trips_purchased == 1
    assert ana.total_paid == Decimal("35.90")
    assert ana.travel_points == config.POINTS_PER_TRIP
    assert trip.amount_paid == Decimal("35.90")


def test_a_trip_without_activities_cannot_be_purchased(ana: User) -> None:
    trip: Trip = make_trip()

    with pytest.raises(EmptyTripError):
        purchase_trip(trip, ana)

    assert trip.status is TripStatus.DRAFT
    assert (ana.trips_purchased, ana.total_paid, ana.travel_points) == (0, Decimal("0.00"), 0)


# --- purchase_and_save ----------------------------------------------------

def test_the_purchase_is_saved_for_both_the_trip_and_the_buyer(
    ana: User, walk: GuideTour, pub_night: Pubcrawl, trips_repo: TripRepository, users_repo: UserRepository
) -> None:
    trip: Trip = make_trip(activities=[walk, pub_night])

    receipt: PurchaseReceipt = purchase_and_save(trip, ana, trips_repo, users_repo)

    saved_trip: Trip = trips_repo.load("trip-1")
    saved_user: User = users_repo.load("ana")
    assert saved_trip.status is TripStatus.PURCHASED
    assert saved_trip.amount_paid == receipt.amount_paid
    assert saved_user.trips_purchased == 1
    assert saved_user.total_paid == Decimal("35.90")
    assert saved_user.travel_points == config.POINTS_PER_TRIP


def test_the_trip_is_saved_before_the_buyer(
    ana: User, walk: GuideTour, pub_night: Pubcrawl, trips_repo: TripRepository, users_repo: UserRepository
) -> None:
    order: list = []
    trips_repo.save = lambda trip: order.append("trip")  # type: ignore[method-assign]
    users_repo.save = lambda user: order.append("user")  # type: ignore[method-assign]

    purchase_and_save(make_trip(activities=[walk, pub_night]), ana, trips_repo, users_repo)

    assert order == ["trip", "user"]


def test_a_rejected_purchase_saves_nothing(
    walk: GuideTour, pub_night: Pubcrawl, trips_repo: TripRepository, users_repo: UserRepository
) -> None:
    luis: User = User("Luis", "Gil", date(1990, 1, 3), "Madrid", "Spain", ["es"], user_id="luis")

    with pytest.raises(NotTripOwnerError):
        purchase_and_save(make_trip(activities=[walk, pub_night], others=["luis"]), luis, trips_repo, users_repo)

    assert trips_repo.list_ids() == []
    assert users_repo.list_ids() == []


# --- the age check before saving ------------------------------------------

def test_a_minor_on_a_trip_with_a_pub_crawl_stops_the_purchase_and_nothing_is_saved(
    ana: User, walk: GuideTour, pub_night: Pubcrawl, trips_repo: TripRepository, users_repo: UserRepository
) -> None:
    kid: User = User("Pablo", "Kid", date(2012, 6, 1), "Madrid", "Spain", ["es"], user_id="kid")
    users_repo.save(kid)
    trip: Trip = make_trip(activities=[walk, pub_night], others=["kid"])  # the trip could have been saved by an older version

    with pytest.raises(UnderageParticipantError):
        purchase_and_save(trip, ana, trips_repo, users_repo)

    assert trip.status is TripStatus.DRAFT
    assert (ana.trips_purchased, ana.travel_points, ana.total_paid) == (0, 0, Decimal("0.00"))
    assert trips_repo.list_ids() == []
    assert users_repo.list_ids() == ["kid"]  # only the profile that was already there


def test_the_owner_is_checked_before_the_ages(walk: GuideTour, pub_night: Pubcrawl, trips_repo: TripRepository,
                                              users_repo: UserRepository) -> None:
    kid: User = User("Pablo", "Kid", date(2012, 6, 1), "Madrid", "Spain", ["es"], user_id="kid")
    with pytest.raises(NotTripOwnerError):
        purchase_and_save(make_trip(activities=[walk, pub_night], others=["kid"]), kid, trips_repo, users_repo)
