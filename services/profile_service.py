"""Profile service: creating profiles, logging in and the loyalty summary of a user."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import config
from models.user import User
from repositories.user_repository import UserRepository
from exceptions.errors import InvalidInputError, PasswordAlreadySetError, WrongPasswordError
from services.input_parsing import check_birth_date, clean_text


@dataclass(frozen=True)
class HostProgress:
    """How far a user is from the requirements to become a host."""

    trips_purchased: int
    trips_required: int
    total_paid: Decimal
    paid_required: Decimal
    speaks_english: bool

    @property
    def meets_requirements(self) -> bool:
        return (
            self.trips_purchased >= self.trips_required
            and self.total_paid >= self.paid_required
            and self.speaks_english
        )


def create_profile(users: UserRepository, name: str, surname: str, birth_date: date, city: str,
                   country: str, languages: list[str], password: str, today: date) -> User:
    """Check the values, create the user protected by a password and save it.

    The interface reads and converts what a person types (see services.input_parsing), and the
    rules are checked here again, so a profile can never be created with invalid data.
    """
    if not languages:
        raise InvalidInputError("Languages", "write at least one")
    user: User = User(
        clean_text("Name", name),
        clean_text("Surname", surname),
        check_birth_date(birth_date, today),
        clean_text("City", city),
        clean_text("Country", country),
        languages,  # User copies the list itself
        registered_on=today,
        password=password,  # the user keeps only a hash of it
    )
    users.save(user)
    return user


def log_in(user: User, password: str) -> None:
    """Check the password of a user. Nothing else happens when it is right, and a wrong one raises WrongPasswordError."""
    if not user.check_password(password):
        raise WrongPasswordError(user.user_id)


def set_first_password(users: UserRepository, user: User, password: str) -> None:
    """Give a password to a profile that was saved before passwords existed, and save it.

    A profile that already has a password cannot be changed this way.
    """
    if user.has_password:
        raise PasswordAlreadySetError(user.user_id)
    user.set_password(password)
    users.save(user)


def host_progress(user: User) -> HostProgress:
    return HostProgress(
        trips_purchased=user.trips_purchased,
        trips_required=config.HOST_MIN_TRIPS,
        total_paid=user.total_paid,
        paid_required=config.HOST_MIN_TOTAL_PAID,
        speaks_english=config.HOST_LANGUAGE in user.languages,
    )
