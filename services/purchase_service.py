"""Purchase service: buying a trip changes both the trip and its owner."""
from dataclasses import dataclass
from decimal import Decimal

import config
from exceptions.errors import NotTripOwnerError
from models.trip import Trip
from models.user import User
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from services.age_check_service import check_trip_ages


@dataclass(frozen=True)
class PurchaseReceipt:
    """What a purchase produced. 'frozen' means that it cannot be changed afterwards."""

    trip_id: str
    amount_paid: Decimal
    points_earned: int


def _check_owner(trip: Trip, buyer: User) -> None:
    if buyer.user_id != trip.owner_id:
        raise NotTripOwnerError(trip.trip_id, buyer.user_id)


def purchase_trip(trip: Trip, buyer: User) -> PurchaseReceipt:
    """Purchase a draft trip on behalf of its owner, with a simulated payment.

    The owner pays the total price, the trip is locked, the purchase is counted and the points
    are earned (only if the price reaches config.MIN_TRIP_PRICE_FOR_POINTS). If anything is
    rejected, neither the trip nor the user has changed. Saving them is up to the caller.
    """
    _check_owner(trip, buyer)

    amount: Decimal = trip.total_price()
    # This is the step that can be rejected (already purchased, no activities). It comes before
    # any change to the buyer, so a rejection leaves both objects as they were.
    trip.mark_purchased(amount)

    buyer.record_purchase(amount)
    points: int = config.POINTS_PER_TRIP if amount >= config.MIN_TRIP_PRICE_FOR_POINTS else 0
    if points > 0:
        buyer.earn_points(points)

    return PurchaseReceipt(trip.trip_id, amount, points)


def purchase_and_save(trip: Trip, buyer: User, trips: TripRepository, users: UserRepository) -> PurchaseReceipt:
    """Purchase a trip and save the result: the trip first and then the buyer.

    The order is deliberate. If something failed between the two saves, the worst outcome is a
    purchased trip whose owner did not receive the points yet. The other way round, the trip
    would stay a draft that could be purchased a second time after the points were granted.
    """
    _check_owner(trip, buyer)
    check_trip_ages(trip, users, known=[buyer])  # the buyer is in memory and may not be saved yet
    receipt: PurchaseReceipt = purchase_trip(trip, buyer)
    trips.save(trip)
    users.save(buyer)
    return receipt
