"""Tests for the voucher service: turning points into a voucher and finding vouchers."""
from datetime import date
from pathlib import Path

import pytest

import config
import services.voucher_service
from exceptions.errors import InsufficientPointsError, InvalidVoucherCodeError, VoucherNotFoundError
from models.user import User
from models.voucher import Voucher
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository
from services.voucher_service import find_voucher, issue_voucher, vouchers_issued_by

TODAY: date = date(2026, 12, 3)


def make_user(user_id: str = "ana", points: int = 340) -> User:
    user: User = User("Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es"], user_id=user_id, registered_on=date(2026, 1, 1))
    if points:
        user.earn_points(points)
    return user


# --- issuing --------------------------------------------------------------

def test_the_points_leave_the_balance_and_the_voucher_is_saved(users_repo: UserRepository, vouchers_repo: VoucherRepository) -> None:
    ana: User = make_user(points=340)

    voucher: Voucher = issue_voucher(ana, TODAY, vouchers_repo, users_repo)

    assert voucher.points == config.VOUCHER_POINTS
    assert voucher.issuer_id == "ana"
    assert voucher.issued_on == TODAY
    assert ana.travel_points == 340 - config.VOUCHER_POINTS
    assert users_repo.load("ana").travel_points == 340 - config.VOUCHER_POINTS
    assert vouchers_repo.load(voucher.code).to_dict() == voucher.to_dict()


def test_the_voucher_can_be_used_by_somebody_else_for_a_week(users_repo: UserRepository, vouchers_repo: VoucherRepository) -> None:
    voucher: Voucher = issue_voucher(make_user(), TODAY, vouchers_repo, users_repo)
    assert voucher.expires_on == date(2026, 12, 10)
    voucher.check_redeemable_by("luis", date(2026, 12, 10))  # does not raise


def test_exactly_enough_points_are_enough(users_repo: UserRepository, vouchers_repo: VoucherRepository) -> None:
    ana: User = make_user(points=config.VOUCHER_POINTS)
    issue_voucher(ana, TODAY, vouchers_repo, users_repo)
    assert ana.travel_points == 0


def test_too_few_points_change_and_save_nothing(users_repo: UserRepository, vouchers_repo: VoucherRepository) -> None:
    ana: User = make_user(points=config.VOUCHER_POINTS - 1)

    with pytest.raises(InsufficientPointsError):
        issue_voucher(ana, TODAY, vouchers_repo, users_repo)

    assert ana.travel_points == config.VOUCHER_POINTS - 1
    assert vouchers_repo.list_codes() == []
    assert users_repo.list_ids() == []


def test_the_user_is_saved_before_the_voucher(users_repo: UserRepository, vouchers_repo: VoucherRepository) -> None:
    order: list = []
    users_repo.save = lambda user: order.append("user")  # type: ignore[method-assign]
    vouchers_repo.save = lambda voucher: order.append("voucher")  # type: ignore[method-assign]

    issue_voucher(make_user(), TODAY, vouchers_repo, users_repo)

    assert order == ["user", "voucher"]


def test_each_voucher_gets_its_own_code(users_repo: UserRepository, vouchers_repo: VoucherRepository) -> None:
    ana: User = make_user(points=1000)
    codes: set = {issue_voucher(ana, TODAY, vouchers_repo, users_repo).code for _ in range(5)}
    assert len(codes) == 5
    assert ana.travel_points == 1000 - 5 * config.VOUCHER_POINTS


def test_a_code_that_already_exists_is_not_reused(users_repo: UserRepository, vouchers_repo: VoucherRepository,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    vouchers_repo.save(Voucher("AAAA2222", "eva", 100, TODAY))
    codes: list = ["AAAA2222", "AAAA2222", "BBBB3333"]
    monkeypatch.setattr(services.voucher_service, "new_code", lambda: codes.pop(0))

    voucher: Voucher = issue_voucher(make_user(), TODAY, vouchers_repo, users_repo)

    assert voucher.code == "BBBB3333"
    assert vouchers_repo.load("AAAA2222").issuer_id == "eva"  # the old one is untouched


def test_the_points_of_a_voucher_come_from_the_configuration(users_repo: UserRepository, vouchers_repo: VoucherRepository,
                                                              monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "VOUCHER_POINTS", 250)
    ana: User = make_user(points=300)
    assert issue_voucher(ana, TODAY, vouchers_repo, users_repo).points == 250
    assert ana.travel_points == 50


# --- finding --------------------------------------------------------------

def test_a_code_is_found_whatever_the_capitals_and_the_spaces(vouchers_repo: VoucherRepository) -> None:
    vouchers_repo.save(Voucher("K7M2Q9XA", "ana", 100, TODAY))
    for typed in ("K7M2Q9XA", "k7m2q9xa", "  k7m2Q9xA ", "\tK7M2Q9XA\n"):
        assert find_voucher(typed, vouchers_repo).code == "K7M2Q9XA"


def test_an_unknown_code_is_not_found(vouchers_repo: VoucherRepository) -> None:
    with pytest.raises(VoucherNotFoundError):
        find_voucher("zzzz2222", vouchers_repo)


@pytest.mark.parametrize("typed", ["", "   ", "../x", "a b"])
def test_something_that_cannot_be_a_code_is_rejected(vouchers_repo: VoucherRepository, typed: str) -> None:
    with pytest.raises(InvalidVoucherCodeError):
        find_voucher(typed, vouchers_repo)


# --- vouchers_issued_by ---------------------------------------------------

def test_a_user_sees_only_their_own_vouchers_newest_first(vouchers_repo: VoucherRepository) -> None:
    vouchers_repo.save(Voucher("AAAA2222", "ana", 100, date(2026, 11, 1)))
    vouchers_repo.save(Voucher("BBBB3333", "luis", 100, date(2026, 12, 1)))
    vouchers_repo.save(Voucher("CCCC4444", "ana", 100, date(2026, 12, 2)))
    vouchers_repo.save(Voucher("DDDD5555", "ana", 100, date(2026, 12, 2)))

    mine, unreadable = vouchers_issued_by("ana", vouchers_repo)

    assert [v.code for v in mine] == ["DDDD5555", "CCCC4444", "AAAA2222"]
    assert unreadable == []


def test_a_user_without_vouchers_gets_an_empty_list(vouchers_repo: VoucherRepository) -> None:
    assert vouchers_issued_by("ana", vouchers_repo) == ([], [])


def test_damaged_voucher_files_are_reported(vouchers_repo: VoucherRepository, tmp_path: Path) -> None:
    vouchers_repo.save(Voucher("AAAA2222", "ana", 100, TODAY))
    (tmp_path / "vouchers" / "BROKEN22.json").write_text("{ not json", encoding="utf-8")

    mine, unreadable = vouchers_issued_by("ana", vouchers_repo)

    assert [v.code for v in mine] == ["AAAA2222"]
    assert unreadable == ["BROKEN22"]
