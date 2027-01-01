"""Tests for independently cancelling host event occurrences."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from exceptions.errors import (
    HostEventCapacityCheckError,
    InvalidHostEventFieldError,
)
from models.host_event import HostEvent, HostEventCategory
from models.host_profile import HostProfile
from models.trip import Trip
from models.user import User
from repositories.host_event_repository import HostEventRepository
from repositories.trip_repository import TripRepository
from services.host_event_capacity_service import check_host_event_capacity_for_trip
from services.host_event_service import cancel_host_event_occurrence
from services.purchase_service import purchase_trip
from services.trip_planning_service import available_host_events


TODAY: date = date(2026, 12, 31)
BEFORE_START: datetime = datetime(2027, 3, 14, 9, 0)


def make_host(user_id: str = "host-1") -> User:
    """Build a host with an existing profile; cancellation does not require eligibility."""
    host = User(
        name="Ana",
        surname="Lopez",
        birth_date=date(1990, 3, 10),
        city="Murcia",
        country="Spain",
        languages=["es", "en"],
        user_id=user_id,
        registered_on=date(2026, 1, 1),
    )
    host.attach_host_profile(
        HostProfile(
            user_id=user_id,
            public_name="Ana Lopez",
            nickname="AnaTravels",
            city="La Valleta",
            country="Spain",
            languages=["es", "en"],
        )
    )
    return host


def make_event(
    event_id: str = "event-1",
    starts_at: datetime = datetime(2027, 3, 14, 10, 0),
    host_id: str = "host-1",
) -> HostEvent:
    return HostEvent(
        title="Historic guided walk",
        description="A guided tour around the historic centre.",
        city="La Valleta",
        country="Spain",
        location="Central Square",
        category=HostEventCategory.GUIDED_CITY_AREA_TOUR,
        price=Decimal("10.00"),
        starts_at=starts_at,
        ends_at=starts_at + timedelta(hours=2),
        host_id=host_id,
        activity_id=event_id,
    )


def make_purchased_trip(
    trips: TripRepository,
    events: HostEventRepository,
    event: HostEvent,
) -> Trip:
    buyer = User(
        name="Bea",
        surname="Buyer",
        birth_date=date(1990, 3, 10),
        city="Murcia",
        country="Spain",
        languages=["es", "en"],
        user_id="buyer-1",
        registered_on=date(2026, 1, 1),
    )
    trip = Trip(
        owner_id=buyer.user_id,
        destination="La Valleta",
        start_date=date(2027, 3, 12),
        end_date=date(2027, 3, 16),
        activities=[event],
        participant_ids=[],
        trip_id="purchased-trip-1",
    )
    purchase_trip(
        trip,
        buyer,
        TODAY,
        trips=trips,
        host_events=events,
    )
    trips.save(trip)
    return trip


def test_cancels_one_occurrence_and_persists_its_timestamp(
    tmp_path: Path,
) -> None:
    events = HostEventRepository(str(tmp_path / "events"))
    trips = TripRepository(str(tmp_path / "trips"))
    host = make_host()
    event = make_event()
    events.save(event)

    cancelled = cancel_host_event_occurrence(
        events,
        trips,
        host,
        event.event_id,
        BEFORE_START,
    )

    saved = events.load(event.event_id)
    assert cancelled.is_cancelled is True
    assert cancelled.cancelled_at == BEFORE_START
    assert saved.is_cancelled is True
    assert saved.cancelled_at == BEFORE_START
    assert saved.event_id == event.event_id


def test_cancelling_one_occurrence_does_not_change_other_occurrences(
    tmp_path: Path,
) -> None:
    events = HostEventRepository(str(tmp_path / "events"))
    trips = TripRepository(str(tmp_path / "trips"))
    host = make_host()
    first = make_event("event-1")
    second = make_event(
        "event-2",
        starts_at=datetime(2027, 3, 21, 10, 0),
    )
    events.save(first)
    events.save(second)

    cancel_host_event_occurrence(
        events,
        trips,
        host,
        first.event_id,
        BEFORE_START,
    )

    assert events.load(first.event_id).is_cancelled is True
    assert events.load(second.event_id).is_cancelled is False
    assert events.load(second.event_id).cancelled_at is None


def test_only_the_event_host_can_cancel_an_occurrence(
    tmp_path: Path,
) -> None:
    events = HostEventRepository(str(tmp_path / "events"))
    trips = TripRepository(str(tmp_path / "trips"))
    event = make_event()
    events.save(event)

    with pytest.raises(InvalidHostEventFieldError, match="only the host"):
        cancel_host_event_occurrence(
            events,
            trips,
            make_host("another-host"),
            event.event_id,
            BEFORE_START,
        )

    assert events.load(event.event_id).is_cancelled is False


def test_an_occurrence_cannot_be_cancelled_after_it_has_started(
    tmp_path: Path,
) -> None:
    events = HostEventRepository(str(tmp_path / "events"))
    trips = TripRepository(str(tmp_path / "trips"))
    event = make_event()
    events.save(event)

    with pytest.raises(InvalidHostEventFieldError, match="before it starts"):
        cancel_host_event_occurrence(
            events,
            trips,
            make_host(),
            event.event_id,
            datetime(2027, 3, 14, 10, 0),
        )

    assert events.load(event.event_id).is_cancelled is False


def test_an_occurrence_with_confirmed_purchases_cannot_be_cancelled(
    tmp_path: Path,
) -> None:
    events = HostEventRepository(str(tmp_path / "events"))
    trips = TripRepository(str(tmp_path / "trips"))
    event = make_event()
    events.save(event)
    make_purchased_trip(trips, events, event)

    with pytest.raises(InvalidHostEventFieldError, match="confirmed purchases"):
        cancel_host_event_occurrence(
            events,
            trips,
            make_host(),
            event.event_id,
            BEFORE_START,
        )

    assert events.load(event.event_id).is_cancelled is False


def test_draft_trips_do_not_prevent_cancellation_but_cannot_buy_it_afterward(
    tmp_path: Path,
) -> None:
    events = HostEventRepository(str(tmp_path / "events"))
    trips = TripRepository(str(tmp_path / "trips"))
    event = make_event()
    events.save(event)

    draft = Trip(
        owner_id="buyer-1",
        destination="La Valleta",
        start_date=date(2027, 3, 12),
        end_date=date(2027, 3, 16),
        activities=[event],
        trip_id="draft-trip-1",
    )
    trips.save(draft)

    cancel_host_event_occurrence(
        events,
        trips,
        make_host(),
        event.event_id,
        BEFORE_START,
    )

    with pytest.raises(HostEventCapacityCheckError, match="cancelled"):
        check_host_event_capacity_for_trip(draft, trips, events)


def test_cancelled_occurrences_are_not_offered_to_new_trips(
    tmp_path: Path,
) -> None:
    events = HostEventRepository(str(tmp_path / "events"))
    trips = TripRepository(str(tmp_path / "trips"))
    event = make_event()
    events.save(event)

    cancel_host_event_occurrence(
        events,
        trips,
        make_host(),
        event.event_id,
        BEFORE_START,
    )

    draft = Trip(
        owner_id="buyer-1",
        destination="La Valleta",
        start_date=date(2027, 3, 12),
        end_date=date(2027, 3, 16),
        activities=[],
        trip_id="draft-trip-2",
    )

    assert available_host_events(draft, events) == []


def test_legacy_event_data_without_cancellation_field_remains_active() -> None:
    event = make_event()
    legacy_data = event.to_dict()
    legacy_data.pop("cancelled_at", None)

    restored = HostEvent.to_activity(legacy_data)

    assert restored.is_cancelled is False
    assert restored.cancelled_at is None
