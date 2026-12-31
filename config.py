"""Business rules that are plain numbers.

Every number of the loyalty system lives here, so changing a rule never means searching the
code. Other modules read these values when they need them (as 'config.POINTS_PER_TRIP') and
never copy them.
"""
from decimal import Decimal

# Points the owner earns for each trip purchased...
POINTS_PER_TRIP: int = 40

# ...as long as the trip costs at least this much before any discount.
MIN_TRIP_PRICE_FOR_POINTS: Decimal = Decimal("25.00")

# What a user needs to become a host.
HOST_MIN_TRIPS: int = 5
HOST_MIN_TOTAL_PAID: Decimal = Decimal("200.00")
HOST_LANGUAGE: str = "en"

# Maximum capacity for each host event occurrence.
HOST_EVENT_TOUR_CAPACITY: int = 15
HOST_EVENT_PUB_CRAWL_CAPACITY: int = 25

# Allowed prices per person for each host event category.
# Both limits are inclusive.
HOST_EVENT_GUIDED_CITY_AREA_TOUR_MIN_PRICE: Decimal = Decimal("5.00")
HOST_EVENT_GUIDED_CITY_AREA_TOUR_MAX_PRICE: Decimal = Decimal("10.00")

HOST_EVENT_MUSEUM_TOUR_MIN_PRICE: Decimal = Decimal("5.00")
HOST_EVENT_MUSEUM_TOUR_MAX_PRICE: Decimal = Decimal("10.00")

HOST_EVENT_NIGHT_PUB_CRAWL_MIN_PRICE: Decimal = Decimal("10.00")
HOST_EVENT_NIGHT_PUB_CRAWL_MAX_PRICE: Decimal = Decimal("20.00")

# Passwords: scrypt costs about 128 * n * r bytes of memory, which makes guessing slow and expensive.
PASSWORD_MIN_LENGTH: int = 8
PASSWORD_MAX_LENGTH: int = 128
PASSWORD_SCRYPT_N: int = 2 ** 14
PASSWORD_SCRYPT_R: int = 8
PASSWORD_SCRYPT_P: int = 1

# How many times the password can be typed wrongly before going back to the start screen.
MAX_LOGIN_ATTEMPTS: int = 3

# The age needed to take part in a pub crawl, counted on the day of the activity.
PUBCRAWL_MIN_AGE: int = 18

# What one travel point is worth when it is used to pay for a trip.
POINT_VALUE: Decimal = Decimal("0.05")

# The most that points and a voucher can take off the price of one trip, as a percentage of that price.
MAX_DISCOUNT_PERCENT: int = 10

# Points the owner earns for each trip purchased...
POINTS_PER_TRIP: int = 40

# ...as long as the trip costs at least this much before any discount.
MIN_TRIP_PRICE_FOR_POINTS: Decimal = Decimal("25.00")

# Points a user earns on their birthday.
POINTS_PER_BIRTHDAY: int = 20

# What a user needs to become a host.
HOST_MIN_TRIPS: int = 5
HOST_MIN_TOTAL_PAID: Decimal = Decimal("200.00")
HOST_LANGUAGE: str = "en"

# A voucher is made of this many points (100 points are worth 5.00 EUR) and can be used for a week.
VOUCHER_POINTS: int = 100
VOUCHER_VALID_DAYS: int = 7

# A user is "new", and can use a voucher, with no purchases and at most this many days after registering.
NEW_USER_MAX_DAYS: int = 30

# Percentage of the original host event price paid to the host.
HOST_EVENT_HOST_SHARE_PERCENT: int = 75

# Allowed host tip amounts.
HOST_TIP_ALLOWED_AMOUNTS: tuple[Decimal, ...] = (
    Decimal("5.00"),
    Decimal("10.00"),
)

# Host and platform shares of each tip.
HOST_TIP_HOST_SHARE_PERCENT: int = 80
HOST_TIP_PLATFORM_SHARE_PERCENT: int = 20