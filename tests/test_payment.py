"""Tests for Payment: the record of how a trip was paid."""
import dataclasses
from decimal import Decimal

import pytest

from models.payment import Payment


def make_payment() -> Payment:
    # A trip of 100.00 paid with 40 points (2.00) and a voucher of 100 points (5.00): 93.00 paid.
    return Payment(Decimal("100.00"), 40, "K7M2Q9XA", 100, 40, Decimal("93.00"))


def test_the_discount_is_the_price_minus_what_was_paid() -> None:
    assert make_payment().discount == Decimal("7.00")


def test_a_payment_without_discounts_has_no_discount() -> None:
    assert Payment(Decimal("35.90"), 0, None, 0, 40, Decimal("35.90")).discount == Decimal("0.00")


def test_a_payment_cannot_be_changed() -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        make_payment().amount_paid = Decimal("1.00")  # type: ignore[misc]


def test_two_payments_with_the_same_values_are_equal() -> None:
    assert make_payment() == make_payment()


def test_the_payment_survives_a_round_trip() -> None:
    assert Payment.from_dict(make_payment().to_dict()) == make_payment()


def test_the_dictionary_uses_text_for_the_money_so_it_can_be_written_as_json() -> None:
    saved: dict = make_payment().to_dict()
    assert saved == {
        "price": "100.00", "points_redeemed": 40, "voucher_code": "K7M2Q9XA",
        "voucher_points": 100, "points_earned": 40, "amount_paid": "93.00",
    }


def test_a_payment_without_a_voucher_is_saved_with_an_empty_code() -> None:
    payment: Payment = Payment(Decimal("35.90"), 0, None, 0, 40, Decimal("35.90"))
    assert payment.to_dict()["voucher_code"] is None
    assert Payment.from_dict(payment.to_dict()) == payment


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("points_redeemed", -1),
        ("points_redeemed", 1.5),
        ("points_redeemed", True),
        ("points_redeemed", "3"),
        ("voucher_points", -5),
        ("points_earned", None),
        ("voucher_code", 5),
        ("price", "-3.00"),
        ("price", "lots"),
        ("amount_paid", "12.345"),
    ],
)
def test_a_saved_value_that_makes_no_sense_is_rejected(field: str, bad_value: object) -> None:
    saved: dict = make_payment().to_dict()
    saved[field] = bad_value
    with pytest.raises(ValueError):
        Payment.from_dict(saved)


@pytest.mark.parametrize("missing", ["price", "points_redeemed", "voucher_code", "voucher_points", "points_earned", "amount_paid"])
def test_a_missing_field_is_reported(missing: str) -> None:
    saved: dict = make_payment().to_dict()
    del saved[missing]
    with pytest.raises(KeyError):
        Payment.from_dict(saved)
