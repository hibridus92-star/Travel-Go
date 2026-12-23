"""Purchase service: buying a trip changes the trip, its owner and, if one is used, a voucher."""
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR, Decimal

import config
from exceptions.errors import (
    DiscountLimitError,
    InsufficientPointsError,
    InvalidPointsAmountError,
    NotANewUserError,
    NotTripOwnerError,
    VoucherTooValuableError,
)
from models.trip import Trip
from models.user import User
from models.voucher import Voucher
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository
from services.age_check_service import check_trip_ages

_CENT: Decimal = Decimal("0.01")


@dataclass(frozen=True)
class DiscountLimits:
    """How much can be taken off a trip, worked out before asking the buyer for anything."""

    price: Decimal  # the total price, before any discount
    max_discount: Decimal  # the most that points and a voucher can take off together
    voucher_discount: Decimal  # what the voucher takes off, 0.00 if there is none
    limit_points: int  # how many points the limit still allows once the voucher is counted
    usable_points: int  # the most points the buyer can use now: the limit or their balance, the smaller

    def amount_to_pay(self, points: int) -> Decimal:
        """What the buyer pays if they use that many points (and the voucher, if there is one)."""
        return self.price - self.voucher_discount - points * config.POINT_VALUE


@dataclass(frozen=True)
class PurchaseReceipt:
    """What a purchase produced. 'frozen' means that it cannot be changed afterwards."""

    trip_id: str
    price: Decimal
    voucher_discount: Decimal
    points_redeemed: int
    amount_paid: Decimal
    points_earned: int

    @property
    def points_discount(self) -> Decimal:
        return self.points_redeemed * config.POINT_VALUE


def minimum_trip_price(voucher_value: Decimal) -> Decimal:
    """The cheapest trip on which a voucher of that value fits inside the discount limit."""
    return (voucher_value * 100 / config.MAX_DISCOUNT_PERCENT).quantize(_CENT, rounding=ROUND_CEILING)


def discount_limits(trip: Trip, buyer: User, voucher: Voucher | None = None) -> DiscountLimits:
    """Work out the discount limit of a trip for this buyer.

    Points and a voucher share one limit, config.MAX_DISCOUNT_PERCENT of the price. A voucher
    must fit inside that limit completely, or part of its value would be lost without a word.
    """
    price: Decimal = trip.total_price()
    max_discount: Decimal = (price * config.MAX_DISCOUNT_PERCENT / 100).quantize(_CENT, rounding=ROUND_DOWN)
    voucher_discount: Decimal = Decimal("0.00") if voucher is None else voucher.value
    if voucher is not None and voucher_discount > max_discount:
        raise VoucherTooValuableError(voucher.code, voucher_discount, max_discount, minimum_trip_price(voucher_discount))

    left: Decimal = max_discount - voucher_discount
    limit_points: int = int((left / config.POINT_VALUE).to_integral_value(rounding=ROUND_FLOOR))
    return DiscountLimits(price, max_discount, voucher_discount, limit_points, min(limit_points, buyer.travel_points))


def _check_owner(trip: Trip, buyer: User) -> None:
    if buyer.user_id != trip.owner_id:
        raise NotTripOwnerError(trip.trip_id, buyer.user_id)


def purchase_trip(trip: Trip, buyer: User, today: date, points_to_use: int = 0,
                  voucher: Voucher | None = None) -> PurchaseReceipt:
    """Purchase a draft trip on behalf of its owner, with a simulated payment.

    The buyer can use points and, if they are a new user, one voucher, within the discount limit.
    The trip is locked with a record of how it was paid, the purchase is counted and the points
    are earned (only if the price before discounts reaches config.MIN_TRIP_PRICE_FOR_POINTS).
    If anything is rejected, the trip, the user and the voucher are exactly as they were.
    Saving them is up to the caller (see purchase_and_save).
    """
    _check_owner(trip, buyer)
    trip.check_purchasable()  # already purchased or empty: reported before anything about discounts
    if isinstance(points_to_use, bool) or not isinstance(points_to_use, int) or points_to_use < 0:
        raise InvalidPointsAmountError(points_to_use)
    if voucher is not None:
        voucher.check_redeemable_by(buyer.user_id, today)
        if not buyer.is_new_user(today):
            raise NotANewUserError(buyer.user_id)

    limits: DiscountLimits = discount_limits(trip, buyer, voucher)
    if points_to_use > buyer.travel_points:
        raise InsufficientPointsError(points_to_use, buyer.travel_points)
    if points_to_use > limits.limit_points:
        raise DiscountLimitError(points_to_use, limits.limit_points)

    amount: Decimal = limits.amount_to_pay(points_to_use)
    points_earned: int = config.POINTS_PER_TRIP if limits.price >= config.MIN_TRIP_PRICE_FOR_POINTS else 0

    # Every rule has been checked, so nothing below can be rejected.
    trip.mark_purchased(
        amount,
        points_redeemed=points_to_use,
        voucher_code=None if voucher is None else voucher.code,
        voucher_points=0 if voucher is None else voucher.points,
        points_earned=points_earned,
    )
    if voucher is not None:
        voucher.redeem(buyer.user_id, today)
    if points_to_use > 0:
        buyer.redeem_points(points_to_use)
    buyer.record_purchase(amount)
    if points_earned > 0:
        buyer.earn_points(points_earned)

    return PurchaseReceipt(trip.trip_id, limits.price, limits.voucher_discount, points_to_use, amount, points_earned)


def purchase_and_save(trip: Trip, buyer: User, trips: TripRepository, users: UserRepository,
                      vouchers: VoucherRepository, today: date, points_to_use: int = 0,
                      voucher: Voucher | None = None) -> PurchaseReceipt:
    """Purchase a trip and save the result: the voucher first, then the trip and then the buyer.

    The order is deliberate. If something failed between the saves, the worst outcomes are a
    guest who lost their voucher without the trip being purchased, or a purchased trip whose owner
    did not receive the points yet. Both are visible and can be put right. The other orders could
    leave a voucher that is still usable after it paid for a trip, which would cost the platform
    money without anyone noticing, or let a trip be purchased a second time.
    """
    _check_owner(trip, buyer)
    check_trip_ages(trip, users, known=[buyer])  # the buyer is in memory and may not be saved yet
    receipt: PurchaseReceipt = purchase_trip(trip, buyer, today, points_to_use, voucher)
    if voucher is not None:
        vouchers.save(voucher)
    trips.save(trip)
    users.save(buyer)
    return receipt
