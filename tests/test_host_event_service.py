"""Tests for host event creation and weekly recurrence."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from exceptions.errors import (
    HostNotEligibleError,
    HostProfileRequiredError,
    InvalidHostEventFieldError,
    InvalidPriceError,
)
from models.host_event import HostEvent, HostEventCategory
from models.host_profile import HostProfile
from models.user import User
from repositories.host_event_repository import HostEventRepository
from services.host_event_service import create_host_event_occurrences


START: datetime = datetime(2027, 3, 1, 10, 0)
END: datetime = datetime(2027, 3, 1, 12, 0)


@pytest.fixture
def events_repo(tmp_path: Path) -> HostEventRepository:
    return HostEventRepository(str(tmp_path / "host_events"))


def make_host(
    user_id: str = "host-1",
    languages: list[str] | None = None,
    with_profile: bool = True,
) -> User:
    """Build an eligible host with an optional frozen host profile."""
    user = User(
        name="Ana",
        surname="Lopez",
        birth_date=date(2000, 3, 10),
        city="Madrid",
        country="Spain",
        languages=["es", "en"] if languages is None else languages,
        user_id=user_id,
        registered_on=date(2026, 1, 1),
    )

    for _ in range(5):
        user.record_purchase("40.00")

    if with_profile:
        profile = HostProfile(
            user_id=user_id,
            public_name="Ana Lopez",
            nickname="AnaTravels",
            city="MÃ¡laga",
            country="Spain",
            languages=["es", "en"],
        )
        user.attach_host_profile(profile)

    return user


def create_events(
    repository: HostEventRepository,
    host: User,
    **changes: object,
) -> list[HostEvent]:
    """Create events using a valid default request."""
    values: dict[str, object] = {
        "title": "Historic City Walk",
        "description": "A guided visit around the historic centre.",
        "location": "Main Square",
        "category": HostEventCategory.GUIDED_CITY_AREA_TOUR,
        "price": "10.00",
        "starts_at": START,
        "ends_at": END,
        "recurrence_end_date": None,
    }
    values.update(changes)

    return create_host_event_occurrences(
        events=repository,
        host=host,
        title=values["title"],  # type: ignore[arg-type]
        description=values["description"],  # type: ignore[arg-type]
        location=values["location"],  # type: ignore[arg-type]
        category=values["category"],  # type: ignore[arg-type]
        price=values["price"],  # type: ignore[arg-type]
        starts_at=values["starts_at"],  # type: ignore[arg-type]
        ends_at=values["ends_at"],  # type: ignore[arg-type]
        recurrence_end_date=values["recurrence_end_date"],  # type: ignore[arg-type]
    )


# --- single occurrence ----------------------------------------------------


def test_a_host_can_create_one_event_occurrence(
    events_repo: HostEventRepository,
) -> None:
    host = make_host()

    occurrences = create_events(events_repo, host)

    assert len(occurrences) == 1
    assert isinstance(occurrences[0], HostEvent)
    assert events_repo.list_ids() == [occurrences[0].event_id]


def test_event_uses_the_frozen_host_city_and_country(
    events_repo: HostEventRepository,
) -> None:
    host = make_host()

    # The user's personal location has changed since the host profile was created.
    host.city = "Barcelona"
    host.country = "France"

    event = create_events(events_repo, host)[0]

    assert event.city == "MÃ¡laga"
    assert event.country == "Spain"


def test_event_uses_the_host_user_id(
    events_repo: HostEventRepository,
) -> None:
    event = create_events(events_repo, make_host())[0]

    assert event.host_id == "host-1"


def test_event_preserves_its_requested_data(
    events_repo: HostEventRepository,
) -> None:
    event = create_events(
        events_repo,
        make_host(),
        title="Museum Visit",
        description="A visit to the local museum.",
        location="Museum Entrance",
        category=HostEventCategory.MUSEUM_TOUR,
        price="9.50",
    )[0]

    assert event.title == "Museum Visit"
    assert event.description == "A visit to the local museum."
    assert event.location == "Museum Entrance"
    assert event.category is HostEventCategory.MUSEUM_TOUR
    assert event.price == Decimal("9.50")


def test_a_created_event_is_saved_and_can_be_loaded(
    events_repo: HostEventRepository,
) -> None:
    event = create_events(events_repo, make_host())[0]

    loaded = events_repo.load(event.event_id)

    assert loaded.to_dict() == event.to_dict()


# --- category-specific prices --------------------------------------------


@pytest.mark.parametrize(
    ("category", "minimum", "maximum"),
    [
        (
            HostEventCategory.GUIDED_CITY_AREA_TOUR,
            Decimal("5.00"),
            Decimal("10.00"),
        ),
        (
            HostEventCategory.MUSEUM_TOUR,
            Decimal("5.00"),
            Decimal("10.00"),
        ),
        (
            HostEventCategory.NIGHT_PUB_CRAWL,
            Decimal("10.00"),
            Decimal("20.00"),
        ),
    ],
)
def test_category_minimum_and_maximum_prices_are_accepted(
    events_repo: HostEventRepository,
    category: HostEventCategory,
    minimum: Decimal,
    maximum: Decimal,
) -> None:
    minimum_event = create_events(
        events_repo,
        make_host(),
        category=category,
        price=minimum,
    )[0]

    maximum_event = create_events(
        events_repo,
        make_host(),
        category=category,
        price=maximum,
    )[0]

    assert minimum_event.price == minimum
    assert maximum_event.price == maximum


@pytest.mark.parametrize(
    ("category", "invalid_price"),
    [
        (HostEventCategory.GUIDED_CITY_AREA_TOUR, "4.99"),
        (HostEventCategory.GUIDED_CITY_AREA_TOUR, "10.01"),
        (HostEventCategory.MUSEUM_TOUR, "4.99"),
        (HostEventCategory.MUSEUM_TOUR, "10.01"),
        (HostEventCategory.NIGHT_PUB_CRAWL, "9.99"),
        (HostEventCategory.NIGHT_PUB_CRAWL, "20.01"),
    ],
)
def test_prices_outside_the_category_range_are_rejected(
    events_repo: HostEventRepository,
    category: HostEventCategory,
    invalid_price: str,
) -> None:
    with pytest.raises(InvalidHostEventFieldError) as error:
        create_events(
            events_repo,
            make_host(),
            category=category,
            price=invalid_price,
            recurrence_end_date=date(2027, 3, 15),
        )

    assert error.value.field == "price"
    assert events_repo.list_ids() == []


# --- weekly recurrence ----------------------------------------------------


def test_recurrence_creates_events_every_seven_days(
    events_repo: HostEventRepository,
) -> None:
    occurrences = create_events(
        events_repo,
        make_host(),
        recurrence_end_date=date(2027, 3, 15),
    )

    assert [event.starts_at for event in occurrences] == [
        datetime(2027, 3, 1, 10, 0),
        datetime(2027, 3, 8, 10, 0),
        datetime(2027, 3, 15, 10, 0),
    ]


def test_recurrence_end_date_is_inclusive(
    events_repo: HostEventRepository,
) -> None:
    occurrences = create_events(
        events_repo,
        make_host(),
        recurrence_end_date=date(2027, 3, 15),
    )

    assert occurrences[-1].starts_at.date() == date(2027, 3, 15)


def test_recurrence_does_not_create_an_occurrence_after_the_end_date(
    events_repo: HostEventRepository,
) -> None:
    occurrences = create_events(
        events_repo,
        make_host(),
        recurrence_end_date=date(2027, 3, 14),
    )

    assert [event.starts_at.date() for event in occurrences] == [
        date(2027, 3, 1),
        date(2027, 3, 8),
    ]


def test_recurrence_end_on_the_first_day_creates_one_occurrence(
    events_repo: HostEventRepository,
) -> None:
    occurrences = create_events(
        events_repo,
        make_host(),
        recurrence_end_date=date(2027, 3, 1),
    )

    assert len(occurrences) == 1


def test_recurrence_preserves_the_event_duration(
    events_repo: HostEventRepository,
) -> None:
    occurrences = create_events(
        events_repo,
        make_host(),
        recurrence_end_date=date(2027, 3, 15),
    )

    assert all(
        event.ends_at - event.starts_at == timedelta(hours=2)
        for event in occurrences
    )


def test_recurrence_shifts_both_start_and_end_by_one_week(
    events_repo: HostEventRepository,
) -> None:
    occurrences = create_events(
        events_repo,
        make_host(),
        recurrence_end_date=date(2027, 3, 8),
    )

    assert occurrences[1].starts_at == START + timedelta(weeks=1)
    assert occurrences[1].ends_at == END + timedelta(weeks=1)


def test_each_occurrence_has_a_different_id(
    events_repo: HostEventRepository,
) -> None:
    occurrences = create_events(
        events_repo,
        make_host(),
        recurrence_end_date=date(2027, 3, 15),
    )

    ids = [event.event_id for event in occurrences]

    assert len(ids) == len(set(ids))


def test_each_occurrence_is_saved_independently(
    events_repo: HostEventRepository,
) -> None:
    occurrences = create_events(
        events_repo,
        make_host(),
        recurrence_end_date=date(2027, 3, 15),
    )

    assert events_repo.list_ids() == sorted(
        event.event_id for event in occurrences
    )

    for event in occurrences:
        assert events_repo.load(event.event_id).to_dict() == event.to_dict()


def test_modifying_one_occurrence_does_not_change_the_others(
    events_repo: HostEventRepository,
) -> None:
    occurrences = create_events(
        events_repo,
        make_host(),
        recurrence_end_date=date(2027, 3, 15),
    )

    occurrences[0].name = "Modified First Walk"
    occurrences[0].price = "9.00"

    assert occurrences[1].name == "Historic City Walk"
    assert occurrences[2].name == "Historic City Walk"
    assert occurrences[1].price == Decimal("10.00")
    assert occurrences[2].price == Decimal("10.00")


def test_every_occurrence_keeps_its_own_capacity(
    events_repo: HostEventRepository,
) -> None:
    occurrences = create_events(
        events_repo,
        make_host(),
        category=HostEventCategory.NIGHT_PUB_CRAWL,
        recurrence_end_date=date(2027, 3, 15),
    )

    assert [event.capacity for event in occurrences] == [25, 25, 25]


# --- host eligibility -----------------------------------------------------


def test_a_user_without_a_host_profile_cannot_create_events(
    events_repo: HostEventRepository,
) -> None:
    host = make_host(with_profile=False)

    with pytest.raises(HostProfileRequiredError) as error:
        create_events(events_repo, host)

    assert error.value.user_id == host.user_id
    assert events_repo.list_ids() == []


def test_a_host_who_loses_english_language_cannot_create_new_events(
    events_repo: HostEventRepository,
) -> None:
    host = make_host()
    host.languages = ["es"]

    with pytest.raises(HostNotEligibleError):
        create_events(events_repo, host)

    assert events_repo.list_ids() == []


def test_a_host_who_loses_the_purchase_requirement_cannot_create_events(
    events_repo: HostEventRepository,
) -> None:
    host = make_host()
    host._trips_purchased = 4

    with pytest.raises(HostNotEligibleError):
        create_events(events_repo, host)

    assert events_repo.list_ids() == []


# --- validation and persistence safety -----------------------------------


@pytest.mark.parametrize(
    "bad_recurrence_end",
    [
        date(2027, 2, 28),
        datetime(2027, 3, 15, 10, 0),
        "2027-03-15",
        None,
    ],
)
def test_invalid_recurrence_dates_are_rejected_when_not_none(
    events_repo: HostEventRepository,
    bad_recurrence_end: object,
) -> None:
    if bad_recurrence_end is None:
        return

    with pytest.raises(InvalidHostEventFieldError):
        create_events(
            events_repo,
            make_host(),
            recurrence_end_date=bad_recurrence_end,
        )

    assert events_repo.list_ids() == []


def test_an_invalid_start_datetime_is_rejected(
    events_repo: HostEventRepository,
) -> None:
    with pytest.raises(InvalidHostEventFieldError):
        create_events(
            events_repo,
            make_host(),
            starts_at=date(2027, 3, 1),
        )

    assert events_repo.list_ids() == []


def test_an_invalid_end_datetime_is_rejected(
    events_repo: HostEventRepository,
) -> None:
    with pytest.raises(InvalidHostEventFieldError):
        create_events(
            events_repo,
            make_host(),
            ends_at="12:00",
        )

    assert events_repo.list_ids() == []


def test_end_must_be_later_than_start(
    events_repo: HostEventRepository,
) -> None:
    with pytest.raises(InvalidHostEventFieldError):
        create_events(
            events_repo,
            make_host(),
            ends_at=START,
        )

    assert events_repo.list_ids() == []


def test_invalid_price_does_not_save_any_occurrence(
    events_repo: HostEventRepository,
) -> None:
    with pytest.raises(InvalidPriceError):
        create_events(
            events_repo,
            make_host(),
            price="20.999",
            recurrence_end_date=date(2027, 3, 15),
        )

    assert events_repo.list_ids() == []


def test_invalid_event_data_does_not_save_any_occurrence(
    events_repo: HostEventRepository,
) -> None:
    with pytest.raises(InvalidHostEventFieldError):
        create_events(
            events_repo,
            make_host(),
            description="",
            recurrence_end_date=date(2027, 3, 15),
        )

    assert events_repo.list_ids() == []