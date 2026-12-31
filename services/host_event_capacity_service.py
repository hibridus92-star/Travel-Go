"""Global capacity checks for host event occurrences."""

from models.host_event import HostEvent
from models.trip import Trip, TripStatus
from models.user import User
from repositories.host_event_repository import HostEventRepository
from repositories.trip_repository import TripRepository
from services.age_check_service import check_age_for

from exceptions.errors import (
    ActivityError,
    HostEventCapacityCheckError,
    HostEventCapacityExceededError,
    HostEventCapacityRepositoryRequiredError,
    HostEventHostParticipationError,
    HostEventStorageError,
    TripError,
    TripStorageError,
)


def confirmed_participant_count(
    event_id: str,
    trips: TripRepository,
) -> int:
    """Count seats occupied by confirmed purchases of one occurrence.

    Draft trips never occupy seats. An unreadable trip file prevents a safe
    global count, so the operation fails rather than risking overselling.
    """
    confirmed: int = 0

    for trip_id in trips.list_ids():
        try:
            trip = trips.load(trip_id)
        except (
            ActivityError,
            TripError,
            TripStorageError,
            KeyError,
            TypeError,
            ValueError,
        ) as error:
            raise HostEventCapacityCheckError(
                event_id,
                trip_id,
                str(error),
            ) from None

        if trip.status is not TripStatus.PURCHASED:
            continue

        contains_event: bool = any(
            isinstance(activity, HostEvent)
            and activity.event_id == event_id
            for activity in trip.activities
        )

        if contains_event:
            confirmed += len(trip.participant_ids)

    return confirmed


def check_host_event_capacity_for_trip(
    trip: Trip,
    trips: TripRepository,
    events: HostEventRepository,
    additional_participants: int = 0,
) -> None:
    """Check all host event occurrences in a trip against global confirmed bookings.

    The current trip's participants are counted as a proposed booking, but
    the trip itself is not persisted or marked as purchased by this function.
    """
    if (
        isinstance(additional_participants, bool)
        or not isinstance(additional_participants, int)
        or additional_participants < 0
    ):
        raise ValueError("additional_participants must be a non-negative integer")

    host_events: list[HostEvent] = [
        activity
        for activity in trip.activities
        if isinstance(activity, HostEvent)
    ]

    for event in host_events:
        try:
            canonical_event: HostEvent = events.load(event.event_id)
        except HostEventStorageError as error:
            raise HostEventCapacityCheckError(
                event.event_id,
                trip.trip_id,
                f"the saved event occurrence is unavailable: {error}",
            ) from None

        # A cancelled occurrence cannot be purchased from a draft trip that
        # still contains an older snapshot of the event.
        if canonical_event.is_cancelled:
            raise HostEventCapacityCheckError(
                event.event_id,
                trip.trip_id,
                "the saved host event occurrence has been cancelled and cannot be purchased",
            )

        # The trip must use the exact occurrence data saved in the event
        # repository. This protects its frozen price, capacity and identity.
        if event.to_dict() != canonical_event.to_dict():
            raise HostEventCapacityCheckError(
                event.event_id,
                trip.trip_id,
                "the event data in the trip differs from the saved occurrence",
            )

        confirmed: int = confirmed_participant_count(
            event.event_id,
            trips,
        )
        requested: int = len(trip.participant_ids) + additional_participants

        if confirmed + requested > canonical_event.capacity:
            raise HostEventCapacityExceededError(
                event.event_id,
                canonical_event.capacity,
                confirmed,
                requested,
            )


def add_participant_with_capacity(
    trip: Trip,
    user: User,
    trips: TripRepository,
    events: HostEventRepository,
) -> None:
    """Add a participant after age, self-hosting and global capacity checks.

    A draft does not reserve seats. The check is provisional and is repeated
    when the trip is purchased.
    """
    # Let Trip raise its established errors for locked trips, duplicate users
    # and event hosts before performing the capacity calculation.
    if (
        trip.status is TripStatus.PURCHASED
        or user.user_id in trip.participant_ids
        or any(
            isinstance(activity, HostEvent)
            and activity.host_id == user.user_id
            for activity in trip.activities
        )
    ):
        trip.add_participant(user.user_id)

    for activity in trip.activities:
        check_age_for(activity, user)

    check_host_event_capacity_for_trip(
        trip,
        trips,
        events,
        additional_participants=1,
    )

    # No participant data has changed before all checks have passed.
    trip.add_participant(user.user_id)
