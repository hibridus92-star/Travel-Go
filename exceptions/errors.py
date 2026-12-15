"""Custom exceptions for Travel&Go."""

from datetime import date, datetime


class ActivityError(Exception):
    """Base exception for invalid activity data."""


class InvalidActivityNameError(ActivityError):
    """Raised when an activity name is not text, is empty or has only spaces."""

    def __init__(self, name: object) -> None:
        self.name: object = name
        super().__init__(f"Activity name must be a non-empty text, got {name!r}.")


class InvalidActivityCityError(ActivityError):
    """Raised when an activity city is not text, is empty or has only spaces."""

    def __init__(self, city: object) -> None:
        self.city: object = city
        super().__init__(f"Activity city must be a non-empty text, got {city!r}.")


class InvalidActivityIdError(ActivityError):
    """Raised when an activity ID has characters other than letters, digits, '-' and '_'."""

    def __init__(self, activity_id: object) -> None:
        self.activity_id: object = activity_id
        super().__init__(f"Invalid activity ID {activity_id!r}: only letters, digits, '-' and '_' are allowed.")


class InvalidPriceError(ActivityError):
    """Raised when a price is not a non-negative amount with at most two decimals."""

    def __init__(self, price: object, reason: str) -> None:
        self.price: object = price
        self.reason: str = reason
        super().__init__(f"Invalid price {price!r}: {reason}.")


class InvalidStartTimeError(ActivityError):
    """Raised when an activity start is not a datetime without a time zone."""

    def __init__(self, starts_at: object, reason: str) -> None:
        self.starts_at: object = starts_at
        self.reason: str = reason
        super().__init__(f"Invalid start {starts_at}: {reason}.")


class InvalidTypeError(ActivityError):
    """Raised when a saved activity has an unknown 'type' field."""

    def __init__(self, activity_type: str, message: str = "Unknown activity type") -> None:
        self.type: str = activity_type
        super().__init__(f"{message}: {activity_type}")


class PointsError(Exception):
    """Base exception for travel points errors."""


class InvalidPointsAmountError(PointsError):
    """Raised when the points amount is zero or negative."""

    def __init__(self, amount: int) -> None:
        self.amount: int = amount
        super().__init__(f"Points amount must be positive, got {amount}.")


class InsufficientPointsError(PointsError):
    """Raised when the requested points exceed the available balance."""

    def __init__(self, amount: int, balance: int) -> None:
        self.amount: int = amount
        self.balance: int = balance
        super().__init__(f"Cannot redeem {amount} points: only {balance} points available.")


class ParticipantError(Exception):
    """Base exception for trip participant errors."""


class DuplicateParticipantError(ParticipantError):
    """Raised when a user is already a participant in the trip."""

    def __init__(self, user_id: str) -> None:
        self.user_id: str = user_id
        super().__init__(f"User {user_id} is already a participant in this trip.")


class ParticipantNotFoundError(ParticipantError):
    """Raised when a user is not a participant in the trip."""

    def __init__(self, user_id: str) -> None:
        self.user_id: str = user_id
        super().__init__(f"User {user_id} is not a participant in this trip.")


class InvalidTravelPointsBalanceError(Exception):
    """Raised when a saved travel points balance is negative."""

    def __init__(self, balance: int) -> None:
        self.balance: int = balance
        super().__init__(
            f"Travel points balance cannot be negative, got {balance}."
        )


class UserStorageError(Exception):
    """Base exception for errors when saving or loading users."""


class UserNotFoundError(UserStorageError):
    """Raised when there is no saved user with the requested ID."""

    def __init__(self, user_id: str) -> None:
        self.user_id: str = user_id
        super().__init__(f"No saved user with ID {user_id!r}.")


class InvalidUserIdError(UserStorageError):
    """Raised when a user ID cannot be safely used as a file name."""

    def __init__(self, user_id: str) -> None:
        self.user_id: str = user_id
        super().__init__(
            f"Invalid user ID {user_id!r}: only letters, digits, '-' and '_' are allowed."
        )


class TripError(Exception):
    """Base exception for invalid trip data and invalid trip operations."""


class InvalidTripDatesError(TripError):
    """Raised when the start and end dates of a trip are not usable."""

    def __init__(self, start_date: object, end_date: object, reason: str) -> None:
        self.start_date: object = start_date
        self.end_date: object = end_date
        self.reason: str = reason
        super().__init__(f"Invalid trip dates {start_date} to {end_date}: {reason}.")


class ActivityOutsideTripDatesError(TripError):
    """Raised when an activity does not take place between the start and end of the trip."""

    def __init__(self, activity_name: str, starts_at: datetime, start_date: date, end_date: date) -> None:
        self.activity_name: str = activity_name
        self.starts_at: datetime = starts_at
        self.start_date: date = start_date
        self.end_date: date = end_date
        super().__init__(
            f"Activity '{activity_name}' starts on {starts_at:%Y-%m-%d %H:%M}, "
            f"outside the trip dates ({start_date} to {end_date})."
        )


class ActivityNotInTripError(TripError):
    """Raised when removing an activity that is not part of the trip."""

    def __init__(self, activity_name: str) -> None:
        self.activity_name: str = activity_name
        super().__init__(f"Activity '{activity_name}' is not part of this trip.")


class TripLockedError(TripError):
    """Raised when a purchased trip is changed."""

    def __init__(self, trip_id: str, action: str) -> None:
        self.trip_id: str = trip_id
        self.action: str = action
        super().__init__(f"Trip {trip_id} is already purchased and cannot be changed ({action}).")


class InvalidTripFileError(TripError):
    """Raised when a saved trip has a missing or unreadable field."""

    def __init__(self, field: str, reason: str) -> None:
        self.field: str = field
        self.reason: str = reason
        super().__init__(f"Invalid trip file, field '{field}': {reason}.")


class TripStorageError(Exception):
    """Base exception for problems saving or loading trips."""


class TripNotFoundError(TripStorageError):
    """Raised when there is no saved trip with the given ID."""

    def __init__(self, trip_id: str) -> None:
        self.trip_id: str = trip_id
        super().__init__(f"No saved trip with ID {trip_id!r}.")


class InvalidTripIdError(TripStorageError):
    """Raised when a trip ID has characters other than letters, digits, '-' and '_'."""

    def __init__(self, trip_id: object) -> None:
        self.trip_id: object = trip_id
        super().__init__(f"Invalid trip ID {trip_id!r}: only letters, digits, '-' and '_' are allowed.")


class CatalogError(Exception):
    """Base exception for problems with the activity catalogue."""


class ActivityNotFoundError(CatalogError):
    """Raised when the catalogue has no activity with the given ID."""

    def __init__(self, activity_id: str) -> None:
        self.activity_id: str = activity_id
        super().__init__(f"No activity with ID {activity_id!r} in the catalogue.")


class DuplicateActivityIdError(CatalogError):
    """Raised when two activities of the catalogue share the same ID."""

    def __init__(self, activity_id: str) -> None:
        self.activity_id: str = activity_id
        super().__init__(f"The catalogue has more than one activity with ID {activity_id!r}.")


class InvalidCatalogFileError(CatalogError):
    """Raised when the catalogue file cannot be read or has a wrong entry."""

    def __init__(self, reason: str) -> None:
        self.reason: str = reason
        super().__init__(f"Invalid catalogue file: {reason}.")


class OwnerRemovalError(ParticipantError):
    """Raised when the owner of a trip is removed from its participants."""

    def __init__(self, user_id: str) -> None:
        self.user_id: str = user_id
        super().__init__(f"User {user_id!r} owns the trip and cannot be removed from it.")


class NotTripOwnerError(TripError):
    """Raised when someone who does not own a trip tries to purchase it."""

    def __init__(self, trip_id: str, user_id: str) -> None:
        self.trip_id: str = trip_id
        self.user_id: str = user_id
        super().__init__(f"User {user_id!r} is not the owner of trip {trip_id!r} and cannot purchase it.")


class EmptyTripError(TripError):
    """Raised when a trip without activities is purchased."""

    def __init__(self, trip_id: str) -> None:
        self.trip_id: str = trip_id
        super().__init__(f"Trip {trip_id!r} has no activities and cannot be purchased.")


class InvalidUserFileError(UserStorageError):
    """Raised when a saved user has a field that cannot be read."""

    def __init__(self, field: str, reason: str) -> None:
        self.field: str = field
        self.reason: str = reason
        super().__init__(f"Invalid user file, field '{field}': {reason}.")


class InvalidInputError(Exception):
    """Raised when a value typed by the user cannot be used (an empty name, a bad date...)."""

    def __init__(self, field: str, reason: str) -> None:
        self.field: str = field
        self.reason: str = reason
        super().__init__(f"{field}: {reason}.")


class AuthenticationError(Exception):
    """Base exception for problems with passwords and logging in."""


class InvalidPasswordError(AuthenticationError):
    """Raised when a new password does not follow the rules."""

    def __init__(self, reason: str) -> None:
        self.reason: str = reason
        super().__init__(f"Invalid password: {reason}.")


class WrongPasswordError(AuthenticationError):
    """Raised when the password typed is not the one of the user."""

    def __init__(self, user_id: str) -> None:
        self.user_id: str = user_id
        super().__init__("Wrong password.")


class PasswordAlreadySetError(AuthenticationError):
    """Raised when a first password is set on a user that already has one."""

    def __init__(self, user_id: str) -> None:
        self.user_id: str = user_id
        super().__init__(f"User {user_id!r} already has a password.")


class UnderageParticipantError(TripError):
    """Raised when someone who is too young would take part in an activity with an age limit."""

    def __init__(self, user_name: str, age: int, min_age: int, activity_name: str) -> None:
        self.user_name: str = user_name
        self.age: int = age
        self.min_age: int = min_age
        self.activity_name: str = activity_name
        super().__init__(
            f"{user_name} will be {age} on the day of '{activity_name}', and it is only for people aged {min_age} or over."
        )
