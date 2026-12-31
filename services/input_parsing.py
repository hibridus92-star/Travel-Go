"""Turn the text a person types into clean values, or explain what is wrong.

The console and any future interface share these rules, so none of them lives in the interface.
"""
from datetime import date, datetime

from exceptions.errors import InvalidInputError, InvalidPasswordError
from models.password import check_password_rules


def clean_text(field: str, value: str) -> str:
    """Return the text without surrounding spaces. An empty text is not accepted."""
    cleaned: str = value.strip()
    if not cleaned:
        raise InvalidInputError(field, "it cannot be empty")
    return cleaned


def parse_iso_date(field: str, text: str) -> date:
    """Read a date written as YYYY-MM-DD, for example 2027-03-14."""
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        raise InvalidInputError(field, f"'{text.strip()}' is not a date, write it as YYYY-MM-DD") from None


def parse_local_datetime(field: str, text: str) -> datetime:
    """Read a local date and time written as YYYY-MM-DD HH:MM.

    Timezone information and seconds are not accepted. The returned datetime
    is naive and represents the local time at the event destination.
    """
    cleaned: str = text.strip()
    expected_format: str = "%Y-%m-%d %H:%M"

    try:
        parsed: datetime = datetime.strptime(cleaned, expected_format)
    except ValueError:
        raise InvalidInputError(
            field,
            (
                f"'{cleaned}' is not a valid date and time. "
                "Write it as YYYY-MM-DD HH:MM using local time without a timezone."
            ),
        ) from None

    # strptime accepts some non-zero-padded values. The round-trip check
    # requires the exact format documented in the prompt.
    if parsed.strftime(expected_format) != cleaned:
        raise InvalidInputError(
            field,
            (
                f"'{cleaned}' is not a valid date and time. "
                "Write it as YYYY-MM-DD HH:MM using local time without a timezone."
            ),
        )

    return parsed


def check_birth_date(birth_date: date, today: date) -> date:
    """A birth date cannot be today or in the future."""
    if birth_date >= today:
        raise InvalidInputError("Birth date", "it must be in the past")
    return birth_date


def parse_birth_date(text: str, today: date) -> date:
    """Read a birth date written as YYYY-MM-DD."""
    return check_birth_date(parse_iso_date("Birth date", text), today)


def parse_trip_start(text: str, today: date) -> date:
    """Read the first day of a trip, which cannot be in the past."""
    start: date = parse_iso_date("Start date", text)
    if start < today:
        raise InvalidInputError("Start date", "a trip cannot start in the past")
    return start


def parse_points(text: str) -> int:
    """Read a whole number of travel points, allowing zero but not negative values."""
    cleaned: str = text.strip()
    if not cleaned.isdecimal():
        raise InvalidInputError("Points", "write a whole number of zero or more")
    try:
        return int(cleaned)
    except ValueError:
        # Also handle inputs that exceed Python's integer-string conversion limit.
        raise InvalidInputError("Points", "write a whole number of zero or more") from None


def parse_languages(text: str) -> list[str]:
    """Read languages separated by commas ('es, en') as lower-case codes without repeats."""
    languages: list[str] = []
    for part in text.split(","):
        code: str = part.strip().lower()
        if code and code not in languages:
            languages.append(code)
    if not languages:
        raise InvalidInputError("Languages", "write at least one, separated by commas (for example es, en)")
    return languages


def parse_new_password(password: str, confirmation: str) -> str:
    """Check a new password and that it was typed the same twice. It is not trimmed: spaces can be part of it."""
    try:
        check_password_rules(password)
    except InvalidPasswordError as error:
        raise InvalidInputError("Password", error.reason) from None
    if password != confirmation:
        raise InvalidInputError("Password", "the two passwords are not the same")
    return password