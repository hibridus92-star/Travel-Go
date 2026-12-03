"""Tests that keep the layers apart: the rules live in models and services, the interface only asks and shows."""
import ast
from pathlib import Path

import pytest

ROOT: Path = Path(__file__).resolve().parent.parent

# Nothing but the console may read the keyboard or write to the screen.
SILENT_FILES: list = sorted(
    [p for folder in ("models", "services", "repositories", "exceptions") for p in (ROOT / folder).glob("*.py")]
    + [ROOT / "config.py", ROOT / "cli" / "app.py"]
)


def imported_packages(path: Path) -> set:
    """The first part of every module that a file imports ('models.user' gives 'models')."""
    found: set = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module.split(".")[0])
        elif isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
    return found


def files_in(folder: str) -> list:
    return sorted((ROOT / folder).glob("*.py"))


@pytest.mark.parametrize("path", SILENT_FILES, ids=lambda p: str(p.relative_to(ROOT)))
def test_only_the_console_talks_to_the_keyboard_and_the_screen(path: Path) -> None:
    calls: list = [
        node.func.id for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("print", "input")
    ]
    assert calls == []


@pytest.mark.parametrize(
    ("folder", "forbidden"),
    [
        ("exceptions", {"models", "repositories", "services", "cli"}),
        ("models", {"repositories", "services", "cli"}),
        ("repositories", {"services", "cli"}),
        ("services", {"cli"}),
    ],
)
def test_a_layer_does_not_depend_on_the_layers_above_it(folder: str, forbidden: set) -> None:
    for path in files_in(folder):
        assert imported_packages(path) & forbidden == set(), path.name


def test_the_application_file_does_not_touch_the_files_directly() -> None:
    # Reading and writing files is the job of the repositories.
    app_source: str = (ROOT / "cli" / "app.py").read_text(encoding="utf-8")
    for forbidden in ("open(", "json", "os.path", "os.listdir"):
        assert forbidden not in app_source, forbidden
