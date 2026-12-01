"""Tests for the loyalty data of a User: registration day, purchases and birthday points."""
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


# --- birthday points ------------------------------------------------------
# Born on 10 March 2000 and registered on 1 January 2026 unless a test says otherwise.

def test_nothing_is_awarded_before_the_first_birthday_after_registering() -> None:
    user: User = make_user()
    assert user.award_birthday_points(date(2026, 3, 9)) == 0
    assert user.travel_points == 0
    assert user.last_birthday_award_year is None


def test_the_first_birthday_after_registering_gives_the_points() -> None:
    user: User = make_user()
    assert user.award_birthday_points(date(2026, 3, 10)) == config.POINTS_PER_BIRTHDAY
    assert user.travel_points == config.POINTS_PER_BIRTHDAY
    assert user.last_birthday_award_year == 2026


def test_a_birthday_is_awarded_late_if_the_user_logs_in_afterwards() -> None:
    user: User = make_user()
    assert user.award_birthday_points(date(2026, 6, 1)) == config.POINTS_PER_BIRTHDAY


def test_a_birthday_is_awarded_only_once() -> None:
    user: User = make_user()
    user.award_birthday_points(date(2026, 3, 10))
    assert user.award_birthday_points(date(2026, 3, 10)) == 0
    assert user.award_birthday_points(date(2026, 12, 31)) == 0
    assert user.award_birthday_points(date(2027, 3, 9)) == 0  # still the 2026 birthday
    assert user.travel_points == config.POINTS_PER_BIRTHDAY


def test_the_next_year_gives_points_again() -> None:
    user: User = make_user()
    user.award_birthday_points(date(2026, 3, 10))
    assert user.award_birthday_points(date(2027, 3, 10)) == config.POINTS_PER_BIRTHDAY
    assert user.travel_points == 2 * config.POINTS_PER_BIRTHDAY
    assert user.last_birthday_award_year == 2027


def test_missed_birthdays_are_lost_and_only_the_latest_is_awarded() -> None:
    user: User = make_user()
    user.award_birthday_points(date(2026, 3, 10))
    assert user.award_birthday_points(date(2029, 6, 1)) == config.POINTS_PER_BIRTHDAY  # 2027 and 2028 are lost
    assert user.travel_points == 2 * config.POINTS_PER_BIRTHDAY
    assert user.last_birthday_award_year == 2029


def test_registering_on_the_birthday_does_not_give_points_that_day() -> None:
    user: User = make_user(registered_on=date(2026, 3, 10))
    assert user.award_birthday_points(date(2026, 3, 10)) == 0
    assert user.award_birthday_points(date(2027, 3, 10)) == config.POINTS_PER_BIRTHDAY


def test_registering_just_after_the_birthday_waits_for_the_next_one() -> None:
    user: User = make_user(registered_on=date(2026, 3, 11))
    assert user.award_birthday_points(date(2026, 12, 1)) == 0
    assert user.award_birthday_points(date(2027, 3, 10)) == config.POINTS_PER_BIRTHDAY


def test_a_leap_day_birthday_is_celebrated_on_28_february_in_other_years() -> None:
    user: User = make_user(birth_date=date(2000, 2, 29), registered_on=date(2026, 6, 1))
    assert user.award_birthday_points(date(2027, 2, 27)) == 0
    assert user.award_birthday_points(date(2027, 2, 28)) == config.POINTS_PER_BIRTHDAY  # 2027 is not a leap year
    assert user.award_birthday_points(date(2028, 2, 28)) == 0  # in 2028 it moves to the 29th
    assert user.award_birthday_points(date(2028, 2, 29)) == config.POINTS_PER_BIRTHDAY


def test_the_points_come_from_the_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "POINTS_PER_BIRTHDAY", 55)
    user: User = make_user()
    assert user.award_birthday_points(date(2026, 3, 10)) == 55
    assert user.travel_points == 55


# --- saving ---------------------------------------------------------------

def test_the_loyalty_data_survives_a_round_trip() -> None:
    user: User = make_user()
    user.record_purchase("107.70")
    user.award_birthday_points(date(2026, 3, 10))

    loaded: User = User.from_dict(user.to_dict())

    assert loaded.registered_on == REGISTERED
    assert loaded.trips_purchased == 1
    assert loaded.total_paid == Decimal("107.70")
    assert loaded.last_birthday_award_year == 2026
    assert loaded.travel_points == config.POINTS_PER_BIRTHDAY
    assert loaded.to_dict() == user.to_dict()


def test_a_loaded_user_does_not_get_the_same_birthday_twice() -> None:
    user: User = make_user()
    user.award_birthday_points(date(2026, 3, 10))
    loaded: User = User.from_dict(user.to_dict())
    assert loaded.award_birthday_points(date(2026, 3, 10)) == 0


def test_the_dictionary_uses_text_for_the_day_and_the_money() -> None:
    saved: dict = make_user().to_dict()
    assert saved["registered_on"] == "2026-01-01"
    assert saved["total_paid"] == "0.00"
    assert saved["last_birthday_award_year"] is None


def test_a_file_saved_before_the_loyalty_data_still_loads() -> None:
    saved: dict = make_user().to_dict()
    for field in ("registered_on", "trips_purchased", "total_paid", "last_birthday_award_year"):
        del saved[field]

    loaded: User = User.from_dict(saved)

    assert loaded.registered_on == date.today()  # an older user counts as registered now: no points for the past
    assert loaded.trips_purchased == 0
    assert loaded.total_paid == Decimal("0.00")
    assert loaded.last_birthday_award_year is None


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
        ("last_birthday_award_year", "2026"),
        ("last_birthday_award_year", True),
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
