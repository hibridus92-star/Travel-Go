"""Tests for Voucher: points turned into a code that invites a new user."""
from datetime import date
from decimal import Decimal

import pytest

import config
from exceptions.errors import (
    InvalidPointsAmountError,
    InvalidVoucherCodeError,
    InvalidVoucherFileError,
    OwnVoucherError,
    VoucherAlreadyRedeemedError,
    VoucherError,
    VoucherExpiredError,
)
from models.voucher import CODE_LENGTH, Voucher, VoucherStatus, new_code

ISSUED: date = date(2026, 12, 1)


def make_voucher(points: int = 100) -> Voucher:
    return Voucher("K7M2Q9XA", "ana", points, ISSUED)


# --- codes ----------------------------------------------------------------

def test_a_new_code_has_the_right_length_and_no_confusing_characters() -> None:
    for _ in range(200):
        code: str = new_code()
        assert len(code) == CODE_LENGTH
        assert code.isalnum() and code == code.upper()
        assert not set(code) & set("01OIl")  # nobody should mistake a zero for an O


def test_new_codes_are_different() -> None:
    assert len({new_code() for _ in range(200)}) == 200


@pytest.mark.parametrize("bad_code", ["", "a b", "../x", "a/b", None, 5])
def test_an_unsafe_code_is_rejected(bad_code: object) -> None:
    with pytest.raises(InvalidVoucherCodeError) as error:
        Voucher(bad_code, "ana", 100, ISSUED)  # type: ignore[arg-type]
    assert error.value.code is bad_code


@pytest.mark.parametrize("bad_points", [0, -100, 1.5, True, "100", None])
def test_the_points_must_be_a_positive_whole_number(bad_points: object) -> None:
    with pytest.raises(InvalidPointsAmountError):
        Voucher("K7M2Q9XA", "ana", bad_points, ISSUED)  # type: ignore[arg-type]


# --- value and dates ------------------------------------------------------

def test_the_value_is_the_points_times_the_value_of_a_point() -> None:
    assert make_voucher(100).value == Decimal("5.00")
    assert make_voucher(40).value == Decimal("2.00")


def test_the_value_follows_the_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "POINT_VALUE", Decimal("0.10"))
    assert make_voucher(100).value == Decimal("10.00")


def test_a_voucher_lasts_a_week() -> None:
    assert make_voucher().expires_on == date(2026, 12, 8)


def test_the_validity_follows_the_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "VOUCHER_VALID_DAYS", 2)
    assert make_voucher().expires_on == date(2026, 12, 3)


def test_the_properties_are_read_only() -> None:
    voucher: Voucher = make_voucher()
    for name in ("code", "issuer_id", "points", "issued_on", "redeemed_by", "redeemed_on", "expires_on", "value"):
        with pytest.raises(AttributeError):
            setattr(voucher, name, "x")


# --- status ---------------------------------------------------------------

@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (date(2026, 12, 1), VoucherStatus.VALID),  # the day it was issued
        (date(2026, 12, 8), VoucherStatus.VALID),  # the last day
        (date(2026, 12, 9), VoucherStatus.EXPIRED),  # the day after
        (date(2027, 6, 1), VoucherStatus.EXPIRED),
    ],
)
def test_the_status_depends_on_the_day(today: date, expected: VoucherStatus) -> None:
    assert make_voucher().status(today) is expected


def test_a_voucher_that_was_used_stays_used_after_its_last_day() -> None:
    voucher: Voucher = make_voucher()
    voucher.redeem("luis", date(2026, 12, 2))
    assert voucher.status(date(2026, 12, 2)) is VoucherStatus.REDEEMED
    assert voucher.status(date(2027, 6, 1)) is VoucherStatus.REDEEMED


# --- redeeming ------------------------------------------------------------

def test_a_voucher_can_be_used_by_someone_else_until_its_last_day() -> None:
    voucher: Voucher = make_voucher()
    voucher.check_redeemable_by("luis", date(2026, 12, 8))  # does not raise


def test_redeeming_records_who_and_when() -> None:
    voucher: Voucher = make_voucher()
    voucher.redeem("luis", date(2026, 12, 5))
    assert voucher.redeemed_by == "luis"
    assert voucher.redeemed_on == date(2026, 12, 5)


def test_a_voucher_can_only_be_used_once() -> None:
    voucher: Voucher = make_voucher()
    voucher.redeem("luis", date(2026, 12, 2))
    with pytest.raises(VoucherAlreadyRedeemedError) as error:
        voucher.redeem("eva", date(2026, 12, 3))
    assert error.value.code == "K7M2Q9XA"
    assert voucher.redeemed_by == "luis"  # the first use stays on record


def test_an_expired_voucher_is_rejected_and_stays_unused() -> None:
    voucher: Voucher = make_voucher()
    with pytest.raises(VoucherExpiredError) as error:
        voucher.redeem("luis", date(2026, 12, 9))
    assert error.value.expired_on == date(2026, 12, 8)
    assert voucher.redeemed_by is None


def test_the_person_who_issued_it_cannot_use_it() -> None:
    voucher: Voucher = make_voucher()
    with pytest.raises(OwnVoucherError):
        voucher.redeem("ana", date(2026, 12, 2))
    assert voucher.redeemed_by is None


def test_checking_does_not_change_the_voucher() -> None:
    voucher: Voucher = make_voucher()
    voucher.check_redeemable_by("luis", date(2026, 12, 2))
    assert voucher.redeemed_by is None and voucher.redeemed_on is None


def test_voucher_errors_share_a_base_exception() -> None:
    voucher: Voucher = make_voucher()
    with pytest.raises(VoucherError):
        voucher.redeem("ana", date(2026, 12, 2))
    with pytest.raises(VoucherError):
        voucher.redeem("luis", date(2027, 1, 1))


# --- saving ---------------------------------------------------------------

def test_an_unused_voucher_survives_a_round_trip() -> None:
    voucher: Voucher = make_voucher()
    loaded: Voucher = Voucher.from_dict(voucher.to_dict())
    assert loaded.to_dict() == voucher.to_dict()
    assert loaded.redeemed_by is None


def test_a_used_voucher_survives_a_round_trip_and_cannot_be_used_again() -> None:
    voucher: Voucher = make_voucher()
    voucher.redeem("luis", date(2026, 12, 2))

    loaded: Voucher = Voucher.from_dict(voucher.to_dict())

    assert (loaded.redeemed_by, loaded.redeemed_on) == ("luis", date(2026, 12, 2))
    with pytest.raises(VoucherAlreadyRedeemedError):
        loaded.redeem("eva", date(2026, 12, 3))


def test_the_dictionary_uses_text_for_the_dates() -> None:
    saved: dict = make_voucher().to_dict()
    assert saved["issued_on"] == "2026-12-01"
    assert saved["redeemed_on"] is None


@pytest.mark.parametrize("missing", ["code", "issuer_id", "points", "issued_on"])
def test_a_missing_field_is_reported_by_name(missing: str) -> None:
    saved: dict = make_voucher().to_dict()
    del saved[missing]
    with pytest.raises(InvalidVoucherFileError) as error:
        Voucher.from_dict(saved)
    assert error.value.field == missing


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("issued_on", "yesterday"),
        ("issued_on", 20261201),
        ("points", 0),
        ("points", "100"),
        ("points", True),
        ("issuer_id", 5),
        ("redeemed_by", "luis"),  # given without a date
        ("redeemed_on", "2026-12-02"),  # given without a user
    ],
)
def test_a_value_that_makes_no_sense_is_rejected_and_names_the_field(field: str, bad_value: object) -> None:
    saved: dict = make_voucher().to_dict()
    saved[field] = bad_value
    with pytest.raises(InvalidVoucherFileError) as error:
        Voucher.from_dict(saved)
    assert error.value.field in (field, "redeemed_by")


def test_a_saved_redemption_with_a_bad_date_is_rejected() -> None:
    saved: dict = make_voucher().to_dict()
    saved["redeemed_by"] = "luis"
    saved["redeemed_on"] = "someday"
    with pytest.raises(InvalidVoucherFileError) as error:
        Voucher.from_dict(saved)
    assert error.value.field == "redeemed_on"
