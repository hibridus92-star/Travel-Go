"""Trip: an aggregation of activities between two dates, with a draft and purchased lifecycle."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum

import config
from models.activity import Activity, Pubcrawl
from models.identifiers import is_safe_id, new_id
from models.money import parse_price
from models.payment import Payment
from exceptions.errors import (
    ActivityNotInTripError,
    ActivityOutsideTripDatesError,
    DuplicateParticipantError,
    EmptyTripError,
    InconsistentPaymentError,
    InvalidPriceError,
    InvalidTripDatesError,
    InvalidTripFileError,
    InvalidUserIdError,
    OwnerRemovalError,
    ParticipantNotFoundError,
    TripLockedError,
)


class TripStatus(Enum):
    """The two states of a trip. A draft can be edited, a purchased trip is locked."""

    DRAFT = "draft"
    PURCHASED = "purchased"


def _is_plain_date(value: object) -> bool:
    """True for a date without time (datetime is a subclass of date, so it is excluded explicitly)."""
    return isinstance(value, date) and not isinstance(value, datetime)


def _read_trip_id(data: dict) -> str:
    """Read the trip ID. Files saved before trips had a text ID hold a number in 'id_number'."""
    if 'trip_id' in data:
        return data['trip_id']
    if 'id_number' in data:
        return str(data['id_number'])
    raise InvalidTripFileError('trip_id', "the field is missing")


def _read_owner_id(data: dict) -> str:
    """Read the owner. Files saved before trips had an owner take the first participant."""
    if 'owner_id' in data:
        return data['owner_id']
    participants: list = data.get('participant_ids', [])
    if participants:
        return participants[0]
    raise InvalidTripFileError('owner_id', "the field is missing and there is no participant to take it from")


def _read_date(data: dict, field: str) -> date:
    """Read a date saved as text in ISO format (for example '2027-03-12')."""
    try:
        value: object = data[field]
    except KeyError:
        raise InvalidTripFileError(field, "the field is missing") from None
    try:
        return date.fromisoformat(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise InvalidTripFileError(field, f"{value!r} is not a valid ISO date") from None


class Trip:
    def __init__(
        self,
        owner_id: str,
        destination: str,
        start_date: date,
        end_date: date,
        activities: list[Activity],
        participant_ids: list[str] | None = None,
        trip_id: str | None = None,
    ) -> None:
        if not is_safe_id(owner_id):
            raise InvalidUserIdError(owner_id)
        if not (_is_plain_date(start_date) and _is_plain_date(end_date)):
            raise InvalidTripDatesError(start_date, end_date, "both must be dates without a time")
        if start_date > end_date:
            raise InvalidTripDatesError(start_date, end_date, "the trip cannot start after it ends")

        self._trip_id: str = new_id() if trip_id is None else trip_id
        self._owner_id: str = owner_id
        self._payment: Payment | None = None
        self.destination: str = destination
        self._start_date: date = start_date
        self._end_date: date = end_date
        self._status: TripStatus = TripStatus.DRAFT
        self._activities: list[Activity] = []
        for activity in activities:
            self._check_inside_dates(activity)
            self._activities.append(activity)
        self._participant_ids: list[str] = (
            list(participant_ids) if participant_ids is not None else []
        )
        # The owner is always a participant, and comes first
        if owner_id not in self._participant_ids:
            self._participant_ids.insert(0, owner_id)

    # --- read-only data ---------------------------------------------------

    @property
    def trip_id(self) -> str:
        """The unique ID of the trip. It is also the name of its file."""
        return self._trip_id

    @property
    def owner_id(self) -> str:
        """The ID of the user who books the trip. The owner pays and cannot leave the trip."""
        return self._owner_id

    @property
    def payment(self) -> Payment | None:
        """How the trip was paid, or None while it is a draft.

        It is a record made at the moment of the purchase, so it does not change if the price
        of a shared activity changes later.
        """
        return self._payment

    @property
    def amount_paid(self) -> Decimal | None:
        """What was paid when the trip was purchased, or None while it is a draft."""
        return None if self._payment is None else self._payment.amount_paid

    @property
    def start_date(self) -> date:
        return self._start_date

    @property
    def end_date(self) -> date:
        return self._end_date

    @property
    def status(self) -> TripStatus:
        return self._status

    @property
    def activities(self) -> list[Activity]:
        """Return a copy of the trip's activities."""
        return list(self._activities)

    @property
    def participant_ids(self) -> list[str]:
        """Return a copy of the trip's participant IDs."""
        return list(self._participant_ids)

    # --- rules shared by the operations below -----------------------------

    def _check_editable(self, action: str) -> None:
        if self._status is TripStatus.PURCHASED:
            raise TripLockedError(self._trip_id, action)

    def fits_dates(self, activity: Activity) -> bool:
        """True if the activity starts between the first and the last day of the trip, both included."""
        return self._start_date <= activity.starts_at.date() <= self._end_date

    def _check_inside_dates(self, activity: Activity) -> None:
        if not self.fits_dates(activity):
            raise ActivityOutsideTripDatesError(
                activity.name, activity.starts_at, self._start_date, self._end_date
            )

    # --- activities -------------------------------------------------------

    def add_activity(self, activity: Activity) -> None:
        """Add an activity to a draft trip. It must take place within the trip dates."""
        self._check_editable("add an activity")
        self._check_inside_dates(activity)

        self._activities.append(activity)

    def remove_activity(self, activity: Activity) -> None:
        """Remove an activity from a draft trip."""
        self._check_editable("remove an activity")
        if activity not in self._activities:
            raise ActivityNotInTripError(activity.name)

        self._activities.remove(activity)

    # --- participants -----------------------------------------------------

    def add_participant(self, user_id: str) -> None:
        """Add a participant to a draft trip."""
        self._check_editable("add a participant")
        if user_id in self._participant_ids:
            raise DuplicateParticipantError(user_id)

        self._participant_ids.append(user_id)

    def remove_participant(self, user_id: str) -> None:
        """Remove a participant from a draft trip."""
        self._check_editable("remove a participant")
        if user_id == self._owner_id:
            raise OwnerRemovalError(user_id)
        if user_id not in self._participant_ids:
            raise ParticipantNotFoundError(user_id)

        self._participant_ids.remove(user_id)

    # --- lifecycle --------------------------------------------------------

    def check_purchasable(self) -> None:
        """Raise the reason why the trip cannot be purchased now (already purchased, or no activities)."""
        self._check_editable("purchase it again")
        if not self._activities:
            raise EmptyTripError(self._trip_id)

    def mark_purchased(self, amount_paid: Decimal | int | str, *, points_redeemed: int = 0,
                       voucher_code: str | None = None, voucher_points: int = 0, points_earned: int = 0) -> None:
        """Lock the trip and record how it was paid.

        The amount paid must be the price of the trip minus what the points and the voucher took
        off, so a mistake in whoever calls this cannot leave a wrong record. The payment, the
        discounts and the points of the buyer are handled by services.purchase_service.
        """
        self.check_purchasable()
        amount: Decimal = parse_price(amount_paid)  # validate before changing anything
        price: Decimal = self.total_price()
        expected: Decimal = price - (points_redeemed + voucher_points) * config.POINT_VALUE
        if amount != expected:
            raise InconsistentPaymentError(self._trip_id, expected, amount)

        self._status = TripStatus.PURCHASED
        self._payment = Payment(price, points_redeemed, voucher_code, voucher_points, points_earned, amount)

    # --- prices -----------------------------------------------------------

    def price_per_person(self) -> Decimal:
        """The sum of the prices of the activities. Every price is per person."""
        cost: Decimal = Decimal("0.00")
        for activity in self._activities:
            cost += activity.price
        return cost

    def total_price(self) -> Decimal:
        """The price per person multiplied by the number of participants."""
        return self.price_per_person() * len(self._participant_ids)

    # --- description ------------------------------------------------------

    def describe(self, participant_names: list[str] | None = None) -> str:
        """Describe the trip and its activities.

        Pass the names of the participants to show them. Without names the IDs are shown,
        because a Trip only knows IDs and cannot look users up (see services.trip_service).
        """
        shown: list[str] = participant_names if participant_names is not None else self._participant_ids
        people: str = ", ".join(shown) if shown else "none"
        state: str = self._status.value
        if self._payment is not None:
            state += f", paid {self._payment.amount_paid}"
        description: str = (
            f"Trip to {self.destination}, {self._start_date} to {self._end_date} ({state})"
            f"\nParticipants: {people}"
        )
        for activity in self._activities:
            description += activity.describe()
        return description

    def alcoholic_events(self) -> int:
        alcoholic: int = 0
        for activity in self._activities:
            alcoholic += isinstance(activity, Pubcrawl)
        return alcoholic

    # --- persistence ------------------------------------------------------

    def to_dict(self) -> dict:
        activities_as_dicts: list[dict] = [activity.to_dict() for activity in self._activities]
        return {
            'trip_id': self._trip_id,
            'owner_id': self._owner_id,
            'destination': self.destination,
            'start_date': self._start_date.isoformat(),
            'end_date': self._end_date.isoformat(),
            'status': self._status.value,
            'payment': None if self._payment is None else self._payment.to_dict(),
            'activities': activities_as_dicts,
            'participant_ids': self.participant_ids
        }

    @classmethod
    def from_dict(cls, data: dict) -> Trip:
        """Build a trip from a dictionary. A missing or unreadable field raises InvalidTripFileError."""
        trip_id: str = _read_trip_id(data)
        owner_id: str = _read_owner_id(data)
        start_date: date = _read_date(data, 'start_date')
        end_date: date = _read_date(data, 'end_date')
        try:
            destination: str = data['destination']
            # Activities saved before they had a city take the destination of their trip.
            activities: list[Activity] = [
                Activity.activity_from_dict({'city': destination, **a}) for a in data['activities']
            ]
            trip: Trip = cls(
                owner_id, destination, start_date, end_date, activities, data.get('participant_ids', []), trip_id,
            )
        except KeyError as error:
            raise InvalidTripFileError(str(error.args[0]), "the field is missing") from None

        saved_status: str = data.get('status', TripStatus.DRAFT.value)
        try:
            # The status is restored from inside the class, as User restores its points.
            trip._status = TripStatus(saved_status)
        except ValueError:
            raise InvalidTripFileError('status', f"{saved_status!r} is not a valid status") from None

        saved_payment: object = data.get('payment')
        saved_amount: object = data.get('amount_paid')  # the older way, before the payment was recorded in full
        if saved_payment is not None:
            if trip._status is TripStatus.DRAFT:
                raise InvalidTripFileError('payment', "a trip that is still a draft has no payment")
            try:
                trip._payment = Payment.from_dict(saved_payment)  # type: ignore[arg-type]
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidTripFileError('payment', f"it cannot be read ({error})") from None
        elif saved_amount is not None:
            if trip._status is TripStatus.DRAFT:
                raise InvalidTripFileError('amount_paid', "a trip that is still a draft has no amount paid")
            try:
                amount: Decimal = parse_price(saved_amount)  # type: ignore[arg-type]
            except InvalidPriceError:
                raise InvalidTripFileError('amount_paid', f"{saved_amount!r} is not an amount of money") from None
            trip._payment = Payment(trip.total_price(), 0, None, 0, 0, amount)
        elif trip._status is TripStatus.PURCHASED:
            # Purchased before any amount was recorded: the current price is the best value known.
            trip._payment = Payment(trip.total_price(), 0, None, 0, 0, trip.total_price())
        return trip
