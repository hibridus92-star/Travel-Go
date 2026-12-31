"""Tests for the host earnings panel in the console application."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from cli.app import App
from cli.console import Console
from models.host_earning import HostEarning
from models.host_event import HostEvent, HostEventCategory
from models.host_profile import HostProfile
from models.user import User
from repositories.activity_catalog import ActivityCatalog
from repositories.host_earning_repository import HostEarningRepository
from repositories.host_event_repository import HostEventRepository
from repositories.tip_repository import TipRepository
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository


TODAY = date(2027, 3, 14)
NOW = datetime(2027, 3, 14, 14, 0)


def make_host() -> User:
    host = User(
        name="Ana",
        surname="Host",
        birth_date=date(1990, 3, 10),
        city="Murcia",
        country="Spain",
        languages=["es", "en"],
        user_id="host-1",
        registered_on=date(2026, 1, 1),
    )
    host.attach_host_profile(
        HostProfile(
            user_id=host.user_id,
            public_name="Ana Host",
            nickname="AnaTravels",
            city="La Valleta",
            country="Spain",
            languages=["es", "en"],
        )
    )
    return host


def make_event(event_id: str, title: str, ends_at: datetime) -> HostEvent:
    return HostEvent(
        title=title,
        description="A guided tour.",
        city="La Valleta",
        country="Spain",
        location="Main Square",
        category=HostEventCategory.GUIDED_CITY_AREA_TOUR,
        price=Decimal("10.00"),
        starts_at=ends_at - timedelta(hours=2),
        ends_at=ends_at,
        host_id="host-1",
        activity_id=event_id,
    )


def make_earning(
    earning_id: str,
    event_id: str,
    ends_at: datetime,
    participant_count: int,
) -> HostEarning:
    price = Decimal("10.00")
    share_percent = 75
    return HostEarning(
        earning_id=earning_id,
        trip_id=f"trip-{earning_id}",
        event_id=event_id,
        host_id="host-1",
        participant_count=participant_count,
        price_per_person=price,
        share_percent=share_percent,
        amount=HostEarning.calculate_amount(
            price,
            participant_count,
            share_percent,
        ),
        event_ends_at=ends_at,
        recorded_on=date(2027, 3, 1),
    )


def make_app(
    *,
    users_repo: UserRepository,
    trips_repo: TripRepository,
    vouchers_repo: VoucherRepository,
    catalog: ActivityCatalog,
    host: User,
    earnings: HostEarningRepository,
    events: HostEventRepository,
    tips: TipRepository,
    answers: list[str],
) -> tuple[App, list[str], list[str]]:
    remaining = list(answers)
    lines: list[str] = []

    def fake_input(prompt: str) -> str:
        if not remaining:
            raise EOFError(f"Unexpected input requested: {prompt}")
        answer = remaining.pop(0)
        lines.append(prompt + answer)
        return answer

    def fake_secret(prompt: str) -> str:
        if not remaining:
            raise EOFError(f"Unexpected secret input requested: {prompt}")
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
        host_events=events,
        host_earnings=earnings,
        tips=tips,
        now=lambda: NOW,
    )
    app._user = host
    return app, remaining, lines


def test_host_earnings_panel_separates_pending_and_available_amounts(
    tmp_path: Path,
    users_repo: UserRepository,
    trips_repo: TripRepository,
    vouchers_repo: VoucherRepository,
    catalog: ActivityCatalog,
) -> None:
    host = make_host()
    earnings = HostEarningRepository(str(tmp_path / "earnings"))
    events = HostEventRepository(str(tmp_path / "events"))
    tips = TipRepository(str(tmp_path / "tips"))

    pending_end = NOW + timedelta(days=1)
    available_end = NOW - timedelta(days=1)

    events.save(make_event("event-pending", "Future city walk", pending_end))
    events.save(make_event("event-available", "Completed museum tour", available_end))

    earnings.save(
        make_earning(
            "earning-pending",
            "event-pending",
            pending_end,
            participant_count=2,
        )
    )
    earnings.save(
        make_earning(
            "earning-available",
            "event-available",
            available_end,
            participant_count=3,
        )
    )
    # Earnings belonging to another host must not appear in this profile.
    earnings.save(
        HostEarning(
            earning_id="earning-other-host",
            trip_id="trip-other-host",
            event_id="event-other-host",
            host_id="host-2",
            participant_count=10,
            price_per_person=Decimal("10.00"),
            share_percent=75,
            amount=Decimal("75.00"),
            event_ends_at=available_end,
            recorded_on=date(2027, 3, 1),
        )
    )

    app, remaining, lines = make_app(
        users_repo=users_repo,
        trips_repo=trips_repo,
        vouchers_repo=vouchers_repo,
        catalog=catalog,
        host=host,
        earnings=earnings,
        events=events,
        tips=tips,
        answers=[""],
    )

    app._show_my_host_earnings()
    transcript = "\n".join(lines)

    assert remaining == []
    assert "Pending earnings: 15.00 EUR" in transcript
    assert "Available to collect: 22.50 EUR" in transcript
    assert "Total host earnings: 37.50 EUR" in transcript
    assert "Future city walk" in transcript
    assert "Completed museum tour" in transcript
    assert "earning-other-host" not in transcript
    assert "host-2" not in transcript


def test_host_without_current_eligibility_can_still_open_earnings(
    tmp_path: Path,
    users_repo: UserRepository,
    trips_repo: TripRepository,
    vouchers_repo: VoucherRepository,
    catalog: ActivityCatalog,
) -> None:
    host = make_host()
    earnings = HostEarningRepository(str(tmp_path / "earnings"))
    events = HostEventRepository(str(tmp_path / "events"))
    tips = TipRepository(str(tmp_path / "tips"))

    app, remaining, lines = make_app(
        users_repo=users_repo,
        trips_repo=trips_repo,
        vouchers_repo=vouchers_repo,
        catalog=catalog,
        host=host,
        earnings=earnings,
        events=events,
        tips=tips,
        answers=["", "2", "", "0"],
    )

    app._manage_host_profile()
    transcript = "\n".join(lines)

    assert remaining == []
    assert "Your host eligibility requirements are no longer met." in transcript
    assert "View my earnings" in transcript
    assert "--- My host earnings ---" in transcript
