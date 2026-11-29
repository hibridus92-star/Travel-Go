"""Trip service: operations that need both trips and users.

A Trip only stores the IDs of its participants and trip.py must not import user.py, so the
code that looks users up lives here.
"""
from exceptions.errors import UserNotFoundError
from models.trip import Trip
from models.user import USERS_DIR, User


def participant_names(trip: Trip, users_directory: str = USERS_DIR) -> list[str]:
    """Return the full name of each participant, in the order of the trip.

    A participant without a saved user is shown by ID instead of failing, so that a trip can
    always be displayed.
    """
    names: list[str] = []
    for user_id in trip.participant_ids:
        try:
            user: User = User.load(user_id, users_directory)
            names.append(f"{user.name} {user.surname}")
        except UserNotFoundError:
            names.append(f"(unknown user {user_id})")
    return names


def describe_trip(trip: Trip, users_directory: str = USERS_DIR) -> str:
    """Describe a trip showing the names of its participants, not their IDs."""
    return trip.describe(participant_names(trip, users_directory))
