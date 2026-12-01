"""Tests for the trip service: showing participants by name instead of by ID."""
from datetime import date
from pathlib import Path

import pytest

from models.trip import Trip
from models.user import User
from services.trip_service import describe_trip, participant_names


@pytest.fixture
def users_dir(tmp_path: Path) -> str:
    directory: str = str(tmp_path / "users")
    User("Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es"], user_id="ana-id").save(directory)
    User("Luis", "Gil", date(1990, 1, 3), "Madrid", "Spain", ["es", "en"], user_id="luis-id").save(directory)
    return directory


def trip_with(owner_id: str, *other_ids: str) -> Trip:
    trip: Trip = Trip(owner_id, "La Valleta", date(2027, 3, 12), date(2027, 3, 16), [], trip_id="trip-1")
    for user_id in other_ids:
        trip.add_participant(user_id)
    return trip


def test_names_follow_the_order_of_the_participants(users_dir: str) -> None:
    # The owner always comes first, then the others in the order they were added.
    assert participant_names(trip_with("luis-id", "ana-id"), users_dir) == ["Luis Gil", "Ana Lopez"]


def test_a_trip_with_only_its_owner_has_one_name(users_dir: str) -> None:
    assert participant_names(trip_with("ana-id"), users_dir) == ["Ana Lopez"]


def test_a_participant_without_a_saved_user_is_shown_by_id(users_dir: str) -> None:
    names: list[str] = participant_names(trip_with("ana-id", "ghost-id"), users_dir)
    assert names == ["Ana Lopez", "(unknown user ghost-id)"]


def test_describe_trip_shows_names_and_not_ids(users_dir: str) -> None:
    text: str = describe_trip(trip_with("ana-id", "luis-id"), users_dir)

    assert "Participants: Ana Lopez, Luis Gil" in text
    assert "ana-id" not in text
    assert "luis-id" not in text


def test_the_trip_is_not_changed_by_describing_it(users_dir: str) -> None:
    trip: Trip = trip_with("ana-id", "luis-id")
    describe_trip(trip, users_dir)
    assert trip.participant_ids == ["ana-id", "luis-id"]
