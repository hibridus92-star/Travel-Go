"""Immutable records of host income earned from confirmed event purchases."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

from exceptions.errors import ActivityError, InvalidHostEarningError
from models.identifiers import is_safe_id
from models.money import parse_price

_CENT: Decimal = Decimal("0.01")
_HUNDRED: Decimal = Decimal("100")


def _validate_id(field: str, value: object) -> str:
    if not is_safe_id(value):
        raise InvalidHostEarningError(
            field, value, "must contain only letters, digits, '-' and '_'"
        )
    return value


def _validate_participant_count(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise InvalidHostEarningError(
            "participant_count", value, "must be a positive integer"
        )
    return value


def _validate_percentage(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100:
        raise InvalidHostEarningError(
            "share_percent", value, "must be an integer between 0 and 100"
        )
    return value


def _validate_event_end(value: object) -> datetime:
    if not isinstance(value, datetime):
        raise InvalidHostEarningError("event_ends_at", value, "must be a datetime")
    if value.tzinfo is not None:
        raise InvalidHostEarningError(
            "event_ends_at", value, "must not have a timezone"
        )
    return value


@dataclass(frozen=True)
class HostEarning:
    """One host's share of one event occurrence in one confirmed trip purchase."""

    earning_id: str
    trip_id: str
    event_id: str
    host_id: str
    participant_count: int
    price_per_person: Decimal
    share_percent: int
    amount: Decimal
    event_ends_at: datetime
    recorded_on: date

    def __post_init__(self) -> None:
        _validate_id("earning_id", self.earning_id)
        _validate_id("trip_id", self.trip_id)
        _validate_id("event_id", self.event_id)
        _validate_id("host_id", self.host_id)

        participant_count = _validate_participant_count(self.participant_count)
        share_percent = _validate_percentage(self.share_percent)
        event_ends_at = _validate_event_end(self.event_ends_at)

        if not isinstance(self.recorded_on, date) or isinstance(
            self.recorded_on, datetime
        ):
            raise InvalidHostEarningError(
                "recorded_on", self.recorded_on, "must be a date"
            )

        try:
            price_per_person = parse_price(self.price_per_person)
            amount = parse_price(self.amount)
        except (ActivityError, TypeError, ValueError) as error:
            raise InvalidHostEarningError(
                "amount", self.amount, str(error)
            ) from None

        expected_amount = self.calculate_amount(
            price_per_person, participant_count, share_percent
        )
        if amount != expected_amount:
            raise InvalidHostEarningError(
                "amount",
                amount,
                f"must equal the calculated host share ({expected_amount})",
            )

        object.__setattr__(self, "participant_count", participant_count)
        object.__setattr__(self, "share_percent", share_percent)
        object.__setattr__(self, "price_per_person", price_per_person)
        object.__setattr__(self, "amount", amount)
        object.__setattr__(self, "event_ends_at", event_ends_at)

    @staticmethod
    def calculate_amount(
        price_per_person: Decimal,
        participant_count: int,
        share_percent: int,
    ) -> Decimal:
        """Round the host share per seat, then multiply by the number of seats."""
        share_per_person = (
            price_per_person * Decimal(share_percent) / _HUNDRED
        ).quantize(_CENT, rounding=ROUND_HALF_UP)
        return (share_per_person * participant_count).quantize(_CENT)

    def is_available_to_collect(self, now: datetime) -> bool:
        """Return whether the event has finished at the supplied local time."""
        if not isinstance(now, datetime) or now.tzinfo is not None:
            raise InvalidHostEarningError(
                "now", now, "must be a local datetime without a timezone"
            )
        return now >= self.event_ends_at

    def to_dict(self) -> dict:
        """Convert the earning into JSON-compatible data."""
        return {
            "type": "HostEarning",
            "earning_id": self.earning_id,
            "trip_id": self.trip_id,
            "event_id": self.event_id,
            "host_id": self.host_id,
            "participant_count": self.participant_count,
            "price_per_person": str(self.price_per_person),
            "share_percent": self.share_percent,
            "amount": str(self.amount),
            "event_ends_at": self.event_ends_at.isoformat(),
            "recorded_on": self.recorded_on.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "HostEarning":
        """Rebuild a host earning from its saved dictionary."""
        if not isinstance(data, dict):
            raise InvalidHostEarningError(
                "data", data, "must be a dictionary"
            )

        if data.get("type") != "HostEarning":
            raise InvalidHostEarningError(
                "type", data.get("type"), "must be 'HostEarning'"
            )

        try:
            return cls(
                earning_id=data["earning_id"],
                trip_id=data["trip_id"],
                event_id=data["event_id"],
                host_id=data["host_id"],
                participant_count=data["participant_count"],
                price_per_person=parse_price(data["price_per_person"]),
                share_percent=data["share_percent"],
                amount=parse_price(data["amount"]),
                event_ends_at=datetime.fromisoformat(data["event_ends_at"]),
                recorded_on=date.fromisoformat(data["recorded_on"]),
            )
        except InvalidHostEarningError:
            raise
        except (ActivityError, KeyError, TypeError, ValueError) as error:
            raise InvalidHostEarningError(
                "file", data, str(error)
            ) from None