"""Tests for immutable tips and their financial split."""

import json
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from exceptions.errors import (
    InvalidTipError,
    TipAmountNotAllowedError,
)
from models.tip import Tip, calculate_tip_split

PUBLISHED_AT = datetime(2027, 3, 14, 14, 0)


def make_tip(**changes: object) -> Tip:
    values: dict[str, object] = {
        "tip_id": "tip-1",
        "event_id": "event-1",
        "trip_id": "trip-1",
        "tipper_id": "participant-1",
        "host_id": "host-1",
        "amount": Decimal("5.00"),
        "host_share_percent": 80,
        "platform_share_percent": 20,
        "host_amount": Decimal("4.00"),
        "platform_amount": Decimal("1.00"),
        "published_at": PUBLISHED_AT,
    }
    values.update(changes)
    return Tip(**values)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("amount", "host_amount", "platform_amount"),
    [
        (Decimal("5.00"), Decimal("4.00"), Decimal("1.00")),
        (Decimal("10.00"), Decimal("8.00"), Decimal("2.00")),
    ],
)
def test_tip_stores_its_amount_and_split(
    amount: Decimal,
    host_amount: Decimal,
    platform_amount: Decimal,
) -> None:
    tip = make_tip(
        amount=amount,
        host_amount=host_amount,
        platform_amount=platform_amount,
    )

    assert tip.amount == amount
    assert tip.host_amount == host_amount
    assert tip.platform_amount == platform_amount
    assert tip.host_amount + tip.platform_amount == tip.amount


def test_tip_uses_the_configured_share_percentages() -> None:
    tip = make_tip()

    assert tip.host_share_percent == 80
    assert tip.platform_share_percent == 20


def test_calculate_tip_split_rounds_half_up() -> None:
    host, platform = calculate_tip_split(
        Decimal("5.00"), 80, 20
    )

    assert host == Decimal("4.00")
    assert platform == Decimal("1.00")


def test_calculate_tip_split_rejects_percentages_not_adding_to_one_hundred() -> None:
    with pytest.raises(InvalidTipError):
        calculate_tip_split(Decimal("5.00"), 80, 25)


@pytest.mark.parametrize(
    "amount",
    [
        Decimal("0.00"),
        Decimal("4.99"),
        Decimal("7.50"),
        Decimal("10.01"),
        Decimal("15.00"),
    ],
)
def test_tip_rejects_amounts_not_allowed(amount: Decimal) -> None:
    with pytest.raises(TipAmountNotAllowedError):
        make_tip(amount=amount)


def test_tip_cannot_be_sent_by_the_host_to_themselves() -> None:
    with pytest.raises(InvalidTipError) as error:
        make_tip(tipper_id="host-1")

    assert error.value.field == "tipper_id"


@pytest.mark.parametrize(
    "bad_percentage",
    [-1, 101, True, 80.0],
)
def test_tip_rejects_invalid_share_percentages(bad_percentage: object) -> None:
    with pytest.raises(InvalidTipError):
        make_tip(host_share_percent=bad_percentage)


def test_tip_rejects_incorrect_host_share() -> None:
    with pytest.raises(InvalidTipError) as error:
        make_tip(host_amount=Decimal("3.99"))

    assert error.value.field == "host_amount"


def test_tip_rejects_incorrect_platform_share() -> None:
    with pytest.raises(InvalidTipError) as error:
        make_tip(platform_amount=Decimal("1.01"))

    assert error.value.field == "platform_amount"


def test_tip_is_immutable() -> None:
    tip = make_tip()

    with pytest.raises(FrozenInstanceError):
        tip.amount = Decimal("10.00")  # type: ignore[misc]


def test_tip_rejects_timezone_aware_publication_datetime() -> None:
    aware_datetime = datetime(
        2027, 3, 14, 14, 0, tzinfo=timezone.utc
    )

    with pytest.raises(InvalidTipError):
        make_tip(published_at=aware_datetime)


def test_tip_to_dict_contains_complete_private_data() -> None:
    data = make_tip().to_dict()

    assert data == {
        "type": "Tip",
        "tip_id": "tip-1",
        "event_id": "event-1",
        "trip_id": "trip-1",
        "tipper_id": "participant-1",
        "host_id": "host-1",
        "amount": "5.00",
        "host_share_percent": 80,
        "platform_share_percent": 20,
        "host_amount": "4.00",
        "platform_amount": "1.00",
        "published_at": PUBLISHED_AT.isoformat(),
    }


def test_tip_round_trips_through_its_dictionary() -> None:
    tip = make_tip()

    rebuilt = Tip.from_dict(tip.to_dict())

    assert rebuilt == tip


def test_tip_dictionary_is_json_compatible() -> None:
    tip = make_tip()

    encoded = json.dumps(tip.to_dict())
    decoded = json.loads(encoded)

    assert Tip.from_dict(decoded) == tip


@pytest.mark.parametrize(
    "bad_id",
    ["", "a b", "../tip", "a/b", "a.b", None, 5],
)
def test_tip_rejects_unsafe_ids(bad_id: object) -> None:
    with pytest.raises(InvalidTipError):
        make_tip(tip_id=bad_id)