"""Purchase service: buying a trip changes both the trip and its owner."""
from dataclasses import dataclass
from decimal import Decimal

import config
from exceptions.errors import NotTripOwnerError
from models.trip import Trip
from models.user import User


@dataclass(frozen=True)
class PurchaseReceipt:
    """What a purchase produced. 'frozen' means that it cannot be changed afterwards."""

    trip_id: str
    amount_paid: Decimal
    points_earned: int


def purchase_trip(trip: Trip, buyer: User) -> PurchaseReceipt:
    """Purchase a draft trip on behalf of its owner, with a simulated payment.

    The owner pays the total price, the trip is locked, the purchase is counted and the points
    are earned (only if the price reaches config.MIN_TRIP_PRICE_FOR_POINTS). If anything is
    rejected, neither the trip nor the user has changed. Saving them is up to the caller.
    """
    if buyer.user_id != trip.owner_id:
        raise NotTripOwnerError(trip.trip_id, buyer.user_id)

    amount: Decimal = trip.total_price()
    # This is the step that can be rejected (already purchased, no activities). It comes before
    # any change to the buyer, so a rejection leaves both objects as they were.
    trip.mark_purchased(amount)

    buyer.record_purchase(amount)
    points: int = config.POINTS_PER_TRIP if amount >= config.MIN_TRIP_PRICE_FOR_POINTS else 0
    if points > 0:
        buyer.earn_points(points)

    return PurchaseReceipt(trip.trip_id, amount, points)
