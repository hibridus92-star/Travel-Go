"""Tests for tip eligibility, persistence and financial behaviour."""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from exceptions.errors import (
    DuplicateTipError,
    EventNotFinishedError,
    HostProfileRequiredError,
    TipAmountNotAllowedError,
    TipEventNotEligibleError,
    InvalidTipError,
)
from models.host_event import HostEvent, HostEventCategory
from models.host_profile import HostProfile
from models.host_reference import HostReference
from models.tip import Tip
from models.trip import Trip
from models.user import User
from repositories.event_reference_repository import EventReferenceRepository
from repositories.host_event_repository import HostEventRepository
from repositories.tip_repository import TipRepository
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from services.event_reference_service import publish_host_reference
from services.purchase_service import purchase_trip
from services.tip_service import send_tip

TODAY = date(2027, 3, 14)
NOW = datetime(2027, 3, 14, 14, 0)


def make_user(user_id: str, with_profile: bool = False) -> User:
    user = User(
        name="Ana",
        surname="Lopez",
        birth_date=date(1990, 3, 10),
        city="Murcia",
        country="Spain",
        languages=["es", "en"],
        user_id=user_id,
        registered_on=date(2026, 1, 1),
    )

    if with_profile:
        user.attach_host_profile(
            HostProfile(
                user_id=user_id,
                public_name="Ana Lopez",
                nickname="AnaTravels",
                city="La Valleta",
                country="Spain",
                languages=["es", "en"],
            )
        )

    return user


def make_event(ends_at: datetime | None = None) -> HostEvent:
    end = (
        datetime(2027, 3, 14, 12, 0)
        if ends_at is None
        else ends_at
    )

    return HostEvent(
        title="Historic guided walk",
        description="A guided tour around the historic centre.",
        city="La Valleta",
        country="Spain",
        location="Central Square",
        category=HostEventCategory.GUIDED_CITY_AREA_TOUR,
        price=Decimal("20.00"),
        starts_at=end - timedelta(hours=2),
        ends_at=end,
        host_id="host-1",
        activity_id="event-1",
    )


def make_context(
    tmp_path,
    event_end: datetime | None = None,
    with_host_profile: bool = True,
):
    """Create repositories, users, event and a confirmed trip."""
    trips = TripRepository(str(tmp_path / "trips"))
    events = HostEventRepository(str(tmp_path / "events"))
    references = EventReferenceRepository(str(tmp_path / "references"))
    tips = TipRepository(str(tmp_path / "tips"))
    users = UserRepository(str(tmp_path / "users"))

    buyer = make_user("buyer-1")
    host = make_user("host-1", with_profile=with_host_profile)

    event = make_event(event_end)
    events.save(event)

    trip = Trip(
        owner_id="buyer-1",
        destination="La Valleta",
        start_date=date(2027, 3, 12),
        end_date=date(2027, 3, 16),
        activities=[event],
        participant_ids=["guest-1"],
        trip_id="trip-1",
    )

    purchase_trip(
        trip,
        buyer,
        TODAY,
        trips=trips,
        host_events=events,
    )
    trips.save(trip)

    users.save(buyer)
    users.save(host)

    return trips, events, references, tips, users, trip, event, buyer


def publish_positive_reference(
    trips,
    events,
    references,
    users,
    trip,
    event,
    tipper_id: str = "buyer-1",
) -> HostReference:
    return publish_host_reference(
        trips,
        events,
        references,
        users,
        trip.trip_id,
        event.event_id,
        tipper_id,
        True,
        "An excellent host.",
        NOW,
    )


# --- successful tips -----------------------------------------------------


def test_sends_a_five_euro_tip_and_splits_it_eighty_twenty(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path)
    )
    publish_positive_reference(
        trips, events, references, users, trip, event
    )

    tip = send_tip(
        trips, events, references, tips, users,
        trip.trip_id, event.event_id, "buyer-1",
        Decimal("5.00"), NOW,
    )

    assert tip.amount == Decimal("5.00")
    assert tip.host_amount == Decimal("4.00")
    assert tip.platform_amount == Decimal("1.00")
    assert tip.host_share_percent == 80
    assert tip.platform_share_percent == 20
    assert tips.load(tip.tip_id) == tip


def test_sends_a_ten_euro_tip_and_splits_it_eighty_twenty(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path)
    )
    publish_positive_reference(
        trips, events, references, users, trip, event
    )

    tip = send_tip(
        trips, events, references, tips, users,
        trip.trip_id, event.event_id, "buyer-1",
        Decimal("10.00"), NOW,
    )

    assert tip.amount == Decimal("10.00")
    assert tip.host_amount == Decimal("8.00")
    assert tip.platform_amount == Decimal("2.00")


def test_tip_is_persisted_independently_of_the_trip(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path)
    )
    publish_positive_reference(
        trips, events, references, users, trip, event
    )

    tip = send_tip(
        trips, events, references, tips, users,
        trip.trip_id, event.event_id, "buyer-1",
        5, NOW,
    )

    # The tip repository does not need the trip repository to reload it.
    assert tips.load(tip.tip_id) == tip


def test_same_request_returns_the_original_tip_without_creating_another(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path)
    )
    publish_positive_reference(
        trips, events, references, users, trip, event
    )

    first = send_tip(
        trips, events, references, tips, users,
        trip.trip_id, event.event_id, "buyer-1",
        5, NOW,
    )
    second = send_tip(
        trips, events, references, tips, users,
        trip.trip_id, event.event_id, "buyer-1",
        5, NOW + timedelta(minutes=5),
    )

    assert second == first
    assert len(tips.list_ids()) == 1
    assert first.published_at == NOW


def test_a_different_amount_cannot_create_a_second_tip(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path)
    )
    publish_positive_reference(
        trips, events, references, users, trip, event
    )

    send_tip(
        trips, events, references, tips, users,
        trip.trip_id, event.event_id, "buyer-1",
        5, NOW,
    )

    with pytest.raises(DuplicateTipError):
        send_tip(
            trips, events, references, tips, users,
            trip.trip_id, event.event_id, "buyer-1",
            10, NOW,
        )

    assert len(tips.list_ids()) == 1


# --- eligibility ---------------------------------------------------------


def test_a_tip_requires_a_positive_host_reference(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path)
    )

    with pytest.raises(TipEventNotEligibleError):
        send_tip(
            trips, events, references, tips, users,
            trip.trip_id, event.event_id, "buyer-1",
            5, NOW,
        )

    assert tips.list_ids() == []


def test_a_negative_host_reference_does_not_allow_a_tip(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path)
    )

    publish_host_reference(
        trips,
        events,
        references,
        users,
        trip.trip_id,
        event.event_id,
        "buyer-1",
        False,
        "The host was not prepared.",
        NOW,
    )

    with pytest.raises(TipEventNotEligibleError):
        send_tip(
            trips, events, references, tips, users,
            trip.trip_id, event.event_id, "buyer-1",
            5, NOW,
        )

    assert tips.list_ids() == []


def test_a_tip_is_not_allowed_before_the_event_finishes(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(
            tmp_path,
            event_end=datetime(2027, 3, 14, 15, 0),
        )
    )

    with pytest.raises(EventNotFinishedError):
        send_tip(
            trips, events, references, tips, users,
            trip.trip_id, event.event_id, "buyer-1",
            5, NOW,
        )

    assert tips.list_ids() == []


def test_a_tip_requires_a_confirmed_purchase(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path)
    )

    draft = Trip(
        "buyer-1",
        "La Valleta",
        date(2027, 3, 12),
        date(2027, 3, 16),
        [event],
        trip_id="draft-trip",
    )
    trips.save(draft)

    publish_positive_reference(
        trips, events, references, users, trip, event
    )

    with pytest.raises(TipEventNotEligibleError):
        send_tip(
            trips, events, references, tips, users,
            draft.trip_id, event.event_id, "buyer-1",
            5, NOW,
        )

    assert tips.list_ids() == []


def test_a_tip_requires_the_tipper_to_be_a_trip_participant(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path)
    )

    publish_positive_reference(
        trips, events, references, users, trip, event
    )

    with pytest.raises(TipEventNotEligibleError):
        send_tip(
            trips, events, references, tips, users,
            trip.trip_id, event.event_id, "outsider",
            5, NOW,
        )

    assert tips.list_ids() == []


def test_a_host_cannot_tip_themselves(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path)
    )

    publish_positive_reference(
        trips, events, references, users, trip, event
    )

    with pytest.raises(TipEventNotEligibleError) as error:
        send_tip(
            trips, events, references, tips, users,
            trip.trip_id, event.event_id, "host-1",
            5, NOW,
        )

    assert "cannot tip themselves" in error.value.reason
    assert tips.list_ids() == []


def test_the_host_must_still_have_a_host_profile(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path, with_host_profile=False)
    )

    # Simulate a previously published positive reference.
    references.save(
        HostReference(
            reference_id="host-ref-1",
            trip_id=trip.trip_id,
            event_id=event.event_id,
            author_id="buyer-1",
            host_id=event.host_id,
            is_positive=True,
            opinion="Excellent host.",
            published_at=NOW,
        )
    )

    with pytest.raises(HostProfileRequiredError):
        send_tip(
            trips, events, references, tips, users,
            trip.trip_id, event.event_id, "buyer-1",
            5, NOW,
        )

    assert tips.list_ids() == []


@pytest.mark.parametrize(
    "bad_amount",
    [
        0,
        -5,
        4.99,
        7.50,
        10.01,
        15,
        True,
        "five",
    ],
)
def test_only_configured_tip_amounts_are_accepted(
    tmp_path,
    bad_amount: object,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path)
    )
    publish_positive_reference(
        trips, events, references, users, trip, event
    )

    with pytest.raises((TipAmountNotAllowedError, InvalidTipError)):
        send_tip(
            trips, events, references, tips, users,
            trip.trip_id, event.event_id, "buyer-1",
            bad_amount, NOW,  # type: ignore[arg-type]
        )

    assert tips.list_ids() == []


# --- no loyalty side effects ---------------------------------------------


def test_sending_a_tip_does_not_change_travel_points_or_purchase_totals(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path)
    )
    publish_positive_reference(
        trips, events, references, users, trip, event
    )

    before_buyer = users.load("buyer-1")
    before_host = users.load("host-1")

    send_tip(
        trips, events, references, tips, users,
        trip.trip_id, event.event_id, "buyer-1",
        5, NOW,
    )

    after_buyer = users.load("buyer-1")
    after_host = users.load("host-1")

    assert after_buyer.travel_points == before_buyer.travel_points
    assert after_buyer.trips_purchased == before_buyer.trips_purchased
    assert after_buyer.total_paid == before_buyer.total_paid

    assert (
        after_host.host_profile.positive_reference_count
        == before_host.host_profile.positive_reference_count
    )
    assert (
        after_host.host_profile.negative_reference_count
        == before_host.host_profile.negative_reference_count
    )


def test_tipper_can_retrieve_their_own_tip_history(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path)
    )
    publish_positive_reference(
        trips, events, references, users, trip, event
    )

    tip = send_tip(
        trips, events, references, tips, users,
        trip.trip_id, event.event_id, "buyer-1",
        5, NOW,
    )

    assert tips.list_for_tipper("buyer-1") == [tip]


def test_host_can_see_tip_count_and_host_total_without_tipper_ids(
    tmp_path,
) -> None:
    trips, events, references, tips, users, trip, event, buyer = (
        make_context(tmp_path)
    )
    publish_positive_reference(
        trips, events, references, users, trip, event
    )

    send_tip(
        trips, events, references, tips, users,
        trip.trip_id, event.event_id, "buyer-1",
        5, NOW,
    )

    count, total = tips.summary_for_host("host-1")

    assert count == 1
    assert total == Decimal("4.00")