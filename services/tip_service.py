"""Services for sending tips to hosts after completed events."""

from datetime import datetime
from decimal import Decimal
from hashlib import sha256

import config
from exceptions.errors import (
    ActivityError,
    EventNotFinishedError,
    HostProfileRequiredError,
    InvalidTipError,
    TipAmountNotAllowedError,
    TipEventNotEligibleError,
    DuplicateTipError,
)
from models.host_event import HostEvent
from models.host_reference import HostReference
from models.money import parse_price
from models.tip import Tip, calculate_tip_split
from models.trip import TripStatus
from repositories.event_reference_repository import EventReferenceRepository
from repositories.host_event_repository import HostEventRepository
from repositories.tip_repository import TipRepository
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository


def _validate_now(value: object) -> datetime:
    """Validate the local datetime used to send a tip."""
    if not isinstance(value, datetime):
        raise InvalidTipError("now", value, "must be a datetime")

    if value.tzinfo is not None:
        raise InvalidTipError(
            "now", value, "must not have a timezone"
        )

    return value


def _validate_amount(value: object) -> Decimal:
    """Validate and normalise an allowed tip amount."""
    try:
        amount = parse_price(value)  # type: ignore[arg-type]
    except (ActivityError, TypeError, ValueError) as error:
        raise InvalidTipError(
            "amount", value, str(error)
        ) from None

    if amount not in config.HOST_TIP_ALLOWED_AMOUNTS:
        raise TipAmountNotAllowedError(
            amount, config.HOST_TIP_ALLOWED_AMOUNTS
        )

    return amount


def _tip_id(event_id: str, tipper_id: str) -> str:
    """Build a stable ID for one participant and one event occurrence."""
    source = f"{event_id}\0{tipper_id}".encode("utf-8")
    return f"tip_{sha256(source).hexdigest()}"


def _load_eligible_event(
    trips: TripRepository,
    events: HostEventRepository,
    references: EventReferenceRepository,
    users: UserRepository,
    trip_id: str,
    event_id: str,
    tipper_id: str,
    now: datetime,
) -> HostEvent:
    """Validate purchase, participation, event completion and positive reference."""
    trip = trips.load(trip_id)

    if trip.status is not TripStatus.PURCHASED:
        raise TipEventNotEligibleError(
            tipper_id, event_id, "the trip has not been purchased"
        )

    trip_event = next(
        (
            activity
            for activity in trip.activities
            if isinstance(activity, HostEvent)
            and activity.event_id == event_id
        ),
        None,
    )

    if trip_event is None:
        raise TipEventNotEligibleError(
            tipper_id, event_id, "the event is not included in this trip"
        )

    event = events.load(event_id)

    if trip_event.to_dict() != event.to_dict():
        raise TipEventNotEligibleError(
            tipper_id, event_id,
            "the trip event does not match the saved occurrence",
        )

    if tipper_id == event.host_id:
        raise TipEventNotEligibleError(
            tipper_id, event_id, "a host cannot tip themselves"
        )

    if tipper_id not in trip.participant_ids:
        raise TipEventNotEligibleError(
            tipper_id, event_id,
            "the tipper was not a participant in the purchased trip",
        )

    if now < event.ends_at:
        raise EventNotFinishedError(event_id, event.ends_at, now)

    positive_reference_exists = any(
        isinstance(reference, HostReference)
        and reference.event_id == event_id
        and reference.author_id == tipper_id
        and reference.host_id == event.host_id
        and reference.is_positive
        for reference in references.list_for_event(event_id)
    )

    if not positive_reference_exists:
        raise TipEventNotEligibleError(
            tipper_id,
            event_id,
            "a positive host reference is required before sending a tip",
        )

    host_user = users.load(event.host_id)

    if host_user.host_profile is None:
        raise HostProfileRequiredError(event.host_id)

    return event


def send_tip(
    trips: TripRepository,
    events: HostEventRepository,
    references: EventReferenceRepository,
    tips: TipRepository,
    users: UserRepository,
    trip_id: str,
    event_id: str,
    tipper_id: str,
    amount: Decimal | int | str,
    now: datetime,
) -> Tip:
    """Send and persist one allowed tip after a positive host reference.

    The tip is stored independently of the trip. Repeating the same request
    returns the original record; a different amount cannot create a second tip.
    No travel points, discounts or purchase totals are changed.
    """
    published_at = _validate_now(now)
    tip_amount = _validate_amount(amount)

    event = _load_eligible_event(
        trips,
        events,
        references,
        users,
        trip_id,
        event_id,
        tipper_id,
        published_at,
    )

    tip_id = _tip_id(event_id, tipper_id)

    if tips.exists(tip_id):
        existing = tips.load(tip_id)

        if (
            existing.event_id == event_id
            and existing.tipper_id == tipper_id
            and existing.host_id == event.host_id
            and existing.amount == tip_amount
        ):
            return existing

        raise DuplicateTipError(event_id, tipper_id)

    host_amount, platform_amount = calculate_tip_split(
        tip_amount,
        config.HOST_TIP_HOST_SHARE_PERCENT,
        config.HOST_TIP_PLATFORM_SHARE_PERCENT,
    )

    tip = Tip(
        tip_id=tip_id,
        event_id=event_id,
        trip_id=trip_id,
        tipper_id=tipper_id,
        host_id=event.host_id,
        amount=tip_amount,
        host_share_percent=config.HOST_TIP_HOST_SHARE_PERCENT,
        platform_share_percent=config.HOST_TIP_PLATFORM_SHARE_PERCENT,
        host_amount=host_amount,
        platform_amount=platform_amount,
        published_at=published_at,
    )

    tips.save(tip)
    return tip