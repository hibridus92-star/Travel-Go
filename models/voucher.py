"""Voucher: points that one user turns into a code to invite someone new."""
from __future__ import annotations

import secrets
from datetime import date, timedelta
from decimal import Decimal
from enum import Enum

import config
from exceptions.errors import (
    InvalidPointsAmountError,
    InvalidVoucherCodeError,
    InvalidVoucherFileError,
    OwnVoucherError,
    VoucherAlreadyRedeemedError,
    VoucherExpiredError,
)
from models.identifiers import is_safe_id

# Letters and digits that cannot be mistaken for each other when a code is read out or typed.
_CODE_ALPHABET: str = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH: int = 8


def new_code() -> str:
    """Return a random voucher code such as 'K7M2Q9XA'."""
    return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(CODE_LENGTH))


class VoucherStatus(Enum):
    VALID = "valid"
    REDEEMED = "redeemed"
    EXPIRED = "expired"


class Voucher:
    def __init__(self, code: str, issuer_id: str, points: int, issued_on: date) -> None:
        if not is_safe_id(code):
            raise InvalidVoucherCodeError(code)
        if isinstance(points, bool) or not isinstance(points, int) or points <= 0:
            raise InvalidPointsAmountError(points)
        self._code: str = code
        self._issuer_id: str = issuer_id
        self._points: int = points
        self._issued_on: date = issued_on
        self._redeemed_by: str | None = None
        self._redeemed_on: date | None = None

    @property
    def code(self) -> str:
        return self._code

    @property
    def issuer_id(self) -> str:
        return self._issuer_id

    @property
    def points(self) -> int:
        return self._points

    @property
    def issued_on(self) -> date:
        return self._issued_on

    @property
    def redeemed_by(self) -> str | None:
        return self._redeemed_by

    @property
    def redeemed_on(self) -> date | None:
        return self._redeemed_on

    @property
    def expires_on(self) -> date:
        """The last day the voucher can be used."""
        return self._issued_on + timedelta(days=config.VOUCHER_VALID_DAYS)

    @property
    def value(self) -> Decimal:
        """What the voucher takes off the price of a trip."""
        return self._points * config.POINT_VALUE

    def status(self, today: date) -> VoucherStatus:
        if self._redeemed_by is not None:
            return VoucherStatus.REDEEMED
        if today > self.expires_on:
            return VoucherStatus.EXPIRED
        return VoucherStatus.VALID

    def check_redeemable_by(self, user_id: str, today: date) -> None:
        """Raise the reason why this user cannot use the voucher today. It does not change anything."""
        if self._redeemed_by is not None:
            raise VoucherAlreadyRedeemedError(self._code)
        if today > self.expires_on:
            raise VoucherExpiredError(self._code, self.expires_on)
        if user_id == self._issuer_id:
            raise OwnVoucherError(self._code)

    def redeem(self, user_id: str, today: date) -> None:
        """Mark the voucher as used by this user."""
        self.check_redeemable_by(user_id, today)

        self._redeemed_by = user_id
        self._redeemed_on = today

    def to_dict(self) -> dict:
        return {
            'code': self._code,
            'issuer_id': self._issuer_id,
            'points': self._points,
            'issued_on': self._issued_on.isoformat(),
            'redeemed_by': self._redeemed_by,
            'redeemed_on': None if self._redeemed_on is None else self._redeemed_on.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> Voucher:
        """Rebuild a voucher. A missing or unreadable field raises InvalidVoucherFileError."""
        def read(field: str) -> object:
            try:
                return data[field]
            except KeyError:
                raise InvalidVoucherFileError(field, "the field is missing") from None

        def read_date(field: str, value: object) -> date:
            try:
                return date.fromisoformat(value)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                raise InvalidVoucherFileError(field, f"{value!r} is not a valid ISO date") from None

        issued_on: date = read_date('issued_on', read('issued_on'))
        points: object = read('points')
        if isinstance(points, bool) or not isinstance(points, int) or points <= 0:
            raise InvalidVoucherFileError('points', f"{points!r} is not a positive number of points")
        issuer_id: object = read('issuer_id')
        if not isinstance(issuer_id, str):
            raise InvalidVoucherFileError('issuer_id', f"{issuer_id!r} is not a user ID")
        voucher: Voucher = cls(read('code'), issuer_id, points, issued_on)  # type: ignore[arg-type]

        redeemed_by: object = data.get('redeemed_by')
        redeemed_on: object = data.get('redeemed_on')
        if (redeemed_by is None) != (redeemed_on is None):
            raise InvalidVoucherFileError('redeemed_by', "it and 'redeemed_on' must both be given or both be empty")
        if redeemed_by is not None:
            if not isinstance(redeemed_by, str):
                raise InvalidVoucherFileError('redeemed_by', f"{redeemed_by!r} is not a user ID")
            # The state is restored from inside the class, as User restores its points.
            voucher._redeemed_by = redeemed_by
            voucher._redeemed_on = read_date('redeemed_on', redeemed_on)
        return voucher

