"""Tests for publishing host-event references through the CLI."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Callable

import pytest

from cli.app import App
from cli.console import Console
from models.activity_reference import ActivityReference
from models.host_event import HostEvent, HostEventCategory
from models.host_profile import HostProfile
from models.host_reference import HostReference
from models.trip import Trip
from models.user import User
from repositories.activity_catalog import ActivityCatalog
from repositories.event_reference_repository import EventReferenceRepository
from repositories.host_earning_repository import HostEarningRepository
from repositories.host_event_repository import HostEventRepository
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository
from services.event_reference_service import publish_activity_reference
from services.purchase_service import purchase_trip


TODAY: date = date(2027, 3, 14)
NOW: datetime = datetime(2027, 3, 14, 14, 0)


class ReferenceContext:
    """Repositories and domain objects required by one CLI reference test."""

    def __init__(
        self,
        app: App,
        buyer: User,
        host: User,
        event: HostEvent,
        trip: Trip,
        references: EventReferenceRepository,
        users: UserRepository,
        trips: TripRepository,
    ) -> None:
        self.app = app
        self.buyer = buyer
        self.host = host
        self.event = event
        self.trip = trip
        self.references = references
        self.users = users
        self.trips = trips

    def run(self, answers: list[str]) -> str:
        """Run the purchased-trip screen with scripted answers."""
        remaining: list[str] = list(answers)
        lines: list[str] = []

        def fake_input(prompt: str) -> str:
            if not remaining:
                lines.append(prompt)
                raise EOFError

            answer = remaining.pop(0)
            lines.append(prompt + answer)
            return answer

        def fake_secret(prompt: str) -> str:
            if not remaining:
                lines.append(prompt)
                raise EOFError

            answer = remaining.pop(0)
            lines.append(prompt + "<hidden>")
            return answer

        self.app._console = Console(
            fake_input,
            lines.append,
            fake_secret,
        )

        self.app._trip_screen(self.trip)

        assert remaining == [], f"Unused scripted answers: {remaining}"
        return "\n".join(lines)


@pytest.fixture
def make_reference_context(
    tmp_path: Path,
    users_repo: UserRepository,
    trips_repo: TripRepository,
    vouchers_repo: VoucherRepository,
    catalog: ActivityCatalog,
) -> Callable[..., ReferenceContext]:
    """Build a purchased trip containing one independently saved host event."""

    def make(
        event_ends_at: datetime = datetime(2027, 3, 14, 12, 0),
    ) -> ReferenceContext:
        host_events = HostEventRepository(
            str(tmp_path / "host_events")
        )
        host_earnings = HostEarningRepository(
            str(tmp_path / "host_earnings")
        )
        references = EventReferenceRepository(
            str(tmp_path / "event_references")
        )

        buyer = User(
            name="Bea",
            surname="Buyer",
            birth_date=date(1990, 3, 10),
            city="Murcia",
            country="Spain",
            languages=["es", "en"],
            user_id="buyer-1",
            registered_on=date(2026, 1, 1),
        )

        host = User(
            name="Ana",
            surname="Host",
            birth_date=date(1990, 4, 10),
            city="Murcia",
            country="Spain",
            languages=["es", "en"],
            user_id="host-1",
            registered_on=date(2026, 1, 1),
        )

        host.attach_host_profile(
            HostProfile(
                user_id=host.user_id,
                public_name="Ana Host",
                nickname="AnaTravels",
                city="La Valleta",
                country="Spain",
                languages=["es", "en"],
            )
        )

        guest = User(
            name="Carlos",
            surname="Guest",
            birth_date=date(1992, 5, 15),
            city="Madrid",
            country="Spain",
            languages=["es", "en"],
            user_id="guest-1",
            registered_on=date(2026, 1, 1),
        )

        event = HostEvent(
            title="Historic guided walk",
            description="A guided tour around the historic centre.",
            city="La Valleta",
            country="Spain",
            location="Central Square",
            category=HostEventCategory.GUIDED_CITY_AREA_TOUR,
            price=Decimal("10.00"),
            starts_at=event_ends_at - timedelta(hours=2),
            ends_at=event_ends_at,
            host_id=host.user_id,
            activity_id="event-1",
        )

        host_events.save(event)

        trip = Trip(
            owner_id=buyer.user_id,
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
            trips=trips_repo,
            host_events=host_events,
        )
        trips_repo.save(trip)

        users_repo.save(buyer)
        users_repo.save(host)
        users_repo.save(guest)

        def unused_input(prompt: str) -> str:
            raise AssertionError(
                f"Unexpected input requested while creating the app: {prompt}"
            )

        app = App(
            Console(unused_input, lambda text: None, unused_input),
            users_repo.directory,
            trips_repo,
            vouchers_repo,
            catalog,
            TODAY,
            host_events=host_events,
            host_earnings=host_earnings,
            event_references=references,
            now=lambda: NOW,
        )
        app._user = buyer

        return ReferenceContext(
            app=app,
            buyer=buyer,
            host=host,
            event=event,
            trip=trip,
            references=references,
            users=users_repo,
            trips=trips_repo,
        )

    return make


def test_a_participant_can_publish_activity_and_host_references(
    make_reference_context: Callable[..., ReferenceContext],
) -> None:
    context = make_reference_context()

    transcript = context.run([
        "1",
        "1",
        "5",
        "Excellent guided tour.",
        "1",
        "1",
        "yes",
        "Friendly and knowledgeable.",
        "0",
    ])

    saved_references = context.references.list_for_event(
        context.event.event_id
    )

    activity_references = [
        reference
        for reference in saved_references
        if isinstance(reference, ActivityReference)
    ]
    host_references = [
        reference
        for reference in saved_references
        if isinstance(reference, HostReference)
    ]

    assert len(activity_references) == 1
    assert activity_references[0].stars == 5
    assert activity_references[0].opinion == "Excellent guided tour."

    assert len(host_references) == 1
    assert host_references[0].is_positive is True
    assert host_references[0].opinion == "Friendly and knowledgeable."

    saved_host = context.users.load(context.host.user_id)

    assert saved_host.host_profile is not None
    assert saved_host.host_profile.positive_reference_count == 1
    assert saved_host.host_profile.negative_reference_count == 0

    assert "Your activity reference has been published." in transcript
    assert "Your host reference has been published." in transcript
    assert "Completed host events" in transcript
    assert "Historic guided walk" in transcript

def test_the_cli_does_not_offer_an_activity_reference_twice(
    make_reference_context: Callable[..., ReferenceContext],
) -> None:
    context = make_reference_context()

    publish_activity_reference(
        trips=context.trips,
        events=context.app._host_events,
        references=context.references,
        trip_id=context.trip.trip_id,
        event_id=context.event.event_id,
        author_id=context.buyer.user_id,
        stars=4,
        opinion="A very enjoyable walk.",
        now=NOW,
    )

    transcript = context.run([
        "1",
        "1",
        "yes",
        "A helpful and friendly host.",
        "0",
    ])

    saved_references = context.references.list_for_event(
        context.event.event_id
    )

    assert "Review the host" in transcript
    assert "Rate the activity" not in transcript

    assert sum(
        isinstance(reference, ActivityReference)
        for reference in saved_references
    ) == 1

    assert sum(
        isinstance(reference, HostReference)
        for reference in saved_references
    ) == 1


def test_the_cli_does_not_offer_references_before_the_event_finishes(
    make_reference_context: Callable[..., ReferenceContext],
) -> None:
    context = make_reference_context(
        event_ends_at=NOW + timedelta(days=1)
    )

    transcript = context.run([""])

    assert "There are no completed host events with pending references or tips right now." in transcript
    assert "Completed host events" not in transcript
    assert context.references.list_for_event(context.event.event_id) == []