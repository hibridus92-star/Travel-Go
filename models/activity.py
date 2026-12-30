"""Activity hierarchy: Activity, GuideTour and Pubcrawl."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from exceptions.errors import (
    InvalidActivityCityError,
    InvalidActivityIdError,
    InvalidActivityNameError,
    InvalidStartTimeError,
    InvalidTypeError,
)
from models.identifiers import is_safe_id, new_id
from models.money import parse_price, price_from_json


def _validate_name(name: object) -> str:
    """Return the name without surrounding spaces, or raise if it is not usable."""
    if not isinstance(name, str) or not name.strip():
        raise InvalidActivityNameError(name)
    return name.strip()


def _validate_city(city: object) -> str:
    """Return the city without surrounding spaces, or raise if it is not usable."""
    if not isinstance(city, str) or not city.strip():
        raise InvalidActivityCityError(city)
    return city.strip()


def _validate_activity_id(activity_id: object) -> str:
    """Return the ID if it is safe to use in a file or a catalogue, or raise."""
    if not is_safe_id(activity_id):
        raise InvalidActivityIdError(activity_id)
    return activity_id  # type: ignore[return-value]


def _validate_start(starts_at: object) -> datetime:
    """Return the start if it is a datetime without time zone, or raise."""
    if not isinstance(starts_at, datetime):
        raise InvalidStartTimeError(starts_at, "it must be a datetime (a date and a time)")
    if starts_at.tzinfo is not None:
        raise InvalidStartTimeError(
            starts_at,
            "it must not have a time zone, use the local time of the destination",
        )
    return starts_at


def _start_from_json(value: object) -> datetime:
    """Read a start saved as text in ISO format."""
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            raise InvalidStartTimeError(
                value, "it is not a valid ISO date and time"
            ) from None
    return _validate_start(value)


class Activity:
    events_count: int = 0

    def __init__(
        self,
        name: str,
        city: str,
        location: str,
        price: Decimal | int | str,
        starts_at: datetime,
        activity_id: str | None = None,
    ) -> None:
        self._name: str = _validate_name(name)
        self._city: str = _validate_city(city)
        self.location: str = location
        self._price: Decimal = parse_price(price)
        self._starts_at: datetime = _validate_start(starts_at)
        self._activity_id: str = (
            new_id() if activity_id is None else _validate_activity_id(activity_id)
        )
        Activity.events_count += 1

    @property
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        self._name = _validate_name(value)

    @property
    def price(self) -> Decimal:
        return self._price

    @price.setter
    def price(self, value: Decimal | int | str) -> None:
        self._price = parse_price(value)

    @property
    def city(self) -> str:
        """The city where the activity takes place. It cannot change."""
        return self._city

    @property
    def activity_id(self) -> str:
        """The ID of the activity: fixed in the catalogue, or generated for a new one."""
        return self._activity_id

    @property
    def starts_at(self) -> datetime:
        """The start of the activity. It cannot change."""
        return self._starts_at

    def describe(self) -> str:
        return (
            f"\nEvent: {self.name}\nCity: {self.city}\nLocation: {self.location}"
            f"\nStarts: {self.starts_at:%Y-%m-%d %H:%M}\nPrice: {self.price}"
        )

    def __lt__(self, other: Activity) -> bool:
        return self.price < other.price

    def to_dict(self) -> dict:
        """Convert the activity to a dictionary.

        The price is saved as text because JSON has no exact decimal type.
        """
        return {
            "activity_id": self.activity_id,
            "name": self.name,
            "city": self.city,
            "location": self.location,
            "price": str(self.price),
            "starts_at": self.starts_at.isoformat(),
        }

    @staticmethod
    def activity_from_dict(data: dict) -> Activity:
        """Build the right subclass from a dictionary, based on its 'type' field."""
        activity_type: str = data["type"]

        if activity_type == "GuideTour":
            return GuideTour.to_activity(data)

        if activity_type == "Pubcrawl":
            return Pubcrawl.to_activity(data)

        if activity_type == "HostEvent":
            # Local import avoids a circular import: HostEvent extends Activity.
            from models.host_event import HostEvent

            return HostEvent.to_activity(data)

        raise InvalidTypeError(activity_type)


class GuideTour(Activity):
    def __init__(
        self,
        name: str,
        city: str,
        location: str,
        price: Decimal | int | str,
        starts_at: datetime,
        tips_included: bool,
        activity_id: str | None = None,
    ) -> None:
        super().__init__(name, city, location, price, starts_at, activity_id)
        self.tips_included: bool = tips_included

    def describe(self) -> str:
        return f"{super().describe()}\nTips included: {self.tips_included}\n"

    def to_dict(self) -> dict:
        data: dict = super().to_dict()
        data["tips_included"] = self.tips_included
        data["type"] = "GuideTour"
        return data

    @classmethod
    def to_activity(cls, data: dict) -> GuideTour:
        return cls(
            data["name"],
            data["city"],
            data["location"],
            price_from_json(data["price"]),
            _start_from_json(data["starts_at"]),
            data["tips_included"],
            data.get("activity_id"),
        )


class Pubcrawl(Activity):
    def __init__(
        self,
        name: str,
        city: str,
        location: str,
        price: Decimal | int | str,
        starts_at: datetime,
        drinks_included: int,
        activity_id: str | None = None,
    ) -> None:
        super().__init__(name, city, location, price, starts_at, activity_id)
        self.drinks_included: int = drinks_included

    def describe(self) -> str:
        return f"{super().describe()}\nDrinks included: {self.drinks_included}\n"

    def to_dict(self) -> dict:
        data: dict = super().to_dict()
        data["drinks_included"] = self.drinks_included
        data["type"] = "Pubcrawl"
        return data

    @classmethod
    def to_activity(cls, data: dict) -> Pubcrawl:
        return cls(
            data["name"],
            data["city"],
            data["location"],
            price_from_json(data["price"]),
            _start_from_json(data["starts_at"]),
            data["drinks_included"],
            data.get("activity_id"),
        )