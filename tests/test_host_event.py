"""Tests for host event occurrences and their Activity integration."""

import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

import config
from exceptions.errors import (
    ActivityError,
    InvalidHostEventFieldError,
    InvalidPriceError,
    InvalidStartTimeError,
)
from models.activity import Activity
from models.host_event import HostEvent, HostEventCategory
from models.trip import Trip
from services.age_check_service import min_age_for


START: datetime = datetime(2027, 3, 14, 10, 0)
END: datetime = datetime(2027, 3, 14, 12, 0)


def make_event(
    category: HostEventCategory | str = HostEventCategory.GUIDED_CITY_AREA_TOUR,
    **changes: object,
) -> HostEvent:
    """Build a valid host event, allowing individual values to be replaced."""
    values: dict[str, object] = {
        "title": "Historic Murcia Walk",
        "description": "A guided visit around the historic city centre.",
        "city": "Murcia",
        "country": "Spain",
        "location": "Plaza del Cardenal Belluga",
        "category": category,
        "price": "20.00",
        "starts_at": START,
        "ends_at": END,
        "host_id": "host-1",
        "activity_id": "murcia-walk-1",
    }
    values.update(changes)

    return HostEvent(
        title=values["title"],  # type: ignore[arg-type]
        description=values["description"],  # type: ignore[arg-type]
        city=values["city"],  # type: ignore[arg-type]
        country=values["country"],  # type: ignore[arg-type]
        location=values["location"],  # type: ignore[arg-type]
        category=values["category"],  # type: ignore[arg-type]
        price=values["price"],  # type: ignore[arg-type]
        starts_at=values["starts_at"],  # type: ignore[arg-type]
        ends_at=values["ends_at"],  # type: ignore[arg-type]
        host_id=values["host_id"],  # type: ignore[arg-type]
        activity_id=values["activity_id"],  # type: ignore[arg-type]
    )


# --- categories and capacities -------------------------------------------


@pytest.mark.parametrize(
    ("category", "expected_capacity"),
    [
        (HostEventCategory.GUIDED_CITY_AREA_TOUR, 15),
        (HostEventCategory.MUSEUM_TOUR, 15),
        (HostEventCategory.NIGHT_PUB_CRAWL, 25),
    ],
)
def test_each_category_has_its_configured_capacity(
    category: HostEventCategory,
    expected_capacity: int,
) -> None:
    event = make_event(category)

    assert event.capacity == expected_capacity


def test_capacities_come_from_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "HOST_EVENT_TOUR_CAPACITY", 12)
    monkeypatch.setattr(config, "HOST_EVENT_PUB_CRAWL_CAPACITY", 22)

    tour = make_event(HostEventCategory.MUSEUM_TOUR)
    pub_crawl = make_event(HostEventCategory.NIGHT_PUB_CRAWL)

    assert tour.capacity == 12
    assert pub_crawl.capacity == 22


def test_capacity_is_frozen_for_an_occurrence_when_created(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    event = make_event()
    saved = event.to_dict()

    monkeypatch.setattr(config, "HOST_EVENT_TOUR_CAPACITY", 30)

    rebuilt = Activity.activity_from_dict(saved)

    assert isinstance(rebuilt, HostEvent)
    assert rebuilt.capacity == 15


def test_each_occurrence_gets_an_independent_id() -> None:
    first = make_event(activity_id=None)
    second = make_event(activity_id=None)

    assert first.event_id != second.event_id


def test_only_the_three_supported_categories_are_accepted() -> None:
    with pytest.raises(InvalidHostEventFieldError) as error:
        make_event("concert")

    assert error.value.field == "category"


# --- event data -----------------------------------------------------------


def test_event_stores_all_common_and_host_specific_fields() -> None:
    event = make_event()

    assert isinstance(event, Activity)
    assert event.title == "Historic Murcia Walk"
    assert event.name == event.title
    assert event.description == "A guided visit around the historic city centre."
    assert event.city == "Murcia"
    assert event.country == "Spain"
    assert event.location == "Plaza del Cardenal Belluga"
    assert event.category is HostEventCategory.GUIDED_CITY_AREA_TOUR
    assert event.price == Decimal("20.00")
    assert event.starts_at == START
    assert event.ends_at == END
    assert event.host_id == "host-1"
    assert event.event_id == "murcia-walk-1"


def test_city_country_dates_and_host_identity_are_read_only() -> None:
    event = make_event()

    with pytest.raises(AttributeError):
        event.city = "Madrid"  # type: ignore[misc]

    with pytest.raises(AttributeError):
        event.country = "France"  # type: ignore[misc]

    with pytest.raises(AttributeError):
        event.ends_at = datetime(2027, 3, 15, 12, 0)  # type: ignore[misc]

    with pytest.raises(AttributeError):
        event.host_id = "another-host"  # type: ignore[misc]


def test_event_description_includes_its_specific_details() -> None:
    description = make_event().describe()

    assert "Description: A guided visit around the historic city centre." in description
    assert "Country: Spain" in description
    assert "Category: guided_city_area_tour" in description
    assert "Ends: 2027-03-14 12:00" in description
    assert "Capacity: 15" in description


# --- validation -----------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("description", ""),
        ("description", "   "),
        ("description", None),
        ("country", ""),
        ("country", "   "),
        ("country", 5),
        ("location", ""),
        ("location", "\t\n"),
        ("location", None),
    ],
)
def test_required_event_text_fields_are_validated(
    field: str,
    bad_value: object,
) -> None:
    before = Activity.events_count

    with pytest.raises(InvalidHostEventFieldError) as error:
        make_event(**{field: bad_value})

    assert error.value.field == field
    assert Activity.events_count == before


@pytest.mark.parametrize(
    "bad_host_id",
    ["", "host 1", "../host", "host/1", None, 5],
)
def test_host_id_must_be_safe(bad_host_id: object) -> None:
    before = Activity.events_count

    with pytest.raises(InvalidHostEventFieldError) as error:
        make_event(host_id=bad_host_id)

    assert error.value.field == "host_id"
    assert Activity.events_count == before


@pytest.mark.parametrize(
    "bad_end",
    [
        date(2027, 3, 14),
        "not-a-date",
        None,
        datetime(2027, 3, 14, 12, 0, tzinfo=timezone.utc),
    ],
)
def test_end_must_be_a_local_datetime(bad_end: object) -> None:
    before = Activity.events_count

    with pytest.raises(InvalidHostEventFieldError) as error:
        make_event(ends_at=bad_end)

    assert error.value.field == "ends_at"
    assert Activity.events_count == before


def test_end_must_be_later_than_start() -> None:
    with pytest.raises(InvalidHostEventFieldError) as error:
        make_event(ends_at=START)

    assert error.value.field == "ends_at"


def test_end_cannot_be_before_start() -> None:
    with pytest.raises(InvalidHostEventFieldError):
        make_event(ends_at=START - timedelta(minutes=1))


def test_start_uses_the_existing_activity_validation() -> None:
    with pytest.raises(InvalidStartTimeError):
        make_event(starts_at=date(2027, 3, 14))


def test_price_uses_the_existing_money_validation() -> None:
    with pytest.raises(InvalidPriceError):
        make_event(price="12.345")


def test_host_event_validation_errors_share_the_activity_error_family() -> None:
    with pytest.raises(ActivityError):
        make_event(description="")


# --- dictionary and JSON conversion --------------------------------------


def test_to_dict_contains_all_event_fields() -> None:
    data = make_event().to_dict()

    assert data == {
        "activity_id": "murcia-walk-1",
        "name": "Historic Murcia Walk",
        "city": "Murcia",
        "location": "Plaza del Cardenal Belluga",
        "price": "20.00",
        "starts_at": "2027-03-14T10:00:00",
        "type": "HostEvent",
        "description": "A guided visit around the historic city centre.",
        "country": "Spain",
        "category": "guided_city_area_tour",
        "ends_at": "2027-03-14T12:00:00",
        "host_id": "host-1",
        "capacity": 15,
    }


def test_event_dictionary_is_json_compatible() -> None:
    data = make_event().to_dict()

    assert json.loads(json.dumps(data, ensure_ascii=False)) == data


def test_activity_factory_rebuilds_a_host_event() -> None:
    event = make_event()

    rebuilt = Activity.activity_from_dict(event.to_dict())

    assert isinstance(rebuilt, HostEvent)
    assert rebuilt.to_dict() == event.to_dict()


@pytest.mark.parametrize("bad_capacity", [0, -1, True, 1.5, "15"])
def test_invalid_saved_capacity_is_rejected(bad_capacity: object) -> None:
    data = make_event().to_dict()
    data["capacity"] = bad_capacity

    with pytest.raises(InvalidHostEventFieldError) as error:
        Activity.activity_from_dict(data)

    assert error.value.field == "capacity"


# --- Trip integration -----------------------------------------------------


def test_host_event_can_be_added_to_a_trip_and_counted_in_its_price() -> None:
    event = make_event()
    trip = Trip(
        "owner-1",
        "Murcia",
        date(2027, 3, 12),
        date(2027, 3, 16),
        [event],
        trip_id="trip-1",
    )

    assert trip.activities == [event]
    assert trip.price_per_person() == Decimal("20.00")
    assert trip.total_price() == Decimal("20.00")


def test_host_event_survives_a_trip_round_trip() -> None:
    event = make_event()
    trip = Trip(
        "owner-1",
        "Murcia",
        date(2027, 3, 12),
        date(2027, 3, 16),
        [event],
        trip_id="trip-1",
    )

    rebuilt = Trip.from_dict(trip.to_dict())

    assert len(rebuilt.activities) == 1
    assert isinstance(rebuilt.activities[0], HostEvent)
    assert rebuilt.activities[0].to_dict() == event.to_dict()


# --- pub crawl age rule ---------------------------------------------------


def test_host_tours_do_not_have_a_minimum_age() -> None:
    assert min_age_for(make_event(HostEventCategory.GUIDED_CITY_AREA_TOUR)) is None
    assert min_age_for(make_event(HostEventCategory.MUSEUM_TOUR)) is None


def test_host_night_pub_crawl_uses_the_existing_minimum_age() -> None:
    event = make_event(HostEventCategory.NIGHT_PUB_CRAWL)

    assert min_age_for(event) == config.PUBCRAWL_MIN_AGE