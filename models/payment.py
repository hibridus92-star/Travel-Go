"""Payment: what a purchase cost and how it was paid, kept with the trip."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from exceptions.errors import InvalidPriceError
from models.money import parse_price


@dataclass(frozen=True)
class Payment:
    """The record of one purchase. It cannot be changed, and a cancellation will need all of it.

    'price' is the total price before any discount. What was paid is the price minus the
    discount that the points and the voucher gave.
    """

    price: Decimal
    points_redeemed: int
    voucher_code: str | None
    voucher_points: int
    points_earned: int
    amount_paid: Decimal

    @property
    def discount(self) -> Decimal:
        return self.price - self.amount_paid

    def to_dict(self) -> dict:
        return {
            'price': str(self.price),
            'points_redeemed': self.points_redeemed,
            'voucher_code': self.voucher_code,
            'voucher_points': self.voucher_points,
            'points_earned': self.points_earned,
            'amount_paid': str(self.amount_paid),
        }

    @classmethod
    def from_dict(cls, data: dict) -> Payment:
        """Rebuild a payment. A value that makes no sense raises ValueError (the trip names the field)."""
        counts: dict = {}
        for field in ('points_redeemed', 'voucher_points', 'points_earned'):
            value: object = data[field]
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{field}: {value!r} is not a whole number of zero or more")
            counts[field] = value
        code: object = data['voucher_code']
        if code is not None and not isinstance(code, str):
            raise ValueError(f"voucher_code: {code!r} is not a code")
        try:
            return cls(parse_price(data['price']), counts['points_redeemed'], code, counts['voucher_points'],
                       counts['points_earned'], parse_price(data['amount_paid']))
        except InvalidPriceError as error:
            raise ValueError(str(error)) from None
