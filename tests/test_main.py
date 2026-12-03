"""Tests for main(): the real wiring of the application, with a fake keyboard and a temporary folder."""
import shutil
from pathlib import Path

import pytest

from cli.app import main

ROOT: Path = Path(__file__).resolve().parent.parent


@pytest.fixture
def project_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A folder that looks like the project (it has the catalogue) and is where the program runs."""
    shutil.copytree(ROOT / "catalog", tmp_path / "catalog")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def type_answers(monkeypatch: pytest.MonkeyPatch, answers: list) -> list:
    remaining: list = list(answers)

    def fake_input(prompt: str = "") -> str:
        print(prompt, end="")
        if not remaining:
            raise EOFError
        return remaining.pop(0)

    monkeypatch.setattr("builtins.input", fake_input)
    return remaining


def test_a_session_through_main_saves_its_data_in_the_data_folder(
    project_folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    remaining: list = type_answers(monkeypatch, ["1", "Ana", "Lopez", "2000-03-10", "Murcia", "Spain", "es, en", "0"])

    main()

    assert "Profile created. Welcome, Ana!" in capsys.readouterr().out
    assert remaining == []
    assert len(list((project_folder / "data" / "users").glob("*.json"))) == 1


def test_main_stops_with_a_clear_message_when_the_catalogue_is_not_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.chdir(tmp_path)  # a folder without the catalogue
    main()
    assert "The activity catalogue was not found. Run the application from the project folder." in capsys.readouterr().out


def test_ctrl_c_says_goodbye_instead_of_showing_an_error(
    project_folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    def interrupted(prompt: str = "") -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", interrupted)
    main()
    assert "Goodbye." in capsys.readouterr().out


def test_a_problem_with_the_data_folder_is_explained_and_does_not_crash(
    project_folder: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    (project_folder / "data").write_text("this is a file, so the folder data/users cannot be created", encoding="utf-8")
    type_answers(monkeypatch, ["1", "Ana", "Lopez", "2000-03-10", "Murcia", "Spain", "es"])

    main()

    assert "The data files could not be read or written" in capsys.readouterr().out
