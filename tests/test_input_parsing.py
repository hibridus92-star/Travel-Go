"""Tests for the rules that turn typed text into values."""

from datetime import date, datetime

import pytest

from exceptions.errors import InvalidInputError
from services.input_parsing import (
    check_birth_date,
    clean_text,
    parse_birth_date,
    parse_iso_date,
    parse_languages,
    parse_local_datetime,
    parse_new_password,
    parse_points,
    parse_trip_start,
)

TODAY: date = date(2026, 11, 30)


# --- text -----------------------------------------------------------------

def test_clean_text_removes_surrounding_spaces() -> None:
    assert clean_text("Name", "  Ana ") == "Ana"


@pytest.mark.parametrize("empty", ["", "   ", "\t\n"])
def test_clean_text_rejects_an_empty_text_and_names_the_field(empty: str) -> None:
    with pytest.raises(InvalidInputError) as error:
        clean_text("Surname", empty)
    assert error.value.field == "Surname"


# --- dates ----------------------------------------------------------------

def test_a_date_is_read_as_year_month_day() -> None:
    assert parse_iso_date("Start date", " 2027-03-14 ") == date(2027, 3, 14)


@pytest.mark.parametrize(
    "bad",
    ["", "tomorrow", "14/03/2027", "2027-13-01", "2027-02-30", "20270314x"],
)
def test_a_date_that_is_not_valid_is_rejected_and_the_message_says_how_to_write_it(bad: str) -> None:
    with pytest.raises(InvalidInputError) as error:
        parse_iso_date("Start date", bad)
    assert error.value.field == "Start date"
    assert "YYYY-MM-DD" in error.value.reason


def test_a_birth_date_must_be_in_the_past() -> None:
    assert parse_birth_date("2000-03-10", TODAY) == date(2000, 3, 10)
    assert parse_birth_date("2026-11-29", TODAY) == date(2026, 11, 29)
    for text in ("2026-11-30", "2027-01-01"):
        with pytest.raises(InvalidInputError) as error:
            parse_birth_date(text, TODAY)
        assert error.value.field == "Birth date"


def test_check_birth_date_works_on_a_date_that_is_already_parsed() -> None:
    assert check_birth_date(date(2000, 1, 1), TODAY) == date(2000, 1, 1)
    with pytest.raises(InvalidInputError):
        check_birth_date(TODAY, TODAY)


def test_a_trip_can_start_today_but_not_in_the_past() -> None:
    assert parse_trip_start("2026-11-30", TODAY) == TODAY
    assert parse_trip_start("2027-03-12", TODAY) == date(2027, 3, 12)
    with pytest.raises(InvalidInputError) as error:
        parse_trip_start("2026-11-29", TODAY)
    assert error.value.field == "Start date"


# --- local date and time --------------------------------------------------

def test_a_local_datetime_is_read_as_date_and_time() -> None:
    result: datetime = parse_local_datetime(
        "Event start",
        "2027-03-14 10:30",
    )

    assert result == datetime(2027, 3, 14, 10, 30)
    assert result.tzinfo is None


def test_a_local_datetime_accepts_surrounding_spaces() -> None:
    result: datetime = parse_local_datetime(
        "Event start",
        "  2027-03-14 10:30  ",
    )

    assert result == datetime(2027, 3, 14, 10, 30)


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "   ",
        "tomorrow",
        "14/03/2027 10:30",
        "2027-13-01 10:30",
        "2027-02-30 10:30",
        "2027-03-14",
        "2027-03-14T10:30",
        "2027-03-14 10:30:00",
        "2027-03-14 10:30Z",
        "2027-03-14 10:30+01:00",
        "2027-03-14 24:00",
        "2027-03-14 10:60",
        "2027-3-14 10:30",
        "2027-03-14 9:30",
    ],
)
def test_invalid_local_datetimes_are_rejected(bad: str) -> None:
    with pytest.raises(InvalidInputError) as error:
        parse_local_datetime("Event start", bad)

    assert error.value.field == "Event start"
    assert "YYYY-MM-DD HH:MM" in error.value.reason
    assert "without a timezone" in error.value.reason


def test_local_datetime_can_represent_midnight() -> None:
    assert parse_local_datetime(
        "Event start",
        "2027-03-14 00:00",
    ) == datetime(2027, 3, 14, 0, 0)


def test_local_datetime_can_represent_the_last_minute_of_the_day() -> None:
    assert parse_local_datetime(
        "Event end",
        "2027-03-14 23:59",
    ) == datetime(2027, 3, 14, 23, 59)


# --- travel points ---------------------------------------------------------

@pytest.mark.parametrize(
    ("text", "expected"),
    [("0", 0), ("25", 25), ("  100  ", 100), ("0007", 7)],
)
def test_points_are_read_as_whole_non_negative_numbers(text: str, expected: int) -> None:
    assert parse_points(text) == expected


@pytest.mark.parametrize(
    "bad",
    ["", "   ", "-1", "1.5", "1.0", "many", "10 points"],
)
def test_points_that_are_not_whole_non_negative_numbers_are_rejected(bad: str) -> None:
    with pytest.raises(InvalidInputError) as error:
        parse_points(bad)
    assert error.value.field == "Points"
    assert "whole number" in error.value.reason


# --- languages ------------------------------------------------------------

@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("es, en", ["es", "en"]),
        ("ES,EN", ["es", "en"]),
        ("  en  ", ["en"]),
        ("es, , en,", ["es", "en"]),
        ("es, es, ES", ["es"]),
    ],
)
def test_languages_are_read_as_lower_case_codes_without_repeats(text: str, expected: list) -> None:
    assert parse_languages(text) == expected


@pytest.mark.parametrize("empty", ["", "  ", ",", " , , "])
def test_at_least_one_language_is_needed(empty: str) -> None:
    with pytest.raises(InvalidInputError) as error:
        parse_languages(empty)
    assert error.value.field == "Languages"


# --- passwords ------------------------------------------------------------

def test_a_password_typed_twice_the_same_is_accepted_untouched() -> None:
    assert parse_new_password("  pass 1234 ", "  pass 1234 ") == "  pass 1234 "


def test_two_different_passwords_are_rejected() -> None:
    with pytest.raises(InvalidInputError) as error:
        parse_new_password("pass-1234", "pass-1235")
    assert error.value.field == "Password"
    assert "not the same" in error.value.reason


@pytest.mark.parametrize("bad", ["", "short", "        "])
def test_a_password_that_breaks_the_rules_is_rejected_before_comparing(bad: str) -> None:
    with pytest.raises(InvalidInputError) as error:
        parse_new_password(bad, bad)
    assert error.value.field == "Password"