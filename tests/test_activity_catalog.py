"""Tests for ActivityCatalog: reading the platform's activities and finding them."""
import json
from decimal import Decimal
from pathlib import Path

import pytest

from exceptions.errors import (
    ActivityNotFoundError,
    CatalogError,
    DuplicateActivityIdError,
    InvalidCatalogFileError,
)
from models.activity import Activity, GuideTour, Pubcrawl
from repositories.activity_catalog import ActivityCatalog

SHIPPED_CATALOG: Path = Path(__file__).resolve().parent.parent / "catalog" / "activities.json"


def entry(activity_id: str, city: str = "Rome", **changes: object) -> dict:
    data: dict = {
        "type": "GuideTour", "activity_id": activity_id, "name": f"Tour {activity_id}", "city": city,
        "location": "Square", "price": "10.00", "starts_at": "2027-04-10T10:00:00", "tips_included": True,
    }
    data.update(changes)
    return data


def write_catalog(tmp_path: Path, entries: list) -> str:
    path: Path = tmp_path / "activities.json"
    path.write_text(json.dumps({"activities": entries}), encoding="utf-8")
    return str(path)


# --- the catalogue that ships with the project ----------------------------

def test_the_shipped_catalog_is_valid() -> None:
    catalog: ActivityCatalog = ActivityCatalog.load(str(SHIPPED_CATALOG))
    assert len(catalog.all()) >= 6
    assert catalog.cities() == ["La Valleta", "Lisbon", "Rome"]


def test_the_shipped_catalog_has_both_kinds_of_activity_in_every_city() -> None:
    catalog: ActivityCatalog = ActivityCatalog.load(str(SHIPPED_CATALOG))
    for city in catalog.cities():
        kinds: set = {type(a) for a in catalog.by_city(city)}
        assert kinds == {GuideTour, Pubcrawl}, city


# --- searching ------------------------------------------------------------

@pytest.fixture
def catalog(tmp_path: Path) -> ActivityCatalog:
    return ActivityCatalog.load(write_catalog(tmp_path, [
        entry("rome-1", "Rome"),
        entry("valletta-1", "La Valleta"),
        entry("rome-2", "Rome", type="Pubcrawl", drinks_included=2, tips_included=None),
    ]))


def test_all_returns_the_activities_in_file_order(catalog: ActivityCatalog) -> None:
    assert [a.activity_id for a in catalog.all()] == ["rome-1", "valletta-1", "rome-2"]


def test_activities_come_back_as_the_right_subclass(catalog: ActivityCatalog) -> None:
    assert isinstance(catalog.get("rome-1"), GuideTour)
    assert isinstance(catalog.get("rome-2"), Pubcrawl)


def test_get_returns_the_activity_with_that_id(catalog: ActivityCatalog) -> None:
    activity: Activity = catalog.get("valletta-1")
    assert activity.city == "La Valleta"
    assert activity.price == Decimal("10.00")


def test_get_with_an_unknown_id_is_an_error(catalog: ActivityCatalog) -> None:
    with pytest.raises(ActivityNotFoundError) as error:
        catalog.get("nowhere-1")
    assert error.value.activity_id == "nowhere-1"


def test_by_city_ignores_capitals_and_surrounding_spaces(catalog: ActivityCatalog) -> None:
    assert [a.activity_id for a in catalog.by_city("  ROME ")] == ["rome-1", "rome-2"]
    assert [a.activity_id for a in catalog.by_city("la valleta")] == ["valletta-1"]


def test_by_city_returns_an_empty_list_for_a_city_without_activities(catalog: ActivityCatalog) -> None:
    assert catalog.by_city("Atlantis") == []


def test_cities_are_sorted_and_without_repeats(catalog: ActivityCatalog) -> None:
    assert catalog.cities() == ["La Valleta", "Rome"]


def test_the_returned_lists_are_copies(catalog: ActivityCatalog) -> None:
    catalog.all().clear()
    catalog.by_city("Rome").clear()
    assert len(catalog.all()) == 3


# --- building and validating ----------------------------------------------

def test_two_activities_with_the_same_id_are_rejected(walk: GuideTour) -> None:
    twin: GuideTour = GuideTour("Other", "La Valleta", "Elsewhere", "5.00", walk.starts_at, False, walk.activity_id)
    with pytest.raises(DuplicateActivityIdError) as error:
        ActivityCatalog([walk, twin])
    assert error.value.activity_id == "valletta-historic-walk"


def test_an_empty_catalog_is_allowed() -> None:
    catalog: ActivityCatalog = ActivityCatalog([])
    assert catalog.all() == []
    assert catalog.cities() == []


def test_a_catalog_file_with_a_repeated_id_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(DuplicateActivityIdError):
        ActivityCatalog.load(write_catalog(tmp_path, [entry("a"), entry("a")]))


def test_an_entry_without_an_id_is_rejected_because_it_would_get_a_random_one(tmp_path: Path) -> None:
    bad: dict = entry("a")
    del bad["activity_id"]
    with pytest.raises(InvalidCatalogFileError) as error:
        ActivityCatalog.load(write_catalog(tmp_path, [entry("b"), bad]))
    assert "entry 2" in error.value.reason
    assert "activity_id" in error.value.reason


def test_an_entry_without_a_city_is_rejected_and_names_the_field(tmp_path: Path) -> None:
    bad: dict = entry("a")
    del bad["city"]
    with pytest.raises(InvalidCatalogFileError) as error:
        ActivityCatalog.load(write_catalog(tmp_path, [bad]))
    assert "entry 1" in error.value.reason
    assert "city" in error.value.reason


@pytest.mark.parametrize("content", ["{ not json", "[]", '{"activities": "none"}', '{"activities": [5]}', '{}'])
def test_a_file_with_the_wrong_shape_is_rejected(tmp_path: Path, content: str) -> None:
    path: Path = tmp_path / "activities.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(InvalidCatalogFileError):
        ActivityCatalog.load(str(path))


def test_a_catalog_written_in_utf8_with_accents_loads(tmp_path: Path) -> None:
    path: Path = tmp_path / "activities.json"
    path.write_text(json.dumps({"activities": [entry("a", "M\u00e1laga")]}, ensure_ascii=False), encoding="utf-8")

    assert ActivityCatalog.load(str(path)).cities() == ["M\u00e1laga"]


def test_a_missing_file_raises_file_not_found(tmp_path: Path) -> None:
    # The catalogue ships with the project: a missing file is an installation problem, not bad data.
    with pytest.raises(FileNotFoundError):
        ActivityCatalog.load(str(tmp_path / "missing.json"))


def test_catalog_errors_share_a_base_exception(catalog: ActivityCatalog) -> None:
    with pytest.raises(CatalogError):
        catalog.get("nowhere-1")
