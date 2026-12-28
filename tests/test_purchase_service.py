"""Tests for the purchase service: buying a trip changes the trip, its owner and, if used, a voucher."""
import dataclasses
from datetime import date, datetime
from decimal import Decimal

import pytest

import config
from exceptions.errors import (
    DiscountError,
    DiscountLimitError,
    EmptyTripError,
    InsufficientPointsError,
    InvalidPointsAmountError,
    NotANewUserError,
    NotTripOwnerError,
    OwnVoucherError,
    TripLockedError,
    UnderageParticipantError,
    VoucherAlreadyRedeemedError,
    VoucherExpiredError,
    VoucherTooValuableError,
)
from models.activity import GuideTour, Pubcrawl
from models.payment import Payment
from models.trip import Trip, TripStatus
from models.user import User
from models.voucher import Voucher
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository
from services.purchase_service import (
    DiscountLimits,
    PurchaseReceipt,
    discount_limits,
    minimum_trip_price,
    purchase_and_save,
    purchase_trip,
)

TODAY: date = date(2026, 12, 3)


@pytest.fixture
def ana() -> User:
    """The owner of the trips. Registered long ago, so she is not a new user."""
    return User("Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es"], user_id="ana", registered_on=date(2026, 1, 1))


@pytest.fixture
def ben() -> User:
    """A new user: registered today and with no purchases."""
    return User("Ben", "Gil", date(1995, 5, 5), "Madrid", "Spain", ["es", "en"], user_id="ben", registered_on=TODAY)


def make_trip(owner: str = "ana", activities: list | None = None, others: list | None = None, trip_id: str = "trip-1") -> Trip:
    return Trip(owner, "La Valleta", date(2027, 3, 12), date(2027, 3, 16), activities or [], others, trip_id)


def activity(price: str, name: str = "Walk") -> GuideTour:
    return GuideTour(name, "La Valleta", "Square", price, datetime(2027, 3, 14, 10, 0), False)


def trip_costing(price: str, owner: str = "ana") -> Trip:
    """A trip for one person that costs exactly this much."""
    return make_trip(owner, [activity(price)])


def voucher_from(issuer: str = "eva", points: int = 100, issued_on: date = TODAY, code: str = "K7M2Q9XA") -> Voucher:
    return Voucher(code, issuer, points, issued_on)


def snapshot(trip: Trip, user: User, voucher: Voucher | None = None) -> tuple:
    """Everything a purchase can change, to check that a rejected purchase changed none of it."""
    return (
        trip.status, trip.payment, user.travel_points, user.trips_purchased, user.total_paid,
        None if voucher is None else (voucher.redeemed_by, voucher.redeemed_on),
    )


# --- a purchase without discounts -----------------------------------------

def test_the_owner_pays_the_total_price_and_the_trip_is_locked(ana: User, walk: GuideTour, pub_night: Pubcrawl) -> None:
    trip: Trip = make_trip(activities=[walk, pub_night], others=["luis", "eva"])  # 3 people x 35.90

    receipt: PurchaseReceipt = purchase_trip(trip, ana, TODAY)

    assert receipt.amount_paid == Decimal("107.70")
    assert trip.status is TripStatus.PURCHASED
    assert trip.amount_paid == Decimal("107.70")


def test_the_purchase_is_counted_and_the_points_are_earned(ana: User, walk: GuideTour, pub_night: Pubcrawl) -> None:
    receipt: PurchaseReceipt = purchase_trip(make_trip(activities=[walk, pub_night]), ana, TODAY)

    assert receipt.points_earned == config.POINTS_PER_TRIP
    assert (ana.trips_purchased, ana.total_paid, ana.travel_points) == (1, Decimal("35.90"), config.POINTS_PER_TRIP)


def test_the_receipt_describes_the_purchase(ana: User, walk: GuideTour, pub_night: Pubcrawl) -> None:
    receipt: PurchaseReceipt = purchase_trip(make_trip(activities=[walk, pub_night]), ana, TODAY)
    assert receipt == PurchaseReceipt("trip-1", Decimal("35.90"), Decimal("0.00"), 0, Decimal("35.90"), config.POINTS_PER_TRIP)


def test_the_receipt_cannot_be_changed(ana: User, walk: GuideTour, pub_night: Pubcrawl) -> None:
    receipt: PurchaseReceipt = purchase_trip(make_trip(activities=[walk, pub_night]), ana, TODAY)
    with pytest.raises(dataclasses.FrozenInstanceError):
        receipt.points_earned = 1000  # type: ignore[misc]


def test_the_trip_keeps_the_full_record_of_the_payment(ana: User, walk: GuideTour, pub_night: Pubcrawl) -> None:
    trip: Trip = make_trip(activities=[walk, pub_night])
    purchase_trip(trip, ana, TODAY)
    assert trip.payment == Payment(Decimal("35.90"), 0, None, 0, config.POINTS_PER_TRIP, Decimal("35.90"))


def test_only_the_owner_is_affected_not_the_other_participants(ana: User, walk: GuideTour, pub_night: Pubcrawl) -> None:
    luis: User = User("Luis", "Gil", date(1990, 1, 3), "Madrid", "Spain", ["es"], user_id="luis")
    purchase_trip(make_trip(activities=[walk, pub_night], others=["luis"]), ana, TODAY)
    assert (luis.trips_purchased, luis.travel_points) == (0, 0)


def test_several_purchases_add_up(ana: User, walk: GuideTour, pub_night: Pubcrawl) -> None:
    purchase_trip(make_trip(activities=[walk, pub_night]), ana, TODAY)
    purchase_trip(make_trip(activities=[walk, pub_night], trip_id="trip-2"), ana, TODAY)
    assert (ana.trips_purchased, ana.total_paid, ana.travel_points) == (2, Decimal("71.80"), 2 * config.POINTS_PER_TRIP)


# --- the minimum price to earn points -------------------------------------

def test_a_trip_below_the_minimum_price_gives_no_points_but_still_counts(ana: User) -> None:
    receipt: PurchaseReceipt = purchase_trip(trip_costing("24.99"), ana, TODAY)
    assert receipt.points_earned == 0
    assert (ana.trips_purchased, ana.travel_points, ana.total_paid) == (1, 0, Decimal("24.99"))


def test_a_trip_exactly_at_the_minimum_price_gives_points(ana: User) -> None:
    assert purchase_trip(trip_costing("25.00"), ana, TODAY).points_earned == config.POINTS_PER_TRIP


def test_the_price_that_counts_is_the_total_for_everyone(ana: User) -> None:
    # 15.00 per person is below the minimum, but with two people the trip costs 30.00.
    trip: Trip = make_trip(activities=[activity("15.00")], others=["luis"])
    receipt: PurchaseReceipt = purchase_trip(trip, ana, TODAY)
    assert (receipt.amount_paid, receipt.points_earned) == (Decimal("30.00"), config.POINTS_PER_TRIP)


def test_the_rules_come_from_the_configuration(ana: User, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "POINTS_PER_TRIP", 100)
    monkeypatch.setattr(config, "MIN_TRIP_PRICE_FOR_POINTS", Decimal("5.00"))
    assert purchase_trip(trip_costing("6.00"), ana, TODAY).points_earned == 100
    assert ana.travel_points == 100


# --- the discount limit ---------------------------------------------------

def test_points_can_take_off_at_most_a_tenth_of_the_price(ana: User) -> None:
    ana.earn_points(1000)
    limits: DiscountLimits = discount_limits(trip_costing("100.00"), ana)
    assert limits.price == Decimal("100.00")
    assert limits.max_discount == Decimal("10.00")
    assert limits.limit_points == 200  # 10.00 / 0.05
    assert limits.usable_points == 200


def test_the_buyer_cannot_use_more_points_than_they_have(ana: User) -> None:
    ana.earn_points(120)
    assert discount_limits(trip_costing("100.00"), ana).usable_points == 120


def test_the_limit_is_rounded_down_to_the_cent(ana: User) -> None:
    ana.earn_points(1000)
    limits: DiscountLimits = discount_limits(trip_costing("33.33"), ana)  # a tenth is 3.333
    assert limits.max_discount == Decimal("3.33")
    assert limits.limit_points == 66


def test_the_limit_is_shared_with_the_voucher(ana: User) -> None:
    ana.earn_points(1000)
    limits: DiscountLimits = discount_limits(trip_costing("100.00"), ana, voucher_from())  # 5.00 of 10.00 left
    assert (limits.voucher_discount, limits.limit_points) == (Decimal("5.00"), 100)


def test_the_amount_to_pay_follows_the_points_used(ana: User) -> None:
    limits: DiscountLimits = discount_limits(trip_costing("100.00"), ana, voucher_from())
    assert limits.amount_to_pay(0) == Decimal("95.00")
    assert limits.amount_to_pay(100) == Decimal("90.00")


def test_the_limit_and_the_value_of_a_point_come_from_the_configuration(ana: User, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "MAX_DISCOUNT_PERCENT", 20)
    monkeypatch.setattr(config, "POINT_VALUE", Decimal("0.10"))
    ana.earn_points(1000)
    limits: DiscountLimits = discount_limits(trip_costing("100.00"), ana)
    assert (limits.max_discount, limits.limit_points) == (Decimal("20.00"), 200)


@pytest.mark.parametrize(
    ("voucher_value", "expected"),
    [("5.00", "50.00"), ("2.50", "25.00"), ("3.33", "33.30"), ("0.01", "0.10")],
)
def test_the_cheapest_trip_for_a_voucher(voucher_value: str, expected: str) -> None:
    assert minimum_trip_price(Decimal(voucher_value)) == Decimal(expected)


@pytest.mark.parametrize(("price", "fits"), [("50.00", True), ("49.99", False), ("80.00", True), ("40.00", False)])
def test_a_voucher_must_fit_inside_the_limit_completely(ana: User, price: str, fits: bool) -> None:
    if fits:
        discount_limits(trip_costing(price), ana, voucher_from())  # does not raise
        return
    with pytest.raises(VoucherTooValuableError) as error:
        discount_limits(trip_costing(price), ana, voucher_from())
    assert error.value.min_trip_price == Decimal("50.00")
    assert error.value.value == Decimal("5.00")


# --- paying with points ---------------------------------------------------

def test_points_take_money_off_and_leave_the_balance(ana: User) -> None:
    ana.earn_points(500)
    trip: Trip = trip_costing("100.00")

    receipt: PurchaseReceipt = purchase_trip(trip, ana, TODAY, points_to_use=150)

    assert receipt.amount_paid == Decimal("92.50")
    assert receipt.points_redeemed == 150
    assert receipt.points_discount == Decimal("7.50")
    assert ana.travel_points == 500 - 150 + config.POINTS_PER_TRIP
    assert ana.total_paid == Decimal("92.50")  # what was really paid, not the price
    assert trip.payment == Payment(Decimal("100.00"), 150, None, 0, config.POINTS_PER_TRIP, Decimal("92.50"))


def test_the_most_the_limit_allows_is_accepted(ana: User) -> None:
    ana.earn_points(500)
    assert purchase_trip(trip_costing("100.00"), ana, TODAY, points_to_use=200).amount_paid == Decimal("90.00")


def test_one_point_over_the_limit_is_rejected_and_nothing_changes(ana: User) -> None:
    ana.earn_points(500)
    trip: Trip = trip_costing("100.00")
    before: tuple = snapshot(trip, ana)

    with pytest.raises(DiscountLimitError) as error:
        purchase_trip(trip, ana, TODAY, points_to_use=201)

    assert (error.value.requested_points, error.value.max_points) == (201, 200)
    assert snapshot(trip, ana) == before


def test_more_points_than_the_balance_are_rejected_and_nothing_changes(ana: User) -> None:
    ana.earn_points(50)
    trip: Trip = trip_costing("100.00")
    before: tuple = snapshot(trip, ana)

    with pytest.raises(InsufficientPointsError):
        purchase_trip(trip, ana, TODAY, points_to_use=100)

    assert snapshot(trip, ana) == before


@pytest.mark.parametrize("bad_points", [-1, 1.5, True, "10", None])
def test_a_number_of_points_that_makes_no_sense_is_rejected(ana: User, bad_points: object) -> None:
    ana.earn_points(500)
    trip: Trip = trip_costing("100.00")
    before: tuple = snapshot(trip, ana)
    with pytest.raises(InvalidPointsAmountError):
        purchase_trip(trip, ana, TODAY, points_to_use=bad_points)  # type: ignore[arg-type]
    assert snapshot(trip, ana) == before


def test_using_no_points_is_the_same_as_not_using_them(ana: User) -> None:
    ana.earn_points(500)
    assert purchase_trip(trip_costing("100.00"), ana, TODAY, points_to_use=0).amount_paid == Decimal("100.00")
    assert ana.travel_points == 500 + config.POINTS_PER_TRIP


def test_the_points_of_a_purchase_depend_on_the_price_before_the_discount(ana: User) -> None:
    ana.earn_points(500)
    # 26.00 earns points, and using 52 points (2.60) leaves 23.40, which is below the minimum.
    receipt: PurchaseReceipt = purchase_trip(trip_costing("26.00"), ana, TODAY, points_to_use=52)
    assert receipt.amount_paid == Decimal("23.40")
    assert receipt.points_earned == config.POINTS_PER_TRIP


def test_the_value_of_a_point_comes_from_the_configuration(ana: User, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "POINT_VALUE", Decimal("0.10"))
    ana.earn_points(500)
    assert purchase_trip(trip_costing("100.00"), ana, TODAY, points_to_use=100).amount_paid == Decimal("90.00")


# --- paying with a voucher ------------------------------------------------

def test_a_new_user_pays_less_with_a_voucher_and_the_voucher_is_used(ben: User) -> None:
    voucher: Voucher = voucher_from()
    trip: Trip = trip_costing("100.00", owner="ben")

    receipt: PurchaseReceipt = purchase_trip(trip, ben, TODAY, voucher=voucher)

    assert (receipt.amount_paid, receipt.voucher_discount) == (Decimal("95.00"), Decimal("5.00"))
    assert (voucher.redeemed_by, voucher.redeemed_on) == ("ben", TODAY)
    assert trip.payment == Payment(Decimal("100.00"), 0, "K7M2Q9XA", 100, config.POINTS_PER_TRIP, Decimal("95.00"))
    assert (ben.trips_purchased, ben.total_paid, ben.travel_points) == (1, Decimal("95.00"), config.POINTS_PER_TRIP)


def test_a_voucher_and_points_can_be_used_together_up_to_the_limit(ben: User) -> None:
    ben.earn_points(500)
    receipt: PurchaseReceipt = purchase_trip(trip_costing("100.00", "ben"), ben, TODAY, points_to_use=100, voucher=voucher_from())
    assert receipt.amount_paid == Decimal("90.00")  # 5.00 of voucher and 5.00 of points: the whole 10 %


def test_with_a_voucher_the_points_have_less_room(ben: User) -> None:
    ben.earn_points(500)
    trip: Trip = trip_costing("100.00", "ben")
    voucher: Voucher = voucher_from()
    before: tuple = snapshot(trip, ben, voucher)

    with pytest.raises(DiscountLimitError) as error:
        purchase_trip(trip, ben, TODAY, points_to_use=101, voucher=voucher)

    assert error.value.max_points == 100
    assert snapshot(trip, ben, voucher) == before


def test_a_voucher_worth_more_than_the_limit_is_rejected_and_stays_valid(ben: User) -> None:
    trip: Trip = trip_costing("40.00", "ben")
    voucher: Voucher = voucher_from()
    before: tuple = snapshot(trip, ben, voucher)

    with pytest.raises(VoucherTooValuableError) as error:
        purchase_trip(trip, ben, TODAY, voucher=voucher)

    assert error.value.min_trip_price == Decimal("50.00")
    assert snapshot(trip, ben, voucher) == before


def test_a_voucher_can_be_used_on_its_last_day(ben: User) -> None:
    voucher: Voucher = voucher_from(issued_on=date(2026, 11, 26))  # a week before today
    assert voucher.expires_on == TODAY
    assert purchase_trip(trip_costing("100.00", "ben"), ben, TODAY, voucher=voucher).voucher_discount == Decimal("5.00")


def test_an_expired_voucher_is_rejected(ben: User) -> None:
    trip: Trip = trip_costing("100.00", "ben")
    voucher: Voucher = voucher_from(issued_on=date(2026, 11, 25))
    before: tuple = snapshot(trip, ben, voucher)
    with pytest.raises(VoucherExpiredError):
        purchase_trip(trip, ben, TODAY, voucher=voucher)
    assert snapshot(trip, ben, voucher) == before


def test_a_voucher_that_was_already_used_is_rejected(ben: User) -> None:
    voucher: Voucher = voucher_from()
    voucher.redeem("someone-else", TODAY)
    trip: Trip = trip_costing("100.00", "ben")
    before: tuple = snapshot(trip, ben, voucher)
    with pytest.raises(VoucherAlreadyRedeemedError):
        purchase_trip(trip, ben, TODAY, voucher=voucher)
    assert snapshot(trip, ben, voucher) == before


def test_the_person_who_issued_a_voucher_cannot_use_it(ben: User) -> None:
    trip: Trip = trip_costing("100.00", "ben")
    voucher: Voucher = voucher_from(issuer="ben")
    before: tuple = snapshot(trip, ben, voucher)
    with pytest.raises(OwnVoucherError):
        purchase_trip(trip, ben, TODAY, voucher=voucher)
    assert snapshot(trip, ben, voucher) == before


def test_only_new_users_can_use_a_voucher(ana: User, ben: User) -> None:
    for user, reason in ((ana, "registered long ago"), (ben, "already bought a trip")):
        if user is ben:
            ben.record_purchase("10.00")
        voucher: Voucher = voucher_from()
        trip: Trip = trip_costing("100.00", user.user_id)
        before: tuple = snapshot(trip, user, voucher)
        with pytest.raises(NotANewUserError):
            purchase_trip(trip, user, TODAY, voucher=voucher)
        assert snapshot(trip, user, voucher) == before, reason


def test_discount_errors_share_a_base_exception(ana: User) -> None:
    ana.earn_points(500)
    with pytest.raises(DiscountError):
        purchase_trip(trip_costing("100.00"), ana, TODAY, points_to_use=201)


# --- rejected purchases change nothing ------------------------------------

def test_someone_who_is_not_the_owner_cannot_purchase(walk: GuideTour, pub_night: Pubcrawl, ben: User) -> None:
    trip: Trip = make_trip(activities=[walk, pub_night], others=["ben"])
    voucher: Voucher = voucher_from()
    before: tuple = snapshot(trip, ben, voucher)

    with pytest.raises(NotTripOwnerError) as error:
        purchase_trip(trip, ben, TODAY, voucher=voucher)

    assert (error.value.trip_id, error.value.user_id) == ("trip-1", "ben")
    assert snapshot(trip, ben, voucher) == before


def test_a_trip_cannot_be_purchased_twice(ana: User, walk: GuideTour, pub_night: Pubcrawl) -> None:
    trip: Trip = make_trip(activities=[walk, pub_night])
    purchase_trip(trip, ana, TODAY)
    before: tuple = snapshot(trip, ana)

    with pytest.raises(TripLockedError):
        purchase_trip(trip, ana, TODAY)

    assert snapshot(trip, ana) == before


def test_a_locked_trip_is_reported_before_anything_about_the_discounts(ana: User) -> None:
    trip: Trip = trip_costing("100.00")
    purchase_trip(trip, ana, TODAY)
    with pytest.raises(TripLockedError):
        purchase_trip(trip, ana, TODAY, points_to_use=-5)


def test_a_trip_without_activities_cannot_be_purchased(ana: User) -> None:
    trip: Trip = make_trip()
    before: tuple = snapshot(trip, ana)
    with pytest.raises(EmptyTripError):
        purchase_trip(trip, ana, TODAY)
    assert snapshot(trip, ana) == before


# --- purchase_and_save ----------------------------------------------------

def test_the_purchase_is_saved_for_the_trip_the_buyer_and_the_voucher(
    ben: User, trips_repo: TripRepository, users_repo: UserRepository, vouchers_repo: VoucherRepository
) -> None:
    ben.earn_points(500)
    voucher: Voucher = voucher_from()
    trip: Trip = trip_costing("100.00", "ben")

    receipt: PurchaseReceipt = purchase_and_save(trip, ben, trips_repo, users_repo, vouchers_repo, TODAY, 100, voucher)

    saved_trip: Trip = trips_repo.load("trip-1")
    assert saved_trip.status is TripStatus.PURCHASED
    assert saved_trip.payment == trip.payment
    assert saved_trip.amount_paid == receipt.amount_paid == Decimal("90.00")
    saved_user: User = users_repo.load("ben")
    assert (saved_user.trips_purchased, saved_user.total_paid) == (1, Decimal("90.00"))
    assert saved_user.travel_points == 500 - 100 + config.POINTS_PER_TRIP
    assert vouchers_repo.load("K7M2Q9XA").redeemed_by == "ben"


def test_the_voucher_is_saved_first_then_the_trip_and_then_the_buyer(
    ben: User, trips_repo: TripRepository, users_repo: UserRepository, vouchers_repo: VoucherRepository
) -> None:
    order: list = []
    vouchers_repo.save = lambda voucher: order.append("voucher")  # type: ignore[method-assign]
    trips_repo.save = lambda trip: order.append("trip")  # type: ignore[method-assign]
    users_repo.save = lambda user: order.append("user")  # type: ignore[method-assign]

    purchase_and_save(trip_costing("100.00", "ben"), ben, trips_repo, users_repo, vouchers_repo, TODAY, 0, voucher_from())

    assert order == ["voucher", "trip", "user"]


def test_without_a_voucher_only_the_trip_and_the_buyer_are_saved(
    ana: User, walk: GuideTour, pub_night: Pubcrawl, trips_repo: TripRepository, users_repo: UserRepository,
    vouchers_repo: VoucherRepository
) -> None:
    purchase_and_save(make_trip(activities=[walk, pub_night]), ana, trips_repo, users_repo, vouchers_repo, TODAY)
    assert vouchers_repo.list_codes() == []
    assert (trips_repo.list_ids(), users_repo.list_ids()) == (["trip-1"], ["ana"])


def test_a_rejected_purchase_saves_nothing(
    ben: User, trips_repo: TripRepository, users_repo: UserRepository, vouchers_repo: VoucherRepository
) -> None:
    with pytest.raises(VoucherTooValuableError):
        purchase_and_save(trip_costing("40.00", "ben"), ben, trips_repo, users_repo, vouchers_repo, TODAY, 0, voucher_from())

    assert trips_repo.list_ids() == []
    assert users_repo.list_ids() == []
    assert vouchers_repo.list_codes() == []


# --- the age check before saving ------------------------------------------

def test_a_minor_on_a_trip_with_a_pub_crawl_stops_the_purchase_and_nothing_is_saved(
    ana: User, walk: GuideTour, pub_night: Pubcrawl, trips_repo: TripRepository, users_repo: UserRepository,
    vouchers_repo: VoucherRepository
) -> None:
    kid: User = User("Pablo", "Kid", date(2012, 6, 1), "Madrid", "Spain", ["es"], user_id="kid")
    users_repo.save(kid)
    trip: Trip = make_trip(activities=[walk, pub_night], others=["kid"])  # the trip could have been saved by an older version
    before: tuple = snapshot(trip, ana)

    with pytest.raises(UnderageParticipantError):
        purchase_and_save(trip, ana, trips_repo, users_repo, vouchers_repo, TODAY)

    assert snapshot(trip, ana) == before
    assert trips_repo.list_ids() == []
    assert users_repo.list_ids() == ["kid"]  # only the profile that was already there


def test_the_owner_is_checked_before_the_ages(
    walk: GuideTour, pub_night: Pubcrawl, trips_repo: TripRepository, users_repo: UserRepository,
    vouchers_repo: VoucherRepository
) -> None:
    kid: User = User("Pablo", "Kid", date(2012, 6, 1), "Madrid", "Spain", ["es"], user_id="kid")
    with pytest.raises(NotTripOwnerError):
        purchase_and_save(make_trip(activities=[walk, pub_night], others=["kid"]), kid, trips_repo, users_repo, vouchers_repo, TODAY)


def test_a_voucher_is_not_used_up_when_the_ages_stop_the_purchase(
    walk: GuideTour, pub_night: Pubcrawl, ben: User, trips_repo: TripRepository, users_repo: UserRepository,
    vouchers_repo: VoucherRepository
) -> None:
    kid: User = User("Pablo", "Kid", date(2012, 6, 1), "Madrid", "Spain", ["es"], user_id="kid")
    users_repo.save(kid)
    trip: Trip = make_trip("ben", [walk, pub_night], ["kid"])
    voucher: Voucher = voucher_from()

    with pytest.raises(UnderageParticipantError):
        purchase_and_save(trip, ben, trips_repo, users_repo, vouchers_repo, TODAY, 0, voucher)

    assert voucher.redeemed_by is None
    assert vouchers_repo.list_codes() == []
