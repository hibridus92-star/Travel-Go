"""Age check service: pub crawls are only for adults.

The age is declared when a profile is created and cannot be verified, so this is a barrier and not
a guarantee. It is counted on the day of the activity: someone who turns 18 before it can join.
"""
import config
from exceptions.errors import UnderageParticipantError
from models.activity import Activity, Pubcrawl
from models.host_event import HostEvent, HostEventCategory
from models.trip import Trip
from models.user import User
from repositories.user_repository import UserRepository


def min_age_for(activity: Activity) -> int | None:
    """The age needed for an activity, or None if anybody can take part."""
    if isinstance(activity, Pubcrawl):
        return config.PUBCRAWL_MIN_AGE

    if (
        isinstance(activity, HostEvent)
        and activity.category is HostEventCategory.NIGHT_PUB_CRAWL
    ):
        return config.PUBCRAWL_MIN_AGE

    return None


def check_age_for(activity: Activity, user: User) -> None:
    """Raise UnderageParticipantError if the user is too young on the day of the activity."""
    min_age: int | None = min_age_for(activity)
    if min_age is None:
        return

    age: int = user.age_on(activity.starts_at.date())
    if age < min_age:
        raise UnderageParticipantError(
            f"{user.name} {user.surname}",
            age,
            min_age,
            activity.name,
        )


def load_participants(
    trip: Trip,
    users: UserRepository,
    known: list[User] | None = None,
) -> list[User]:
    """The users who take part in a trip, in order."""
    in_memory: dict[str, User] = {
        user.user_id: user for user in (known or [])
    }
    return [
        in_memory[user_id] if user_id in in_memory else users.load(user_id)
        for user_id in trip.participant_ids
    ]


def add_activity_checked(
    trip: Trip,
    activity: Activity,
    users: UserRepository,
) -> None:
    """Add an activity to a draft trip if everybody on it is old enough."""
    if min_age_for(activity) is not None:
        for participant in load_participants(trip, users):
            check_age_for(activity, participant)

    trip.add_activity(activity)


def add_participant_checked(trip: Trip, user: User) -> None:
    """Add a participant to a draft trip if they are old enough for every activity in it."""
    for activity in trip.activities:
        check_age_for(activity, user)

    trip.add_participant(user.user_id)


def check_trip_ages(
    trip: Trip,
    users: UserRepository,
    known: list[User] | None = None,
) -> None:
    """Check everybody on a trip against every activity with an age limit."""
    restricted: list[Activity] = [
        activity
        for activity in trip.activities
        if min_age_for(activity) is not None
    ]

    if not restricted:
        return

    for participant in load_participants(trip, users, known):
        for activity in restricted:
            check_age_for(activity, participant)