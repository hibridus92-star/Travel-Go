"""Tests for optional trip destination country and host-event country matching."""

from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from exceptions.errors import HostEventCountryMismatchError
from models.host_event import HostEvent, HostEventCategory
from models.trip import Trip
from repositories.host_event_repository import HostEventRepository
from services.trip_planning_service import (
    add_host_event_to_trip,
    available_host_events,
)


START: date = date(2027, 3, 12)
END: date = date(2027, 3, 16)


@pytest.fixture
def events_repo(tmp_path: Path) -> HostEventRepository:
    return HostEventRepository(str(tmp_path / "host_events"))


def make_event(
    event_id: str = "event-1",
    country: str = "Spain",
) -> HostEvent:
    return HostEvent(
        title=f"Event {event_id}",
        description="A local guided event.",
        city="Murcia",
        country=country,
        location="City Centre",
        category=HostEventCategory.GUIDED_CITY_AREA_TOUR,
        price="10.00",
        starts_at=datetime(2027, 3, 14, 10, 0),
        ends_at=datetime(2027, 3, 14, 12, 0),
        host_id=f"host-{event_id}",
        activity_id=event_id,
    )


def make_trip(destination_country: str | None = "Spain") -> Trip:
    return Trip(
        owner_id="buyer-1",
        destination="Murcia",
        start_date=START,
        end_date=END,
        activities=[],
        trip_id="trip-1",
        destination_country=destination_country,
    )


def test_destination_country_is_saved_and_restored() -> None:
    trip = make_trip("Spain")

    saved = trip.to_dict()
    restored = Trip.from_dict(saved)

    assert saved["destination_country"] == "Spain"
    assert restored.destination_country == "Spain"


def test_legacy_trip_without_destination_country_remains_compatible() -> None:
    trip = make_trip(None)
    legacy_data = trip.to_dict()
    legacy_data.pop("destination_country", None)

    restored = Trip.from_dict(legacy_data)

    assert restored.destination_country is None
    assert "destination_country" not in restored.to_dict()


def test_available_host_events_excludes_events_from_another_country(
    events_repo: HostEventRepository,
) -> None:
    events_repo.save(make_event("spain", country="Spain"))
    events_repo.save(make_event("france", country="France"))

    offered = available_host_events(make_trip("Spain"), events_repo)

    assert [event.event_id for event in offered] == ["spain"]


def test_country_matching_ignores_case_and_outer_spaces(
    events_repo: HostEventRepository,
) -> None:
    events_repo.save(make_event("spain", country="  sPaIn  "))

    offered = available_host_events(make_trip(" Spain "), events_repo)

    assert [event.event_id for event in offered] == ["spain"]


def test_legacy_trip_without_country_keeps_city_only_matching(
    events_repo: HostEventRepository,
) -> None:
    events_repo.save(make_event("france", country="France"))

    offered = available_host_events(make_trip(None), events_repo)

    assert [event.event_id for event in offered] == ["france"]


def test_adding_event_from_another_country_is_rejected(
    events_repo: HostEventRepository,
) -> None:
    event = make_event("france", country="France")
    events_repo.save(event)
    trip = make_trip("Spain")

    with pytest.raises(HostEventCountryMismatchError):
        add_host_event_to_trip(trip, event.event_id, events_repo)

    assert trip.activities == []


def test_adding_event_is_allowed_when_legacy_trip_has_no_country(
    events_repo: HostEventRepository,
) -> None:
    event = make_event("france", country="France")
    events_repo.save(event)
    trip = make_trip(None)

    added = add_host_event_to_trip(trip, event.event_id, events_repo)

    assert added.event_id == event.event_id
    assert trip.activities == [added]
