"""Purchase service: buying a trip changes the trip, its owner and, if one is used, a voucher."""
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, ROUND_DOWN, ROUND_FLOOR, Decimal

import config
from exceptions.errors import (
    DiscountLimitError,
    HostEventCapacityRepositoryRequiredError,
    InsufficientPointsError,
    InvalidPointsAmountError,
    NotANewUserError,
    NotTripOwnerError,
    VoucherTooValuableError,
    HostEarningRepositoryRequiredError,
)
from models.host_event import HostEvent
from models.trip import Trip
from models.user import User
from models.voucher import Voucher
from repositories.host_event_repository import HostEventRepository
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository
from services.age_check_service import check_trip_ages
from services.host_event_capacity_service import check_host_event_capacity_for_trip
from repositories.host_earning_repository import HostEarningRepository
from services.host_earning_service import register_host_earnings

_CENT: Decimal = Decimal("0.01")


@dataclass(frozen=True)
class DiscountLimits:
    """How much can be taken off a trip, worked out before asking the buyer for anything."""

    price: Decimal
    max_discount: Decimal
    voucher_discount: Decimal
    limit_points: int
    usable_points: int

    def amount_to_pay(self, points: int) -> Decimal:
        """What the buyer pays if they use points and a voucher."""
        return self.price - self.voucher_discount - points * config.POINT_VALUE


@dataclass(frozen=True)
class PurchaseReceipt:
    """What a purchase produced."""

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
    """The cheapest trip on which a voucher fits inside the discount limit."""
    return (
        voucher_value * 100 / config.MAX_DISCOUNT_PERCENT
    ).quantize(_CENT, rounding=ROUND_CEILING)


def discount_limits(
    trip: Trip,
    buyer: User,
    voucher: Voucher | None = None,
) -> DiscountLimits:
    """Work out the discount limit of a trip for this buyer."""
    price: Decimal = trip.total_price()
    max_discount: Decimal = (
        price * config.MAX_DISCOUNT_PERCENT / 100
    ).quantize(_CENT, rounding=ROUND_DOWN)

    voucher_discount: Decimal = (
        Decimal("0.00") if voucher is None else voucher.value
    )

    if voucher is not None and voucher_discount > max_discount:
        raise VoucherTooValuableError(
            voucher.code,
            voucher_discount,
            max_discount,
            minimum_trip_price(voucher_discount),
        )

    left: Decimal = max_discount - voucher_discount
    limit_points: int = int(
        (left / config.POINT_VALUE).to_integral_value(rounding=ROUND_FLOOR)
    )

    return DiscountLimits(
        price,
        max_discount,
        voucher_discount,
        limit_points,
        min(limit_points, buyer.travel_points),
    )


def _check_owner(trip: Trip, buyer: User) -> None:
    if buyer.user_id != trip.owner_id:
        raise NotTripOwnerError(trip.trip_id, buyer.user_id)


def _check_host_event_capacity_repositories(
    trip: Trip,
    trips: TripRepository | None,
    host_events: HostEventRepository | None,
) -> None:
    """Require both repositories when a trip includes host event occurrences."""
    contains_host_events: bool = any(
        isinstance(activity, HostEvent)
        for activity in trip.activities
    )

    if not contains_host_events:
        return

    if trips is None or host_events is None:
        raise HostEventCapacityRepositoryRequiredError(trip.trip_id)

    check_host_event_capacity_for_trip(
        trip,
        trips,
        host_events,
    )

def _check_host_earning_repository(
    trip: Trip,
    host_earnings: HostEarningRepository | None,
) -> bool:
    """Require an independent earnings repository for trips with host events."""
    contains_host_events = any(
        isinstance(activity, HostEvent)
        for activity in trip.activities
    )

    if contains_host_events and host_earnings is None:
        raise HostEarningRepositoryRequiredError(trip.trip_id)

    return contains_host_events


def purchase_trip(
    trip: Trip,
    buyer: User,
    today: date,
    points_to_use: int = 0,
    voucher: Voucher | None = None,
    *,
    trips: TripRepository | None = None,
    host_events: HostEventRepository | None = None,
) -> PurchaseReceipt:
    """Purchase a draft trip on behalf of its owner.

    Host event capacity is checked before any purchase-related state changes.
    The optional repositories remain optional for trips that contain no
    HostEvent instances, preserving existing purchase behaviour.
    """
    _check_owner(trip, buyer)
    trip.check_purchasable()

    # Capacity validation happens before discounts, points, vouchers or
    # purchase state can be modified.
    _check_host_event_capacity_repositories(
        trip,
        trips,
        host_events,
    )

    if (
        isinstance(points_to_use, bool)
        or not isinstance(points_to_use, int)
        or points_to_use < 0
    ):
        raise InvalidPointsAmountError(points_to_use)

    if voucher is not None:
        voucher.check_redeemable_by(buyer.user_id, today)

        if not buyer.is_new_user(today):
            raise NotANewUserError(buyer.user_id)

    limits: DiscountLimits = discount_limits(trip, buyer, voucher)

    if points_to_use > buyer.travel_points:
        raise InsufficientPointsError(
            points_to_use,
            buyer.travel_points,
        )

    if points_to_use > limits.limit_points:
        raise DiscountLimitError(
            points_to_use,
            limits.limit_points,
        )

    amount: Decimal = limits.amount_to_pay(points_to_use)
    points_earned: int = (
        config.POINTS_PER_TRIP
        if limits.price >= config.MIN_TRIP_PRICE_FOR_POINTS
        else 0
    )

    # All checks have passed, so the purchase can now change state.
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

    return PurchaseReceipt(
        trip.trip_id,
        limits.price,
        limits.voucher_discount,
        points_to_use,
        amount,
        points_earned,
    )


def purchase_and_save(
    trip: Trip,
    buyer: User,
    trips: TripRepository,
    users: UserRepository,
    vouchers: VoucherRepository,
    today: date,
    points_to_use: int = 0,
    voucher: Voucher | None = None,
    *,
    host_events: HostEventRepository | None = None,
    host_earnings: HostEarningRepository | None = None,
) -> PurchaseReceipt:
    """Purchase and save a trip, buyer and optional voucher.

    Host event capacity is rechecked immediately before purchase confirmation.
    """
    _check_owner(trip, buyer)
    check_trip_ages(trip, users, known=[buyer])

    # Check event capacity before checking the earnings repository.
    # This preserves capacity errors as the first purchase-related failure.
    _check_host_event_capacity_repositories(
        trip,
        trips,
        host_events,
    )

    contains_host_events = _check_host_earning_repository(
        trip, host_earnings
    )

    receipt: PurchaseReceipt = purchase_trip(
        trip,
        buyer,
        today,
        points_to_use,
        voucher,
        trips=trips,
        host_events=host_events,
    )

    if voucher is not None:
        vouchers.save(voucher)

    trips.save(trip)

    if contains_host_events:
        register_host_earnings(
            trip,
            host_earnings,
            today,
        )

    users.save(buyer)

    return receipt