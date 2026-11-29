"""Identifiers: generate them and check that they are safe to use as file names."""
import re
import uuid

_SAFE_ID = re.compile(r"[A-Za-z0-9_-]+")


def new_id() -> str:
    """Return a new random identifier (a UUID as text)."""
    return str(uuid.uuid4())


def is_safe_id(value: object) -> bool:
    """True if the value is a text made only of letters, digits, '-' and '_'.

    This keeps an ID from containing path separators or dots, so it can never make a
    file name escape its folder (for example '../secret').
    """
    return isinstance(value, str) and _SAFE_ID.fullmatch(value) is not None
