"""Console integration tests for viewing and issuing a user's own vouchers."""
from datetime import date
from typing import Callable

import config
import pytest
from cli.app import App
from cli.console import Console
from models.user import User
from models.voucher import Voucher, VoucherStatus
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
AddProfile = Callable[..., User]


@pytest.fixture
def add_profile(users_repo: UserRepository) -> AddProfile:
    """Save a profile that can be chosen from the start screen."""
    def add(points: int = 0, user_id: str = "ana") -> User:
        user = User(
            "Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es", "en"],
            user_id=user_id, registered_on=TODAY, password=PASSWORD,
        )
        if points:
            user.earn_points(points)
        users_repo.save(user)
        return user
    return add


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


def login() -> list[str]:
    """Choose the only saved profile and type its password."""
    return ["2", "1", PASSWORD]


def test_my_vouchers_is_added_without_changing_the_switch_profile_option(
    run_app: RunApp, add_profile: AddProfile,
) -> None:
    add_profile()

    session = run_app([*login(), "0"])

    main_menu = session.transcript.split("--- Main menu (Ana) ---", 1)[1].split("Choose an option:", 1)[0]
    assert "5. Switch profile" in main_menu
    assert "6. My vouchers" in main_menu
    assert session.unused_answers == []


def test_a_user_without_vouchers_is_told_so(
    run_app: RunApp, add_profile: AddProfile,
) -> None:
    add_profile()

    session = run_app([*login(), "6", "1", "", "0"])

    assert "--- My vouchers ---" in session.transcript
    assert "You have not issued any vouchers yet." in session.transcript
    assert session.unused_answers == []


def test_only_the_users_own_vouchers_are_listed_with_their_status(
    run_app: RunApp, add_profile: AddProfile, vouchers_repo: VoucherRepository,
) -> None:
    owner = add_profile()
    valid = Voucher("OWNVALID", owner.user_id, config.VOUCHER_POINTS, TODAY)
    redeemed = Voucher("OWNUSED1", owner.user_id, config.VOUCHER_POINTS, TODAY)
    redeemed.redeem("another-user", TODAY)
    other = Voucher("OTHER001", "luis", config.VOUCHER_POINTS, TODAY)
    vouchers_repo.save(valid)
    vouchers_repo.save(redeemed)
    vouchers_repo.save(other)

    session = run_app([*login(), "6", "1", "", "0"])

    assert "OWNVALID" in session.transcript
    assert "Status: valid" in session.transcript
    assert "OWNUSED1" in session.transcript
    assert "Status: redeemed" in session.transcript
    assert "OTHER001" not in session.transcript
    assert session.unused_answers == []


def test_a_user_can_create_a_voucher_and_the_points_are_deducted(
    run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository,
    vouchers_repo: VoucherRepository,
) -> None:
    owner = add_profile(points=config.VOUCHER_POINTS)

    session = run_app([*login(), "6", "2", "0"])

    codes = vouchers_repo.list_codes()
    assert len(codes) == 1
    voucher = vouchers_repo.load(codes[0])
    assert voucher.issuer_id == owner.user_id
    assert voucher.points == config.VOUCHER_POINTS
    assert voucher.status(TODAY) is VoucherStatus.VALID
    assert users_repo.load(owner.user_id).travel_points == 0
    assert f"Voucher created: {voucher.code}." in session.transcript
    assert f"Value: {voucher.value} EUR" in session.transcript
    assert session.unused_answers == []


def test_a_user_without_enough_points_cannot_create_a_voucher(
    run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository,
    vouchers_repo: VoucherRepository,
) -> None:
    owner = add_profile(points=config.VOUCHER_POINTS - 1)

    session = run_app([*login(), "6", "2", "0"])

    assert "Error: Cannot redeem" in session.transcript
    assert users_repo.load(owner.user_id).travel_points == config.VOUCHER_POINTS - 1
    assert vouchers_repo.list_codes() == []
    assert session.unused_answers == []
