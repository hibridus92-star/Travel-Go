"""User: a traveller who accumulates travel points and purchases, with one JSON file per user."""
from __future__ import annotations

import json
import os
from datetime import date
from decimal import Decimal

import config

from exceptions.errors import (
    HostProfileAlreadySetError,
    HostProfileError,
    InsufficientPointsError,
    InvalidHostProfileError,
    InvalidPointsAmountError,
    InvalidPriceError,
    InvalidTravelPointsBalanceError,
    InvalidUserFileError,
    InvalidUserIdError,
    UserNotFoundError,
)
from models.host_profile import HostProfile
from models.identifiers import is_safe_id, new_id
from models.money import parse_price
from models.password import PasswordHash

USERS_DIR: str = os.path.join("data", "users")


def _user_path(user_id: str, directory: str) -> str:
    """Return the file path of a user, rejecting IDs that could escape the directory."""
    if not is_safe_id(user_id):
        raise InvalidUserIdError(user_id)
    return os.path.join(directory, f"{user_id}.json")


def _read_count(data: dict, field: str) -> int:
    """Read a whole number that is zero or more. A field that is missing counts as zero."""
    value: object = data.get(field, 0)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise InvalidUserFileError(field, f"{value!r} is not a whole number of zero or more")
    return value


class User:
    def __init__(self, name: str, surname: str, birth_date: date, city: str,
                 country: str, languages: list[str], user_id: str | None = None,
                 registered_on: date | None = None, password: str | None = None) -> None:
        self.name: str = name
        self.surname: str = surname
        self.birth_date: date = birth_date
        self.city: str = city
        self.country: str = country
        self.languages: list[str] = list(languages)

        # A new user gets a fresh ID; a user loaded from disk keeps the one it had.
        if user_id is None:
            user_id = new_id()
        self._user_id: str = user_id

        # The registration date is the day the account is created, unless a saved one is given.
        self._registered_on: date = date.today() if registered_on is None else registered_on

        # A new user has no points, no purchases and no host profile yet.
        self._travel_points: int = 0
        self._trips_purchased: int = 0
        self._total_paid: Decimal = Decimal("0.00")
        self._host_profile: HostProfile | None = None

        # Only a hash of the password is kept. A user without one comes from an older file.
        self._password: PasswordHash | None = None if password is None else PasswordHash.create(password)

    @property
    def user_id(self) -> str:
        """Return the user's unique ID (read-only)."""
        return self._user_id

    @property
    def host_profile(self) -> HostProfile | None:
        """Return the user's host profile, or None if they have not created one."""
        return self._host_profile

    def attach_host_profile(self, profile: HostProfile) -> None:
        """Attach a host profile belonging to this user.

        A profile cannot be replaced once attached, so its identity and reference
        counters cannot accidentally be lost.
        """
        if self._host_profile is not None:
            raise HostProfileAlreadySetError(self.user_id)

        if not isinstance(profile, HostProfile):
            raise InvalidHostProfileError(
                "profile", profile, "must be a HostProfile instance"
            )

        if profile.user_id != self.user_id:
            raise InvalidHostProfileError(
                "user_id",
                profile.user_id,
                f"must match the owning user's ID {self.user_id!r}",
            )

        self._host_profile = profile

    @property
    def has_password(self) -> bool:
        """True if the user is protected by a password."""
        return self._password is not None

    def set_password(self, password: str) -> None:
        """Protect the user with a new password. The rules are checked before anything changes."""
        self._password = PasswordHash.create(password)

    def check_password(self, password: str) -> bool:
        """True if the password is the one of the user. A user without one never matches."""
        return self._password is not None and self._password.matches(password)

    @property
    def registered_on(self) -> date:
        """Return the day the user registered (read-only)."""
        return self._registered_on

    @property
    def age(self) -> int:
        """Return the age today (read-only)."""
        return self.age_on(date.today())

    def age_on(self, day: date) -> int:
        """Calculate the age on a given day, subtracting one year if the birthday has not occurred yet.

        Someone born on 29 February turns a year older on 1 March in the years without a 29 February.
        """
        age: int = day.year - self.birth_date.year

        if (day.month, day.day) < (self.birth_date.month, self.birth_date.day):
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

    def is_new_user(self, today: date) -> bool:
        """True with no purchases and at most config.NEW_USER_MAX_DAYS days after registering.

        Only a new user can use a voucher, which is what makes vouchers a way to invite people.
        """
        return self._trips_purchased == 0 and (today - self._registered_on).days <= config.NEW_USER_MAX_DAYS

    def record_purchase(self, amount_paid: Decimal | int | str) -> None:
        """Count a purchased trip and add the amount actually paid to the total."""
        amount: Decimal = parse_price(amount_paid)

        self._trips_purchased += 1
        self._total_paid += amount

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
            'password': None if self._password is None else self._password.to_dict(),
            'host_profile': None if self.host_profile is None else self.host_profile.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> User:
        """Create a user from a dictionary, restoring their ID, points and host profile."""
        balance: int = data['travel_points']

        # Validate the saved balance before creating the user.
        if balance < 0:
            raise InvalidTravelPointsBalanceError(balance)

        # The purchase data is new, so files saved before it have none of it.
        registered_on: date = date.today()
        if 'registered_on' in data:
            try:
                registered_on = date.fromisoformat(data['registered_on'])
            except (TypeError, ValueError):
                raise InvalidUserFileError(
                    'registered_on',
                    f"{data['registered_on']!r} is not a valid ISO date",
                ) from None

        trips_purchased: int = _read_count(data, 'trips_purchased')

        try:
            total_paid: Decimal = parse_price(data.get('total_paid', "0.00"))
        except InvalidPriceError:
            raise InvalidUserFileError(
                'total_paid',
                f"{data['total_paid']!r} is not an amount of money",
            ) from None

        saved_password: object = data.get('password')
        password_hash: PasswordHash | None = None
        if saved_password is not None:
            try:
                password_hash = PasswordHash.from_dict(saved_password)  # type: ignore[arg-type]
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidUserFileError(
                    'password',
                    f"it is not a valid password hash ({error})",
                ) from None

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

        # The points and the purchases cannot go through the constructor.
        user._travel_points = balance
        user._trips_purchased = trips_purchased
        user._total_paid = total_paid
        user._password = password_hash

        # Older user files do not contain this field, so they load without a host profile.
        saved_host_profile: object = data.get('host_profile')
        if saved_host_profile is not None:
            try:
                profile: HostProfile = HostProfile.from_dict(saved_host_profile)
                user.attach_host_profile(profile)
            except HostProfileError as error:
                raise InvalidUserFileError(
                    'host_profile', str(error)
                ) from None

        return user

    def save(self, directory: str = USERS_DIR) -> None:
        """Save the user to '<directory>/<user_id>.json', creating the directory if needed."""
        path: str = _user_path(self.user_id, directory)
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
            raise UserNotFoundError(user_id) from None

        return cls.from_dict(data)