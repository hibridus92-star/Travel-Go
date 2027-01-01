"""Trip planning service: starting trips and choosing catalogue or host activities."""

from datetime import date

from exceptions.errors import TripError, TripStorageError
from models.activity import Activity
from models.host_event import HostEvent
from models.trip import Trip
from models.user import User
from repositories.activity_catalog import ActivityCatalog
from repositories.host_event_repository import HostEventRepository
from repositories.trip_repository import TripRepository


def catalog_dates(
    catalog: ActivityCatalog,
    city: str,
) -> tuple[date, date] | None:
    """Return the first and last day with catalogue activities in a city."""
    days: list[date] = [
        activity.starts_at.date()
        for activity in catalog.by_city(city)
    ]

    if not days:
        return None

    return min(days), max(days)


def start_trip(
    owner: User,
    destination: str,
    start_date: date,
    end_date: date,
    trips: TripRepository,
    destination_country: str | None = None,
) -> Trip:
    """Create and save a draft trip, optionally recording its destination country."""
    trip: Trip = Trip(
        owner.user_id,
        destination,
        start_date,
        end_date,
        [],
        destination_country=destination_country,
    )
    trips.save(trip)
    return trip


def available_activities(
    trip: Trip,
    catalog: ActivityCatalog,
) -> list[Activity]:
    """Catalogue activities in the trip destination that fit its dates."""
    already_in_trip: set[str] = {
        activity.activity_id for activity in trip.activities
    }

    fitting: list[Activity] = [
        activity
        for activity in catalog.by_city(trip.destination)
        if trip.fits_dates(activity)
        and activity.activity_id not in already_in_trip
    ]

    return sorted(fitting, key=lambda activity: activity.starts_at)


def available_host_events(
    trip: Trip,
    events: HostEventRepository,
) -> list[HostEvent]:
    """Return active saved host event occurrences that fit this trip.

    Events hosted by an existing participant, already added to the trip,
    in another city or outside the trip dates are not offered. Cancelled
    occurrences remain persisted for history but are not bookable.
    """
    saved_events, _unreadable = events.load_all()

    already_in_trip: set[str] = {
        activity.activity_id for activity in trip.activities
    }
    participants: set[str] = set(trip.participant_ids)

    fitting: list[HostEvent] = [
        event
        for event in saved_events
        if not event.is_cancelled
        and event.event_id not in already_in_trip
        and event.host_id not in participants
        and event.city.strip().casefold()
        == trip.destination.strip().casefold()
        and (
            trip.destination_country is None
            or not event.country.strip()
            or event.country.strip().casefold()
            == trip.destination_country.casefold()
        )
        and trip.fits_dates(event)
    ]

    return sorted(fitting, key=lambda event: event.starts_at)


def add_host_event_to_trip(
    trip: Trip,
    event_id: str,
    events: HostEventRepository,
) -> HostEvent:
    """Add an active saved host event occurrence to a draft trip."""
    event: HostEvent = events.load(event_id)
    if event.is_cancelled:
        raise TripError(
            f"Host event occurrence {event_id!r} has been cancelled and cannot be added."
        )
    trip.add_activity(event)
    return event


def candidate_participants(
    trip: Trip,
    profiles: list[User],
) -> list[User]:
    """Return profiles not already in the trip and not hosting one of its events."""
    already_in_trip: set[str] = set(trip.participant_ids)
    event_hosts: set[str] = {
        activity.host_id
        for activity in trip.activities
        if isinstance(activity, HostEvent)
    }

    return [
        profile
        for profile in profiles
        if profile.user_id not in already_in_trip
        and profile.user_id not in event_hosts
    ]


def find_trips_of(
    user_id: str,
    trips: TripRepository,
) -> tuple[list[Trip], list[str]]:
    """Return trips a user takes part in, soonest first, and unreadable trip IDs."""
    found: list[Trip] = []
    unreadable: list[str] = []

    for trip_id in trips.list_ids():
        try:
            trip: Trip = trips.load(trip_id)
        except (TripError, TripStorageError, KeyError, ValueError):
            unreadable.append(trip_id)
            continue

        if user_id in trip.participant_ids:
            found.append(trip)

    found.sort(
        key=lambda trip: (
            trip.start_date,
            trip.destination.casefold(),
            trip.trip_id,
        )
    )

    return found, unreadable
