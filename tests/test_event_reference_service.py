"""Tests for publishing participant activity and host references."""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from exceptions.errors import (
    DuplicateEventReferenceError,
    EventNotFinishedError,
    EventReferenceNotEligibleError,
    HostProfileRequiredError,
    InvalidEventReferenceError,
)
from models.activity_reference import ActivityReference
from models.host_event import HostEvent, HostEventCategory
from models.host_profile import HostProfile
from models.host_reference import HostReference
from models.trip import Trip
from models.user import User
from repositories.event_reference_repository import EventReferenceRepository
from repositories.host_event_repository import HostEventRepository
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from services.event_reference_service import (
    publish_activity_reference,
    publish_host_reference,
)
from services.purchase_service import purchase_trip

TODAY = date(2027, 3, 14)
NOW = datetime(2027, 3, 14, 14, 0)


def make_event(ends_at: datetime | None = None) -> HostEvent:
    end = (
        datetime(2027, 3, 14, 12, 0)
        if ends_at is None
        else ends_at
    )

    return HostEvent(
        title="Historic guided walk",
        description="A guided tour around the historic centre.",
        city="La Valleta",
        country="Spain",
        location="Central Square",
        category=HostEventCategory.GUIDED_CITY_AREA_TOUR,
        price=Decimal("20.00"),
        starts_at=end - timedelta(hours=2),
        ends_at=end,
        host_id="host-1",
        activity_id="event-1",
    )


def make_user(user_id: str) -> User:
    return User(
        name="Ana",
        surname="Lopez",
        birth_date=date(1990, 3, 10),
        city="Murcia",
        country="Spain",
        languages=["es", "en"],
        user_id=user_id,
        registered_on=date(2026, 1, 1),
    )


def make_context(
    tmp_path,
    event_end: datetime | None = None,
    with_host_profile: bool = True,
    positive_count: int = 0,
    negative_count: int = 0,
):
    """Create repositories, users, event and a confirmed trip."""
    trips = TripRepository(str(tmp_path / "trips"))
    events = HostEventRepository(str(tmp_path / "events"))
    references = EventReferenceRepository(str(tmp_path / "references"))
    users = UserRepository(str(tmp_path / "users"))

    buyer = make_user("buyer-1")
    host = make_user("host-1")

    if with_host_profile:
        host.attach_host_profile(
            HostProfile(
                user_id="host-1",
                public_name="Ana Lopez",
                nickname="AnaTravels",
                city="La Valleta",
                country="Spain",
                languages=["es", "en"],
                positive_reference_count=positive_count,
                negative_reference_count=negative_count,
            )
        )

    event = make_event(event_end)
    events.save(event)

    trip = Trip(
        owner_id="buyer-1",
        destination="La Valleta",
        start_date=date(2027, 3, 12),
        end_date=date(2027, 3, 16),
        activities=[event],
        participant_ids=["guest-1"],
        trip_id="trip-1",
    )

    purchase_trip(
        trip,
        buyer,
        TODAY,
        trips=trips,
        host_events=events,
    )
    trips.save(trip)

    users.save(buyer)
    users.save(host)

    return trips, events, references, users, trip, event


# --- activity references -------------------------------------------------


def test_publishes_an_activity_reference_after_a_completed_purchase(
    tmp_path,
) -> None:
    trips, events, references, users, trip, event = make_context(tmp_path)

    reference = publish_activity_reference(
        trips,
        events,
        references,
        trip.trip_id,
        event.event_id,
        "buyer-1",
        5,
        "Excellent guided tour.",
        NOW,
    )

    assert isinstance(reference, ActivityReference)
    assert reference.stars == 5
    assert reference.author_id == "buyer-1"
    assert reference.event_id == event.event_id
    assert references.load(reference.reference_id) == reference


def test_another_participant_can_publish_an_activity_reference(
    tmp_path,
) -> None:
    trips, events, references, users, trip, event = make_context(tmp_path)

    reference = publish_activity_reference(
        trips,
        events,
        references,
        trip.trip_id,
        event.event_id,
        "guest-1",
        4,
        "Very enjoyable.",
        NOW,
    )

    assert reference.author_id == "guest-1"
    assert reference.stars == 4


def test_activity_reference_requires_a_purchased_trip(tmp_path) -> None:
    trips, events, references, users, trip, event = make_context(tmp_path)

    draft = Trip(
        "buyer-1",
        "La Valleta",
        date(2027, 3, 12),
        date(2027, 3, 16),
        [event],
        trip_id="draft-trip",
    )
    trips.save(draft)

    with pytest.raises(EventReferenceNotEligibleError):
        publish_activity_reference(
            trips,
            events,
            references,
            draft.trip_id,
            event.event_id,
            "buyer-1",
            5,
            "Excellent.",
            NOW,
        )

    assert references.list_ids() == []


def test_activity_reference_requires_the_author_to_be_a_participant(
    tmp_path,
) -> None:
    trips, events, references, users, trip, event = make_context(tmp_path)

    with pytest.raises(EventReferenceNotEligibleError):
        publish_activity_reference(
            trips,
            events,
            references,
            trip.trip_id,
            event.event_id,
            "outsider",
            5,
            "Excellent.",
            NOW,
        )

    assert references.list_ids() == []


def test_activity_reference_is_rejected_before_the_event_finishes(
    tmp_path,
) -> None:
    trips, events, references, users, trip, event = make_context(
        tmp_path,
        event_end=datetime(2027, 3, 14, 15, 0),
    )

    with pytest.raises(EventNotFinishedError):
        publish_activity_reference(
            trips,
            events,
            references,
            trip.trip_id,
            event.event_id,
            "buyer-1",
            5,
            "Excellent.",
            NOW,
        )

    assert references.list_ids() == []


def test_activity_reference_cannot_be_published_twice(
    tmp_path,
) -> None:
    trips, events, references, users, trip, event = make_context(tmp_path)

    publish_activity_reference(
        trips, events, references,
        trip.trip_id, event.event_id,
        "buyer-1", 5, "Excellent.", NOW,
    )

    with pytest.raises(DuplicateEventReferenceError):
        publish_activity_reference(
            trips, events, references,
            trip.trip_id, event.event_id,
            "buyer-1", 4, "A second opinion.", NOW,
        )

    assert len(references.list_for_event(event.event_id)) == 1


def test_activity_reference_is_unique_per_occurrence_not_per_trip(
    tmp_path,
) -> None:
    trips, events, references, users, trip, event = make_context(tmp_path)

    publish_activity_reference(
        trips, events, references,
        trip.trip_id, event.event_id,
        "buyer-1", 5, "Excellent.", NOW,
    )

    another_trip = Trip(
        "buyer-1",
        "La Valleta",
        date(2027, 3, 12),
        date(2027, 3, 16),
        [event],
        trip_id="trip-2",
    )
    another_trip.mark_purchased(Decimal("20.00"))
    trips.save(another_trip)

    with pytest.raises(DuplicateEventReferenceError):
        publish_activity_reference(
            trips, events, references,
            another_trip.trip_id, event.event_id,
            "buyer-1", 3, "Another attempt.", NOW,
        )


# --- host references -----------------------------------------------------


def test_publishes_a_positive_host_reference_and_updates_the_counter(
    tmp_path,
) -> None:
    trips, events, references, users, trip, event = make_context(
        tmp_path, positive_count=9
    )

    reference = publish_host_reference(
        trips,
        events,
        references,
        users,
        trip.trip_id,
        event.event_id,
        "buyer-1",
        True,
        "The host was excellent.",
        NOW,
    )

    saved_host = users.load("host-1")

    assert isinstance(reference, HostReference)
    assert reference.is_positive is True
    assert reference.host_id == "host-1"
    assert saved_host.host_profile.positive_reference_count == 10
    assert saved_host.host_profile.stars == 1


def test_publishes_a_negative_host_reference_and_updates_the_counter(
    tmp_path,
) -> None:
    trips, events, references, users, trip, event = make_context(
        tmp_path, negative_count=4
    )

    reference = publish_host_reference(
        trips,
        events,
        references,
        users,
        trip.trip_id,
        event.event_id,
        "buyer-1",
        False,
        "The host was poorly prepared.",
        NOW,
    )

    saved_host = users.load("host-1")

    assert reference.is_positive is False
    assert saved_host.host_profile.negative_reference_count == 5
    assert saved_host.host_profile.stars == 0


def test_host_reference_cannot_be_published_twice_or_counted_twice(
    tmp_path,
) -> None:
    trips, events, references, users, trip, event = make_context(tmp_path)

    publish_host_reference(
        trips, events, references, users,
        trip.trip_id, event.event_id,
        "buyer-1", True, "Excellent host.", NOW,
    )

    with pytest.raises(DuplicateEventReferenceError):
        publish_host_reference(
            trips, events, references, users,
            trip.trip_id, event.event_id,
            "buyer-1", False, "A second opinion.", NOW,
        )

    saved_host = users.load("host-1")

    assert saved_host.host_profile.positive_reference_count == 1
    assert saved_host.host_profile.negative_reference_count == 0


def test_host_reference_requires_a_host_profile(tmp_path) -> None:
    trips, events, references, users, trip, event = make_context(
        tmp_path, with_host_profile=False
    )

    with pytest.raises(HostProfileRequiredError):
        publish_host_reference(
            trips,
            events,
            references,
            users,
            trip.trip_id,
            event.event_id,
            "buyer-1",
            True,
            "Excellent host.",
            NOW,
        )

    assert references.list_ids() == []


def test_host_and_activity_references_are_independent(tmp_path) -> None:
    trips, events, references, users, trip, event = make_context(tmp_path)

    activity_reference = publish_activity_reference(
        trips, events, references,
        trip.trip_id, event.event_id,
        "buyer-1", 5, "Excellent.", NOW,
    )
    host_reference = publish_host_reference(
        trips, events, references, users,
        trip.trip_id, event.event_id,
        "buyer-1", True, "Excellent host.", NOW,
    )

    assert activity_reference.reference_id != host_reference.reference_id
    assert len(references.list_for_event(event.event_id)) == 2


# --- validation and privacy ----------------------------------------------


def test_reference_public_data_does_not_expose_author_identity(
    tmp_path,
) -> None:
    trips, events, references, users, trip, event = make_context(tmp_path)

    publish_activity_reference(
        trips, events, references,
        trip.trip_id, event.event_id,
        "buyer-1", 5, "Excellent.", NOW,
    )
    publish_host_reference(
        trips, events, references, users,
        trip.trip_id, event.event_id,
        "buyer-1", True, "Excellent host.", NOW,
    )

    public_activity = references.public_for_event(event.event_id)
    public_host = references.public_for_host("host-1")

    for reference in public_activity + public_host:
        assert "author_id" not in reference
        assert "trip_id" not in reference


def test_reference_publication_rejects_timezone_aware_now(
    tmp_path,
) -> None:
    trips, events, references, users, trip, event = make_context(tmp_path)
    aware_now = datetime(2027, 3, 14, 14, 0).astimezone()

    with pytest.raises(InvalidEventReferenceError):
        publish_activity_reference(
            trips,
            events,
            references,
            trip.trip_id,
            event.event_id,
            "buyer-1",
            5,
            "Excellent.",
            aware_now,
        )

    assert references.list_ids() == []