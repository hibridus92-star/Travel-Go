"""Services for creating and managing host event occurrences."""

from datetime import date, datetime, timedelta
from decimal import Decimal

import config
from exceptions.errors import (
    HostNotEligibleError,
    HostProfileRequiredError,
    InvalidHostEventFieldError,
)
from models.host_event import HostEvent, HostEventCategory
from models.host_profile import HostProfile
from models.money import parse_price
from models.user import User
from repositories.host_event_repository import HostEventRepository
from services.profile_service import host_progress


def _validate_local_datetime(field: str, value: object) -> datetime:
    """Validate a local datetime without timezone information."""
    if not isinstance(value, datetime):
        raise InvalidHostEventFieldError(
            field, value, "must be a datetime"
        )

    if value.tzinfo is not None:
        raise InvalidHostEventFieldError(
            field, value, "must not have a timezone"
        )

    return value


def _validate_category(value: object) -> HostEventCategory:
    """Convert a category value into the supported enum."""
    try:
        return HostEventCategory(value)
    except (TypeError, ValueError):
        allowed: str = ", ".join(
            category.value for category in HostEventCategory
        )
        raise InvalidHostEventFieldError(
            "category",
            value,
            f"must be one of: {allowed}",
        ) from None


def _validate_event_price(
    category: HostEventCategory,
    value: Decimal | int | str,
) -> Decimal:
    """Parse a price and enforce the configured range for its category."""
    validated_price: Decimal = parse_price(value)

    if category is HostEventCategory.GUIDED_CITY_AREA_TOUR:
        minimum: Decimal = config.HOST_EVENT_GUIDED_CITY_AREA_TOUR_MIN_PRICE
        maximum: Decimal = config.HOST_EVENT_GUIDED_CITY_AREA_TOUR_MAX_PRICE

    elif category is HostEventCategory.MUSEUM_TOUR:
        minimum = config.HOST_EVENT_MUSEUM_TOUR_MIN_PRICE
        maximum = config.HOST_EVENT_MUSEUM_TOUR_MAX_PRICE

    else:
        minimum = config.HOST_EVENT_NIGHT_PUB_CRAWL_MIN_PRICE
        maximum = config.HOST_EVENT_NIGHT_PUB_CRAWL_MAX_PRICE

    if not minimum <= validated_price <= maximum:
        raise InvalidHostEventFieldError(
            "price",
            value,
            (
                f"must be between {minimum} and {maximum} EUR "
                f"for category {category.value}"
            ),
        )

    return validated_price


def _weekly_start_dates(
    starts_at: datetime,
    recurrence_end_date: date | None,
) -> list[datetime]:
    """Generate weekly starts, including the final date when it matches."""
    if recurrence_end_date is None:
        return [starts_at]

    if (
        not isinstance(recurrence_end_date, date)
        or isinstance(recurrence_end_date, datetime)
    ):
        raise InvalidHostEventFieldError(
            "recurrence_end_date",
            recurrence_end_date,
            "must be a date without a time",
        )

    if recurrence_end_date < starts_at.date():
        raise InvalidHostEventFieldError(
            "recurrence_end_date",
            recurrence_end_date,
            "cannot be earlier than the first event date",
        )

    occurrences: list[datetime] = []
    current: datetime = starts_at

    while current.date() <= recurrence_end_date:
        occurrences.append(current)
        current += timedelta(weeks=1)

    return occurrences


def create_host_event_occurrences(
    events: HostEventRepository,
    host: User,
    title: str,
    description: str,
    location: str,
    category: HostEventCategory | str,
    price: Decimal | int | str,
    starts_at: datetime,
    ends_at: datetime,
    recurrence_end_date: date | None = None,
) -> list[HostEvent]:
    """Create and persist one or more independent host event occurrences.

    If recurrence_end_date is None, only one occurrence is created.
    Otherwise, occurrences repeat every seven days until the inclusive
    recurrence end date.

    Each occurrence receives its own ID and capacity. The host's city and
    country are taken from the frozen HostProfile, not from the mutable
    personal User fields.

    Eligibility and category-specific price limits are checked every time
    the operation is performed.
    """
    profile: HostProfile | None = host.host_profile

    if profile is None:
        raise HostProfileRequiredError(host.user_id)

    progress = host_progress(host)

    if not progress.meets_requirements:
        raise HostNotEligibleError(host.user_id, progress)

    validated_category: HostEventCategory = _validate_category(category)

    validated_price: Decimal = _validate_event_price(
        validated_category,
        price,
    )

    validated_start: datetime = _validate_local_datetime(
        "starts_at", starts_at
    )
    validated_end: datetime = _validate_local_datetime(
        "ends_at", ends_at
    )

    if validated_end <= validated_start:
        raise InvalidHostEventFieldError(
            "ends_at", ends_at, "must be later than starts_at"
        )

    start_dates: list[datetime] = _weekly_start_dates(
        validated_start,
        recurrence_end_date,
    )

    duration: timedelta = validated_end - validated_start

    # Build every occurrence before saving any of them. A validation error
    # therefore cannot leave only part of a recurrence series persisted.
    occurrences: list[HostEvent] = []

    for occurrence_start in start_dates:
        occurrence_end: datetime = occurrence_start + duration

        occurrence = HostEvent(
            title=title,
            description=description,
            city=profile.city,
            country=profile.country,
            location=location,
            category=validated_category,
            price=validated_price,
            starts_at=occurrence_start,
            ends_at=occurrence_end,
            host_id=host.user_id,
        )

        occurrences.append(occurrence)

    for occurrence in occurrences:
        events.save(occurrence)

    return occurrences