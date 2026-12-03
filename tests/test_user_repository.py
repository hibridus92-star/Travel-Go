"""Tests for UserRepository: saving, loading and listing users."""
import json
import os
from datetime import date
from pathlib import Path

import pytest

from exceptions.errors import UserNotFoundError
from models.user import User
from repositories.user_repository import UserRepository


def make_user(name: str, surname: str = "Test", user_id: str | None = None) -> User:
    return User(name, surname, date(1990, 1, 3), "Madrid", "Spain", ["es"], user_id=user_id, registered_on=date(2026, 1, 1))


@pytest.fixture
def repository(tmp_path: Path) -> UserRepository:
    return UserRepository(str(tmp_path / "users"))  # the folder does not exist yet


def test_the_directory_is_available(tmp_path: Path) -> None:
    assert UserRepository(str(tmp_path / "x")).directory == str(tmp_path / "x")


def test_a_saved_user_can_be_loaded_by_id(repository: UserRepository) -> None:
    ana: User = make_user("Ana", user_id="ana")
    ana.earn_points(40)
    repository.save(ana)

    loaded: User = repository.load("ana")

    assert loaded.name == "Ana"
    assert loaded.travel_points == 40


def test_loading_an_unknown_user_is_an_error(repository: UserRepository) -> None:
    with pytest.raises(UserNotFoundError):
        repository.load("nobody")


def test_it_uses_the_same_files_as_user_save(tmp_path: Path, repository: UserRepository) -> None:
    make_user("Ana", user_id="ana").save(repository.directory)
    assert repository.load("ana").name == "Ana"
    assert [p.name for p in (tmp_path / "users").iterdir()] == ["ana.json"]


# --- listing --------------------------------------------------------------

def test_list_ids_is_empty_when_nothing_was_saved(repository: UserRepository) -> None:
    assert repository.list_ids() == []
    assert repository.load_all() == ([], [])


def test_list_ids_returns_the_saved_ids_in_order(repository: UserRepository, monkeypatch: pytest.MonkeyPatch) -> None:
    for user_id in ("b", "c", "a"):
        repository.save(make_user(user_id, user_id=user_id))
    # The operating system lists files in any order, so force a jumbled one.
    monkeypatch.setattr(os, "listdir", lambda directory: ["c.json", "a.json", "b.json"])
    assert repository.list_ids() == ["a", "b", "c"]


def test_list_ids_ignores_files_that_are_not_users(tmp_path: Path, repository: UserRepository) -> None:
    repository.save(make_user("Ana", user_id="ana"))
    (tmp_path / "users" / "notes.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "users" / "bad name.json").write_text("{}", encoding="utf-8")
    assert repository.list_ids() == ["ana"]


def test_load_all_orders_users_by_name_and_surname_ignoring_capitals(repository: UserRepository) -> None:
    repository.save(make_user("luis", "Gil", user_id="1"))
    repository.save(make_user("Ana", "Zapata", user_id="2"))
    repository.save(make_user("Ana", "lopez", user_id="3"))
    users, unreadable = repository.load_all()
    assert [(u.name, u.surname) for u in users] == [("Ana", "lopez"), ("Ana", "Zapata"), ("luis", "Gil")]
    assert unreadable == []


def test_a_damaged_file_does_not_hide_the_others_but_is_reported(tmp_path: Path, repository: UserRepository) -> None:
    repository.save(make_user("Ana", user_id="ana"))
    (tmp_path / "users" / "broken.json").write_text("{ not json", encoding="utf-8")
    (tmp_path / "users" / "incomplete.json").write_text(json.dumps({"user_id": "incomplete"}), encoding="utf-8")

    users, unreadable = repository.load_all()

    assert [u.name for u in users] == ["Ana"]
    assert sorted(unreadable) == ["broken", "incomplete"]


def test_a_file_with_a_negative_balance_is_reported_as_unreadable(tmp_path: Path, repository: UserRepository) -> None:
    data: dict = make_user("Eva", user_id="eva").to_dict()
    data["travel_points"] = -5
    (tmp_path / "users").mkdir()
    (tmp_path / "users" / "eva.json").write_text(json.dumps(data), encoding="utf-8")

    users, unreadable = repository.load_all()

    assert users == []
    assert unreadable == ["eva"]
