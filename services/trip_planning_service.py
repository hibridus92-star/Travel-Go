"""Trip planning service: starting a trip, choosing its activities and finding a user's trips."""
from datetime import date

from exceptions.errors import TripError, TripStorageError
from models.activity import Activity
from models.trip import Trip
from models.user import User
from repositories.activity_catalog import ActivityCatalog
from repositories.trip_repository import TripRepository


def catalog_dates(catalog: ActivityCatalog, city: str) -> tuple[date, date] | None:
    """Return the first and last day with catalogue activities in a city, or None if there are none."""
    days: list[date] = [activity.starts_at.date() for activity in catalog.by_city(city)]
    if not days:
        return None
    return min(days), max(days)


def start_trip(owner: User, destination: str, start_date: date, end_date: date,
               trips: TripRepository) -> Trip:
    """Create a draft trip owned by the user and save it. Invalid dates raise a TripError."""
    trip: Trip = Trip(owner.user_id, destination, start_date, end_date, [])
    trips.save(trip)
    return trip


def available_activities(trip: Trip, catalog: ActivityCatalog) -> list[Activity]:
    """Catalogue activities in the destination of the trip that fit its dates and are not in it yet."""
    already_in_trip: set[str] = {activity.activity_id for activity in trip.activities}
    fitting: list[Activity] = [
        activity for activity in catalog.by_city(trip.destination)
        if trip.fits_dates(activity) and activity.activity_id not in already_in_trip
    ]
    return sorted(fitting, key=lambda activity: activity.starts_at)


def candidate_participants(trip: Trip, profiles: list[User]) -> list[User]:
    """The saved profiles that are not yet part of the trip, in the order they were given."""
    return [profile for profile in profiles if profile.user_id not in trip.participant_ids]


def find_trips_of(user_id: str, trips: TripRepository) -> tuple[list[Trip], list[str]]:
    """Return the trips a user takes part in, soonest first, and the IDs of trip files that cannot be read."""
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
    found.sort(key=lambda trip: (trip.start_date, trip.destination.casefold(), trip.trip_id))
    return found, unreadable
