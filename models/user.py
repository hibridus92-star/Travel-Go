"""User: a traveller who accumulates travel points and purchases, with one JSON file per user."""
from __future__ import annotations

import json
import os
from datetime import date
from decimal import Decimal

import config
from exceptions.errors import (
    InsufficientPointsError,
    InvalidPointsAmountError,
    InvalidPriceError,
    InvalidTravelPointsBalanceError,
    InvalidUserFileError,
    InvalidUserIdError,
    UserNotFoundError,
)
from models.identifiers import is_safe_id, new_id
from models.money import parse_price

USERS_DIR: str = os.path.join("data", "users")


def _user_path(user_id: str, directory: str) -> str:
    """Return the file path of a user, rejecting IDs that could escape the directory."""
    if not is_safe_id(user_id):
        raise InvalidUserIdError(user_id)
    return os.path.join(directory, f"{user_id}.json")


def _birthday_in(birth_date: date, year: int) -> date:
    """The day a birthday is celebrated in a year.

    Someone born on 29 February celebrates on 28 February in the years that are not leap years.
    """
    try:
        return birth_date.replace(year=year)
    except ValueError:  # 29 February in a year without 29 February
        return date(year, 2, 28)


def _read_count(data: dict, field: str) -> int:
    """Read a whole number that is zero or more. A field that is missing counts as zero."""
    value: object = data.get(field, 0)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise InvalidUserFileError(field, f"{value!r} is not a whole number of zero or more")
    return value


class User:
    def __init__(self, name: str, surname: str, birth_date: date, city: str,
                 country: str, languages: list[str], user_id: str | None = None,
                 registered_on: date | None = None) -> None:
        self.name: str = name
        self.surname: str = surname
        self.birth_date: date = birth_date
        self.city: str = city
        self.country: str = country
        self.languages: list[str] = list(languages)  # copy, so the caller's list is not shared

        # A new user gets a fresh ID; a user loaded from disk keeps the one it had
        if user_id is None:
            user_id = new_id()
        self._user_id: str = user_id

        # The registration date is the day the account is created, unless a saved one is given
        self._registered_on: date = date.today() if registered_on is None else registered_on

        # A new user has no points, no purchases and is not a guide yet
        self._travel_points: int = 0
        self._trips_purchased: int = 0
        self._total_paid: Decimal = Decimal("0.00")
        self._last_birthday_award_year: int | None = None
        self.guide_profile: object | None = None

    @property
    def user_id(self) -> str:
        """Return the user's unique ID (read-only)."""
        return self._user_id

    @property
    def registered_on(self) -> date:
        """Return the day the user registered (read-only)."""
        return self._registered_on

    @property
    def age(self) -> int:
        """Calculate the age, subtracting one year if the birthday has not occurred yet."""
        today: date = date.today()
        age: int = today.year - self.birth_date.year

        if (today.month, today.day) < (self.birth_date.month, self.birth_date.day):
            age -= 1

        return age

    @property
    def travel_points(self) -> int:
        """Return the user's current travel points balance (read-only)."""
        return self._travel_points

    @property
    def trips_purchased(self) -> int:
        """Return how many trips the user has purchased (read-only)."""
        return self._trips_purchased

    @property
    def total_paid(self) -> Decimal:
        """Return the total amount the user has paid for trips (read-only)."""
        return self._total_paid

    @property
    def last_birthday_award_year(self) -> int | None:
        """Return the year of the last birthday that gave points, or None (read-only)."""
        return self._last_birthday_award_year

    def record_purchase(self, amount_paid: Decimal | int | str) -> None:
        """Count a purchased trip and add the amount actually paid to the total."""
        amount: Decimal = parse_price(amount_paid)  # validate before changing anything

        self._trips_purchased += 1
        self._total_paid += amount

    def award_birthday_points(self, today: date) -> int:
        """Give the birthday points if a birthday has passed since the last award.

        Meant to be called when the user logs in. A birthday gives points only if it is after
        the registration day, and at most once: if several birthdays passed without logging in,
        one award is given for the latest and the missed ones are lost. Returns the points
        given, which is 0 when there is nothing to award.
        """
        birthday: date = _birthday_in(self.birth_date, today.year)
        if birthday > today:  # this year's birthday has not come yet, so the latest one was last year
            birthday = _birthday_in(self.birth_date, today.year - 1)

        already_awarded: bool = (
            self._last_birthday_award_year is not None and birthday.year <= self._last_birthday_award_year
        )
        if birthday <= self._registered_on or already_awarded:
            return 0

        self.earn_points(config.POINTS_PER_BIRTHDAY)
        self._last_birthday_award_year = birthday.year
        return config.POINTS_PER_BIRTHDAY

    def earn_points(self, amount: int) -> None:
        """Add travel points to the user's balance."""
        if amount <= 0:
            raise InvalidPointsAmountError(amount)

        self._travel_points += amount

    def redeem_points(self, amount: int) -> None:
        """Redeem travel points if the user has enough points."""
        if amount <= 0:
            raise InvalidPointsAmountError(amount)

        if amount > self._travel_points:
            raise InsufficientPointsError(amount, self._travel_points)

        self._travel_points -= amount

    def to_dict(self) -> dict:
        """Convert the user into a dictionary suitable for JSON."""
        return {
            'user_id': self.user_id,
            'name': self.name,
            'surname': self.surname,
            'birth_date': self.birth_date.isoformat(),
            'city': self.city,
            'country': self.country,
            'languages': list(self.languages),
            'travel_points': self.travel_points,
            'registered_on': self.registered_on.isoformat(),
            'trips_purchased': self.trips_purchased,
            'total_paid': str(self.total_paid),
            'last_birthday_award_year': self.last_birthday_award_year,
        }

    @classmethod
    def from_dict(cls, data: dict) -> User:
        """Create a user from a dictionary, restoring their ID and travel points."""
        balance: int = data['travel_points']

        # Validate the saved balance before creating the user.
        if balance < 0:
            raise InvalidTravelPointsBalanceError(balance)

        # The purchase data is new, so files saved before it have none of it.
        registered_on: date = date.today()  # an older user is treated as registered now: no past points
        if 'registered_on' in data:
            try:
                registered_on = date.fromisoformat(data['registered_on'])
            except (TypeError, ValueError):
                raise InvalidUserFileError('registered_on', f"{data['registered_on']!r} is not a valid ISO date") from None
        trips_purchased: int = _read_count(data, 'trips_purchased')
        try:
            total_paid: Decimal = parse_price(data.get('total_paid', "0.00"))
        except InvalidPriceError:
            raise InvalidUserFileError('total_paid', f"{data['total_paid']!r} is not an amount of money") from None
        award_year: object = data.get('last_birthday_award_year')
        if award_year is not None and (isinstance(award_year, bool) or not isinstance(award_year, int)):
            raise InvalidUserFileError('last_birthday_award_year', f"{award_year!r} is not a year")

        user: User = cls(
            name=data['name'],
            surname=data['surname'],
            birth_date=date.fromisoformat(data['birth_date']),
            city=data['city'],
            country=data['country'],
            languages=data['languages'],
            user_id=data['user_id'],
            registered_on=registered_on,
        )

        # The points and the purchases cannot go through the constructor, so they are restored here.
        user._travel_points = balance
        user._trips_purchased = trips_purchased
        user._total_paid = total_paid
        user._last_birthday_award_year = award_year  # type: ignore[assignment]

        return user

    def save(self, directory: str = USERS_DIR) -> None:
        """Save the user to '<directory>/<user_id>.json', creating the directory if needed."""
        path: str = _user_path(self.user_id, directory)  # validate before touching the disk
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=4)

    @classmethod
    def load(cls, user_id: str, directory: str = USERS_DIR) -> User:
        """Load the user with the given ID from the directory."""
        path: str = _user_path(user_id, directory)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data: dict = json.load(f)
        except FileNotFoundError:
            # Hide the low-level error: the caller only needs to know the user does not exist.
            raise UserNotFoundError(user_id) from None

        return cls.from_dict(data)
