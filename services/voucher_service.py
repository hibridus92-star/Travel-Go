"""Voucher service: turning points into a voucher and finding vouchers."""
from datetime import date

import config
from models.user import User
from models.voucher import Voucher, new_code
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository

_MAX_TRIES: int = 20


def _unused_code(vouchers: VoucherRepository) -> str:
    """Return a code that no saved voucher has. Collisions are very unlikely, but they are checked."""
    for _ in range(_MAX_TRIES):
        code: str = new_code()
        if not vouchers.exists(code):
            return code
    raise RuntimeError("No unused voucher code was found")  # pragma: no cover - practically impossible


def issue_voucher(user: User, today: date, vouchers: VoucherRepository, users: UserRepository) -> Voucher:
    """Turn config.VOUCHER_POINTS of the user's points into a voucher and save both.

    The points leave the user's balance now. If the user has too few, nothing changes. The user
    is saved before the voucher: if something failed in between, the points would be lost, which
    is better than a voucher whose points were never taken.
    """
    voucher: Voucher = Voucher(_unused_code(vouchers), user.user_id, config.VOUCHER_POINTS, today)
    user.redeem_points(config.VOUCHER_POINTS)  # raises InsufficientPointsError before anything changes

    users.save(user)
    vouchers.save(voucher)
    return voucher


def find_voucher(code_text: str, vouchers: VoucherRepository) -> Voucher:
    """Find a voucher from what a person typed. Capitals and surrounding spaces do not matter."""
    return vouchers.load(code_text.strip().upper())


def vouchers_issued_by(user_id: str, vouchers: VoucherRepository) -> tuple[list[Voucher], list[str]]:
    """Return the vouchers a user issued, newest first, and the codes of files that cannot be read."""
    every_voucher, unreadable = vouchers.load_all()
    mine: list[Voucher] = [v for v in every_voucher if v.issuer_id == user_id]
    mine.sort(key=lambda voucher: (voucher.issued_on, voucher.code), reverse=True)
    return mine, unreadable
