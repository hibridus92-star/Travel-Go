"""Trip: an aggregation of activities between two dates, with a draft and purchased lifecycle."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum

import config
from exceptions.errors import (
    ActivityNotInTripError,
    ActivityOutsideTripDatesError,
    DuplicateHostEventInTripError,
    DuplicateParticipantError,
    EmptyTripError,
    HostEventCityMismatchError,
    HostEventCountryMismatchError,
    HostEventHostParticipationError,
    InconsistentPaymentError,
    InvalidPriceError,
    InvalidTripDatesError,
    InvalidTripFileError,
    InvalidUserIdError,
    OwnerRemovalError,
    ParticipantNotFoundError,
    TripLockedError,
)
from models.activity import Activity, Pubcrawl
from models.host_event import HostEvent
from models.identifiers import is_safe_id, new_id
from models.money import parse_price
from models.payment import Payment


class TripStatus(Enum):
    """The two states of a trip. A draft can be edited, a purchased trip is locked."""

    DRAFT = "draft"
    PURCHASED = "purchased"


def _is_plain_date(value: object) -> bool:
    """True for a date without time (datetime is a subclass of date, so it is excluded explicitly)."""
    return isinstance(value, date) and not isinstance(value, datetime)


def _read_trip_id(data: dict) -> str:
    """Read the trip ID. Files saved before trips had a text ID hold a number in 'id_number'."""
    if "trip_id" in data:
        return data["trip_id"]
    if "id_number" in data:
        return str(data["id_number"])
    raise InvalidTripFileError("trip_id", "the field is missing")


def _read_owner_id(data: dict) -> str:
    """Read the owner. Files saved before trips had an owner take the first participant."""
    if "owner_id" in data:
        return data["owner_id"]
    participants: list = data.get("participant_ids", [])
    if participants:
        return participants[0]
    raise InvalidTripFileError(
        "owner_id",
        "the field is missing and there is no participant to take it from",
    )


def _read_date(data: dict, field: str) -> date:
    """Read a date saved as text in ISO format."""
    try:
        value: object = data[field]
    except KeyError:
        raise InvalidTripFileError(field, "the field is missing") from None

    try:
        return date.fromisoformat(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise InvalidTripFileError(
            field, f"{value!r} is not a valid ISO date"
        ) from None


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
        destination_country: str | None = None,
    ) -> None:
        if not is_safe_id(owner_id):
            raise InvalidUserIdError(owner_id)

        if not (_is_plain_date(start_date) and _is_plain_date(end_date)):
            raise InvalidTripDatesError(
                start_date, end_date, "both must be dates without a time"
            )

        if start_date > end_date:
            raise InvalidTripDatesError(
                start_date, end_date, "the trip cannot start after it ends"
            )

        if destination_country is not None and not isinstance(destination_country, str):
            raise TypeError("destination_country must be text or None")

        self._trip_id: str = new_id() if trip_id is None else trip_id
        self._owner_id: str = owner_id
        self._payment: Payment | None = None
        self.destination: str = destination
        self.destination_country: str | None = (
            destination_country.strip() or None
            if destination_country is not None
            else None
        )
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

        # The owner is always a participant, and comes first.
        if owner_id not in self._participant_ids:
            self._participant_ids.insert(0, owner_id)

        # A saved or directly constructed trip must obey the same host rule
        # as one assembled through the trip planning service.
        self._check_host_event_participants()

    # --- read-only data ---------------------------------------------------

    @property
    def trip_id(self) -> str:
        """The unique ID of the trip. It is also the name of its file."""
        return self._trip_id

    @property
    def owner_id(self) -> str:
        """The ID of the user who owns the trip."""
        return self._owner_id

    @property
    def payment(self) -> Payment | None:
        """How the trip was paid, or None while it is a draft."""
        return self._payment

    @property
    def amount_paid(self) -> Decimal | None:
        """What was paid when the trip was purchased."""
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
        """True if the activity starts between the first and last trip days, both included."""
        return self._start_date <= activity.starts_at.date() <= self._end_date

    def _check_inside_dates(self, activity: Activity) -> None:
        if not self.fits_dates(activity):
            raise ActivityOutsideTripDatesError(
                activity.name,
                activity.starts_at,
                self._start_date,
                self._end_date,
            )

        if isinstance(activity, HostEvent):
            event_city: str = activity.city.strip().casefold()
            trip_city: str = self.destination.strip().casefold()

            # casefold ignores letter case but preserves accents:
            # Málaga and Malaga are intentionally different cities.
            if event_city != trip_city:
                raise HostEventCityMismatchError(
                    activity.event_id,
                    activity.city,
                    self.destination,
                )

            # Older trips may not have a destination country. In that case,
            # keep the previous city-only validation for backwards compatibility.
            event_country: str = activity.country.strip()
            if self.destination_country is not None and event_country:
                if event_country.casefold() != self.destination_country.casefold():
                    raise HostEventCountryMismatchError(
                        activity.event_id,
                        activity.country,
                        self.destination_country,
                    )

    @staticmethod
    def _check_host_participant(user_id: str, event: HostEvent) -> None:
        if user_id == event.host_id:
            raise HostEventHostParticipationError(
                user_id, event.event_id
            )

    def _check_host_event_participants(self) -> None:
        """Ensure none of the participants hosts an event in this trip."""
        for activity in self._activities:
            if isinstance(activity, HostEvent):
                for user_id in self._participant_ids:
                    self._check_host_participant(user_id, activity)

    # --- activities -------------------------------------------------------

    def add_activity(self, activity: Activity) -> None:
        """Add an activity to a draft trip, checking dates and host event rules."""
        self._check_editable("add an activity")
        self._check_inside_dates(activity)

        if isinstance(activity, HostEvent):
            if any(
                isinstance(existing, HostEvent)
                and existing.event_id == activity.event_id
                for existing in self._activities
            ):
                raise DuplicateHostEventInTripError(activity.event_id)

            for user_id in self._participant_ids:
                self._check_host_participant(user_id, activity)

        self._activities.append(activity)

    def remove_activity(self, activity: Activity) -> None:
        """Remove an activity from a draft trip."""
        self._check_editable("remove an activity")

        if activity not in self._activities:
            raise ActivityNotInTripError(activity.name)

        self._activities.remove(activity)

    # --- participants -----------------------------------------------------

    def add_participant(self, user_id: str) -> None:
        """Add a participant to a draft trip, unless they host one of its events."""
        self._check_editable("add a participant")

        if user_id in self._participant_ids:
            raise DuplicateParticipantError(user_id)

        for activity in self._activities:
            if isinstance(activity, HostEvent):
                self._check_host_participant(user_id, activity)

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
        """Raise the reason why the trip cannot be purchased now."""
        self._check_editable("purchase it again")

        if not self._activities:
            raise EmptyTripError(self._trip_id)

        self._check_host_event_participants()

    def mark_purchased(
        self,
        amount_paid: Decimal | int | str,
        *,
        points_redeemed: int = 0,
        voucher_code: str | None = None,
        voucher_points: int = 0,
        points_earned: int = 0,
    ) -> None:
        """Lock the trip and record how it was paid."""
        self.check_purchasable()
        amount: Decimal = parse_price(amount_paid)
        price: Decimal = self.total_price()
        expected: Decimal = price - (
            points_redeemed + voucher_points
        ) * config.POINT_VALUE

        if amount != expected:
            raise InconsistentPaymentError(
                self._trip_id, expected, amount
            )

        self._status = TripStatus.PURCHASED
        self._payment = Payment(
            price,
            points_redeemed,
            voucher_code,
            voucher_points,
            points_earned,
            amount,
        )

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
        """Describe the trip and its activities."""
        shown: list[str] = (
            participant_names
            if participant_names is not None
            else self._participant_ids
        )
        people: str = ", ".join(shown) if shown else "none"
        state: str = self._status.value

        if self._payment is not None:
            state += f", paid {self._payment.amount_paid}"

        destination_text: str = self.destination
        if self.destination_country is not None:
            destination_text += f", {self.destination_country}"

        description: str = (
            f"Trip to {destination_text}, "
            f"{self._start_date} to {self._end_date} ({state})"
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
        activities_as_dicts: list[dict] = [
            activity.to_dict() for activity in self._activities
        ]

        data: dict = {
            "trip_id": self._trip_id,
            "owner_id": self._owner_id,
            "destination": self.destination,
            "start_date": self._start_date.isoformat(),
            "end_date": self._end_date.isoformat(),
            "status": self._status.value,
            "payment": (
                None if self._payment is None else self._payment.to_dict()
            ),
            "activities": activities_as_dicts,
            "participant_ids": self.participant_ids,
        }
        # Do not add a null field to legacy trips: their JSON shape stays intact.
        if self.destination_country is not None:
            data["destination_country"] = self.destination_country
        return data

    @classmethod
    def from_dict(cls, data: dict) -> Trip:
        """Build a trip from a dictionary, preserving compatibility with older files."""
        trip_id: str = _read_trip_id(data)
        owner_id: str = _read_owner_id(data)
        start_date: date = _read_date(data, "start_date")
        end_date: date = _read_date(data, "end_date")

        try:
            destination: str = data["destination"]
            destination_country: object = data.get("destination_country")
            if destination_country is not None and not isinstance(destination_country, str):
                raise InvalidTripFileError(
                    "destination_country",
                    "the value must be text or null",
                )

            # Activities saved before they had a city take the destination of their trip.
            activities: list[Activity] = [
                Activity.activity_from_dict({"city": destination, **activity})
                for activity in data["activities"]
            ]

            trip: Trip = cls(
                owner_id,
                destination,
                start_date,
                end_date,
                activities,
                data.get("participant_ids", []),
                trip_id,
                destination_country=destination_country,
            )
        except KeyError as error:
            raise InvalidTripFileError(
                str(error.args[0]), "the field is missing"
            ) from None

        saved_status: str = data.get(
            "status", TripStatus.DRAFT.value
        )

        try:
            trip._status = TripStatus(saved_status)
        except ValueError:
            raise InvalidTripFileError(
                "status", f"{saved_status!r} is not a valid status"
            ) from None

        saved_payment: object = data.get("payment")
        saved_amount: object = data.get("amount_paid")

        if saved_payment is not None:
            if trip._status is TripStatus.DRAFT:
                raise InvalidTripFileError(
                    "payment", "a trip that is still a draft has no payment"
                )

            try:
                trip._payment = Payment.from_dict(
                    saved_payment  # type: ignore[arg-type]
                )
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidTripFileError(
                    "payment", f"it cannot be read ({error})"
                ) from None

        elif saved_amount is not None:
            if trip._status is TripStatus.DRAFT:
                raise InvalidTripFileError(
                    "amount_paid",
                    "a trip that is still a draft has no amount paid",
                )

            try:
                amount: Decimal = parse_price(saved_amount)  # type: ignore[arg-type]
            except InvalidPriceError:
                raise InvalidTripFileError(
                    "amount_paid",
                    f"{saved_amount!r} is not an amount of money",
                ) from None

            trip._payment = Payment(
                trip.total_price(), 0, None, 0, 0, amount
            )

        elif trip._status is TripStatus.PURCHASED:
            # Purchased before any amount was recorded: the current price is the best value known.
            trip._payment = Payment(
                trip.total_price(), 0, None, 0, 0, trip.total_price()
            )

        return trip
