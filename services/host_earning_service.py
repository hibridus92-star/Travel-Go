"""Services for recording and querying host event earnings."""

from datetime import date, datetime
from hashlib import sha256

import config
from exceptions.errors import (
    HostEarningAlreadyExistsError,
    HostEarningTripNotPurchasedError,
    InvalidHostEarningError,
)
from models.host_earning import HostEarning
from models.host_event import HostEvent
from models.trip import Trip, TripStatus
from repositories.host_earning_repository import HostEarningRepository


def _earning_id(trip_id: str, event_id: str) -> str:
    """Build a stable ID for one trip and one event occurrence."""
    source = f"{trip_id}\0{event_id}".encode("utf-8")
    return f"earning_{sha256(source).hexdigest()}"


def register_host_earnings(
    trip: Trip,
    repository: HostEarningRepository,
    recorded_on: date,
) -> tuple[HostEarning, ...]:
    """Record the host share for every event in a confirmed trip.

    Each event occurrence creates an independent earning entry. Repeating
    the operation does not duplicate entries, even when the retry happens
    on a different date.
    """
    if trip.status is not TripStatus.PURCHASED:
        raise HostEarningTripNotPurchasedError(trip.trip_id)

    if not isinstance(recorded_on, date) or isinstance(recorded_on, datetime):
        raise InvalidHostEarningError(
            "recorded_on", recorded_on, "must be a date"
        )

    participant_count = len(trip.participant_ids)
    earnings: list[HostEarning] = []

    for activity in trip.activities:
        if not isinstance(activity, HostEvent):
            continue

        earning_id = _earning_id(trip.trip_id, activity.event_id)

        if repository.exists(earning_id):
            existing = repository.load(earning_id)

            # Keep the original recording date on a retry.
            candidate = HostEarning(
                earning_id=earning_id,
                trip_id=trip.trip_id,
                event_id=activity.event_id,
                host_id=activity.host_id,
                participant_count=participant_count,
                price_per_person=activity.price,
                share_percent=config.HOST_EVENT_HOST_SHARE_PERCENT,
                amount=HostEarning.calculate_amount(
                    activity.price,
                    participant_count,
                    config.HOST_EVENT_HOST_SHARE_PERCENT,
                ),
                event_ends_at=activity.ends_at,
                recorded_on=existing.recorded_on,
            )

            if existing != candidate:
                raise HostEarningAlreadyExistsError(earning_id)

            earnings.append(existing)
            continue

        amount = HostEarning.calculate_amount(
            activity.price,
            participant_count,
            config.HOST_EVENT_HOST_SHARE_PERCENT,
        )

        earning = HostEarning(
            earning_id=earning_id,
            trip_id=trip.trip_id,
            event_id=activity.event_id,
            host_id=activity.host_id,
            participant_count=participant_count,
            price_per_person=activity.price,
            share_percent=config.HOST_EVENT_HOST_SHARE_PERCENT,
            amount=amount,
            event_ends_at=activity.ends_at,
            recorded_on=recorded_on,
        )

        repository.save(earning)
        earnings.append(earning)

    return tuple(earnings)