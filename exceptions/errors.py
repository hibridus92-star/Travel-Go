"""Custom exceptions for Travel&Go."""

from datetime import date, datetime
from decimal import Decimal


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


class InconsistentPaymentError(TripError):
    """Raised when the amount paid is not the price minus the discounts."""

    def __init__(self, trip_id: str, expected: Decimal, amount_paid: Decimal) -> None:
        self.trip_id: str = trip_id
        self.expected: Decimal = expected
        self.amount_paid: Decimal = amount_paid
        super().__init__(f"Trip {trip_id!r} should cost {expected} after the discounts, but {amount_paid} was given.")


class DiscountError(Exception):
    """Base exception for discounts that cannot be applied."""


class DiscountLimitError(DiscountError):
    """Raised when a person asks for more points than the discount limit of the trip allows."""

    def __init__(self, requested_points: int, max_points: int) -> None:
        self.requested_points: int = requested_points
        self.max_points: int = max_points
        super().__init__(f"{requested_points} points is more than this trip allows: the most you can use is {max_points}.")


class VoucherError(Exception):
    """Base exception for vouchers that cannot be used."""


class VoucherExpiredError(VoucherError):
    """Raised when a voucher is used after its last valid day."""

    def __init__(self, code: str, expired_on: date) -> None:
        self.code: str = code
        self.expired_on: date = expired_on
        super().__init__(f"Voucher {code} expired on {expired_on}.")


class VoucherAlreadyRedeemedError(VoucherError):
    """Raised when a voucher that was already used is used again."""

    def __init__(self, code: str) -> None:
        self.code: str = code
        super().__init__(f"Voucher {code} has already been used.")


class OwnVoucherError(VoucherError):
    """Raised when the person who issued a voucher tries to use it."""

    def __init__(self, code: str) -> None:
        self.code: str = code
        super().__init__(f"Voucher {code} was issued by you. It is meant to invite someone new.")


class NotANewUserError(VoucherError):
    """Raised when someone who is not a new user tries to use a voucher."""

    def __init__(self, user_id: str) -> None:
        self.user_id: str = user_id
        super().__init__("Vouchers can only be used by new users: no purchases and registered recently.")


class VoucherTooValuableError(VoucherError):
    """Raised when the voucher is worth more than the discount limit of the trip."""

    def __init__(self, code: str, value: Decimal, max_discount: Decimal, min_trip_price: Decimal) -> None:
        self.code: str = code
        self.value: Decimal = value
        self.max_discount: Decimal = max_discount
        self.min_trip_price: Decimal = min_trip_price
        super().__init__(
            f"Voucher {code} is worth {value} EUR, but this trip allows at most {max_discount} EUR of discount. "
            f"Use it on a trip of at least {min_trip_price} EUR."
        )


class VoucherStorageError(Exception):
    """Base exception for problems saving or loading vouchers."""


class VoucherNotFoundError(VoucherStorageError):
    """Raised when there is no saved voucher with the given code."""

    def __init__(self, code: str) -> None:
        self.code: str = code
        super().__init__(f"There is no voucher with code {code!r}.")


class InvalidVoucherCodeError(VoucherStorageError):
    """Raised when a voucher code has characters other than letters, digits, '-' and '_'."""

    def __init__(self, code: object) -> None:
        self.code: object = code
        super().__init__(f"Invalid voucher code {code!r}: only letters, digits, '-' and '_' are allowed.")


class InvalidVoucherFileError(VoucherStorageError):
    """Raised when a saved voucher has a missing or unreadable field."""

    def __init__(self, field: str, reason: str) -> None:
        self.field: str = field
        self.reason: str = reason
        super().__init__(f"Invalid voucher file, field '{field}': {reason}.")

class HostProfileError(Exception):
    """Base exception for host profile errors."""

class InvalidHostProfileError(HostProfileError):
    """Raised when a host profile field contains invalid data."""

    def __init__(self, field: str, value: object, reason: str) -> None:
        self.field: str = field
        self.value: object = value
        self.reason: str = reason
        super().__init__(
            f"Invalid host profile field '{field}' with value {value!r}: {reason}."
        )

class HostProfileAlreadySetError(HostProfileError):
    """Raised when a user tries to replace an existing host profile."""

    def __init__(self, user_id: str) -> None:
        self.user_id: str = user_id
        super().__init__(f"User {user_id!r} already has a host profile.")

class HostNotEligibleError(HostProfileError):
    """Raised when a user does not meet the requirements to become a host."""

    def __init__(self, user_id: str, progress: object) -> None:
        self.user_id: str = user_id
        self.progress: object = progress
        super().__init__(
            f"User {user_id!r} does not meet the requirements to become a host."
        )

class InvalidHostEventFieldError(ActivityError):
    """Raised when a host event contains an invalid field."""

    def __init__(self, field: str, value: object, reason: str) -> None:
        self.field: str = field
        self.value: object = value
        self.reason: str = reason
        super().__init__(
            f"Invalid host event field '{field}' with value {value!r}: {reason}."
        )

class HostEventStorageError(Exception):
    """Base exception for host event storage problems."""


class HostEventNotFoundError(HostEventStorageError):
    """Raised when a host event occurrence does not exist."""

    def __init__(self, event_id: str) -> None:
        self.event_id: str = event_id
        super().__init__(f"No saved host event with ID {event_id!r}.")


class InvalidHostEventIdError(HostEventStorageError):
    """Raised when an event ID cannot safely be used as a file name."""

    def __init__(self, event_id: object) -> None:
        self.event_id: object = event_id
        super().__init__(
            f"Invalid host event ID {event_id!r}: "
            "only letters, digits, '-' and '_' are allowed."
        )


class InvalidHostEventFileError(HostEventStorageError):
    """Raised when a saved host event file cannot be read."""

    def __init__(self, field: str, reason: str) -> None:
        self.field: str = field
        self.reason: str = reason
        super().__init__(
            f"Invalid host event file, field '{field}': {reason}."
        )

class HostProfileRequiredError(HostProfileError):
    """Raised when an operation requires a host profile that does not exist."""

    def __init__(self, user_id: str) -> None:
        self.user_id: str = user_id
        super().__init__(
            f"User {user_id!r} does not have a host profile."
        )

class HostEventCityMismatchError(TripError):
    """Raised when a host event is added to a trip in another city."""

    def __init__(self, event_id: str, event_city: str, destination: str) -> None:
        self.event_id: str = event_id
        self.event_city: str = event_city
        self.destination: str = destination
        super().__init__(
            f"Host event {event_id!r} takes place in {event_city!r}, "
            f"not in trip destination {destination!r}."
        )

class HostEventCountryMismatchError(TripError):
    """Raised when a host event belongs to another destination country."""

    def __init__(
        self,
        event_id: str,
        event_country: str,
        destination_country: str,
    ) -> None:
        self.event_id: str = event_id
        self.event_country: str = event_country
        self.destination_country: str = destination_country
        super().__init__(
            f"Host event {event_id!r} belongs to {event_country!r}, "
            f"not to trip destination country {destination_country!r}."
        )

class HostEventHostParticipationError(TripError):
    """Raised when a host is included as a participant in their own event."""

    def __init__(self, user_id: str, event_id: str) -> None:
        self.user_id: str = user_id
        self.event_id: str = event_id
        super().__init__(
            f"Host {user_id!r} cannot participate in their own event {event_id!r}."
        )


class DuplicateHostEventInTripError(TripError):
    """Raised when the same host event occurrence is added twice to a trip."""

    def __init__(self, event_id: str) -> None:
        self.event_id: str = event_id
        super().__init__(
            f"Host event occurrence {event_id!r} is already in this trip."
        )

class HostEventCapacityError(TripError):
    """Base exception for host event capacity problems."""


class HostEventCapacityExceededError(HostEventCapacityError):
    """Raised when a host event occurrence does not have enough seats."""

    def __init__(
        self,
        event_id: str,
        capacity: int,
        confirmed_participants: int,
        requested_participants: int,
    ) -> None:
        self.event_id: str = event_id
        self.capacity: int = capacity
        self.confirmed_participants: int = confirmed_participants
        self.requested_participants: int = requested_participants
        self.total_requested: int = confirmed_participants + requested_participants
        super().__init__(
            f"Host event {event_id!r} has capacity {capacity}, but "
            f"{confirmed_participants} confirmed seat(s) are already occupied "
            f"and {requested_participants} more are requested."
        )


class HostEventCapacityCheckError(HostEventCapacityError):
    """Raised when global reservations cannot be checked safely."""

    def __init__(
        self,
        event_id: str,
        trip_id: str,
        reason: str,
    ) -> None:
        self.event_id: str = event_id
        self.trip_id: str = trip_id
        self.reason: str = reason
        super().__init__(
            f"Could not verify capacity for event {event_id!r}: "
            f"trip {trip_id!r} could not be checked ({reason})."
        )


class HostEventCapacityRepositoryRequiredError(HostEventCapacityError):
    """Raised when a trip with host events is processed without the required repositories."""

    def __init__(self, trip_id: str) -> None:
        self.trip_id: str = trip_id
        super().__init__(
            f"Trip {trip_id!r} contains host events and requires the trip "
            "and host event repositories for capacity validation."
        )

class HostEarningError(Exception):
    """Base exception for host earning operations."""


class InvalidHostEarningError(HostEarningError):
    """Raised when a host earning contains invalid data."""

    def __init__(self, field: str, value: object, reason: str) -> None:
        self.field: str = field
        self.value: object = value
        self.reason: str = reason
        super().__init__(
            f"Invalid host earning field '{field}' with value {value!r}: {reason}."
        )


class HostEarningRepositoryRequiredError(HostEarningError):
    """Raised when a purchased trip with host events has no earnings repository."""

    def __init__(self, trip_id: str) -> None:
        self.trip_id: str = trip_id
        super().__init__(
            f"Trip {trip_id!r} contains host events and requires a host earnings repository."
        )


class HostEarningTripNotPurchasedError(HostEarningError):
    """Raised when earnings are registered for a trip that is not purchased."""

    def __init__(self, trip_id: str) -> None:
        self.trip_id: str = trip_id
        super().__init__(
            f"Cannot register host earnings for trip {trip_id!r}: it is not purchased."
        )


class HostEarningStorageError(Exception):
    """Base exception for host earning storage problems."""


class HostEarningNotFoundError(HostEarningStorageError):
    """Raised when a host earning entry does not exist."""

    def __init__(self, earning_id: str) -> None:
        self.earning_id: str = earning_id
        super().__init__(f"No host earning with ID {earning_id!r}.")


class InvalidHostEarningIdError(HostEarningStorageError):
    """Raised when an earning ID cannot safely be used as a file name."""

    def __init__(self, earning_id: object) -> None:
        self.earning_id: object = earning_id
        super().__init__(
            f"Invalid host earning ID {earning_id!r}: "
            "only letters, digits, '-' and '_' are allowed."
        )


class InvalidHostEarningFileError(HostEarningStorageError):
    """Raised when a saved host earning file cannot be read."""

    def __init__(self, field: str, reason: str) -> None:
        self.field: str = field
        self.reason: str = reason
        super().__init__(
            f"Invalid host earning file, field '{field}': {reason}."
        )


class HostEarningAlreadyExistsError(HostEarningError):
    """Raised when an existing earning ID is reused for different data."""

    def __init__(self, earning_id: str) -> None:
        self.earning_id: str = earning_id
        super().__init__(
            f"Host earning {earning_id!r} already exists with different data."
        )

class EventReferenceError(Exception):
    """Base exception for event reference operations."""


class InvalidEventReferenceError(EventReferenceError):
    """Raised when an event reference contains invalid data."""

    def __init__(self, field: str, value: object, reason: str) -> None:
        self.field: str = field
        self.value: object = value
        self.reason: str = reason
        super().__init__(
            f"Invalid event reference field '{field}' with value {value!r}: {reason}."
        )


class DuplicateEventReferenceError(EventReferenceError):
    """Raised when a participant tries to publish a reference twice."""

    def __init__(self, event_id: str, author_id: str, reference_type: str) -> None:
        self.event_id: str = event_id
        self.author_id: str = author_id
        self.reference_type: str = reference_type
        super().__init__(
            f"User {author_id!r} has already published a {reference_type} "
            f"reference for event {event_id!r}."
        )


class EventNotFinishedError(EventReferenceError):
    """Raised when someone tries to reference an event before it has finished."""

    def __init__(self, event_id: str, ends_at: object, current_time: object) -> None:
        self.event_id: str = event_id
        self.ends_at: object = ends_at
        self.current_time: object = current_time
        super().__init__(
            f"Event {event_id!r} has not finished yet "
            f"(ends at {ends_at}, current time is {current_time})."
        )


class EventReferenceNotEligibleError(EventReferenceError):
    """Raised when a user is not allowed to publish a reference for an event."""

    def __init__(self, user_id: str, event_id: str, reason: str) -> None:
        self.user_id: str = user_id
        self.event_id: str = event_id
        self.reason: str = reason
        super().__init__(
            f"User {user_id!r} cannot reference event {event_id!r}: {reason}."
        )


class EventReferenceStorageError(Exception):
    """Base exception for event reference storage problems."""


class EventReferenceNotFoundError(EventReferenceStorageError):
    """Raised when an event reference does not exist."""

    def __init__(self, reference_id: str) -> None:
        self.reference_id: str = reference_id
        super().__init__(f"No event reference with ID {reference_id!r}.")


class InvalidEventReferenceIdError(EventReferenceStorageError):
    """Raised when a reference ID cannot safely be used as a file name."""

    def __init__(self, reference_id: object) -> None:
        self.reference_id: object = reference_id
        super().__init__(
            f"Invalid event reference ID {reference_id!r}: "
            "only letters, digits, '-' and '_' are allowed."
        )


class InvalidEventReferenceFileError(EventReferenceStorageError):
    """Raised when a saved event reference file cannot be read."""

    def __init__(self, field: str, reason: str) -> None:
        self.field: str = field
        self.reason: str = reason
        super().__init__(
            f"Invalid event reference file, field '{field}': {reason}."
        )

class TipError(Exception):
    """Base exception for tip operations."""


class InvalidTipError(TipError):
    """Raised when a tip contains invalid data."""

    def __init__(self, field: str, value: object, reason: str) -> None:
        self.field: str = field
        self.value: object = value
        self.reason: str = reason
        super().__init__(
            f"Invalid tip field '{field}' with value {value!r}: {reason}."
        )


class TipAmountNotAllowedError(TipError):
    """Raised when a tip amount is not one of the configured amounts."""

    def __init__(self, amount: object, allowed: tuple) -> None:
        self.amount: object = amount
        self.allowed: tuple = allowed
        super().__init__(
            f"Tip amount {amount!r} is not allowed. "
            f"Allowed amounts are: {', '.join(str(value) for value in allowed)}."
        )


class TipNotEligibleError(TipError):
    """Raised when a participant cannot tip the host of an event."""

    def __init__(self, tipper_id: str, event_id: str, reason: str) -> None:
        self.tipper_id: str = tipper_id
        self.event_id: str = event_id
        self.reason: str = reason
        super().__init__(
            f"User {tipper_id!r} cannot tip for event {event_id!r}: {reason}."
        )


class DuplicateTipError(TipError):
    """Raised when a participant tries to tip the same occurrence twice."""

    def __init__(self, event_id: str, tipper_id: str) -> None:
        self.event_id: str = event_id
        self.tipper_id: str = tipper_id
        super().__init__(
            f"User {tipper_id!r} has already tipped for event {event_id!r}."
        )


class TipStorageError(Exception):
    """Base exception for tip persistence problems."""


class TipNotFoundError(TipStorageError):
    """Raised when a tip does not exist."""

    def __init__(self, tip_id: str) -> None:
        self.tip_id: str = tip_id
        super().__init__(f"No tip with ID {tip_id!r}.")


class InvalidTipIdError(TipStorageError):
    """Raised when a tip ID cannot safely be used as a file name."""

    def __init__(self, tip_id: object) -> None:
        self.tip_id: object = tip_id
        super().__init__(
            f"Invalid tip ID {tip_id!r}: "
            "only letters, digits, '-' and '_' are allowed."
        )


class InvalidTipFileError(TipStorageError):
    """Raised when a saved tip file cannot be read."""

    def __init__(self, field: str, reason: str) -> None:
        self.field: str = field
        self.reason: str = reason
        super().__init__(
            f"Invalid tip file, field '{field}': {reason}."
        )

class TipEventNotEligibleError(TipError):
    """Raised when an event does not meet the requirements for a tip."""

    def __init__(self, tipper_id: str, event_id: str, reason: str) -> None:
        self.tipper_id: str = tipper_id
        self.event_id: str = event_id
        self.reason: str = reason
        super().__init__(
            f"User {tipper_id!r} cannot tip for event {event_id!r}: {reason}."
        )