"""Console integration tests for paying with travel points and vouchers."""
from datetime import date, datetime
from decimal import Decimal
from typing import Callable

import config
import pytest
from cli.app import App
from cli.console import Console
from models.activity import GuideTour
from models.trip import Trip, TripStatus
from models.user import User
from models.voucher import Voucher
from repositories.activity_catalog import ActivityCatalog
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository


TODAY: date = date(2026, 11, 30)
PASSWORD: str = "pass-1234"


class Session:
    """The result of running the application with a script of answers."""

    def __init__(self, transcript: str, unused_answers: list[str]) -> None:
        self.transcript: str = transcript
        self.unused_answers: list[str] = unused_answers


RunApp = Callable[..., Session]


@pytest.fixture
def run_app(
    users_repo: UserRepository,
    trips_repo: TripRepository,
    vouchers_repo: VoucherRepository,
    catalog: ActivityCatalog,
) -> RunApp:
    """Run the console application with answers supplied by the test."""
    def run(answers: list[str], today: date = TODAY) -> Session:
        lines: list[str] = []
        remaining: list[str] = list(answers)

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
            lines.append(prompt + "<hidden>")
            return remaining.pop(0)

        app = App(
            Console(fake_input, lines.append, fake_secret),
            users_repo.directory,
            trips_repo,
            vouchers_repo,
            catalog,
            today,
        )
        app.run()
        return Session("\n".join(lines), remaining)
    return run


def make_user(users_repo: UserRepository, *, points: int = 0, registered_on: date = TODAY) -> User:
    user = User(
        "Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es", "en"],
        user_id="ana", registered_on=registered_on, password=PASSWORD,
    )
    if points:
        user.earn_points(points)
    users_repo.save(user)
    return user


def make_trip(trips_repo: TripRepository, owner_id: str = "ana") -> Trip:
    activity = GuideTour(
        "Private Tour", "La Valleta", "Central Square", Decimal("100.00"),
        datetime(2027, 3, 14, 10, 0), True, "private-tour",
    )
    trip = Trip(
        owner_id, "La Valleta", date(2027, 3, 12), date(2027, 3, 16),
        [activity], trip_id="trip-1",
    )
    trips_repo.save(trip)
    return trip


def start_and_open_trip() -> list[str]:
    """Log in, open the only saved trip and choose its purchase option."""
    return ["2", "1", PASSWORD, "4", "1", "5"]


def leave_purchased_trip() -> list[str]:
    """Press Enter on the purchased trip, leave My trips and then the main menu."""
    return ["", "0", "0"]


def test_a_buyer_can_use_travel_points_and_the_payment_breakdown_is_shown(
    run_app: RunApp,
    users_repo: UserRepository,
    trips_repo: TripRepository,
    vouchers_repo: VoucherRepository,
) -> None:
    user = make_user(users_repo, points=500)
    make_trip(trips_repo)

    session = run_app(start_and_open_trip() + ["200", "yes"] + leave_purchased_trip())

    saved_user = users_repo.load(user.user_id)
    saved_trip = trips_repo.load("trip-1")
    assert saved_trip.status is TripStatus.PURCHASED
    assert saved_trip.payment is not None
    assert saved_trip.payment.points_redeemed == 200
    assert saved_trip.amount_paid == Decimal("90.00")
    assert saved_user.travel_points == 340  # 500 - 200 redeemed + 40 earned
    assert "Points discount: 10.00 EUR (200 points)" in session.transcript
    assert "Amount to pay: 90.00 EUR" in session.transcript
    assert "Travel points used: 200 (10.00 EUR discount)." in session.transcript
    assert session.unused_answers == []
    assert vouchers_repo.list_codes() == []


def test_a_new_user_can_combine_a_voucher_and_points_up_to_the_shared_limit(
    run_app: RunApp,
    users_repo: UserRepository,
    trips_repo: TripRepository,
    vouchers_repo: VoucherRepository,
) -> None:
    user = make_user(users_repo, points=500)
    make_trip(trips_repo)
    voucher = Voucher("K7M2Q9XA", "another-user", config.VOUCHER_POINTS, TODAY)
    vouchers_repo.save(voucher)

    session = run_app(start_and_open_trip() + [voucher.code, "100", "yes"] + leave_purchased_trip())

    saved_user = users_repo.load(user.user_id)
    saved_trip = trips_repo.load("trip-1")
    saved_voucher = vouchers_repo.load(voucher.code)
    assert saved_trip.status is TripStatus.PURCHASED
    assert saved_trip.payment is not None
    assert saved_trip.payment.voucher_code == voucher.code
    assert saved_trip.payment.points_redeemed == 100
    assert saved_trip.amount_paid == Decimal("90.00")
    assert saved_user.travel_points == 440  # 500 - 100 redeemed + 40 earned
    assert saved_voucher.redeemed_by == user.user_id
    assert "Voucher discount: 5.00 EUR" in session.transcript
    assert "Points discount: 5.00 EUR (100 points)" in session.transcript
    assert "Amount to pay: 90.00 EUR" in session.transcript
    assert "Voucher redeemed: K7M2Q9XA (5.00 EUR discount)." in session.transcript
    assert session.unused_answers == []


def test_entering_more_points_than_the_trip_allows_is_asked_again(
    run_app: RunApp,
    users_repo: UserRepository,
    trips_repo: TripRepository,
) -> None:
    user = make_user(users_repo, points=500)
    make_trip(trips_repo)

    session = run_app(start_and_open_trip() + ["201", "200", "yes"] + leave_purchased_trip())

    assert "Error: you can use at most 200 points on this trip." in session.transcript
    assert trips_repo.load("trip-1").amount_paid == Decimal("90.00")
    assert users_repo.load(user.user_id).travel_points == 340
    assert session.unused_answers == []


def test_a_bad_voucher_code_is_reported_without_purchasing_or_changing_the_trip(
    run_app: RunApp,
    users_repo: UserRepository,
    trips_repo: TripRepository,
    vouchers_repo: VoucherRepository,
) -> None:
    make_user(users_repo)
    make_trip(trips_repo)
    vouchers_repo.save(Voucher("K7M2Q9XA", "another-user", config.VOUCHER_POINTS, TODAY))

    session = run_app(start_and_open_trip() + ["UNKNOWN1", "0", "0", "0"])

    assert "Error: There is no voucher with code 'UNKNOWN1'." in session.transcript
    assert trips_repo.load("trip-1").status is TripStatus.DRAFT
    assert vouchers_repo.load("K7M2Q9XA").redeemed_by is None
    assert session.unused_answers == []


def test_a_cancelled_purchase_does_not_consume_points_or_a_voucher(
    run_app: RunApp,
    users_repo: UserRepository,
    trips_repo: TripRepository,
    vouchers_repo: VoucherRepository,
) -> None:
    user = make_user(users_repo, points=500)
    make_trip(trips_repo)
    voucher = Voucher("K7M2Q9XA", "another-user", config.VOUCHER_POINTS, TODAY)
    vouchers_repo.save(voucher)

    session = run_app(start_and_open_trip() + [voucher.code, "100", "no", "0", "0"])

    assert "Purchase cancelled." in session.transcript
    assert trips_repo.load("trip-1").status is TripStatus.DRAFT
    assert users_repo.load(user.user_id).travel_points == 500
    assert vouchers_repo.load(voucher.code).redeemed_by is None
    assert session.unused_answers == []
