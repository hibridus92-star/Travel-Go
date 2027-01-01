"""Tests for immutable host earning records and their JSON repository."""

from dataclasses import FrozenInstanceError
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from exceptions.errors import (
    HostEarningAlreadyExistsError,
    HostEarningNotFoundError,
    InvalidHostEarningError,
    InvalidHostEarningFileError,
)
from models.host_earning import HostEarning
from repositories.host_earning_repository import HostEarningRepository


def make_earning(**overrides) -> HostEarning:
    values = {
        "earning_id": "trip-1_event-1",
        "trip_id": "trip-1",
        "event_id": "event-1",
        "host_id": "host-1",
        "participant_count": 2,
        "price_per_person": Decimal("10.01"),
        "share_percent": 75,
        "amount": Decimal("15.02"),
        "event_ends_at": datetime(2027, 3, 14, 12, 0),
        "recorded_on": date(2026, 12, 31),
    }
    values.update(overrides)
    return HostEarning(**values)


def test_host_share_is_rounded_per_participant() -> None:
    earning = make_earning()

    assert earning.price_per_person == Decimal("10.01")
    assert earning.amount == Decimal("15.02")


def test_host_share_calculation_uses_half_up_rounding() -> None:
    amount = HostEarning.calculate_amount(
        Decimal("10.01"), 3, 75
    )

    assert amount == Decimal("22.53")


def test_earning_is_immutable() -> None:
    earning = make_earning()

    with pytest.raises(FrozenInstanceError):
        earning.amount = Decimal("20.00")  # type: ignore[misc]


def test_event_earning_is_not_available_before_its_end() -> None:
    earning = make_earning()
    now = earning.event_ends_at - timedelta(seconds=1)

    assert earning.is_available_to_collect(now) is False


def test_event_earning_becomes_available_at_its_end() -> None:
    earning = make_earning()

    assert earning.is_available_to_collect(earning.event_ends_at) is True


def test_event_earning_remains_available_after_its_end() -> None:
    earning = make_earning()
    now = earning.event_ends_at + timedelta(days=1)

    assert earning.is_available_to_collect(now) is True


def test_availability_requires_a_local_naive_datetime() -> None:
    earning = make_earning()
    aware_now = datetime(2027, 3, 14, 12, 0, tzinfo=timezone.utc)

    with pytest.raises(InvalidHostEarningError):
        earning.is_available_to_collect(aware_now)


@pytest.mark.parametrize("bad_count", [0, -1, True, 1.5])
def test_participant_count_must_be_a_positive_integer(bad_count) -> None:
    with pytest.raises(InvalidHostEarningError):
        make_earning(participant_count=bad_count)


@pytest.mark.parametrize("bad_percentage", [-1, 101, True, 75.0])
def test_share_percentage_must_be_an_integer_between_zero_and_one_hundred(
    bad_percentage,
) -> None:
    with pytest.raises(InvalidHostEarningError):
        make_earning(share_percent=bad_percentage)


def test_amount_must_match_the_calculated_host_share() -> None:
    with pytest.raises(InvalidHostEarningError):
        make_earning(amount=Decimal("15.01"))


def test_event_end_must_be_naive() -> None:
    aware_end = datetime(2027, 3, 14, 12, 0, tzinfo=timezone.utc)

    with pytest.raises(InvalidHostEarningError):
        make_earning(event_ends_at=aware_end)


def test_earning_round_trips_through_its_dictionary() -> None:
    earning = make_earning()

    assert HostEarning.from_dict(earning.to_dict()) == earning


def test_repository_saves_and_loads_an_earning(tmp_path) -> None:
    repository = HostEarningRepository(str(tmp_path / "earnings"))
    earning = make_earning()

    repository.save(earning)

    assert repository.exists(earning.earning_id)
    assert repository.load(earning.earning_id) == earning
    assert repository.list_ids() == [earning.earning_id]


def test_repository_treats_an_identical_save_as_a_retry(tmp_path) -> None:
    repository = HostEarningRepository(str(tmp_path / "earnings"))
    earning = make_earning()

    repository.save(earning)
    repository.save(earning)

    assert repository.list_ids() == [earning.earning_id]


def test_repository_rejects_different_data_with_the_same_id(tmp_path) -> None:
    repository = HostEarningRepository(str(tmp_path / "earnings"))
    repository.save(make_earning())

    conflicting = make_earning(host_id="another-host")

    with pytest.raises(HostEarningAlreadyExistsError):
        repository.save(conflicting)


def test_repository_reports_an_unknown_earning(tmp_path) -> None:
    repository = HostEarningRepository(str(tmp_path / "earnings"))

    with pytest.raises(HostEarningNotFoundError):
        repository.load("missing-earning")


def test_load_all_reports_unreadable_files(tmp_path) -> None:
    repository = HostEarningRepository(str(tmp_path / "earnings"))
    repository.save(make_earning())

    broken_path = tmp_path / "earnings" / "broken.json"
    broken_path.parent.mkdir(parents=True, exist_ok=True)
    broken_path.write_text("{ invalid json", encoding="utf-8")

    earnings, unreadable = repository.load_all()

    assert earnings == [make_earning()]
    assert unreadable == ["broken"]


def test_repository_rejects_a_file_with_the_wrong_record_type(tmp_path) -> None:
    repository = HostEarningRepository(str(tmp_path / "earnings"))
    repository.save(make_earning())

    path = tmp_path / "earnings" / "trip-1_event-1.json"
    data = make_earning().to_dict()
    data["type"] = "SomethingElse"
    import json
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(InvalidHostEarningFileError):
        repository.load("trip-1_event-1")