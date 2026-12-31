"""Tests for independent tip persistence and privacy-safe queries."""

import json
import os
from datetime import datetime
from decimal import Decimal

import pytest

from exceptions.errors import (
    DuplicateTipError,
    InvalidTipFileError,
    InvalidTipIdError,
    TipNotFoundError,
)
from models.tip import Tip
from repositories.tip_repository import TipRepository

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


@pytest.fixture
def tips_repo(tmp_path) -> TipRepository:
    return TipRepository(str(tmp_path / "tips"))


def test_saves_and_loads_a_tip(tips_repo: TipRepository) -> None:
    tip = make_tip()

    tips_repo.save(tip)

    assert tips_repo.load(tip.tip_id) == tip
    assert tips_repo.exists(tip.tip_id)
    assert tips_repo.list_ids() == ["tip-1"]


def test_each_tip_is_saved_in_an_independent_json_file(
    tips_repo: TipRepository,
) -> None:
    first = make_tip()
    second = make_tip(
        tip_id="tip-2",
        event_id="event-2",
        trip_id="trip-2",
        tipper_id="participant-2",
    )

    tips_repo.save(first)
    tips_repo.save(second)

    assert tips_repo.list_ids() == ["tip-1", "tip-2"]


def test_saving_an_identical_tip_twice_is_idempotent(
    tips_repo: TipRepository,
) -> None:
    tip = make_tip()

    tips_repo.save(tip)
    tips_repo.save(tip)

    assert tips_repo.list_ids() == ["tip-1"]


def test_same_participant_cannot_tip_twice_for_one_occurrence(
    tips_repo: TipRepository,
) -> None:
    tips_repo.save(make_tip())

    second_tip = make_tip(
        tip_id="another-tip",
        trip_id="trip-2",
        amount=Decimal("10.00"),
        host_amount=Decimal("8.00"),
        platform_amount=Decimal("2.00"),
    )

    with pytest.raises(DuplicateTipError):
        tips_repo.save(second_tip)

    assert tips_repo.list_ids() == ["tip-1"]


def test_different_participants_can_tip_for_the_same_occurrence(
    tips_repo: TipRepository,
) -> None:
    first = make_tip()
    second = make_tip(
        tip_id="tip-2",
        tipper_id="participant-2",
    )

    tips_repo.save(first)
    tips_repo.save(second)

    assert tips_repo.list_ids() == ["tip-1", "tip-2"]


def test_different_occurrences_allow_the_same_participant_to_tip(
    tips_repo: TipRepository,
) -> None:
    first = make_tip()
    second = make_tip(
        tip_id="tip-2",
        event_id="event-2",
        trip_id="trip-2",
    )

    tips_repo.save(first)
    tips_repo.save(second)

    assert tips_repo.list_ids() == ["tip-1", "tip-2"]


def test_load_reports_a_missing_tip(tips_repo: TipRepository) -> None:
    with pytest.raises(TipNotFoundError):
        tips_repo.load("missing-tip")


def test_unsafe_tip_ids_are_rejected(tips_repo: TipRepository) -> None:
    with pytest.raises(InvalidTipIdError):
        tips_repo.load("../outside")


def test_load_rejects_invalid_json(tips_repo: TipRepository) -> None:
    os.makedirs(tips_repo.directory, exist_ok=True)
    path = os.path.join(tips_repo.directory, "broken.json")

    with open(path, "w", encoding="utf-8") as file:
        file.write("{ invalid json")

    with pytest.raises(InvalidTipFileError):
        tips_repo.load("broken")


def test_load_rejects_a_file_with_an_unknown_record_type(
    tips_repo: TipRepository,
) -> None:
    os.makedirs(tips_repo.directory, exist_ok=True)
    path = os.path.join(tips_repo.directory, "unknown.json")

    with open(path, "w", encoding="utf-8") as file:
        json.dump({"type": "Unknown"}, file)

    with pytest.raises(InvalidTipFileError):
        tips_repo.load("unknown")


def test_load_all_reports_unreadable_files(tips_repo: TipRepository) -> None:
    tip = make_tip()
    tips_repo.save(tip)

    broken_path = os.path.join(tips_repo.directory, "broken.json")
    with open(broken_path, "w", encoding="utf-8") as file:
        file.write("{ invalid json")

    tips, unreadable = tips_repo.load_all()

    assert tips == [tip]
    assert unreadable == ["broken"]


def test_list_for_tipper_returns_only_their_own_tips(
    tips_repo: TipRepository,
) -> None:
    first = make_tip()
    second = make_tip(
        tip_id="tip-2",
        event_id="event-2",
        trip_id="trip-2",
        tipper_id="participant-2",
    )

    tips_repo.save(first)
    tips_repo.save(second)

    assert tips_repo.list_for_tipper("participant-1") == [first]


def test_host_summary_returns_count_and_host_share_only(
    tips_repo: TipRepository,
) -> None:
    first = make_tip()
    second = make_tip(
        tip_id="tip-2",
        event_id="event-2",
        trip_id="trip-2",
        tipper_id="participant-2",
        amount=Decimal("10.00"),
        host_amount=Decimal("8.00"),
        platform_amount=Decimal("2.00"),
    )

    tips_repo.save(first)
    tips_repo.save(second)

    count, total = tips_repo.summary_for_host("host-1")

    assert count == 2
    assert total == Decimal("12.00")


def test_host_summary_does_not_return_tipper_information(
    tips_repo: TipRepository,
) -> None:
    tips_repo.save(make_tip())

    summary = tips_repo.summary_for_host("host-1")

    assert summary == (1, Decimal("4.00"))
    assert not hasattr(summary, "tipper_id")


def test_host_summary_excludes_other_hosts(
    tips_repo: TipRepository,
) -> None:
    tips_repo.save(make_tip())
    tips_repo.save(
        make_tip(
            tip_id="tip-2",
            event_id="event-2",
            trip_id="trip-2",
            tipper_id="participant-2",
            host_id="host-2",
        )
    )

    assert tips_repo.summary_for_host("host-1") == (
        1, Decimal("4.00")
    )


def test_host_summary_fails_if_a_tip_file_is_unreadable(
    tips_repo: TipRepository,
) -> None:
    os.makedirs(tips_repo.directory, exist_ok=True)
    path = os.path.join(tips_repo.directory, "broken.json")

    with open(path, "w", encoding="utf-8") as file:
        file.write("{ invalid json")

    with pytest.raises(InvalidTipFileError):
        tips_repo.summary_for_host("host-1")


def test_a_tip_is_persistent_without_its_trip_file(
    tips_repo: TipRepository,
) -> None:
    tip = make_tip()
    tips_repo.save(tip)

    # No TripRepository or trip file is needed to retrieve the tip.
    assert tips_repo.load(tip.tip_id) == tip