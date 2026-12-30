"""Host event occurrences that can be included in trips."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum

import config
from exceptions.errors import InvalidHostEventFieldError
from models.activity import Activity, _start_from_json
from models.identifiers import is_safe_id
from models.money import price_from_json


class HostEventCategory(str, Enum):
    """The three types of host events supported by Travel&Go."""

    GUIDED_CITY_AREA_TOUR = "guided_city_area_tour"
    MUSEUM_TOUR = "museum_tour"
    NIGHT_PUB_CRAWL = "night_pub_crawl"


def _validate_event_text(field: str, value: object) -> str:
    """Return stripped non-empty text."""
    if not isinstance(value, str) or not value.strip():
        raise InvalidHostEventFieldError(
            field, value, "must be non-empty text"
        )
    return value.strip()


def _validate_category(value: object) -> HostEventCategory:
    """Convert a category value into the supported enum."""
    try:
        return HostEventCategory(value)
    except (TypeError, ValueError):
        allowed: str = ", ".join(category.value for category in HostEventCategory)
        raise InvalidHostEventFieldError(
            "category", value, f"must be one of: {allowed}"
        ) from None


def _validate_end_time(value: object) -> datetime:
    """Validate a local end datetime without a timezone."""
    if not isinstance(value, datetime):
        raise InvalidHostEventFieldError(
            "ends_at", value, "must be a datetime"
        )

    if value.tzinfo is not None:
        raise InvalidHostEventFieldError(
            "ends_at", value, "must not have a timezone"
        )

    return value


def _end_from_json(value: object) -> datetime:
    """Parse an end datetime saved in ISO format."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            raise InvalidHostEventFieldError(
                "ends_at", value, "is not a valid ISO date and time"
            ) from None

    return _validate_end_time(value)


def _default_capacity(category: HostEventCategory) -> int:
    """Return the configured capacity for a new occurrence."""
    if category is HostEventCategory.NIGHT_PUB_CRAWL:
        return config.HOST_EVENT_PUB_CRAWL_CAPACITY

    return config.HOST_EVENT_TOUR_CAPACITY


def _validate_capacity(value: object) -> int:
    """Validate a persisted occurrence capacity."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise InvalidHostEventFieldError(
            "capacity", value, "must be a positive integer"
        )
    return value


class HostEvent(Activity):
    """One independently managed occurrence of an event organised by a host."""

    def __init__(
        self,
        title: str,
        description: str,
        city: str,
        country: str,
        location: str,
        category: HostEventCategory | str,
        price: Decimal | int | str,
        starts_at: datetime,
        ends_at: datetime,
        host_id: str,
        activity_id: str | None = None,
        *,
        _capacity: int | None = None,
    ) -> None:
        validated_description: str = _validate_event_text(
            "description", description
        )
        validated_country: str = _validate_event_text("country", country)
        validated_location: str = _validate_event_text("location", location)
        validated_category: HostEventCategory = _validate_category(category)
        validated_end: datetime = _validate_end_time(ends_at)

        if not is_safe_id(host_id):
            raise InvalidHostEventFieldError(
                "host_id",
                host_id,
                "must contain only letters, digits, '-' and '_'",
            )

        # Compare the datetimes before calling Activity.__init__, because the
        # base class increments its activity counter after successful validation.
        if (
            isinstance(starts_at, datetime)
            and starts_at.tzinfo is None
            and validated_end <= starts_at
        ):
            raise InvalidHostEventFieldError(
                "ends_at", ends_at, "must be later than starts_at"
            )

        capacity: int = (
            _default_capacity(validated_category)
            if _capacity is None
            else _validate_capacity(_capacity)
        )

        super().__init__(
            title,
            city,
            validated_location,
            price,
            starts_at,
            activity_id,
        )

        self._description: str = validated_description
        self._country: str = validated_country
        self._category: HostEventCategory = validated_category
        self._ends_at: datetime = validated_end
        self._host_id: str = host_id
        self._capacity: int = capacity

    @property
    def title(self) -> str:
        """The event title, using Activity.name for trip compatibility."""
        return self.name

    @property
    def description(self) -> str:
        return self._description

    @property
    def country(self) -> str:
        return self._country

    @property
    def category(self) -> HostEventCategory:
        return self._category

    @property
    def ends_at(self) -> datetime:
        return self._ends_at

    @property
    def host_id(self) -> str:
        return self._host_id

    @property
    def event_id(self) -> str:
        """The occurrence ID, shared with the Activity ID used by trips."""
        return self.activity_id

    @property
    def capacity(self) -> int:
        """The capacity frozen for this occurrence when it was created."""
        return self._capacity

    def describe(self) -> str:
        return (
            f"{super().describe()}"
            f"\nDescription: {self.description}"
            f"\nCountry: {self.country}"
            f"\nCategory: {self.category.value}"
            f"\nEnds: {self.ends_at:%Y-%m-%d %H:%M}"
            f"\nCapacity: {self.capacity}\n"
        )

    def to_dict(self) -> dict:
        """Convert the occurrence into JSON-compatible data."""
        data: dict = super().to_dict()
        data.update(
            {
                "type": "HostEvent",
                "description": self.description,
                "country": self.country,
                "category": self.category.value,
                "ends_at": self.ends_at.isoformat(),
                "host_id": self.host_id,
                "capacity": self.capacity,
            }
        )
        return data

    @classmethod
    def to_activity(cls, data: dict) -> HostEvent:
        """Rebuild a host event from the activity dictionary factory."""
        return cls(
            title=data["name"],
            description=data["description"],
            city=data["city"],
            country=data["country"],
            location=data["location"],
            category=data["category"],
            price=price_from_json(data["price"]),
            starts_at=_start_from_json(data["starts_at"]),
            ends_at=_end_from_json(data["ends_at"]),
            host_id=data["host_id"],
            activity_id=data.get("activity_id"),
            _capacity=data.get("capacity"),
        )