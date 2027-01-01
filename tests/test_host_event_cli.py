
"""Tests for host event creation and viewing through the CLI."""

from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Callable

import pytest

from cli.app import App
from cli.console import Console
from models.host_event import HostEvent, HostEventCategory
from models.user import User
from repositories.activity_catalog import ActivityCatalog
from repositories.host_earning_repository import HostEarningRepository
from repositories.host_event_repository import HostEventRepository
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository
from services.host_profile_service import create_host_profile


PASSWORD: str = "pass-1234"
TODAY: date = date(2026, 11, 30)


class Session:
    """The result of running the application with scripted answers."""

    def __init__(self, transcript: str, unused_answers: list[str]) -> None:
        self.transcript = transcript
        self.unused_answers = unused_answers


RunApp = Callable[[list[str]], Session]


def login() -> list[str]:
    return ["2", "1", PASSWORD]


@pytest.fixture
def host_events_repo(tmp_path: Path) -> HostEventRepository:
    return HostEventRepository(str(tmp_path / "host_events"))


@pytest.fixture
def host_earnings_repo(tmp_path: Path) -> HostEarningRepository:
    return HostEarningRepository(str(tmp_path / "host_earnings"))


@pytest.fixture
def add_eligible_host(users_repo: UserRepository) -> Callable[[], User]:
    """Create an eligible user with an existing frozen host profile."""

    def add() -> User:
        host = User(
            name="Ana",
            surname="Lopez",
            birth_date=date(2000, 3, 10),
            city="Murcia",
            country="Spain",
            languages=["es", "en"],
            user_id="host-ana",
            registered_on=date(2026, 6, 1),
            password=PASSWORD,
        )

        for _ in range(5):
            host.record_purchase("40.00")

        users_repo.save(host)
        create_host_profile(users_repo, host, "AnaTravels")

        return users_repo.load(host.user_id)

    return add


@pytest.fixture
def run_app(
    users_repo: UserRepository,
    trips_repo: TripRepository,
    vouchers_repo: VoucherRepository,
    catalog: ActivityCatalog,
    host_events_repo: HostEventRepository,
    host_earnings_repo: HostEarningRepository,
) -> RunApp:
    """Run the CLI using isolated repositories and scripted input."""

    def run(answers: list[str]) -> Session:
        remaining: list[str] = list(answers)
        lines: list[str] = []

        def fake_input(prompt: str) -> str:
            if not remaining:
                lines.append(prompt)
                raise EOFError

            answer = remaining.pop(0)
            lines.append(prompt + answer)
            return answer

        def fake_secret(prompt: str) -> str:
            if not remaining:
                lines.append(prompt)
                raise EOFError

            answer = remaining.pop(0)
            lines.append(prompt + "<hidden>")
            return answer

        app = App(
            Console(fake_input, lines.append, fake_secret),
            users_repo.directory,
            trips_repo,
            vouchers_repo,
            catalog,
            TODAY,
            host_events=host_events_repo,
            host_earnings=host_earnings_repo,
        )

        app.run()

        return Session("\n".join(lines), remaining)

    return run


def make_saved_event(host: User) -> HostEvent:
    """Build an existing event belonging to the supplied host."""

    profile = host.host_profile
    assert profile is not None

    return HostEvent(
        title="Existing City Walk",
        description="A saved walking tour.",
        city=profile.city,
        country=profile.country,
        location="Main Square",
        category=HostEventCategory.GUIDED_CITY_AREA_TOUR,
        price="10.00",
        starts_at=datetime(2027, 3, 14, 10, 0),
        ends_at=datetime(2027, 3, 14, 12, 0),
        host_id=host.user_id,
        activity_id="existing-host-event",
    )


def test_a_host_can_create_one_event_using_the_frozen_profile_location(
    run_app: RunApp,
    add_eligible_host: Callable[[], User],
    users_repo: UserRepository,
    host_events_repo: HostEventRepository,
) -> None:
    host = add_eligible_host()

    # Change the user's personal location after creating the host profile.
    host.city = "Valencia"
    host.country = "France"
    users_repo.save(host)

    session = run_app([
        *login(),
        "7",
        "",
        "1",
        "1",
        "Historic Murcia Walk",
        "A guided visit around the historic centre.",
        "Main Square",
        "2027-03-14 10:00",
        "2027-03-14 12:00",
        "10.00",
        "no",
        "",
        "0",
        "0",
    ])

    events, unreadable = host_events_repo.load_all()

    assert unreadable == []
    assert len(events) == 1

    event = events[0]

    assert event.title == "Historic Murcia Walk"
    assert event.category is HostEventCategory.GUIDED_CITY_AREA_TOUR
    assert event.price == Decimal("10.00")
    assert event.city == "Murcia"
    assert event.country == "Spain"
    assert event.host_id == host.user_id

    assert "Successfully created 1 host event occurrence." in session.transcript
    assert session.unused_answers == []


def test_a_host_can_create_weekly_museum_occurrences(
    run_app: RunApp,
    add_eligible_host: Callable[[], User],
    host_events_repo: HostEventRepository,
) -> None:
    add_eligible_host()

    session = run_app([
        *login(),
        "7",
        "",
        "1",
        "2",
        "Museum Visit",
        "A guided visit to the local museum.",
        "Museum Entrance",
        "2027-03-14 10:00",
        "2027-03-14 12:00",
        "5.00",
        "yes",
        "2027-03-28",
        "",
        "0",
        "0",
    ])

    events, unreadable = host_events_repo.load_all()

    assert unreadable == []
    assert len(events) == 3

    assert [event.starts_at.date() for event in sorted(
        events, key=lambda event: event.starts_at
    )] == [
        date(2027, 3, 14),
        date(2027, 3, 21),
        date(2027, 3, 28),
    ]

    assert all(
        event.category is HostEventCategory.MUSEUM_TOUR
        for event in events
    )
    assert all(event.price == Decimal("5.00") for event in events)
    assert "Successfully created 3 host event occurrences." in session.transcript
    assert session.unused_answers == []


def test_an_ineligible_host_can_view_existing_events_but_cannot_create_new_ones(
    run_app: RunApp,
    add_eligible_host: Callable[[], User],
    users_repo: UserRepository,
    host_events_repo: HostEventRepository,
) -> None:
    host = add_eligible_host()

    event = make_saved_event(host)
    host_events_repo.save(event)

    # The host loses English after creating their host profile.
    host.languages = ["es"]
    users_repo.save(host)

    session = run_app([
        *login(),
        "7",
        "",
        "1",
        "",
        "0",
        "0",
    ])

    assert "Your host eligibility requirements are no longer met." in session.transcript
    assert "Create a host event" not in session.transcript
    assert "Existing City Walk" in session.transcript
    assert host_events_repo.load(event.event_id).to_dict() == event.to_dict()
    assert session.unused_answers == []


def test_the_cli_reports_an_invalid_event_price_without_saving_it(
    run_app: RunApp,
    add_eligible_host: Callable[[], User],
    host_events_repo: HostEventRepository,
) -> None:
    add_eligible_host()

    session = run_app([
        *login(),
        "7",
        "",
        "1",
        "1",
        "Invalid Price Walk",
        "A guided visit.",
        "Main Square",
        "2027-03-14 10:00",
        "2027-03-14 12:00",
        "4.99",
        "no",
        "0",
        "0",
    ])

    assert "Error:" in session.transcript
    assert "must be between 5.00 and 10.00 EUR" in session.transcript
    assert host_events_repo.list_ids() == []
    assert session.unused_answers == []
