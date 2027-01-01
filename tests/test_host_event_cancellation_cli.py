"""CLI tests for cancelling host event occurrences."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from cli.app import App
from cli.console import Console
from models.host_event import HostEvent, HostEventCategory
from models.host_profile import HostProfile
from models.trip import Trip
from models.user import User
from repositories.activity_catalog import ActivityCatalog
from repositories.host_earning_repository import HostEarningRepository
from repositories.host_event_repository import HostEventRepository
from repositories.tip_repository import TipRepository
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository
from services.purchase_service import purchase_trip


TODAY: date = date(2026, 11, 30)
NOW: datetime = datetime(2026, 12, 31, 12, 0)


def test_host_can_cancel_a_future_occurrence_from_the_host_menu(
    tmp_path: Path,
    catalog: ActivityCatalog,
) -> None:
    users = UserRepository(str(tmp_path / "users"))
    trips = TripRepository(str(tmp_path / "trips"))
    vouchers = VoucherRepository(str(tmp_path / "vouchers"))
    events = HostEventRepository(str(tmp_path / "events"))
    earnings = HostEarningRepository(str(tmp_path / "earnings"))
    tips = TipRepository(str(tmp_path / "tips"))

    host = User(
        name="Ana",
        surname="Lopez",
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
            public_name="Ana Lopez",
            nickname="AnaTravels",
            city="La Valleta",
            country="Spain",
            languages=["es", "en"],
        )
    )

    event = HostEvent(
        title="Future City Walk",
        description="A guided tour around the centre.",
        city="La Valleta",
        country="Spain",
        location="Main Square",
        category=HostEventCategory.GUIDED_CITY_AREA_TOUR,
        price=Decimal("10.00"),
        starts_at=datetime(2027, 3, 14, 10, 0),
        ends_at=datetime(2027, 3, 14, 12, 0),
        host_id=host.user_id,
        activity_id="event-future-1",
    )
    events.save(event)
    users.save(host)

    answers = ["1", "yes", ""]
    transcript: list[str] = []

    def fake_input(prompt: str) -> str:
        if not answers:
            raise AssertionError(f"Unexpected input requested: {prompt}")
        answer = answers.pop(0)
        transcript.append(prompt + answer)
        return answer

    def fake_secret(prompt: str) -> str:
        raise AssertionError(f"Unexpected secret input requested: {prompt}")

    app = App(
        Console(fake_input, transcript.append, fake_secret),
        users.directory,
        trips,
        vouchers,
        catalog,
        TODAY,
        host_events=events,
        host_earnings=earnings,
        now=lambda: NOW,
    )
    app._user = host

    app._cancel_host_event()

    assert answers == []
    assert "has been cancelled" in "\n".join(transcript)
    saved = events.load(event.event_id)
    assert saved.is_cancelled is True
    assert saved.cancelled_at == NOW


def test_cancel_action_is_available_even_if_host_loses_eligibility(
    tmp_path: Path,
    catalog: ActivityCatalog,
) -> None:
    users = UserRepository(str(tmp_path / "users"))
    trips = TripRepository(str(tmp_path / "trips"))
    vouchers = VoucherRepository(str(tmp_path / "vouchers"))
    events = HostEventRepository(str(tmp_path / "events"))
    earnings = HostEarningRepository(str(tmp_path / "earnings"))
    tips = TipRepository(str(tmp_path / "tips"))

    host = User(
        name="Ana",
        surname="Lopez",
        birth_date=date(1990, 3, 10),
        city="Murcia",
        country="Spain",
        languages=["es"],
        user_id="host-2",
        registered_on=date(2026, 1, 1),
    )
    host.attach_host_profile(
        HostProfile(
            user_id=host.user_id,
            public_name="Ana Lopez",
            nickname="AnaTravels",
            city="La Valleta",
            country="Spain",
            languages=["es", "en"],
        )
    )
    users.save(host)

    answers = ["", "0"]
    transcript: list[str] = []

    def fake_input(prompt: str) -> str:
        if not answers:
            raise AssertionError(f"Unexpected input requested: {prompt}")
        answer = answers.pop(0)
        transcript.append(prompt + answer)
        return answer

    app = App(
        Console(fake_input, transcript.append, fake_input),
        users.directory,
        trips,
        vouchers,
        catalog,
        TODAY,
        host_events=events,
        host_earnings=earnings,
        tips=tips,
        now=lambda: NOW,
    )
    app._user = host

    app._manage_host_profile()

    output = "\n".join(transcript)
    assert "Your host eligibility requirements are no longer met." in output
    assert "Cancel a future host event occurrence" in output
    assert answers == []


def test_cli_reports_confirmed_purchase_and_keeps_occurrence_active(
    tmp_path: Path,
    catalog: ActivityCatalog,
) -> None:
    """The host menu must handle a rejected cancellation without crashing."""
    users = UserRepository(str(tmp_path / "users"))
    trips = TripRepository(str(tmp_path / "trips"))
    vouchers = VoucherRepository(str(tmp_path / "vouchers"))
    events = HostEventRepository(str(tmp_path / "events"))
    earnings = HostEarningRepository(str(tmp_path / "earnings"))

    host = User(
        name="Ana",
        surname="Lopez",
        birth_date=date(1990, 3, 10),
        city="Murcia",
        country="Spain",
        languages=["es"],
        user_id="host-booked-1",
        registered_on=date(2026, 1, 1),
    )
    host.attach_host_profile(
        HostProfile(
            user_id=host.user_id,
            public_name="Ana Lopez",
            nickname="AnaTravels",
            city="La Valleta",
            country="Spain",
            languages=["es", "en"],
        )
    )

    event = HostEvent(
        title="Already Booked City Walk",
        description="A guided tour around the centre.",
        city="La Valleta",
        country="Spain",
        location="Main Square",
        category=HostEventCategory.GUIDED_CITY_AREA_TOUR,
        price=Decimal("10.00"),
        starts_at=datetime(2027, 3, 14, 10, 0),
        ends_at=datetime(2027, 3, 14, 12, 0),
        host_id=host.user_id,
        activity_id="event-booked-1",
    )
    events.save(event)

    buyer = User(
        name="Bea",
        surname="Buyer",
        birth_date=date(1990, 3, 10),
        city="Murcia",
        country="Spain",
        languages=["es", "en"],
        user_id="buyer-booked-1",
        registered_on=date(2026, 1, 1),
    )
    purchased_trip = Trip(
        owner_id=buyer.user_id,
        destination="La Valleta",
        start_date=date(2027, 3, 12),
        end_date=date(2027, 3, 16),
        activities=[event],
        participant_ids=[],
        trip_id="purchased-trip-booked-1",
    )
    purchase_trip(
        purchased_trip,
        buyer,
        TODAY,
        trips=trips,
        host_events=events,
    )
    trips.save(purchased_trip)

    answers = ["", "3", "1", "yes", "0"]
    transcript: list[str] = []

    def fake_input(prompt: str) -> str:
        if not answers:
            raise AssertionError(f"Unexpected input requested: {prompt}")
        answer = answers.pop(0)
        transcript.append(prompt + answer)
        return answer

    app = App(
        Console(fake_input, transcript.append, fake_input),
        users.directory,
        trips,
        vouchers,
        catalog,
        TODAY,
        host_events=events,
        host_earnings=earnings,
        now=lambda: NOW,
    )
    app._user = host

    app._manage_host_profile()

    output = "\n".join(transcript)
    assert answers == []
    assert "confirmed purchases" in output
    assert events.load(event.event_id).is_cancelled is False
