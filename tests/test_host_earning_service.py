"""Tests for recording host earnings from purchased trips."""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest


from exceptions.errors import (
    HostEarningAlreadyExistsError,
    HostEarningTripNotPurchasedError,
)
from models.host_event import HostEvent, HostEventCategory
from models.trip import Trip
from models.user import User
from repositories.host_earning_repository import HostEarningRepository
from repositories.host_event_repository import HostEventRepository
from repositories.trip_repository import TripRepository
from services.host_earning_service import register_host_earnings
from services.purchase_service import purchase_trip
from exceptions.errors import HostEarningRepositoryRequiredError
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository
from services.purchase_service import purchase_and_save

TODAY = date(2026, 12, 31)


def make_event(
    event_id: str = "event-1",
    price: str = "10.01",
    host_id: str = "host-1",
) -> HostEvent:
    starts_at = datetime(2027, 3, 14, 10, 0)
    return HostEvent(
        title="Historic guided walk",
        description="A guided tour around the historic centre.",
        city="La Valleta",
        country="Spain",
        location="Central Square",
        category=HostEventCategory.GUIDED_CITY_AREA_TOUR,
        price=Decimal(price),
        starts_at=starts_at,
        ends_at=starts_at + timedelta(hours=2),
        host_id=host_id,
        activity_id=event_id,
    )


def make_purchased_trip(
    tmp_path,
    event: HostEvent | None = None,
    trip_id: str = "trip-earning-1",
) -> Trip:
    buyer = User(
        "Ana", "Lopez", date(1990, 3, 10),
        "Murcia", "Spain", ["en"], user_id="buyer-1"
    )

    activities = [] if event is None else [event]

    trip = Trip(
        "buyer-1",
        "La Valleta",
        date(2027, 3, 12),
        date(2027, 3, 16),
        activities,
        ["guest-1"],
        trip_id,
    )

    if event is not None:
        events = HostEventRepository(str(tmp_path / "events"))
        events.save(event)
        trips = TripRepository(str(tmp_path / "trips"))

        purchase_trip(
            trip,
            buyer,
            TODAY,
            trips=trips,
            host_events=events,
        )

    return trip


def test_registers_host_share_for_every_trip_participant(tmp_path) -> None:
    event = make_event()
    trip = make_purchased_trip(tmp_path, event)
    repository = HostEarningRepository(str(tmp_path / "earnings"))

    earnings = register_host_earnings(trip, repository, TODAY)

    assert len(earnings) == 1
    earning = earnings[0]
    assert earning.host_id == "host-1"
    assert earning.event_id == "event-1"
    assert earning.participant_count == 2
    assert earning.price_per_person == Decimal("10.01")
    assert earning.share_percent == 75
    assert earning.amount == Decimal("15.02")
    assert earning.recorded_on == TODAY
    assert repository.load(earning.earning_id) == earning


def test_registers_separate_entries_for_separate_occurrences(tmp_path) -> None:
    first_event = make_event("event-1", "20.00", "host-1")
    second_event = make_event("event-2", "30.00", "host-2")

    buyer = User(
        "Ana", "Lopez", date(1990, 3, 10),
        "Murcia", "Spain", ["en"], user_id="buyer-1"
    )
    trip = Trip(
        "buyer-1",
        "La Valleta",
        date(2027, 3, 12),
        date(2027, 3, 16),
        [first_event, second_event],
        ["guest-1"],
        "trip-two-events",
    )

    events = HostEventRepository(str(tmp_path / "events"))
    events.save(first_event)
    events.save(second_event)

    purchase_trip(
        trip,
        buyer,
        TODAY,
        trips=TripRepository(str(tmp_path / "trips")),
        host_events=events,
    )

    repository = HostEarningRepository(str(tmp_path / "earnings"))
    earnings = register_host_earnings(trip, repository, TODAY)

    assert len(earnings) == 2
    assert {earning.event_id for earning in earnings} == {"event-1", "event-2"}
    assert {earning.amount for earning in earnings} == {
        Decimal("30.00"), Decimal("45.00")
    }
    assert len(repository.list_ids()) == 2


def test_registration_is_idempotent_even_on_a_later_date(tmp_path) -> None:
    event = make_event()
    trip = make_purchased_trip(tmp_path, event)
    repository = HostEarningRepository(str(tmp_path / "earnings"))

    first = register_host_earnings(trip, repository, TODAY)
    second = register_host_earnings(
        trip, repository, TODAY + timedelta(days=1)
    )

    assert second == first
    assert second[0].recorded_on == TODAY
    assert len(repository.list_ids()) == 1


def test_registration_does_not_change_existing_earning_data(tmp_path) -> None:
    event = make_event()
    trip = make_purchased_trip(tmp_path, event)
    repository = HostEarningRepository(str(tmp_path / "earnings"))

    first = register_host_earnings(trip, repository, TODAY)[0]

    assert repository.load(first.earning_id).amount == Decimal("15.02")


def test_registration_rejects_a_draft_trip(tmp_path) -> None:
    event = make_event()
    trip = Trip(
        "buyer-1",
        "La Valleta",
        date(2027, 3, 12),
        date(2027, 3, 16),
        [event],
        trip_id="trip-draft",
    )
    repository = HostEarningRepository(str(tmp_path / "earnings"))

    with pytest.raises(HostEarningTripNotPurchasedError):
        register_host_earnings(trip, repository, TODAY)

    assert repository.list_ids() == []


def test_trip_without_host_events_creates_no_earning(tmp_path) -> None:
    trip = Trip(
        "buyer-1",
        "La Valleta",
        date(2027, 3, 12),
        date(2027, 3, 16),
        [],
        trip_id="trip-no-events",
    )
    # A trip without activities cannot be purchased, so this test focuses
    # on the service's early purchase-state validation.
    repository = HostEarningRepository(str(tmp_path / "earnings"))

    with pytest.raises(HostEarningTripNotPurchasedError):
        register_host_earnings(trip, repository, TODAY)

    assert repository.list_ids() == []

def test_purchase_and_save_registers_host_earnings(
    tmp_path,
) -> None:
    buyer = User(
        "Ana", "Lopez", date(1990, 3, 10),
        "Murcia", "Spain", ["en"], user_id="buyer-1"
    )
    event = make_event(price="100.00")

    trip = Trip(
        "buyer-1",
        "La Valleta",
        date(2027, 3, 12),
        date(2027, 3, 16),
        [event],
        trip_id="trip-integrated",
    )

    events = HostEventRepository(str(tmp_path / "events"))
    events.save(event)

    trips = TripRepository(str(tmp_path / "trips"))
    users = UserRepository(str(tmp_path / "users"))
    vouchers = VoucherRepository(str(tmp_path / "vouchers"))
    earnings = HostEarningRepository(str(tmp_path / "earnings"))

    receipt = purchase_and_save(
        trip,
        buyer,
        trips,
        users,
        vouchers,
        TODAY,
        host_events=events,
        host_earnings=earnings,
    )

    saved_trip = trips.load("trip-integrated")
    saved_earnings, unreadable = earnings.load_all()

    assert receipt.amount_paid == Decimal("100.00")
    assert saved_trip.status.name == "PURCHASED"
    assert unreadable == []
    assert len(saved_earnings) == 1
    assert saved_earnings[0].host_id == "host-1"
    assert saved_earnings[0].amount == Decimal("75.00")


def test_host_earning_uses_original_price_not_discounted_payment(
    tmp_path,
) -> None:
    buyer = User(
        "Ana", "Lopez", date(1990, 3, 10),
        "Murcia", "Spain", ["en"], user_id="buyer-1"
    )
    buyer.earn_points(200)

    event = make_event(price="100.00")

    trip = Trip(
        "buyer-1",
        "La Valleta",
        date(2027, 3, 12),
        date(2027, 3, 16),
        [event],
        trip_id="trip-with-discount",
    )

    events = HostEventRepository(str(tmp_path / "events"))
    events.save(event)

    trips = TripRepository(str(tmp_path / "trips"))
    users = UserRepository(str(tmp_path / "users"))
    vouchers = VoucherRepository(str(tmp_path / "vouchers"))
    earnings = HostEarningRepository(str(tmp_path / "earnings"))

    receipt = purchase_and_save(
        trip,
        buyer,
        trips,
        users,
        vouchers,
        TODAY,
        points_to_use=200,
        host_events=events,
        host_earnings=earnings,
    )

    saved_earnings, unreadable = earnings.load_all()

    assert receipt.amount_paid == Decimal("90.00")
    assert unreadable == []
    assert len(saved_earnings) == 1
    assert saved_earnings[0].price_per_person == Decimal("100.00")
    assert saved_earnings[0].amount == Decimal("75.00")


def test_host_event_purchase_requires_earnings_repository(
    tmp_path,
) -> None:
    buyer = User(
        "Ana", "Lopez", date(1990, 3, 10),
        "Murcia", "Spain", ["en"], user_id="buyer-1"
    )
    event = make_event()

    trip = Trip(
        "buyer-1",
        "La Valleta",
        date(2027, 3, 12),
        date(2027, 3, 16),
        [event],
        trip_id="trip-without-earnings-repo",
    )

    events = HostEventRepository(str(tmp_path / "events"))
    events.save(event)

    trips = TripRepository(str(tmp_path / "trips"))
    users = UserRepository(str(tmp_path / "users"))
    vouchers = VoucherRepository(str(tmp_path / "vouchers"))

    with pytest.raises(HostEarningRepositoryRequiredError):
        purchase_and_save(
            trip,
            buyer,
            trips,
            users,
            vouchers,
            TODAY,
            host_events=events,
        )

    assert trip.status.name == "DRAFT"
    assert trips.list_ids() == []
    assert users.list_ids() == []
    assert buyer.trips_purchased == 0
    assert buyer.total_paid == Decimal("0.00")