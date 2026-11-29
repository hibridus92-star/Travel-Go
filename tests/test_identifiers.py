"""Tests for the shared ID helpers."""
import pytest

from models.identifiers import is_safe_id, new_id


def test_new_ids_are_unique_and_safe() -> None:
    first: str = new_id()
    second: str = new_id()
    assert first != second
    assert is_safe_id(first)


@pytest.mark.parametrize("good_id", ["abc", "A-1_b", "valletta-historic-walk", "2334", "0f8fad5b-d9cb-469f-a165-0305c70b1ddb"])
def test_safe_ids_are_accepted(good_id: str) -> None:
    assert is_safe_id(good_id)


@pytest.mark.parametrize(
    "bad_id", ["", " ", "a b", "a.b", "../secret", "..\\secret", "a/b", "abc\n", "caf\u00e9", None, 5, ["a"]]
)
def test_unsafe_ids_are_rejected(bad_id: object) -> None:
    assert not is_safe_id(bad_id)
