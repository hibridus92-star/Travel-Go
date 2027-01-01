"""Tests for integrating host event occurrences into trips."""

from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from exceptions.errors import (
    ActivityOutsideTripDatesError,
    DuplicateHostEventInTripError,
    HostEventCityMismatchError,
    HostEventHostParticipationError,
)
from models.host_event import HostEvent, HostEventCategory
from models.trip import Trip
from models.user import User
from repositories.host_event_repository import HostEventRepository
from services.trip_planning_service import (
    add_host_event_to_trip,
    available_host_events,
    candidate_participants,
)


START: date = date(2027, 3, 12)
END: date = date(2027, 3, 16)


@pytest.fixture
def events_repo(tmp_path: Path) -> HostEventRepository:
    return HostEventRepository(str(tmp_path / "host_events"))


def make_event(
    event_id: str = "event-1",
    city: str = "Málaga",
    host_id: str = "host-1",
    starts_at: datetime = datetime(2027, 3, 14, 10, 0),
) -> HostEvent:
    """Build an event occurrence for trip integration tests."""
    return HostEvent(
        title=f"Event {event_id}",
        description="A local guided event.",
        city=city,
        country="Spain",
        location="City Centre",
        category=HostEventCategory.GUIDED_CITY_AREA_TOUR,
        price="20.00",
        starts_at=starts_at,
        ends_at=starts_at + timedelta(hours=2),
        host_id=host_id,
        activity_id=event_id,
    )


def make_trip(
    activities: list[HostEvent] | None = None,
    participants: list[str] | None = None,
    destination: str = "Málaga",
) -> Trip:
    """Build a trip covering the test event dates."""
    return Trip(
        owner_id="buyer-1",
        destination=destination,
        start_date=START,
        end_date=END,
        activities=[] if activities is None else activities,
        participant_ids=participants,
        trip_id="trip-1",
    )


def make_user(user_id: str, name: str = "Test") -> User:
    return User(
        name,
        "User",
        date(1990, 1, 1),
        "Madrid",
        "Spain",
        ["es"],
        user_id=user_id,
    )


# --- availability ---------------------------------------------------------


def test_available_host_events_lists_saved_occurrences_for_the_trip(
    events_repo: HostEventRepository,
) -> None:
    first = make_event("event-b", starts_at=datetime(2027, 3, 14, 12, 0))
    second = make_event("event-a", starts_at=datetime(2027, 3, 14, 10, 0))
    events_repo.save(first)
    events_repo.save(second)

    offered = available_host_events(make_trip(), events_repo)

    assert [event.event_id for event in offered] == ["event-a", "event-b"]


def test_available_events_excludes_other_cities(
    events_repo: HostEventRepository,
) -> None:
    events_repo.save(make_event("right-city", city="Málaga"))
    events_repo.save(make_event("other-city", city="Madrid"))

    offered = available_host_events(make_trip(), events_repo)

    assert [event.event_id for event in offered] == ["right-city"]


def test_city_matching_ignores_case_and_outer_spaces(
    events_repo: HostEventRepository,
) -> None:
    events_repo.save(make_event("event-1", city="  MÁLAGA  "))

    offered = available_host_events(
        make_trip(destination="málaga"),
        events_repo,
    )

    assert [event.event_id for event in offered] == ["event-1"]


def test_city_matching_preserves_diacritics(
    events_repo: HostEventRepository,
) -> None:
    events_repo.save(make_event("event-1", city="Málaga"))

    offered = available_host_events(
        make_trip(destination="Malaga"),
        events_repo,
    )

    assert offered == []


def test_available_events_excludes_occurrences_outside_trip_dates(
    events_repo: HostEventRepository,
) -> None:
    events_repo.save(
        make_event(
            "too-early",
            starts_at=datetime(2027, 3, 11, 10, 0),
        )
    )
    events_repo.save(
        make_event(
            "too-late",
            starts_at=datetime(2027, 3, 17, 10, 0),
        )
    )

    assert available_host_events(make_trip(), events_repo) == []


def test_available_events_includes_both_trip_boundary_dates(
    events_repo: HostEventRepository,
) -> None:
    events_repo.save(
        make_event(
            "first-day",
            starts_at=datetime(2027, 3, 12, 10, 0),
        )
    )
    events_repo.save(
        make_event(
            "last-day",
            starts_at=datetime(2027, 3, 16, 10, 0),
        )
    )

    offered = available_host_events(make_trip(), events_repo)

    assert [event.event_id for event in offered] == [
        "first-day",
        "last-day",
    ]


def test_available_events_excludes_events_already_in_the_trip(
    events_repo: HostEventRepository,
) -> None:
    event = make_event()
    events_repo.save(event)

    trip = make_trip(activities=[event])

    assert available_host_events(trip, events_repo) == []


def test_available_events_excludes_events_hosted_by_a_trip_participant(
    events_repo: HostEventRepository,
) -> None:
    event = make_event(host_id="guest-host")
    events_repo.save(event)

    trip = make_trip(participants=["guest-host"])

    assert available_host_events(trip, events_repo) == []


def test_available_events_does_not_change_the_trip(
    events_repo: HostEventRepository,
) -> None:
    event = make_event()
    events_repo.save(event)
    trip = make_trip()

    available_host_events(trip, events_repo)

    assert trip.activities == []
    assert trip.participant_ids == ["buyer-1"]


# --- adding a saved occurrence --------------------------------------------


def test_add_host_event_to_trip_loads_the_saved_occurrence(
    events_repo: HostEventRepository,
) -> None:
    event = make_event()
    events_repo.save(event)
    trip = make_trip()

    added = add_host_event_to_trip(
        trip,
        event.event_id,
        events_repo,
    )

    assert added.event_id == event.event_id
    assert len(trip.activities) == 1
    assert trip.activities[0].to_dict() == event.to_dict()
    assert trip.activities[0] is not event


def test_adding_a_host_event_keeps_it_inside_trip_pricing(
    events_repo: HostEventRepository,
) -> None:
    event = make_event()
    events_repo.save(event)
    trip = make_trip()

    add_host_event_to_trip(trip, event.event_id, events_repo)

    assert trip.price_per_person().as_tuple() == event.price.as_tuple()
    assert trip.total_price() == event.price


def test_adding_an_event_from_another_city_is_rejected(
    events_repo: HostEventRepository,
) -> None:
    event = make_event(city="Madrid")
    events_repo.save(event)
    trip = make_trip()

    with pytest.raises(HostEventCityMismatchError):
        add_host_event_to_trip(trip, event.event_id, events_repo)

    assert trip.activities == []


def test_adding_an_event_outside_trip_dates_is_rejected(
    events_repo: HostEventRepository,
) -> None:
    event = make_event(
        starts_at=datetime(2027, 3, 20, 10, 0)
    )
    events_repo.save(event)
    trip = make_trip()

    with pytest.raises(ActivityOutsideTripDatesError):
        add_host_event_to_trip(trip, event.event_id, events_repo)

    assert trip.activities == []


def test_adding_the_same_occurrence_twice_is_rejected(
    events_repo: HostEventRepository,
) -> None:
    event = make_event()
    events_repo.save(event)
    trip = make_trip()

    add_host_event_to_trip(trip, event.event_id, events_repo)

    with pytest.raises(DuplicateHostEventInTripError):
        add_host_event_to_trip(trip, event.event_id, events_repo)

    assert len(trip.activities) == 1


def test_trip_can_be_serialised_and_reloaded_with_host_events(
    events_repo: HostEventRepository,
) -> None:
    event = make_event()
    events_repo.save(event)
    trip = make_trip()

    add_host_event_to_trip(trip, event.event_id, events_repo)

    loaded = Trip.from_dict(trip.to_dict())

    assert len(loaded.activities) == 1
    assert loaded.activities[0].to_dict() == event.to_dict()


# --- host cannot participate in their own event --------------------------


def test_host_cannot_add_their_own_event_to_their_trip(
    events_repo: HostEventRepository,
) -> None:
    event = make_event(host_id="buyer-1")
    events_repo.save(event)
    trip = make_trip()

    with pytest.raises(HostEventHostParticipationError) as error:
        add_host_event_to_trip(trip, event.event_id, events_repo)

    assert error.value.user_id == "buyer-1"
    assert error.value.event_id == event.event_id
    assert trip.activities == []


def test_host_cannot_be_added_to_a_trip_that_already_contains_their_event() -> None:
    event = make_event(host_id="host-1")
    trip = make_trip(activities=[event])

    with pytest.raises(HostEventHostParticipationError) as error:
        trip.add_participant("host-1")

    assert error.value.user_id == "host-1"
    assert error.value.event_id == event.event_id
    assert trip.participant_ids == ["buyer-1"]


def test_a_trip_owner_cannot_own_a_trip_that_contains_their_event() -> None:
    event = make_event(host_id="host-1")

    with pytest.raises(HostEventHostParticipationError):
        Trip(
            owner_id="host-1",
            destination="Málaga",
            start_date=START,
            end_date=END,
            activities=[event],
            trip_id="invalid-trip",
        )


def test_a_trip_rejects_an_existing_host_participant_when_built() -> None:
    event = make_event(host_id="host-1")

    with pytest.raises(HostEventHostParticipationError):
        make_trip(
            activities=[event],
            participants=["host-1"],
        )


def test_an_event_host_is_not_offered_as_a_candidate_participant() -> None:
    event = make_event(host_id="host-1")
    trip = make_trip(activities=[event])

    host = make_user("host-1", "Host")
    guest = make_user("guest-1", "Guest")

    assert candidate_participants(trip, [host, guest]) == [guest]