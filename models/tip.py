"""Immutable tips sent by participants to hosts after completed events."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

import config
from exceptions.errors import ActivityError, InvalidTipError, TipAmountNotAllowedError
from models.identifiers import is_safe_id
from models.money import parse_price

_CENT: Decimal = Decimal("0.01")
_HUNDRED: Decimal = Decimal("100")


def _validate_id(field: str, value: object) -> str:
    if not is_safe_id(value):
        raise InvalidTipError(
            field, value, "must contain only letters, digits, '-' and '_'"
        )
    return value


def _validate_percentage(field: str, value: object) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not 0 <= value <= 100
    ):
        raise InvalidTipError(
            field, value, "must be an integer between 0 and 100"
        )
    return value


def _validate_published_at(value: object) -> datetime:
    if not isinstance(value, datetime):
        raise InvalidTipError(
            "published_at", value, "must be a datetime"
        )
    if value.tzinfo is not None:
        raise InvalidTipError(
            "published_at", value, "must not have a timezone"
        )
    return value


def _validated_money(field: str, value: object) -> Decimal:
    try:
        return parse_price(value)  # type: ignore[arg-type]
    except (ActivityError, TypeError, ValueError) as error:
        raise InvalidTipError(field, value, str(error)) from None


def calculate_tip_split(
    amount: Decimal,
    host_share_percent: int,
    platform_share_percent: int,
) -> tuple[Decimal, Decimal]:
    """Calculate the host and platform shares, rounded to cents."""
    if host_share_percent + platform_share_percent != 100:
        raise InvalidTipError(
            "shares",
            (host_share_percent, platform_share_percent),
            "host and platform percentages must add up to 100",
        )

    host_amount = (
        amount * Decimal(host_share_percent) / _HUNDRED
    ).quantize(_CENT, rounding=ROUND_HALF_UP)

    platform_amount = (
        amount * Decimal(platform_share_percent) / _HUNDRED
    ).quantize(_CENT, rounding=ROUND_HALF_UP)

    if host_amount + platform_amount != amount:
        raise InvalidTipError(
            "shares",
            amount,
            "the rounded host and platform amounts must add up to the tip",
        )

    return host_amount, platform_amount


@dataclass(frozen=True)
class Tip:
    """One independent tip from a participant to the host of an event."""

    tip_id: str
    event_id: str
    trip_id: str
    tipper_id: str
    host_id: str
    amount: Decimal
    host_share_percent: int
    platform_share_percent: int
    host_amount: Decimal
    platform_amount: Decimal
    published_at: datetime

    def __post_init__(self) -> None:
        _validate_id("tip_id", self.tip_id)
        _validate_id("event_id", self.event_id)
        _validate_id("trip_id", self.trip_id)
        _validate_id("tipper_id", self.tipper_id)
        _validate_id("host_id", self.host_id)

        if self.tipper_id == self.host_id:
            raise InvalidTipError(
                "tipper_id", self.tipper_id, "a host cannot tip themselves"
            )

        amount = _validated_money("amount", self.amount)
        host_amount = _validated_money("host_amount", self.host_amount)
        platform_amount = _validated_money(
            "platform_amount", self.platform_amount
        )

        if amount not in config.HOST_TIP_ALLOWED_AMOUNTS:
            raise TipAmountNotAllowedError(
                amount, config.HOST_TIP_ALLOWED_AMOUNTS
            )

        host_share = _validate_percentage(
            "host_share_percent", self.host_share_percent
        )
        platform_share = _validate_percentage(
            "platform_share_percent", self.platform_share_percent
        )

        expected_host, expected_platform = calculate_tip_split(
            amount, host_share, platform_share
        )

        if host_amount != expected_host:
            raise InvalidTipError(
                "host_amount",
                host_amount,
                f"must equal the calculated host share ({expected_host})",
            )

        if platform_amount != expected_platform:
            raise InvalidTipError(
                "platform_amount",
                platform_amount,
                f"must equal the calculated platform share ({expected_platform})",
            )

        object.__setattr__(self, "amount", amount)
        object.__setattr__(self, "host_amount", host_amount)
        object.__setattr__(self, "platform_amount", platform_amount)
        object.__setattr__(self, "host_share_percent", host_share)
        object.__setattr__(self, "platform_share_percent", platform_share)
        object.__setattr__(
            self, "published_at", _validate_published_at(self.published_at)
        )

    def to_dict(self) -> dict:
        """Return the complete private record for independent persistence."""
        return {
            "type": "Tip",
            "tip_id": self.tip_id,
            "event_id": self.event_id,
            "trip_id": self.trip_id,
            "tipper_id": self.tipper_id,
            "host_id": self.host_id,
            "amount": str(self.amount),
            "host_share_percent": self.host_share_percent,
            "platform_share_percent": self.platform_share_percent,
            "host_amount": str(self.host_amount),
            "platform_amount": str(self.platform_amount),
            "published_at": self.published_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Tip":
        """Rebuild a tip from its saved dictionary."""
        if not isinstance(data, dict):
            raise InvalidTipError("data", data, "must be a dictionary")

        if data.get("type") != "Tip":
            raise InvalidTipError(
                "type", data.get("type"), "must be 'Tip'"
            )

        try:
            return cls(
                tip_id=data["tip_id"],
                event_id=data["event_id"],
                trip_id=data["trip_id"],
                tipper_id=data["tipper_id"],
                host_id=data["host_id"],
                amount=_validated_money("amount", data["amount"]),
                host_share_percent=data["host_share_percent"],
                platform_share_percent=data["platform_share_percent"],
                host_amount=_validated_money(
                    "host_amount", data["host_amount"]
                ),
                platform_amount=_validated_money(
                    "platform_amount", data["platform_amount"]
                ),
                published_at=datetime.fromisoformat(data["published_at"]),
            )
        except (InvalidTipError, TipAmountNotAllowedError):
            raise
        except (KeyError, TypeError, ValueError) as error:
            raise InvalidTipError("file", data, str(error)) from None