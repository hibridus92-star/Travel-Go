"""Demo: exercise the Travel&Go domain model and its JSON persistence.

Usage:
    python main.py                      run every demo
    python main.py activities users     run only the named demos
"""
import json
import os
import shutil
import sys
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal

from exceptions.errors import (
    ActivityNotFoundError,
    ActivityNotInTripError,
    ActivityOutsideTripDatesError,
    DuplicateParticipantError,
    DiscountLimitError,
    EmptyTripError,
    InsufficientPointsError,
    InvalidActivityNameError,
    InvalidPasswordError,
    InvalidPriceError,
    InvalidStartTimeError,
    InvalidTripDatesError,
    InvalidTripFileError,
    InvalidTripIdError,
    InvalidTypeError,
    InvalidPointsAmountError,
    InvalidTravelPointsBalanceError,
    InvalidUserIdError,
    NotTripOwnerError,
    OwnerRemovalError,
    PasswordAlreadySetError,
    ParticipantNotFoundError,
    TripLockedError,
    TripNotFoundError,
    VoucherExpiredError,
    VoucherTooValuableError,
    UserNotFoundError,
    WrongPasswordError,
)
import config
from models.activity import Activity, GuideTour, Pubcrawl
from models.trip import Trip, TripStatus
from models.user import User
from repositories.activity_catalog import ActivityCatalog
from repositories.trip_repository import TRIPS_DIR, TripRepository
from repositories.user_repository import UserRepository
from services.profile_service import create_profile, log_in, set_first_password
from models.voucher import Voucher
from services.purchase_service import discount_limits, purchase_trip
from services.trip_service import describe_trip, participant_names

DATA_DIR: str = "data"

# Sample values shared by the demos: a five-day trip and two evening and morning activities
TRIP_START: date = date(2027, 3, 12)
TRIP_END: date = date(2027, 3, 16)
MORNING: datetime = datetime(2027, 3, 14, 10, 0)
NIGHT: datetime = datetime(2027, 3, 14, 21, 0)
OWNER_ID: str = "ana-id"
DEMO_TODAY: date = date(2026, 12, 3)  # the day of the demos that need to know it


def demo_activities() -> None:
    """Activities: types, description, comparison by price and creation counter."""
    before: int = Activity.events_count

    historic_walk: GuideTour = GuideTour("Historic Walk", "La Valleta", "Central Square", Decimal("10.00"), MORNING, True)
    drinkers_night: Pubcrawl = Pubcrawl("Drinkers Night", "La Valleta", "The Dolphin Shire", Decimal("25.90"), NIGHT, 2)

    print(historic_walk.describe())
    print(drinkers_night.describe())

    print("Historic Walk is cheaper than Drinkers Night:", historic_walk < drinkers_night)
    print("Activities created in this demo:", Activity.events_count - before)

    # A saved activity with an unknown type must be rejected when loading
    try:
        Activity.activity_from_dict({"type": "Museum", "name": "Prado"})
    except InvalidTypeError as e:
        print("Rejected:", e)


def demo_prices() -> None:
    """Prices: why money is not a float, what is rejected and how old files still load."""
    # The problem with float
    print("float:   0.1 + 0.2 =", 0.1 + 0.2)  # 0.30000000000000004
    print("Decimal: 0.10 + 0.20 =", Decimal("0.10") + Decimal("0.20"))  # 0.30

    # A price is stored with exactly two decimals and saved as text
    walk: GuideTour = GuideTour("Historic Walk", "La Valleta", "Central Square", "10", MORNING, True)
    print("Price stored as:", walk.price)  # 10.00
    print("Price saved as:", repr(walk.to_dict()["price"]))  # '10.00'

    # Invalid prices are rejected, and the activity is not created
    before: int = Activity.events_count
    for bad_price in (-5, "12.345", 9.99, "abc", True):
        try:
            GuideTour("Test", "La Valleta", "Somewhere", bad_price, MORNING, False)
        except InvalidPriceError as e:
            print("Rejected price:", e)

    # Invalid names are rejected too
    try:
        Pubcrawl("   ", "La Valleta", "Somewhere", "5.00", NIGHT, 1)
    except InvalidActivityNameError as e:
        print("Rejected name:", e)
    print("Activities created by mistake:", Activity.events_count - before)  # 0

    # A file saved before prices became decimals still loads
    old_data: dict = {
        "type": "GuideTour", "name": "Old Walk", "city": "La Valleta", "location": "Square",
        "price": 25.9, "starts_at": "2027-03-14T10:00:00", "tips_included": True,
    }
    print("Old float price loaded as:", Activity.activity_from_dict(old_data).price)  # 25.90


def demo_trip_persistence() -> None:
    """Trips: dates, price per person, alcohol-related count and a round trip through the repository."""
    historic_walk: GuideTour = GuideTour("Historic Walk", "La Valleta", "Central Square", Decimal("10.00"), MORNING, True)
    drinkers_night: Pubcrawl = Pubcrawl("Drinkers Night", "La Valleta", "The Dolphin Shire", Decimal("25.90"), NIGHT, 2)
    malta: Trip = Trip(OWNER_ID, "La Valleta", TRIP_START, TRIP_END, [historic_walk, drinkers_night], trip_id="malta-2027")

    repository: TripRepository = TripRepository()
    repository.save(malta)
    print("Trip saved successfully.")

    loaded_trip: Trip = repository.load("malta-2027")
    print("\nTrip loaded successfully.")
    print(f"Destination: {loaded_trip.destination}")
    print(f"ID: {loaded_trip.trip_id}")
    print(f"Dates: {loaded_trip.start_date} to {loaded_trip.end_date}")
    print(f"Status: {loaded_trip.status.value}")
    print(f"Price per person: {loaded_trip.price_per_person()}")
    print(f"Alcoholic events: {loaded_trip.alcoholic_events()}")
    print("\nDescription of the loaded trip:", loaded_trip.describe())

    print("First activity is a GuideTour:", isinstance(loaded_trip.activities[0], GuideTour))
    print("Second activity is a Pubcrawl:", isinstance(loaded_trip.activities[1], Pubcrawl))


def demo_trip_dates() -> None:
    """Trips: dates, the start of each activity and the rule that activities fall inside the trip."""
    # 1. Dates are mandatory and must be in order
    try:
        Trip(OWNER_ID, "Rome", TRIP_END, TRIP_START, [])
    except InvalidTripDatesError as e:
        print("1:", e)

    # 2. An activity needs a date and a time, not only a date
    try:
        GuideTour("Walk", "La Valleta", "Somewhere", "10.00", date(2027, 3, 14), True)  # type: ignore[arg-type]
    except InvalidStartTimeError as e:
        print("2:", e)

    # 3. Activities inside the dates are accepted, the first and last day included
    trip: Trip = Trip(OWNER_ID, "La Valleta", TRIP_START, TRIP_END, [])
    trip.add_activity(GuideTour("Opening Walk", "La Valleta", "Central Square", "10.00", datetime(2027, 3, 12, 0, 0), True))
    trip.add_activity(GuideTour("Farewell Walk", "La Valleta", "Central Square", "10.00", datetime(2027, 3, 16, 23, 59), True))
    print("3: activities in the trip:", [a.name for a in trip.activities])

    # 4. An activity outside the dates is rejected and the trip does not change
    late: Pubcrawl = Pubcrawl("Late Night", "La Valleta", "The Dolphin Shire", "25.90", datetime(2027, 3, 17, 0, 0), 2)
    try:
        trip.add_activity(late)
    except ActivityOutsideTripDatesError as e:
        print("4:", e)
    print("   activities unchanged:", len(trip.activities))

    # 5. Removing an activity that is not in the trip
    try:
        trip.remove_activity(late)
    except ActivityNotInTripError as e:
        print("5:", e)

    # 6. The same activity can belong to two trips
    shared: GuideTour = GuideTour("Shared Walk", "La Valleta", "Central Square", "10.00", MORNING, True)
    first: Trip = Trip(OWNER_ID, "La Valleta", TRIP_START, TRIP_END, [shared])
    second: Trip = Trip(OWNER_ID, "La Valleta", date(2027, 3, 14), date(2027, 3, 14), [shared])
    print("6: same object in both trips:", first.activities[0] is second.activities[0])

    # 7. A trip saved before trips had dates cannot be loaded, and the error names the field
    try:
        Trip.from_dict({"id_number": 2334, "destination": "La Valleta", "activities": []})
    except InvalidTripFileError as e:
        print("7:", e)


def demo_trip_lifecycle() -> None:
    """Trips: draft and purchased, the lock on purchased trips and the price per person."""
    walk: GuideTour = GuideTour("Historic Walk", "La Valleta", "Central Square", "10.00", MORNING, True)
    night: Pubcrawl = Pubcrawl("Drinkers Night", "La Valleta", "The Dolphin Shire", "25.90", NIGHT, 2)
    trip: Trip = Trip(OWNER_ID, "La Valleta", TRIP_START, TRIP_END, [walk, night])

    # 1. A new trip is a draft and can be edited
    print("1: status:", trip.status.value)
    trip.add_participant("luis")  # the owner (ana-id) is already a participant

    # 2. Every price is per person, and the total depends on the participants
    print("2: price per person:", trip.price_per_person(), "| total for", len(trip.participant_ids), "people:", trip.total_price())

    # 3. Once purchased the trip is locked
    trip.mark_purchased(trip.total_price())
    print("3: status:", trip.status.value, "| is purchased:", trip.status is TripStatus.PURCHASED)
    for label, change in (
        ("add an activity", lambda: trip.add_activity(walk)),
        ("remove an activity", lambda: trip.remove_activity(walk)),
        ("add a participant", lambda: trip.add_participant("eva")),
        ("remove a participant", lambda: trip.remove_participant("luis")),
        ("purchase again", lambda: trip.mark_purchased("1.00")),
    ):
        try:
            change()
        except TripLockedError as e:
            print(f"   {label}: rejected ->", e)
    print("   nothing changed:", len(trip.activities), "activities,", trip.participant_ids, "| total:", trip.total_price())

    # 4. The status survives saving and loading
    repository: TripRepository = TripRepository()
    repository.save(trip)
    print("4: loaded status:", repository.load(trip.trip_id).status.value)


def demo_catalog() -> None:
    """The activity catalogue: browsing by city and building a trip from it."""
    catalog: ActivityCatalog = ActivityCatalog.load()
    print("Cities:", catalog.cities())

    # 1. Browsing a city (capitals and spaces do not matter)
    print("1: activities in ' la valleta ':")
    for activity in catalog.by_city(" la valleta "):
        print(f"   {activity.activity_id:<26} {activity.starts_at:%d %b %H:%M}  {activity.price:>6}  {activity.name}")

    # 2. Looking one up by ID
    print("2:", catalog.get("rome-colosseum-walk").name, "in", catalog.get("rome-colosseum-walk").city)

    # 3. An unknown ID
    try:
        catalog.get("atlantis-dive")
    except ActivityNotFoundError as e:
        print("3:", e)

    # 4. Building a trip from the catalogue: the dates rule still applies
    trip: Trip = Trip(OWNER_ID, "La Valleta", TRIP_START, TRIP_END, [])
    trip.add_activity(catalog.get("valletta-historic-walk"))
    trip.add_activity(catalog.get("valletta-drinkers-night"))
    print("4: price per person:", trip.price_per_person())
    try:
        trip.add_activity(catalog.get("rome-colosseum-walk"))  # April, outside the trip
    except ActivityOutsideTripDatesError as e:
        print("   rejected:", e)


def demo_trip_repository() -> None:
    """Trips: one file per trip, loaded by ID, and participants shown by name."""
    users_dir: str = os.path.join(DATA_DIR, "demo_users")
    repository: TripRepository = TripRepository(os.path.join(DATA_DIR, "demo_trips"))

    # 1. Every trip has a unique ID and its own file
    first: Trip = Trip(OWNER_ID, "La Valleta", TRIP_START, TRIP_END, [])
    second: Trip = Trip(OWNER_ID, "Rome", TRIP_START, TRIP_END, [])
    repository.save(first)
    repository.save(second)
    print("1: saved IDs:", len(repository.list_ids()), "| first ID:", first.trip_id)

    # 2. Loading by ID
    print("2:", repository.load(first.trip_id).destination, "| exists:", repository.exists(second.trip_id))

    # 3. An unknown ID and an unsafe ID
    try:
        repository.load("00000000-0000-0000-0000-000000000000")
    except TripNotFoundError as e:
        print("3:", e)
    try:
        repository.load("../secret")
    except InvalidTripIdError as e:
        print("   ", e)

    # 4. The participants are shown by name, not by ID
    shutil.rmtree(users_dir, ignore_errors=True)
    ana: User = User("Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es"])
    luis: User = User("Luis", "Gil", date(1990, 1, 3), "Madrid", "Spain", ["es", "en"])
    ana.save(users_dir)
    luis.save(users_dir)
    first.add_participant(ana.user_id)
    first.add_participant(luis.user_id)
    first.add_participant("ghost-id")
    print("4:", participant_names(first, users_dir))
    print(describe_trip(first, users_dir))
    shutil.rmtree(users_dir, ignore_errors=True)


def demo_purchase() -> None:
    """Purchase: the owner pays, the trip is locked, the counters grow and the points are earned."""
    ana: User = User("Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es"], user_id=OWNER_ID)
    luis: User = User("Luis", "Gil", date(1990, 1, 3), "Madrid", "Spain", ["es", "en"], user_id="luis-id")
    walk: GuideTour = GuideTour("Historic Walk", "La Valleta", "Central Square", "10.00", MORNING, True)
    night: Pubcrawl = Pubcrawl("Drinkers Night", "La Valleta", "The Dolphin Shire", "25.90", NIGHT, 2)
    print(f"Rules: {config.POINTS_PER_TRIP} points per trip from {config.MIN_TRIP_PRICE_FOR_POINTS} euros")

    # 1. The owner is the first participant, and cannot leave
    trip: Trip = Trip(ana.user_id, "La Valleta", TRIP_START, TRIP_END, [walk, night])
    trip.add_participant(luis.user_id)
    print("1: participants:", trip.participant_ids, "| price per person:", trip.price_per_person(), "| total:", trip.total_price())
    try:
        trip.remove_participant(ana.user_id)
    except OwnerRemovalError as e:
        print("   ", e)

    # 2. Only the owner can purchase
    try:
        purchase_trip(trip, luis, DEMO_TODAY)
    except NotTripOwnerError as e:
        print("2:", e)
    print("   nothing changed:", trip.status.value, "|", luis.trips_purchased, "purchases")

    # 3. The purchase
    receipt = purchase_trip(trip, ana, DEMO_TODAY)
    print("3:", receipt)
    print(f"   Ana now has {ana.trips_purchased} trip, {ana.total_paid} euros paid and {ana.travel_points} points")
    print("   trip:", trip.status.value, "| amount paid:", trip.amount_paid)

    # 4. Purchasing again is rejected and nothing is counted twice
    try:
        purchase_trip(trip, ana, DEMO_TODAY)
    except TripLockedError as e:
        print("4:", e)
    print("   Ana still has", ana.trips_purchased, "trip and", ana.travel_points, "points")

    # 5. A trip below the minimum price counts as a purchase but gives no points
    cheap: Trip = Trip(ana.user_id, "La Valleta", TRIP_START, TRIP_END, [GuideTour("Cheap Walk", "La Valleta", "Square", "9.00", MORNING, False)])
    receipt = purchase_trip(cheap, ana, DEMO_TODAY)
    print(f"5: paid {receipt.amount_paid}, points earned: {receipt.points_earned} | Ana: {ana.trips_purchased} trips, {ana.travel_points} points")

    # 6. A trip with no activities cannot be purchased
    try:
        purchase_trip(Trip(ana.user_id, "Rome", TRIP_START, TRIP_END, []), ana, DEMO_TODAY)
    except EmptyTripError as e:
        print("6:", e)


def demo_passwords() -> None:
    """Passwords: only a salted hash is saved, a wrong one is rejected and old profiles must get one."""
    users: UserRepository = UserRepository(os.path.join(DATA_DIR, "demo_passwords"))
    shutil.rmtree(users.directory, ignore_errors=True)

    # 1. A profile is created with a password, and only a hash is saved
    ana: User = create_profile(users, "Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es", "en"], "my-secret-1234", date(2026, 12, 3))
    saved: dict = ana.to_dict()["password"]
    print("1: saved algorithm:", saved["algorithm"], "| salt:", saved["salt"][:12] + "...", "| hash:", saved["hash"][:12] + "...")
    print("   the password is in the file:", "my-secret-1234" in open(os.path.join(users.directory, f"{ana.user_id}.json"), encoding="utf-8").read())

    # 2. The right password is accepted, a wrong one is rejected
    log_in(ana, "my-secret-1234")
    print("2: right password accepted")
    try:
        log_in(ana, "my-secret-4321")
    except WrongPasswordError as e:
        print("   wrong password:", e)

    # 3. The same password gives a different hash for each user, because of the salt
    luis: User = create_profile(users, "Luis", "Gil", date(1990, 1, 3), "Madrid", "Spain", ["es"], "my-secret-1234", date(2026, 12, 3))
    print("3: same password, same hash:", luis.to_dict()["password"]["hash"] == saved["hash"])

    # 4. Passwords that break the rules are rejected and nothing is saved
    for bad in ("short", "        ", "x" * 200):
        try:
            create_profile(users, "Eva", "Ruiz", date(1990, 1, 1), "Lima", "Peru", ["es"], bad, date(2026, 12, 3))
        except InvalidPasswordError as e:
            print("4:", e)
    print("   profiles saved:", len(users.list_ids()))

    # 5. A profile saved before passwords existed gets one the first time, and only once
    old: User = User("Old", "Profile", date(1980, 5, 5), "Rome", "Italy", ["it"], registered_on=date(2025, 1, 1))
    users.save(old)
    print("5: has a password:", old.has_password)
    set_first_password(users, old, "first-password-1")
    print("   after setting it:", users.load(old.user_id).has_password)
    try:
        set_first_password(users, old, "another-password-2")
    except PasswordAlreadySetError as e:
        print("  ", e)
    shutil.rmtree(users.directory, ignore_errors=True)


def demo_discounts() -> None:
    """Discounts: points and a voucher take money off, up to a tenth of the price."""
    print(f"A point is worth {config.POINT_VALUE} EUR and a purchase can be discounted by at most {config.MAX_DISCOUNT_PERCENT} %")

    def trip_costing(price: str, owner: str) -> Trip:
        return Trip(owner, "La Valleta", TRIP_START, TRIP_END, [GuideTour("Walk", "La Valleta", "Square", price, MORNING, False)])

    ana: User = User("Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es"], user_id="ana", registered_on=date(2026, 1, 1))
    ana.earn_points(500)

    # 1. How much can be taken off a trip of 100.00
    trip: Trip = trip_costing("100.00", "ana")
    limits = discount_limits(trip, ana)
    print(f"1: limit {limits.max_discount} EUR = {limits.limit_points} points | Ana has {ana.travel_points}, so she can use {limits.usable_points}")

    # 2. One point over the limit is rejected, and nothing changes
    try:
        purchase_trip(trip, ana, DEMO_TODAY, points_to_use=limits.limit_points + 1)
    except DiscountLimitError as e:
        print("2:", e)
    print("   nothing changed:", trip.status.value, "|", ana.travel_points, "points")

    # 3. Using 150 points
    receipt = purchase_trip(trip, ana, DEMO_TODAY, points_to_use=150)
    print(f"3: 100.00 EUR - {receipt.points_discount} EUR of points = {receipt.amount_paid} EUR paid | Ana now has {ana.travel_points} points (150 used, {receipt.points_earned} earned)")
    print("   the trip keeps the record:", trip.payment)

    # 4. A voucher can only be used by a new user, and it counts towards the same limit
    ben: User = User("Ben", "Gil", date(1995, 5, 5), "Madrid", "Spain", ["es", "en"], user_id="ben", registered_on=DEMO_TODAY)
    voucher: Voucher = Voucher("K7M2Q9XA", "ana", config.VOUCHER_POINTS, DEMO_TODAY)
    print(f"4: voucher {voucher.code}: {voucher.points} points = {voucher.value} EUR, valid until {voucher.expires_on} | Ben is a new user: {ben.is_new_user(DEMO_TODAY)}")
    receipt = purchase_trip(trip_costing("100.00", "ben"), ben, DEMO_TODAY, voucher=voucher)
    print(f"   Ben pays {receipt.amount_paid} EUR | voucher used by {voucher.redeemed_by} on {voucher.redeemed_on}")

    # 5. A voucher worth more than the limit of the trip is rejected, and it stays valid
    cheap: Voucher = Voucher("ZZZZ2222", "ana", config.VOUCHER_POINTS, DEMO_TODAY)
    carl: User = User("Carl", "Ruiz", date(1999, 1, 1), "Lima", "Peru", ["es"], user_id="carl", registered_on=DEMO_TODAY)
    try:
        purchase_trip(trip_costing("40.00", "carl"), carl, DEMO_TODAY, voucher=cheap)
    except VoucherTooValuableError as e:
        print("5:", e)
    print("   the voucher is still unused:", cheap.redeemed_by is None)

    # 6. An expired voucher
    old: Voucher = Voucher("OLDV3333", "ana", config.VOUCHER_POINTS, date(2026, 11, 1))
    try:
        purchase_trip(trip_costing("100.00", "carl"), carl, DEMO_TODAY, voucher=old)
    except VoucherExpiredError as e:
        print("6:", e)


def demo_participants() -> None:
    """Trips: how a trip manages its participants."""
    activity: GuideTour = GuideTour("Historic Walk", "La Valleta", "Central Square", Decimal("10.00"), MORNING, True)

    # 1. A trip without participants starts empty
    trip01: Trip = Trip(OWNER_ID, "Rome", TRIP_START, TRIP_END, [activity])
    print("1:", trip01.participant_ids)

    # 2. Two trips: adding to one must not affect the other
    trip02: Trip = Trip(OWNER_ID, "Paris", TRIP_START, TRIP_END, [])
    trip01.add_participant("a")
    print("2: trip01 =", trip01.participant_ids, "| trip02 =", trip02.participant_ids)

    # 3. Several participants, in order
    trip01.add_participant("b")
    print("3:", trip01.participant_ids)

    # 4. Duplicate: must fail, and the list must not change
    try:
        trip01.add_participant("a")
    except DuplicateParticipantError as e:
        print("4:", e)
    print("   list unchanged:", trip01.participant_ids)

    # 5. Removing someone who is not there
    try:
        trip01.remove_participant("z")
    except ParticipantNotFoundError as e:
        print("5:", e)

    # 6. The returned list is a copy: appending to it must not affect the trip
    trip01.participant_ids.append("x")
    print("6:", trip01.participant_ids)

    # 7. The constructor copies the list it receives
    ids: list[str] = ["a", "b"]
    trip03: Trip = Trip(OWNER_ID, "Lima", TRIP_START, TRIP_END, [], ids)
    ids.append("c")
    print("7: trip03 =", trip03.participant_ids, "| original list =", ids)


def demo_participant_persistence() -> None:
    """Trips: participants survive saving and loading."""
    repository: TripRepository = TripRepository()

    # Round trip
    trip: Trip = Trip(OWNER_ID, "Malta", TRIP_START, TRIP_END, [], trip_id="participants-demo")
    trip.add_participant("a")
    trip.add_participant("b")
    repository.save(trip)
    loaded: Trip = repository.load("participants-demo")
    print("Loaded participants:", loaded.participant_ids)  # ['a', 'b']

    # The validation survives loading
    try:
        loaded.add_participant("a")
    except DuplicateParticipantError as e:
        print("Duplicate rejected:", e)

    # Older format: no owner_id and no status. The first participant becomes the owner
    os.makedirs(TRIPS_DIR, exist_ok=True)
    with open(os.path.join(TRIPS_DIR, "2334.json"), "w", encoding="utf-8") as f:
        json.dump({
            "id_number": 2334, "destination": "La Valleta", "participant_ids": ["luis-id", "eva-id"],
            "start_date": "2027-03-12", "end_date": "2027-03-16", "activities": [],
        }, f)
    old_trip: Trip = repository.load("2334")
    print("Old file loaded:", old_trip.trip_id, "| owner:", old_trip.owner_id, "|", old_trip.participant_ids)

    # An old file with no owner and no participants cannot be loaded: there is nobody to take the owner from
    with open(os.path.join(TRIPS_DIR, "2335.json"), "w", encoding="utf-8") as f:
        json.dump({
            "id_number": 2335, "destination": "Rome",
            "start_date": "2027-03-12", "end_date": "2027-03-16", "activities": [],
        }, f)
    try:
        repository.load("2335")
    except InvalidTripFileError as e:
        print("Rejected:", e)


def demo_user_points() -> None:
    """Users: age, travel points and their validation."""
    ana: User = User("Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es"])
    print("Birth date:", ana.birth_date, "| computed age:", ana.age)
    print("User ID:", ana.user_id)
    try:
        ana.user_id = "another-id"  # type: ignore[misc]
    except AttributeError as e:
        print("Rejected: the ID cannot be reassigned:", e)
    print("Initial points:", ana.travel_points)

    ana.earn_points(100)
    ana.redeem_points(30)
    print("After earning 100 and redeeming 30:", ana.travel_points)

    try:
        ana.redeem_points(500)
    except InsufficientPointsError as e:
        print("Rejected:", e)
    print("Balance unchanged:", ana.travel_points)

    try:
        ana.earn_points(-5)
    except InvalidPointsAmountError as e:
        print("Rejected:", e)

    try:
        ana.travel_points = 999  # type: ignore[misc]
    except AttributeError as e:
        print("Rejected: the balance cannot be assigned directly:", e)


def demo_user_persistence() -> None:
    """Users: conversion to and from dictionaries."""
    user_file: str = os.path.join(DATA_DIR, "test_user.json")

    # Round trip through a real file
    ana: User = User("Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es"])
    ana.earn_points(100)
    with open(user_file, "w") as f:
        json.dump(ana.to_dict(), f, indent=4)

    with open(user_file, "r") as f:
        loaded: User = User.from_dict(json.load(f))
    print("Same ID:", loaded.user_id == ana.user_id)
    print("Points:", loaded.travel_points)                        # 100
    print("birth_date type:", type(loaded.birth_date).__name__)   # date

    # The lists are independent copies
    data: dict = ana.to_dict()
    data["languages"].append("en")
    print("Ana's languages:", ana.languages)                      # ['es']

    # A user with zero points can be restored
    eva: User = User("Eva", "Ruiz", date(2000, 6, 1), "Lima", "Peru", ["es"])
    print("Zero points:", User.from_dict(eva.to_dict()).travel_points)  # 0

    # A corrupted balance is rejected
    corrupted: dict = ana.to_dict()
    corrupted["travel_points"] = -50
    try:
        User.from_dict(corrupted)
    except InvalidTravelPointsBalanceError as e:
        print("Rejected:", e)


def demo_user_storage() -> None:
    """Users: one file per user, loaded by ID."""
    demo_dir: str = os.path.join(DATA_DIR, "demo_users")
    shutil.rmtree(demo_dir, ignore_errors=True)  # start from a clean state

    ana: User = User("Ana", "Lopez", date(2000, 3, 10), "Murcia", "Spain", ["es"])
    ana.earn_points(100)
    luis: User = User("Luis", "Gil", date(1990, 1, 3), "Madrid", "Spain", ["es", "en"])

    # The folder does not exist yet: save() must create it
    print("Folder exists before saving:", os.path.isdir(demo_dir))  # False
    ana.save(demo_dir)
    luis.save(demo_dir)
    print("Folder exists after saving:", os.path.isdir(demo_dir))   # True
    print("Files saved:", sorted(os.listdir(demo_dir)))

    # Load one user by ID
    loaded: User = User.load(ana.user_id, demo_dir)
    print("Loaded:", loaded.name, "| same ID:", loaded.user_id == ana.user_id,
          "| points:", loaded.travel_points)

    # An ID with no file must fail, not return an empty user
    try:
        User.load("00000000-0000-0000-0000-000000000000", demo_dir)
    except UserNotFoundError as e:
        print("Not found:", e)

    # An ID that tries to leave the folder must be rejected
    try:
        User.load("../secret", demo_dir)
    except InvalidUserIdError as e:
        print("Invalid ID:", e)

    # The same rule applies when saving, and nothing is written
    sneaky: User = User("Eve", "Ruiz", date(2000, 6, 1), "Lima", "Peru", ["es"],
                        user_id="../escape")
    try:
        sneaky.save(demo_dir)
    except InvalidUserIdError as e:
        print("Save rejected:", e)
    print("Files saved after the rejections:", len(os.listdir(demo_dir)))  # still 2


DEMOS: dict[str, Callable[[], None]] = {
    "activities": demo_activities,
    "prices": demo_prices,
    "trips": demo_trip_persistence,
    "catalog": demo_catalog,
    "trip-repository": demo_trip_repository,
    "trip-dates": demo_trip_dates,
    "trip-lifecycle": demo_trip_lifecycle,
    "purchase": demo_purchase,
    "discounts": demo_discounts,
    "participants": demo_participants,
    "participant-persistence": demo_participant_persistence,
    "user-points": demo_user_points,
    "passwords": demo_passwords,
    "user-persistence": demo_user_persistence,
    "user-storage": demo_user_storage,
}


def main() -> None:
    names: list[str] = sys.argv[1:] or list(DEMOS)

    unknown: list[str] = [name for name in names if name not in DEMOS]
    if unknown:
        print("Unknown demo:", ", ".join(unknown))
        print("Available demos:", ", ".join(DEMOS))
        sys.exit(2)

    os.makedirs(DATA_DIR, exist_ok=True)

    for name in names:
        print(f"\n=== {name} ===")
        DEMOS[name]()


if __name__ == "__main__":
    main()
