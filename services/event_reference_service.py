"""Services for publishing references about completed host event occurrences."""

from datetime import datetime
from hashlib import sha256

from exceptions.errors import (
    DuplicateEventReferenceError,
    EventNotFinishedError,
    EventReferenceNotEligibleError,
    HostProfileRequiredError,
    InvalidEventReferenceError,
)
from models.activity_reference import ActivityReference
from models.host_event import HostEvent
from models.host_profile import HostProfile
from models.host_reference import HostReference
from models.trip import TripStatus
from repositories.event_reference_repository import EventReferenceRepository
from repositories.host_event_repository import HostEventRepository
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository


def _validate_now(value: object) -> datetime:
    """Validate the local time used to publish a reference."""
    if not isinstance(value, datetime):
        raise InvalidEventReferenceError(
            "now", value, "must be a datetime"
        )
    if value.tzinfo is not None:
        raise InvalidEventReferenceError(
            "now", value, "must not have a timezone"
        )
    return value


def _reference_id(
    reference_type: str,
    event_id: str,
    author_id: str,
) -> str:
    """Build a stable ID for one reference type, occurrence and author."""
    source = f"{reference_type}\0{event_id}\0{author_id}".encode("utf-8")
    return f"{reference_type}_{sha256(source).hexdigest()}"


def _load_reference_context(
    trips: TripRepository,
    events: HostEventRepository,
    trip_id: str,
    event_id: str,
    author_id: str,
    now: datetime,
) -> HostEvent:
    """Validate the purchase, participant, event and completion requirements."""
    trip = trips.load(trip_id)

    if trip.status is not TripStatus.PURCHASED:
        raise EventReferenceNotEligibleError(
            author_id, event_id, "the trip has not been purchased"
        )

    trip_event = next(
        (
            activity
            for activity in trip.activities
            if isinstance(activity, HostEvent)
            and activity.event_id == event_id
        ),
        None,
    )

    if trip_event is None:
        raise EventReferenceNotEligibleError(
            author_id, event_id, "the event is not included in this trip"
        )

    event = events.load(event_id)

    if trip_event.to_dict() != event.to_dict():
        raise EventReferenceNotEligibleError(
            author_id, event_id, "the trip event does not match the saved occurrence"
        )

    if author_id == event.host_id:
        raise EventReferenceNotEligibleError(
            author_id, event_id, "a host cannot reference their own event"
        )

    if author_id not in trip.participant_ids:
        raise EventReferenceNotEligibleError(
            author_id, event_id, "the author was not a participant in the purchased trip"
        )

    if now < event.ends_at:
        raise EventNotFinishedError(event_id, event.ends_at, now)

    return event


def _check_duplicate(
    references: EventReferenceRepository,
    event_id: str,
    author_id: str,
    reference_type: type,
    reference_label: str,
) -> None:
    """Prevent a participant publishing the same reference type twice."""
    for reference in references.list_for_event(event_id):
        if (
            isinstance(reference, reference_type)
            and reference.author_id == author_id
        ):
            raise DuplicateEventReferenceError(
                event_id, author_id, reference_label
            )


def publish_activity_reference(
    trips: TripRepository,
    events: HostEventRepository,
    references: EventReferenceRepository,
    trip_id: str,
    event_id: str,
    author_id: str,
    stars: int,
    opinion: str,
    now: datetime,
) -> ActivityReference:
    """Publish one participant's activity rating after the event has finished."""
    published_at = _validate_now(now)

    event = _load_reference_context(
        trips, events, trip_id, event_id, author_id, published_at
    )

    _check_duplicate(
        references,
        event_id,
        author_id,
        ActivityReference,
        "activity",
    )

    reference = ActivityReference(
        reference_id=_reference_id("activity_ref", event_id, author_id),
        trip_id=trip_id,
        event_id=event_id,
        author_id=author_id,
        stars=stars,
        opinion=opinion,
        published_at=published_at,
    )

    references.save(reference)
    return reference


def publish_host_reference(
    trips: TripRepository,
    events: HostEventRepository,
    references: EventReferenceRepository,
    users: UserRepository,
    trip_id: str,
    event_id: str,
    author_id: str,
    is_positive: bool,
    opinion: str,
    now: datetime,
) -> HostReference:
    """Publish one participant's host reference and update the host counters."""
    published_at = _validate_now(now)

    event = _load_reference_context(
        trips, events, trip_id, event_id, author_id, published_at
    )

    _check_duplicate(
        references,
        event_id,
        author_id,
        HostReference,
        "host",
    )

    host_user = users.load(event.host_id)
    profile: HostProfile | None = host_user.host_profile

    if profile is None:
        raise HostProfileRequiredError(event.host_id)

    reference = HostReference(
        reference_id=_reference_id("host_ref", event_id, author_id),
        trip_id=trip_id,
        event_id=event_id,
        author_id=author_id,
        host_id=event.host_id,
        is_positive=is_positive,
        opinion=opinion,
        published_at=published_at,
    )

    # Persist the reference before updating the profile counters.
    # A duplicate submission is rejected before reaching this point.
    references.save(reference)

    if is_positive:
        profile.record_positive_reference()
    else:
        profile.record_negative_reference()

    users.save(host_user)
    return reference