"""Tests for the loyalty data of a User: registration day, purchases and new users."""
from datetime import date
from decimal import Decimal

import pytest

import config
from exceptions.errors import InvalidPriceError, InvalidUserFileError, UserStorageError
from models.user import User

REGISTERED: date = date(2026, 1, 1)


def make_user(birth_date: date = date(2000, 3, 10), registered_on: date = REGISTERED) -> User:
    return User("Ana", "Lopez", birth_date, "Murcia", "Spain", ["es"], user_id="ana", registered_on=registered_on)


# --- registration day -----------------------------------------------------

def test_the_registration_day_is_stored_and_read_only() -> None:
    user: User = make_user()
    assert user.registered_on == REGISTERED
    with pytest.raises(AttributeError):
        user.registered_on = date(2020, 1, 1)  # type: ignore[misc]


def test_a_new_user_registers_today_unless_told_otherwise() -> None:
    assert User("Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es"]).registered_on == date.today()


# --- purchases ------------------------------------------------------------

def test_a_new_user_has_no_purchases() -> None:
    user: User = make_user()
    assert user.trips_purchased == 0
    assert user.total_paid == Decimal("0.00")


def test_a_purchase_is_counted_and_added_to_the_total() -> None:
    user: User = make_user()
    user.record_purchase("107.70")
    user.record_purchase(Decimal("40.30"))
    assert user.trips_purchased == 2
    assert user.total_paid == Decimal("148.00")


def test_the_total_has_no_rounding_errors() -> None:
    user: User = make_user()
    for _ in range(3):
        user.record_purchase("0.10")
    assert user.total_paid == Decimal("0.30")  # with floats, 0.1 + 0.1 + 0.1 is 0.30000000000000004


def test_a_free_purchase_still_counts() -> None:
    user: User = make_user()
    user.record_purchase(0)
    assert user.trips_purchased == 1
    assert user.total_paid == Decimal("0.00")


@pytest.mark.parametrize("bad_amount", [-1, "12.345", 9.99, "abc", None])
def test_an_invalid_amount_is_rejected_and_nothing_changes(bad_amount: object) -> None:
    user: User = make_user()
    user.record_purchase("10.00")
    with pytest.raises(InvalidPriceError):
        user.record_purchase(bad_amount)  # type: ignore[arg-type]
    assert user.trips_purchased == 1
    assert user.total_paid == Decimal("10.00")


def test_the_purchase_data_cannot_be_assigned_directly() -> None:
    user: User = make_user()
    with pytest.raises(AttributeError):
        user.trips_purchased = 5  # type: ignore[misc]
    with pytest.raises(AttributeError):
        user.total_paid = Decimal("500.00")  # type: ignore[misc]


# --- saving ---------------------------------------------------------------

def test_the_loyalty_data_survives_a_round_trip() -> None:
    user: User = make_user()
    user.record_purchase("107.70")
    user.earn_points(40)

    loaded: User = User.from_dict(user.to_dict())

    assert loaded.registered_on == REGISTERED
    assert loaded.trips_purchased == 1
    assert loaded.total_paid == Decimal("107.70")
    assert loaded.travel_points == 40
    assert loaded.to_dict() == user.to_dict()


def test_the_dictionary_uses_text_for_the_day_and_the_money() -> None:
    saved: dict = make_user().to_dict()
    assert saved["registered_on"] == "2026-01-01"
    assert saved["total_paid"] == "0.00"


def test_the_saved_data_has_no_trace_of_birthday_points() -> None:
    assert "last_birthday_award_year" not in make_user().to_dict()


def test_a_file_saved_when_birthdays_gave_points_still_loads_and_ignores_that_field() -> None:
    saved: dict = make_user().to_dict()
    saved["last_birthday_award_year"] = 2026  # written by an earlier version

    loaded: User = User.from_dict(saved)

    assert "last_birthday_award_year" not in loaded.to_dict()
    assert loaded.travel_points == 0


def test_a_file_saved_before_the_loyalty_data_still_loads() -> None:
    saved: dict = make_user().to_dict()
    for field in ("registered_on", "trips_purchased", "total_paid"):
        del saved[field]

    loaded: User = User.from_dict(saved)

    assert loaded.registered_on == date.today()  # an older user counts as registered now
    assert loaded.trips_purchased == 0
    assert loaded.total_paid == Decimal("0.00")


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("registered_on", "yesterday"),
        ("registered_on", 20260101),
        ("trips_purchased", -1),
        ("trips_purchased", 1.5),
        ("trips_purchased", True),
        ("trips_purchased", "3"),
        ("total_paid", "-5.00"),
        ("total_paid", "lots"),
        ("total_paid", 9.99),
    ],
)
def test_a_saved_value_that_does_not_make_sense_is_rejected_and_names_the_field(field: str, bad_value: object) -> None:
    saved: dict = make_user().to_dict()
    saved[field] = bad_value
    with pytest.raises(InvalidUserFileError) as error:
        User.from_dict(saved)
    assert error.value.field == field


def test_user_file_errors_belong_to_the_storage_family() -> None:
    saved: dict = make_user().to_dict()
    saved["trips_purchased"] = -1
    with pytest.raises(UserStorageError):
        User.from_dict(saved)


# --- new users ------------------------------------------------------------

@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (date(2026, 1, 1), True),  # the day of registration
        (date(2026, 1, 31), True),  # 30 days later: the last day
        (date(2026, 2, 1), False),  # 31 days later
        (date(2026, 12, 1), False),
    ],
)
def test_a_user_is_new_for_thirty_days_after_registering(today: date, expected: bool) -> None:
    assert make_user(registered_on=REGISTERED).is_new_user(today) is expected


def test_a_purchase_ends_the_new_user_status_even_on_the_first_day() -> None:
    user: User = make_user(registered_on=REGISTERED)
    user.record_purchase("0.00")  # even a free trip counts as a purchase
    assert not user.is_new_user(REGISTERED)


def test_the_new_user_period_comes_from_the_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "NEW_USER_MAX_DAYS", 5)
    user: User = make_user(registered_on=REGISTERED)
    assert user.is_new_user(date(2026, 1, 6))
    assert not user.is_new_user(date(2026, 1, 7))
