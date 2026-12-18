"""Fixtures shared by several test files. pytest finds this file by itself."""
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

import config
from models.activity import GuideTour, Pubcrawl
from models.trip import Trip
from repositories.activity_catalog import ActivityCatalog
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository

SHIPPED_CATALOG: Path = Path(__file__).resolve().parent.parent / "catalog" / "activities.json"


@pytest.fixture(autouse=True)
def cheap_password_hashing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hash passwords with a tiny cost in the tests, so that creating a profile is not slow.

    The tests that check the real cost undo this with monkeypatch.undo().
    """
    monkeypatch.setattr(config, "PASSWORD_SCRYPT_N", 16)


@pytest.fixture
def walk() -> GuideTour:
    return GuideTour("Historic Walk", "La Valleta", "Central Square", Decimal("10.00"),
                     datetime(2027, 3, 14, 10, 0), True, "valletta-historic-walk")


@pytest.fixture
def pub_night() -> Pubcrawl:
    return Pubcrawl("Drinkers Night", "La Valleta", "The Dolphin Shire", Decimal("25.90"),
                    datetime(2027, 3, 14, 21, 0), 2, "valletta-drinkers-night")


@pytest.fixture
def empty_trip() -> Trip:
    """A draft trip from 12 to 16 March 2027, with no activities and only its owner as a participant."""
    return Trip("owner-1", "La Valleta", date(2027, 3, 12), date(2027, 3, 16), [], trip_id="trip-1")


@pytest.fixture
def users_repo(tmp_path: Path) -> UserRepository:
    return UserRepository(str(tmp_path / "users"))


@pytest.fixture
def trips_repo(tmp_path: Path) -> TripRepository:
    return TripRepository(str(tmp_path / "trips"))


@pytest.fixture
def vouchers_repo(tmp_path: Path) -> VoucherRepository:
    return VoucherRepository(str(tmp_path / "vouchers"))


@pytest.fixture
def catalog() -> ActivityCatalog:
    return ActivityCatalog.load(str(SHIPPED_CATALOG))
