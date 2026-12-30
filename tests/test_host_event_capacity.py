"""Tests for global host event capacity and confirmed reservations."""

from datetime import date, datetime
from pathlib import Path

import pytest

from exceptions.errors import (
    HostEventCapacityCheckError,
    HostEventCapacityExceededError,
    HostEventCapacityRepositoryRequiredError,
)
from models.host_event import HostEvent, HostEventCategory
from models.trip import Trip, TripStatus
from models.user import User
from repositories.host_event_repository import HostEventRepository
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository
from services.host_event_capacity_service import (
    add_participant_with_capacity,
    check_host_event_capacity_for_trip,
    confirmed_participant_count,
)
from services.purchase_service import purchase_and_save, purchase_trip


TODAY: date = date(2026, 12, 30)
START: datetime = datetime(2027, 3, 14, 10, 0)
END: datetime = datetime(2027, 3, 14, 12, 0)


@pytest.fixture
def events_repo(tmp_path: Path) -> HostEventRepository:
    return HostEventRepository(str(tmp_path / "host_events"))


@pytest.fixture
def trips_repo(tmp_path: Path) -> TripRepository:
    return TripRepository(str(tmp_path / "trips"))


@pytest.fixture
def users_repo(tmp_path: Path) -> UserRepository:
    return UserRepository(str(tmp_path / "users"))


@pytest.fixture
def vouchers_repo(tmp_path: Path) -> VoucherRepository:
    return VoucherRepository(str(tmp_path / "vouchers"))


def make_event(
    event_id: str = "event-1",
    capacity: int = 15,
    host_id: str = "host-1",
) -> HostEvent:
    """Build an independently identifiable host event occurrence."""
    return HostEvent(
        title="Historic Murcia Walk",
        description="A guided visit around Murcia.",
        city="Murcia",
        country="Spain",
        location="Main Square",
        category=HostEventCategory.GUIDED_CITY_AREA_TOUR,
        price="20.00",
        starts_at=START,
        ends_at=END,
        host_id=host_id,
        activity_id=event_id,
        _capacity=capacity,
    )


def make_buyer(user_id: str = "buyer-1") -> User:
    return User(
        "Ana",
        "Lopez",
        date(1990, 3, 10),
        "Madrid",
        "Spain",
        ["es", "en"],
        user_id=user_id,
        registered_on=date(2026, 1, 1),
    )


def make_trip(
    event: HostEvent,
    trip_id: str = "trip-current",
    owner_id: str = "buyer-1",
    other_participants: list[str] | None = None,
) -> Trip:
    """Build a trip containing the given host event occurrence."""
    participant_ids = (
        [owner_id]
        if other_participants is None
        else [owner_id, *other_participants]
    )

    return Trip(
        owner_id=owner_id,
        destination=event.city,
        start_date=START.date(),
        end_date=END.date(),
        activities=[event],
        participant_ids=participant_ids,
        trip_id=trip_id,
    )


def make_purchased_trip(
    event: HostEvent,
    trips: TripRepository,
    trip_id: str,
    participant_count: int,
) -> Trip:
    """Create and persist a confirmed purchase with the requested seat count."""
    owner_id = f"buyer-{trip_id}"
    others = [
        f"guest-{trip_id}-{number}"
        for number in range(1, participant_count)
    ]

    trip = make_trip(
        event,
        trip_id=trip_id,
        owner_id=owner_id,
        other_participants=others,
    )
    trip.mark_purchased(trip.total_price())
    trips.save(trip)

    return trip


# --- confirmed seat counting ---------------------------------------------


def test_a_new_event_has_no_confirmed_seats(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    event = make_event()
    events_repo.save(event)

    assert confirmed_participant_count(event.event_id, trips_repo) == 0


def test_draft_trips_do_not_occupy_event_seats(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    event = make_event()
    events_repo.save(event)

    draft = make_trip(
        event,
        trip_id="draft-trip",
        other_participants=["guest-1", "guest-2"],
    )
    trips_repo.save(draft)

    assert draft.status is TripStatus.DRAFT
    assert confirmed_participant_count(event.event_id, trips_repo) == 0


def test_only_purchased_trips_count_as_confirmed_reservations(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    event = make_event()
    events_repo.save(event)

    make_purchased_trip(event, trips_repo, "booked", 3)

    draft = make_trip(
        event,
        trip_id="draft",
        other_participants=["guest-1", "guest-2"],
    )
    trips_repo.save(draft)

    assert confirmed_participant_count(event.event_id, trips_repo) == 3


def test_confirmed_seats_are_aggregated_across_multiple_trips(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    event = make_event()
    events_repo.save(event)

    make_purchased_trip(event, trips_repo, "booked-a", 4)
    make_purchased_trip(event, trips_repo, "booked-b", 3)

    assert confirmed_participant_count(event.event_id, trips_repo) == 7


def test_bookings_for_another_occurrence_do_not_use_this_capacity(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    first = make_event("event-first", capacity=2)
    second = make_event("event-second", capacity=2)

    events_repo.save(first)
    events_repo.save(second)

    make_purchased_trip(first, trips_repo, "booked-first", 2)

    assert confirmed_participant_count(second.event_id, trips_repo) == 0


# --- adding a participant -------------------------------------------------


def test_adding_a_participant_is_allowed_when_one_seat_remains(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    event = make_event(capacity=3)
    events_repo.save(event)

    make_purchased_trip(event, trips_repo, "already-booked", 1)

    draft = make_trip(event)
    guest = make_buyer("guest-new")

    add_participant_with_capacity(
        draft,
        guest,
        trips_repo,
        events_repo,
    )

    assert draft.participant_ids == ["buyer-1", "guest-new"]


def test_adding_a_participant_is_rejected_when_it_would_exceed_capacity(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    event = make_event(capacity=3)
    events_repo.save(event)

    make_purchased_trip(event, trips_repo, "already-booked", 2)

    draft = make_trip(event)
    guest = make_buyer("guest-new")

    before = draft.participant_ids

    with pytest.raises(HostEventCapacityExceededError) as error:
        add_participant_with_capacity(
            draft,
            guest,
            trips_repo,
            events_repo,
        )

    assert error.value.event_id == event.event_id
    assert error.value.capacity == 3
    assert error.value.confirmed_participants == 2
    assert error.value.requested_participants == 2
    assert draft.participant_ids == before


def test_draft_trip_participants_are_checked_provisionally_but_not_reserved(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    event = make_event(capacity=2)
    events_repo.save(event)

    other_draft = make_trip(
        event,
        trip_id="other-draft",
        owner_id="other-owner",
        other_participants=["other-guest"],
    )
    trips_repo.save(other_draft)

    current_draft = make_trip(event)

    add_participant_with_capacity(
        current_draft,
        make_buyer("new-guest"),
        trips_repo,
        events_repo,
    )

    assert current_draft.participant_ids == [
        "buyer-1",
        "new-guest",
    ]
    assert confirmed_participant_count(event.event_id, trips_repo) == 0


def test_failed_participant_addition_does_not_change_the_draft(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    event = make_event(capacity=1)
    events_repo.save(event)

    make_purchased_trip(event, trips_repo, "full-event", 1)

    draft = make_trip(event)
    before = draft.participant_ids

    with pytest.raises(HostEventCapacityExceededError):
        add_participant_with_capacity(
            draft,
            make_buyer("guest-new"),
            trips_repo,
            events_repo,
        )

    assert draft.participant_ids == before


# --- capacity validation before purchase ---------------------------------


def test_purchase_is_allowed_when_it_fills_the_last_available_seat(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    event = make_event(capacity=2)
    events_repo.save(event)

    make_purchased_trip(event, trips_repo, "already-booked", 1)

    buyer = make_buyer()
    trip = make_trip(event)

    receipt = purchase_trip(
        trip,
        buyer,
        TODAY,
        trips=trips_repo,
        host_events=events_repo,
    )

    assert trip.status is TripStatus.PURCHASED
    assert receipt.trip_id == trip.trip_id
    assert confirmed_participant_count(event.event_id, trips_repo) == 1


def test_purchase_is_rejected_when_global_capacity_is_exceeded(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    event = make_event(capacity=2)
    events_repo.save(event)

    make_purchased_trip(event, trips_repo, "already-full", 2)

    buyer = make_buyer()
    trip = make_trip(event)

    before = (
        trip.status,
        trip.payment,
        buyer.travel_points,
        buyer.trips_purchased,
        buyer.total_paid,
    )

    with pytest.raises(HostEventCapacityExceededError):
        purchase_trip(
            trip,
            buyer,
            TODAY,
            trips=trips_repo,
            host_events=events_repo,
        )

    after = (
        trip.status,
        trip.payment,
        buyer.travel_points,
        buyer.trips_purchased,
        buyer.total_paid,
    )

    assert after == before


def test_purchase_rechecks_capacity_after_a_draft_was_created(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    event = make_event(capacity=2)
    events_repo.save(event)

    draft = make_trip(event)
    trips_repo.save(draft)

    # Another trip confirms both seats after the first draft was created.
    make_purchased_trip(event, trips_repo, "late-booking", 2)

    with pytest.raises(HostEventCapacityExceededError):
        purchase_trip(
            draft,
            make_buyer(),
            TODAY,
            trips=trips_repo,
            host_events=events_repo,
        )

    assert draft.status is TripStatus.DRAFT


def test_event_purchase_requires_both_repositories(
) -> None:
    event = make_event()
    trip = make_trip(event)

    with pytest.raises(HostEventCapacityRepositoryRequiredError):
        purchase_trip(
            trip,
            make_buyer(),
            TODAY,
        )


def test_a_trip_without_host_events_does_not_require_new_repositories(
    trips_repo: TripRepository,
    events_repo: HostEventRepository,
) -> None:
    from models.activity import GuideTour

    activity = GuideTour(
        "Historic Walk",
        "Murcia",
        "Main Square",
        "20.00",
        START,
        False,
    )
    trip = Trip(
        "buyer-1",
        "Murcia",
        START.date(),
        END.date(),
        [activity],
        trip_id="ordinary-trip",
    )

    receipt = purchase_trip(
        trip,
        make_buyer(),
        TODAY,
    )

    assert receipt.trip_id == "ordinary-trip"
    assert trip.status is TripStatus.PURCHASED


# --- purchase_and_save ----------------------------------------------------


def test_purchase_and_save_checks_capacity_before_saving_anything(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
    users_repo: UserRepository,
    vouchers_repo: VoucherRepository,
) -> None:
    event = make_event(capacity=1)
    events_repo.save(event)

    make_purchased_trip(event, trips_repo, "already-full", 1)

    buyer = make_buyer()
    trip = make_trip(event)

    with pytest.raises(HostEventCapacityExceededError):
        purchase_and_save(
            trip,
            buyer,
            trips_repo,
            users_repo,
            vouchers_repo,
            TODAY,
            host_events=events_repo,
        )

    assert trip.status is TripStatus.DRAFT
    assert users_repo.list_ids() == []
    assert trips_repo.list_ids() == ["already-full"]
    assert vouchers_repo.list_codes() == []


# --- fail-safe checks -----------------------------------------------------


def test_modified_event_data_is_rejected_before_purchase(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    event = make_event()
    events_repo.save(event)

    trip_event = make_event()
    trip_event.price = "25.00"
    trip = make_trip(trip_event)

    with pytest.raises(HostEventCapacityCheckError):
        purchase_trip(
            trip,
            make_buyer(),
            TODAY,
            trips=trips_repo,
            host_events=events_repo,
        )

    assert trip.status is TripStatus.DRAFT


def test_an_event_missing_from_its_repository_is_rejected(
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    trip = make_trip(make_event())

    with pytest.raises(HostEventCapacityCheckError):
        purchase_trip(
            trip,
            make_buyer(),
            TODAY,
            trips=trips_repo,
            host_events=events_repo,
        )

    assert trip.status is TripStatus.DRAFT


def test_an_unreadable_trip_prevents_an_unsafe_capacity_check(
    tmp_path: Path,
    events_repo: HostEventRepository,
    trips_repo: TripRepository,
) -> None:
    event = make_event()
    events_repo.save(event)

    trips_folder = tmp_path / "trips"
    trips_folder.mkdir(parents=True, exist_ok=True)
    (trips_folder / "broken.json").write_text(
        "{ not valid json",
        encoding="utf-8",
    )

    trip = make_trip(event)

    with pytest.raises(HostEventCapacityCheckError) as error:
        check_host_event_capacity_for_trip(
            trip,
            trips_repo,
            events_repo,
        )

    assert error.value.event_id == event.event_id
    assert error.value.trip_id == "broken"
    assert trip.status is TripStatus.DRAFT