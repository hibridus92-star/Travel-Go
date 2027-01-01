"""Tests for sending tips and viewing tip summaries through the CLI."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Callable

import pytest

from cli.app import App
from cli.console import Console
from models.host_event import HostEvent, HostEventCategory
from models.host_profile import HostProfile
from models.trip import Trip
from models.user import User
from repositories.activity_catalog import ActivityCatalog
from repositories.event_reference_repository import EventReferenceRepository
from repositories.host_earning_repository import HostEarningRepository
from repositories.host_event_repository import HostEventRepository
from repositories.tip_repository import TipRepository
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository
from services.event_reference_service import publish_host_reference
from services.purchase_service import purchase_trip
from services.tip_service import send_tip


TODAY: date = date(2027, 3, 14)
NOW: datetime = datetime(2027, 3, 14, 14, 0)


@dataclass
class TipCliContext:
    """Repositories and domain objects required by one CLI tip test."""

    app: App
    buyer: User
    host: User
    event: HostEvent
    trip: Trip
    references: EventReferenceRepository
    tips: TipRepository
    users: UserRepository
    trips: TripRepository

    def run_trip(self, answers: list[str]) -> str:
        """Run the purchased-trip screen with scripted answers."""
        return self._run(lambda: self.app._trip_screen(self.trip), answers)

    def run_action(self, action: Callable[[], None], answers: list[str]) -> str:
        """Run a single CLI action with scripted answers."""
        return self._run(action, answers)

    def _run(self, action: Callable[[], None], answers: list[str]) -> str:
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

        action()

        assert remaining == [], f"Unused scripted answers: {remaining}"
        return "\n".join(lines)

    def publish_positive_reference(self) -> None:
        publish_host_reference(
            trips=self.trips,
            events=self.app._host_events,
            references=self.references,
            users=self.users,
            trip_id=self.trip.trip_id,
            event_id=self.event.event_id,
            author_id=self.buyer.user_id,
            is_positive=True,
            opinion="An excellent host.",
            now=NOW,
        )

    def send_tip_directly(self, amount: str = "5.00") -> None:
        send_tip(
            trips=self.trips,
            events=self.app._host_events,
            references=self.references,
            tips=self.tips,
            users=self.users,
            trip_id=self.trip.trip_id,
            event_id=self.event.event_id,
            tipper_id=self.buyer.user_id,
            amount=amount,
            now=NOW,
        )


@pytest.fixture
def make_tip_context(
    tmp_path: Path,
    users_repo: UserRepository,
    trips_repo: TripRepository,
    vouchers_repo: VoucherRepository,
    catalog: ActivityCatalog,
) -> Callable[..., TipCliContext]:
    """Build a purchased trip with one independently saved host event."""

    def make(
        event_ends_at: datetime = datetime(2027, 3, 14, 12, 0),
    ) -> TipCliContext:
        host_events = HostEventRepository(str(tmp_path / "host_events"))
        host_earnings = HostEarningRepository(str(tmp_path / "host_earnings"))
        references = EventReferenceRepository(str(tmp_path / "references"))
        tips = TipRepository(str(tmp_path / "tips"))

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
            participant_ids=[guest.user_id],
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
            tips=tips,
        )
        app._user = buyer

        return TipCliContext(
            app=app,
            buyer=buyer,
            host=host,
            event=event,
            trip=trip,
            references=references,
            tips=tips,
            users=users_repo,
            trips=trips_repo,
        )

    return make


def test_a_participant_can_send_a_five_euro_tip_after_a_positive_reference(
    make_tip_context: Callable[..., TipCliContext],
) -> None:
    context = make_tip_context()
    context.publish_positive_reference()

    transcript = context.run_trip([
        "1",  # Select the completed event.
        "2",  # Send a tip; the activity reference is still available too.
        "1",  # Select the first allowed amount: 5 EUR.
        "0",  # Return to the completed events list.
    ])

    saved_tips = context.tips.list_for_tipper(context.buyer.user_id)

    assert len(saved_tips) == 1
    assert saved_tips[0].amount == Decimal("5.00")
    assert saved_tips[0].host_amount == Decimal("4.00")
    assert saved_tips[0].platform_amount == Decimal("1.00")
    assert "Your tip of 5.00 EUR has been sent successfully." in transcript
    assert context.tips.summary_for_host(context.host.user_id) == (1, Decimal("4.00"))


def test_the_cli_does_not_offer_a_tip_without_a_positive_host_reference(
    make_tip_context: Callable[..., TipCliContext],
) -> None:
    context = make_tip_context()

    transcript = context.run_trip([
        "1",  # Select the completed event.
        "0",  # Back out of the reference menu.
        "0",  # Back out of the completed events list.
    ])

    assert "Review the host" in transcript
    assert "Send a tip" not in transcript
    assert context.tips.list_ids() == []


def test_a_tip_cannot_be_offered_twice_for_the_same_occurrence(
    make_tip_context: Callable[..., TipCliContext],
) -> None:
    context = make_tip_context()
    context.publish_positive_reference()
    context.send_tip_directly()

    transcript = context.run_trip([
        "1",  # Select the completed event.
        "0",  # Back out of the reference menu.
        "0",  # Back out of the completed events list.
    ])

    assert "Rate the activity" in transcript
    assert "Send a tip" not in transcript
    assert len(context.tips.list_for_tipper(context.buyer.user_id)) == 1


def test_a_participant_can_view_their_own_tip_history(
    make_tip_context: Callable[..., TipCliContext],
) -> None:
    context = make_tip_context()
    context.publish_positive_reference()
    context.send_tip_directly("10.00")

    transcript = context.run_action(
        context.app._show_my_tips,
        [""],
    )

    assert "--- My tips ---" in transcript
    assert "Historic guided walk" in transcript
    assert "10.00 EUR" in transcript
    assert "Total sent: 10.00 EUR" in transcript


def test_a_host_sees_tip_count_and_host_total_without_tipper_identity(
    make_tip_context: Callable[..., TipCliContext],
) -> None:
    context = make_tip_context()
    context.publish_positive_reference()
    context.send_tip_directly("5.00")

    saved_host = context.users.load(context.host.user_id)
    assert saved_host.host_profile is not None
    context.app._user = saved_host

    transcript = context.run_action(
        lambda: context.app._show_host_profile(saved_host.host_profile),
        [],
    )

    assert "Tips received: 1" in transcript
    assert "Host total: 4.00 EUR" in transcript
    assert "buyer-1" not in transcript
    assert "Bea" not in transcript
