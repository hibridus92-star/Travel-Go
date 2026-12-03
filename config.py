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

# Points a user earns on their birthday.
POINTS_PER_BIRTHDAY: int = 20

# What a user needs to become a host (the city and the host profile come in a later step).
HOST_MIN_TRIPS: int = 5
HOST_MIN_TOTAL_PAID: Decimal = Decimal("200.00")
HOST_LANGUAGE: str = "en"
