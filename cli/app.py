"""The console application: menus and prompts.

This file only asks and shows. Every rule (validation, prices, points, saving) is in services/
and models/, so a different interface can reuse all of it.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Callable, TypeVar

import config
from cli.console import Console, ConsoleClosedError
from exceptions.errors import (
    ActivityError,
    AuthenticationError,
    CatalogError,
    DiscountError,
    EventReferenceError,
    EventReferenceStorageError,
    HostEarningError,
    HostEarningStorageError,
    HostEventStorageError,
    HostProfileError,
    InvalidInputError,
    ParticipantError,
    PointsError,
    TipError,
    TipStorageError,
    TripError,
    TripStorageError,
    UserStorageError,
    VoucherError,
    VoucherStorageError,
)
from models.activity import Activity, GuideTour, Pubcrawl
from models.activity_reference import ActivityReference
from models.host_earning import HostEarning
from models.host_event import HostEvent, HostEventCategory
from models.host_profile import HostProfile
from models.host_reference import HostReference
from models.trip import Trip, TripStatus
from models.user import USERS_DIR, User
from models.voucher import Voucher
from repositories.activity_catalog import ActivityCatalog
from repositories.event_reference_repository import EventReferenceRepository
from repositories.host_earning_repository import HostEarningRepository
from repositories.host_event_repository import HostEventRepository
from repositories.tip_repository import TipRepository
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository
from services.age_check_service import add_activity_checked
from services.event_reference_service import (
    publish_activity_reference,
    publish_host_reference,
)
from services.host_event_capacity_service import add_participant_with_capacity
from services.host_profile_service import create_host_profile
from services.host_event_service import (
    cancel_host_event_occurrence,
    create_host_event_occurrences,
)
from services.input_parsing import (
    clean_text,
    parse_birth_date,
    parse_iso_date,
    parse_languages,
    parse_local_datetime,
    parse_new_password,
    parse_points,
    parse_trip_start,
)
from services.profile_service import (
    HostProgress,
    create_profile,
    host_progress,
    log_in,
    set_first_password,
)
from services.purchase_service import (
    DiscountLimits,
    PurchaseReceipt,
    discount_limits,
    purchase_and_save,
)
from services.tip_service import send_tip
from services.trip_planning_service import (
    available_activities,
    available_host_events,
    candidate_participants,
    catalog_dates,
    find_trips_of,
    start_trip,
)
from services.trip_service import participant_names
from services.voucher_service import find_voucher, issue_voucher, vouchers_issued_by


# Errors that mean "that did not work, try something else", not "the program is broken"
EXPECTED_ERRORS = (
    ActivityError,
    AuthenticationError,
    CatalogError,
    DiscountError,
    EventReferenceError,
    EventReferenceStorageError,
    HostEarningError,
    HostEarningStorageError,
    HostEventStorageError,
    HostProfileError,
    InvalidInputError,
    ParticipantError,
    PointsError,
    TipError,
    TipStorageError,
    TripError,
    TripStorageError,
    UserStorageError,
    VoucherError,
    VoucherStorageError,
)


T = TypeVar("T")


def _kind(activity: Activity) -> str:
    if isinstance(activity, GuideTour):
        return "guided tour"
    if isinstance(activity, Pubcrawl):
        return f"pub crawl, {config.PUBCRAWL_MIN_AGE}+"
    return "activity"


def _money(amount: object) -> str:
    return f"{amount} EUR"


def _people(count: int) -> str:
    return "1 person" if count == 1 else f"{count} people"


def _activity_line(activity: Activity) -> str:
    return f"{activity.starts_at:%Y-%m-%d %H:%M} | {activity.name} ({_kind(activity)}) | {_money(activity.price)}"


def _trip_destination_label(trip: Trip) -> str:
    """Return the destination with its country when the trip has one."""
    if trip.destination_country is None:
        return trip.destination
    return f"{trip.destination}, {trip.destination_country}"


def _parse_reference_stars(text: str) -> int:
    """Parse a whole-number activity rating from one to five."""
    try:
        stars: int = int(text.strip())
    except ValueError:
        raise InvalidInputError(
            "Stars",
            text,
            "enter a whole number from 1 to 5",
        )

    if not 1 <= stars <= 5:
        raise InvalidInputError(
            "Stars",
            text,
            "enter a whole number from 1 to 5",
        )

    return stars


class App:
    def __init__(
        self,
        console: Console,
        users_directory: str,
        trips: TripRepository,
        vouchers: VoucherRepository,
        catalog: ActivityCatalog,
        today: date,
        *,
        host_events: HostEventRepository | None = None,
        host_earnings: HostEarningRepository | None = None,
        event_references: EventReferenceRepository | None = None,
        now: Callable[[], datetime] | None = None,
        tips: TipRepository | None = None,
    ) -> None:
        self._console: Console = console
        self._users_directory: str = users_directory
        self._users: UserRepository = UserRepository(users_directory)
        self._trips: TripRepository = trips
        self._vouchers: VoucherRepository = vouchers
        self._catalog: ActivityCatalog = catalog
        self._today: date = today  # given from outside, so the application can be tested on any day
        self._host_events: HostEventRepository = (
            host_events
            if host_events is not None
            else HostEventRepository()
        )
        self._host_earnings: HostEarningRepository = (
            host_earnings
            if host_earnings is not None
            else HostEarningRepository()
        )
        self._event_references: EventReferenceRepository = (
            event_references
            if event_references is not None
            else EventReferenceRepository()
        )
        self._tips: TipRepository = (
            tips
            if tips is not None
            else TipRepository()
        )
        self._now: Callable[[], datetime] = (
            now
            if now is not None
            else datetime.now
        )
        self._user: User | None = None

    # --- small helpers ------------------------------------------------------

    def _say(self, text: str = "") -> None:
        self._console.say(text)

    def _menu(self, title: str, labels: list[str], back_label: str = "Back") -> int | None:
        """Show a numbered list. Return the position chosen (from 0), or None for the back option."""
        self._say()
        self._say(f"--- {title} ---")
        for number, label in enumerate(labels, start=1):
            self._say(f"{number}. {label}")
        self._say(f"0. {back_label}")
        while True:
            answer: str = self._console.ask("Choose an option: ")
            if answer == "0":
                return None
            if answer.isdigit() and 1 <= int(answer) <= len(labels):
                return int(answer) - 1
            self._say(f"Please type a number from 0 to {len(labels)}.")

    def _ask_valid(self, prompt: str, convert: Callable[[str], T]) -> T:
        """Ask until the answer is accepted by 'convert', which raises InvalidInputError when it is not."""
        while True:
            try:
                return convert(self._console.ask(prompt))
            except InvalidInputError as error:
                self._say(f"Error: {error}")

    def _wait(self) -> None:
        self._console.ask("Press Enter to continue...")

    def _guarded(self, action: Callable[[], None]) -> None:
        """Run an action and, if the rules reject it, explain why instead of stopping the program."""
        try:
            action()
        except EXPECTED_ERRORS as error:
            self._say(f"Error: {error}")

    def _current_user(self) -> User:
        assert self._user is not None  # the menus below are only reachable after choosing a profile
        return self._user

    def _ask_yes_no(self, prompt: str) -> bool:
        """Ask for an explicit yes/no answer."""
        while True:
            answer: str = self._console.ask(prompt).strip().lower()

            if answer in ("yes", "y"):
                return True

            if answer in ("no", "n"):
                return False

            self._say("Please answer yes or no.")

    # --- start ---------------------------------------------------------------

    def run(self) -> None:
        try:
            self._start_screen()
        except ConsoleClosedError:
            self._say()
            self._say("There is no more input. Goodbye.")

    def _start_screen(self) -> None:
        self._say("=== Travel&Go ===")
        while True:
            choice: int | None = self._menu("Welcome", ["Create a profile", "Choose a profile"], "Exit")
            if choice is None:
                self._say("Goodbye.")
                return
            user: User | None = self._create_profile() if choice == 0 else self._choose_profile()
            if user is None:
                continue
            self._user = user
            if self._main_menu():
                self._say("Goodbye.")
                return

    def _create_profile(self) -> User | None:
        self._say()
        self._say("--- Create a profile ---")
        name: str = self._ask_valid("Name: ", lambda text: clean_text("Name", text))
        surname: str = self._ask_valid("Surname: ", lambda text: clean_text("Surname", text))
        birth_date: date = self._ask_valid("Birth date (YYYY-MM-DD): ", lambda text: parse_birth_date(text, self._today))
        city: str = self._ask_valid("City: ", lambda text: clean_text("City", text))
        country: str = self._ask_valid("Country: ", lambda text: clean_text("Country", text))
        languages: list[str] = self._ask_valid(
            "Languages, separated by commas (for example es, en): ", parse_languages
        )
        password: str = self._ask_new_password()

        profile: User | None = None

        def create() -> None:
            nonlocal profile
            profile = create_profile(self._users, name, surname, birth_date, city, country, languages, password, self._today)

        self._guarded(create)
        if profile is not None:
            self._say(f"Profile created. Welcome, {profile.name}!")
        return profile

    def _choose_profile(self) -> User | None:
        profiles, unreadable = self._users.load_all()
        if unreadable:
            self._say(f"Warning: {len(unreadable)} saved profile file(s) could not be read and are not listed.")
        if not profiles:
            self._say("There are no saved profiles yet. Create one first.")
            return None
        choice: int | None = self._menu(
            "Choose a profile", [f"{p.name} {p.surname} ({p.city})" for p in profiles]
        )
        if choice is None:
            return None
        user: User = profiles[choice]
        if not user.has_password:
            # A profile saved before passwords existed: it has to be protected before it can be used
            self._say("This profile has no password yet. Choose one to protect it.")
            self._guarded(lambda: set_first_password(self._users, user, self._ask_new_password()))
            if not user.has_password:
                return None
            self._say("Password saved.")
        elif not self._ask_password(user):
            return None
        self._say(f"Welcome back, {user.name}!")
        return user

    def _ask_new_password(self) -> str:
        """Ask for a new password twice, until it follows the rules and both times are the same."""
        while True:
            first: str = self._console.ask_secret(f"Password (at least {config.PASSWORD_MIN_LENGTH} characters): ")
            second: str = self._console.ask_secret("Repeat the password: ")
            try:
                return parse_new_password(first, second)
            except InvalidInputError as error:
                self._say(f"Error: {error}")

    def _ask_password(self, user: User) -> bool:
        """Ask for the password of a profile. After too many wrong ones, go back to the start screen."""
        for attempt in range(1, config.MAX_LOGIN_ATTEMPTS + 1):
            try:
                log_in(user, self._console.ask_secret("Password: "))
                return True
            except AuthenticationError:
                left: int = config.MAX_LOGIN_ATTEMPTS - attempt
                self._say("Wrong password." + (f" You have {left} more attempt(s)." if left else ""))
        self._say("Too many wrong passwords. Back to the start screen.")
        return False

    # --- main menu -------------------------------------------------------------

    def _main_menu(self) -> bool:
        """Return True if the person wants to leave the program, False to go back to the profiles."""
        user: User = self._current_user()
        while True:
            choice: int | None = self._menu(
                f"Main menu ({user.name})",
                [
                    "My profile", "Browse the catalogue", "Plan a new trip", "My trips",
                    "Switch profile", "My vouchers", "Host profile", "My tips",
                ],
                "Exit",
            )
            if choice is None:
                return True
            if choice == 4:
                return False
            if choice == 5:
                self._guarded(self._manage_vouchers)
                continue
            if choice == 6:
                self._guarded(self._manage_host_profile)
                continue
            if choice == 7:
                self._guarded(self._show_my_tips)
                continue
            actions: list[Callable[[], None]] = [
                self._show_profile, self._browse_catalogue, self._plan_trip, self._my_trips,
            ]
            self._guarded(actions[choice])

    def _manage_vouchers(self) -> None:
        """Show the voucher options available to the signed-in user."""
        choice: int | None = self._menu("My vouchers", ["View my vouchers", "Create a voucher"])
        if choice is None:
            return
        if choice == 0:
            self._show_my_vouchers()
        else:
            self._issue_voucher()

    def _manage_host_profile(self) -> None:
        """Create or display the host profile and manage its events."""
        user: User = self._current_user()

        self._say()
        self._say("--- Host profile ---")

        profile: HostProfile | None = user.host_profile

        # A user without a host profile must first create one.
        if profile is None:
            progress: HostProgress = host_progress(user)

            self._say(
                f"Host requirements: {progress.trips_purchased} of "
                f"{progress.trips_required} trips, "
                f"{progress.total_paid} of {_money(progress.paid_required)} paid, "
                f"English: {'yes' if progress.speaks_english else 'no'}"
            )

            if not progress.meets_requirements:
                self._say(
                    "You do not yet meet the requirements to become a host."
                )
                self._wait()
                return

            self._say("You meet the requirements to become a host.")

            nickname: str = self._ask_valid(
                "Choose your host nickname: ",
                lambda text: clean_text("Nickname", text),
            )

            profile = create_host_profile(
                self._users,
                user,
                nickname,
            )

            self._say("Host profile created successfully.")
            self._show_host_profile(profile)
            self._wait()
            return

        # Existing host profiles can continue to access their information
        # and existing events even if they lose eligibility.
        self._show_host_profile(profile)
        self._wait()

        while True:
            progress = host_progress(user)

            if not progress.meets_requirements:
                self._say(
                    "Your host eligibility requirements are no longer met. "
                    "You cannot create new events."
                )

            labels: list[str] = []
            actions: list[Callable[[], None]] = []

            if progress.meets_requirements:
                labels.append("Create a host event")
                actions.append(self._create_host_event)

            labels.append("View my host events")
            actions.append(self._show_my_host_events)

            # Existing hosts can always review their independent income ledger,
            # including when they are no longer eligible to create new events.
            labels.append("View my earnings")
            actions.append(self._show_my_host_earnings)

            # Cancelling an occurrence does not require current host eligibility.
            # The cancellation service independently checks ownership and bookings.
            labels.append("Cancel a future host event occurrence")
            actions.append(self._cancel_host_event)

            choice: int | None = self._menu(
                "Host event management",
                labels,
            )

            if choice is None:
                return

            self._guarded(actions[choice])

    def _show_host_profile(self, profile: HostProfile) -> None:
        """Display public host details and a private aggregate of received tips."""
        self._say(f"Public name: {profile.public_name}")
        self._say(f"Nickname: {profile.nickname}")
        self._say(f"Location: {profile.city}, {profile.country}")
        self._say(f"Languages: {', '.join(profile.languages)}")
        self._say(f"Host rating: {profile.stars} stars")
        self._say(
            f"References: {profile.positive_reference_count} positive, "
            f"{profile.negative_reference_count} negative"
        )
        self._show_host_tip_summary()

    def _show_host_tip_summary(self) -> None:
        """Show only the count and host share of tips received by this host."""
        user: User = self._current_user()
        tip_count, host_total = self._tips.summary_for_host(user.user_id)
        self._say(
            f"Tips received: {tip_count} | Host total: {_money(host_total)}"
        )

    def _create_host_event(self) -> None:
        """Collect event information and create its independent occurrences."""
        user: User = self._current_user()

        categories: list[HostEventCategory] = [
            HostEventCategory.GUIDED_CITY_AREA_TOUR,
            HostEventCategory.MUSEUM_TOUR,
            HostEventCategory.NIGHT_PUB_CRAWL,
        ]

        category_labels: list[str] = [
            "Guided city or area tour",
            "Museum tour",
            "Night pub crawl",
        ]

        choice: int | None = self._menu(
            "Choose the event category",
            category_labels,
        )

        if choice is None:
            return

        category: HostEventCategory = categories[choice]

        # Display the applicable category-specific price range.
        price_ranges = {
            HostEventCategory.GUIDED_CITY_AREA_TOUR: (
                config.HOST_EVENT_GUIDED_CITY_AREA_TOUR_MIN_PRICE,
                config.HOST_EVENT_GUIDED_CITY_AREA_TOUR_MAX_PRICE,
            ),
            HostEventCategory.MUSEUM_TOUR: (
                config.HOST_EVENT_MUSEUM_TOUR_MIN_PRICE,
                config.HOST_EVENT_MUSEUM_TOUR_MAX_PRICE,
            ),
            HostEventCategory.NIGHT_PUB_CRAWL: (
                config.HOST_EVENT_NIGHT_PUB_CRAWL_MIN_PRICE,
                config.HOST_EVENT_NIGHT_PUB_CRAWL_MAX_PRICE,
            ),
        }

        minimum_price, maximum_price = price_ranges[category]

        title: str = self._ask_valid(
            "Event title: ",
            lambda text: clean_text("Title", text),
        )

        description: str = self._ask_valid(
            "Event description: ",
            lambda text: clean_text("Description", text),
        )

        location: str = self._ask_valid(
            "Meeting location: ",
            lambda text: clean_text("Location", text),
        )

        starts_at = self._ask_valid(
            "Start date and time (YYYY-MM-DD HH:MM): ",
            lambda text: parse_local_datetime("Start date and time", text),
        )

        ends_at = self._ask_valid(
            "End date and time (YYYY-MM-DD HH:MM): ",
            lambda text: parse_local_datetime("End date and time", text),
        )

        self._say(
            f"Allowed price per person: "
            f"{minimum_price} to {maximum_price} EUR."
        )

        price: str = self._console.ask(
            "Price per person (EUR): "
        ).strip()

        # Weekly recurrence is optional.
        recurrence_end_date: date | None = None

        while True:
            repeat_answer: str = self._console.ask(
                "Repeat this event weekly? (yes/no): "
            ).strip().lower()

            if repeat_answer in ("yes", "y"):
                recurrence_end_date = self._ask_valid(
                    "Repeat until (YYYY-MM-DD): ",
                    lambda text: parse_iso_date(
                        "Recurrence end date",
                        text,
                    ),
                )
                break

            if repeat_answer in ("no", "n"):
                break

            self._say("Please answer yes or no.")

        # The service remains the authority for eligibility, price,
        # dates, recurrence and frozen host-profile location.
        occurrences: list[HostEvent] = create_host_event_occurrences(
            events=self._host_events,
            host=user,
            title=title,
            description=description,
            location=location,
            category=category,
            price=price,
            starts_at=starts_at,
            ends_at=ends_at,
            recurrence_end_date=recurrence_end_date,
        )

        occurrence_word: str = (
            "occurrence" if len(occurrences) == 1 else "occurrences"
        )

        self._say(
            f"Successfully created {len(occurrences)} host event "
            f"{occurrence_word}."
        )

        for event in occurrences:
            self._say(
                f"{event.starts_at:%Y-%m-%d %H:%M} | "
                f"{event.title} | "
                f"{event.location} | "
                f"{_money(event.price)}"
            )

        self._wait()

    def _show_my_host_events(self) -> None:
        """Display all saved event occurrences belonging to the current host."""
        user: User = self._current_user()

        events, unreadable = self._host_events.load_all()

        my_events: list[HostEvent] = sorted(
            [
                event
                for event in events
                if event.host_id == user.user_id
            ],
            key=lambda event: event.starts_at,
        )

        self._say()
        self._say("--- My host events ---")

        if unreadable:
            self._say(
                f"Warning: {len(unreadable)} saved host event file(s) "
                "could not be read."
            )

        if not my_events:
            self._say("You have not created any host events yet.")
        else:
            for number, event in enumerate(my_events, start=1):
                category_name: str = event.category.value.replace("_", " ")

                self._say(
                    f"{number}. {event.title} | {category_name}"
                )
                self._say(
                    f"   Date: {event.starts_at:%Y-%m-%d}"
                )
                self._say(
                    f"   Time: {event.starts_at:%H:%M} - "
                    f"{event.ends_at:%H:%M}"
                )
                self._say(
                    f"   Location: {event.location}"
                )
                self._say(
                    f"   Price: {_money(event.price)} | "
                    f"Capacity: {event.capacity}"
                )
                if event.is_cancelled:
                    status: str = (
                        f"Cancelled on {event.cancelled_at:%Y-%m-%d %H:%M}"
                    )
                elif event.ends_at <= self._now():
                    status = "Completed"
                else:
                    status = "Upcoming"
                self._say(f"   Status: {status}")

        self._wait()

    def _cancel_host_event(self) -> None:
        """Cancel one future occurrence that has no confirmed bookings."""
        user: User = self._current_user()
        now: datetime = self._now()
        events, unreadable = self._host_events.load_all()

        cancellable_events: list[HostEvent] = sorted(
            [
                event
                for event in events
                if event.host_id == user.user_id
                and not event.is_cancelled
                and event.starts_at > now
            ],
            key=lambda event: event.starts_at,
        )

        self._say()
        self._say("--- Cancel a future host event occurrence ---")

        if unreadable:
            self._say(
                f"Warning: {len(unreadable)} saved host event file(s) "
                "could not be read."
            )

        if not cancellable_events:
            self._say("You have no future host event occurrences available to cancel.")
            self._wait()
            return

        labels: list[str] = [
            (
                f"{event.starts_at:%Y-%m-%d %H:%M} | "
                f"{event.title} | {event.city}, {event.country}"
            )
            for event in cancellable_events
        ]

        choice: int | None = self._menu(
            "Choose an occurrence to cancel",
            labels,
        )

        if choice is None:
            return

        selected_event: HostEvent = cancellable_events[choice]
        confirmed: bool = self._ask_yes_no(
            f"Cancel '{selected_event.title}' on "
            f"{selected_event.starts_at:%Y-%m-%d %H:%M}? (yes/no): "
        )

        if not confirmed:
            self._say("Cancellation aborted.")
            return

        cancelled_event: HostEvent = cancel_host_event_occurrence(
            events=self._host_events,
            trips=self._trips,
            host=user,
            event_id=selected_event.event_id,
            now=now,
        )

        self._say(
            f"Host event occurrence '{cancelled_event.title}' "
            "has been cancelled."
        )
        self._wait()

    def _show_my_host_earnings(self) -> None:
        """Display pending and available income from the host's event ledger."""
        user: User = self._current_user()
        now: datetime = self._now()

        all_earnings, unreadable = self._host_earnings.load_all()
        my_earnings: list[HostEarning] = sorted(
            [
                earning
                for earning in all_earnings
                if earning.host_id == user.user_id
            ],
            key=lambda earning: (earning.event_ends_at, earning.recorded_on),
        )

        events, unreadable_events = self._host_events.load_all()
        event_titles: dict[str, str] = {
            event.event_id: event.title
            for event in events
        }

        pending: list[HostEarning] = [
            earning
            for earning in my_earnings
            if not earning.is_available_to_collect(now)
        ]
        available: list[HostEarning] = [
            earning
            for earning in my_earnings
            if earning.is_available_to_collect(now)
        ]

        pending_total: Decimal = sum(
            (earning.amount for earning in pending),
            Decimal("0.00"),
        )
        available_total: Decimal = sum(
            (earning.amount for earning in available),
            Decimal("0.00"),
        )
        total_earned: Decimal = pending_total + available_total

        self._say()
        self._say("--- My host earnings ---")

        if unreadable:
            self._say(
                f"Warning: {len(unreadable)} host earning record(s) "
                "could not be read."
            )

        if unreadable_events:
            self._say(
                f"Warning: {len(unreadable_events)} host event file(s) "
                "could not be read; some event titles may be unavailable."
            )

        if not my_earnings:
            self._say("You do not have any recorded host earnings yet.")
        else:
            self._say(f"Pending earnings: {_money(pending_total)}")
            self._say(f"Available to collect: {_money(available_total)}")
            self._say(f"Total host earnings: {_money(total_earned)}")

            self._say("Pending event earnings:")
            if not pending:
                self._say("  None")
            else:
                for earning in pending:
                    title: str = event_titles.get(
                        earning.event_id,
                        "Host event",
                    )
                    self._say(
                        f"  {title} | Ends: "
                        f"{earning.event_ends_at:%Y-%m-%d %H:%M} | "
                        f"Participants: {earning.participant_count} | "
                        f"Amount: {_money(earning.amount)}"
                    )

            self._say("Available event earnings:")
            if not available:
                self._say("  None")
            else:
                for earning in available:
                    title = event_titles.get(
                        earning.event_id,
                        "Host event",
                    )
                    self._say(
                        f"  {title} | Ended: "
                        f"{earning.event_ends_at:%Y-%m-%d %H:%M} | "
                        f"Participants: {earning.participant_count} | "
                        f"Amount: {_money(earning.amount)}"
                    )

        self._wait()

    def _show_my_vouchers(self) -> None:
        """List vouchers issued by the signed-in user, including their current status."""
        user: User = self._current_user()
        vouchers, unreadable = vouchers_issued_by(user.user_id, self._vouchers)
        self._say()
        self._say("--- My vouchers ---")
        if unreadable:
            self._say(f"Warning: {len(unreadable)} saved voucher file(s) could not be read.")
        if not vouchers:
            self._say("You have not issued any vouchers yet.")
        else:
            for voucher in vouchers:
                status: str = voucher.status(self._today).value
                self._say(
                    f"{voucher.code} | {_money(voucher.value)} | "
                    f"Expires: {voucher.expires_on} | Status: {status}"
                )
        self._wait()

    def _issue_voucher(self) -> None:
        """Turn the configured number of travel points into a voucher."""
        user: User = self._current_user()
        voucher = issue_voucher(user, self._today, self._vouchers, self._users)
        self._say(f"Voucher created: {voucher.code}.")
        self._say(f"Value: {_money(voucher.value)} | Valid until: {voucher.expires_on}.")
        self._say(f"Travel points remaining: {user.travel_points}.")

    def _show_my_tips(self) -> None:
        """Display only the signed-in participant's own tip history."""
        user: User = self._current_user()
        tips = sorted(
            self._tips.list_for_tipper(user.user_id),
            key=lambda tip: (tip.published_at, tip.tip_id),
            reverse=True,
        )
        events, _ = self._host_events.load_all()
        event_titles: dict[str, str] = {
            event.event_id: event.title
            for event in events
        }

        self._say()
        self._say("--- My tips ---")

        if not tips:
            self._say("You have not sent any tips yet.")
        else:
            total_sent: Decimal = sum(
                (tip.amount for tip in tips),
                Decimal("0.00"),
            )

            for tip in tips:
                title: str = event_titles.get(tip.event_id, "Host event")
                self._say(
                    f"{tip.published_at:%Y-%m-%d %H:%M} | "
                    f"{title} | {_money(tip.amount)}"
                )

            self._say(f"Total sent: {_money(total_sent)}")

        self._wait()

    def _show_profile(self) -> None:
        user: User = self._current_user()
        progress: HostProgress = host_progress(user)
        self._say()
        self._say("--- My profile ---")
        self._say(f"Name: {user.name} {user.surname}")
        self._say(f"City: {user.city}, {user.country}")
        self._say(f"Languages: {', '.join(user.languages)}")
        self._say(f"Registered on: {user.registered_on}")
        self._say(f"Travel points: {user.travel_points}")
        self._say(f"Trips purchased: {user.trips_purchased}")
        self._say(f"Total paid: {_money(user.total_paid)}")
        self._say(
            f"Host requirements: {progress.trips_purchased} of {progress.trips_required} trips, "
            f"{progress.total_paid} of {_money(progress.paid_required)} paid, "
            f"English: {'yes' if progress.speaks_english else 'no'}"
        )
        if user.host_profile is not None:
            self._say("You already have a host profile.")
        elif progress.meets_requirements:
            self._say(
                "You meet the requirements to become a host. "
                "Choose 'Host profile' from the main menu to create your profile."
            )
        self._wait()

    def _browse_catalogue(self) -> None:
        cities: list[str] = self._catalog.cities()
        choice: int | None = self._menu("Catalogue: choose a city", cities)
        if choice is None:
            return
        city: str = cities[choice]
        self._say()
        self._say(f"--- Activities in {city} ---")
        for activity in sorted(self._catalog.by_city(city), key=lambda a: a.starts_at):
            self._say(_activity_line(activity))
        self._wait()

    # --- trips ---------------------------------------------------------------------

    def _plan_trip(self) -> None:
        cities: list[str] = self._catalog.cities()
        choice: int | None = self._menu("Plan a trip: choose the destination", cities)
        if choice is None:
            return
        destination: str = cities[choice]
        dates: tuple[date, date] | None = catalog_dates(self._catalog, destination)
        if dates is not None:
            self._say(f"There are activities in {destination} from {dates[0]} to {dates[1]}.")

        trip: Trip | None = None
        while trip is None:
            start_text: str = self._console.ask("Start date (YYYY-MM-DD, empty to cancel): ")
            if not start_text:
                return
            end_text: str = self._console.ask("End date (YYYY-MM-DD): ")
            try:
                start: date = parse_trip_start(start_text, self._today)
                end: date = parse_iso_date("End date", end_text)

                # Validate the date range before asking for the optional country.
                # An invalid range must retry the dates without consuming another answer.
                Trip(
                    self._current_user().user_id,
                    destination,
                    start,
                    end,
                    [],
                )

                country_text: str = self._console.ask(
                    "Destination country (optional; leave blank if unknown): "
                )
                destination_country: str | None = country_text.strip() or None
                trip = start_trip(
                    self._current_user(),
                    destination,
                    start,
                    end,
                    self._trips,
                    destination_country=destination_country,
                )
            except EXPECTED_ERRORS as error:
                self._say(f"Error: {error}")
        self._say(f"Draft trip to {destination} created and saved.")
        self._trip_screen(trip)

    def _my_trips(self) -> None:
        user: User = self._current_user()
        while True:
            trips, unreadable = find_trips_of(user.user_id, self._trips)
            if unreadable:
                self._say(f"Warning: {len(unreadable)} saved trip file(s) could not be read and are not listed.")
            if not trips:
                self._say("You have no trips yet. Plan one from the main menu.")
                return
            labels: list[str] = [
                f"{_trip_destination_label(t)} | {t.start_date} to {t.end_date} | {t.status.value}"
                f"{' | owner' if t.owner_id == user.user_id else ''}"
                for t in trips
            ]
            choice: int | None = self._menu("My trips", labels)
            if choice is None:
                return
            self._trip_screen(trips[choice])

    def _show_trip(self, trip: Trip) -> None:
        names: list[str] = participant_names(trip, self._users_directory)
        self._say()
        self._say(
            f"--- Trip to {_trip_destination_label(trip)} "
            f"({trip.status.value}) ---"
        )
        self._say(f"Dates: {trip.start_date} to {trip.end_date}")
        self._say(f"Owner: {names[0]}")
        self._say(f"Participants: {', '.join(names)}")
        if trip.activities:
            self._say("Activities:")
            for number, activity in enumerate(trip.activities, start=1):
                self._say(f"  {number}. {_activity_line(activity)}")
        else:
            self._say("Activities: none yet")
        self._say(
            f"Price per person: {_money(trip.price_per_person())} | "
            f"Total for {_people(len(trip.participant_ids))}: {_money(trip.total_price())}"
        )
        if trip.amount_paid is not None:
            self._say(f"Amount paid: {_money(trip.amount_paid)}")

    def _reference_actions_for_event(
        self,
        event: HostEvent,
        author_id: str,
    ) -> list[str]:
        """Return reference and tip actions still available for this participant."""
        references = self._event_references.list_for_event(event.event_id)

        activity_already_published: bool = any(
            isinstance(reference, ActivityReference)
            and reference.author_id == author_id
            for reference in references
        )

        host_references = [
            reference
            for reference in references
            if isinstance(reference, HostReference)
            and reference.author_id == author_id
        ]
        host_already_published: bool = bool(host_references)
        positive_host_reference_exists: bool = any(
            reference.is_positive
            for reference in host_references
        )

        actions: list[str] = []

        if not activity_already_published:
            actions.append("Rate the activity")

        if not host_already_published:
            actions.append("Review the host")

        # A tip is available only after this participant has published a
        # positive host reference, and only once for this event occurrence.
        if positive_host_reference_exists:
            existing_tips = self._tips.list_for_tipper(author_id)
            already_tipped: bool = any(
                tip.event_id == event.event_id
                for tip in existing_tips
            )
            if not already_tipped:
                actions.append("Send a tip")

        return actions

    def _reviewable_host_events(self, trip: Trip) -> list[HostEvent]:
        """Find finished host events in a purchased trip that still need a reference or tip."""
        user: User = self._current_user()
        now: datetime = self._now()

        # A trip contains a snapshot of its activities. Only offer references for
        # occurrences that still exist in the independent host-event repository.
        saved_events, _ = self._host_events.load_all()
        saved_event_ids: set[str] = {
            event.event_id
            for event in saved_events
        }

        reviewable: list[HostEvent] = []

        for activity in trip.activities:
            if not isinstance(activity, HostEvent):
                continue

            if activity.event_id not in saved_event_ids:
                continue

            if activity.host_id == user.user_id:
                continue

            if activity.ends_at > now:
                continue

            if self._reference_actions_for_event(activity, user.user_id):
                reviewable.append(activity)

        return sorted(
            reviewable,
            key=lambda event: (event.ends_at, event.title.casefold()),
        )

    def _manage_event_references(
        self,
        trip: Trip,
        event: HostEvent,
    ) -> None:
        """Offer reference types and tips that remain available for one occurrence."""
        user: User = self._current_user()

        actions: list[str] = self._reference_actions_for_event(
            event,
            user.user_id,
        )

        if not actions:
            self._say("There are no more actions available for this event.")
            return

        choice: int | None = self._menu(
            f"References and tips for {event.title}",
            actions,
        )

        if choice is None:
            return

        selected_action = actions[choice]

        if selected_action == "Rate the activity":
            self._guarded(
                lambda: self._publish_activity_reference(trip, event)
            )
        elif selected_action == "Review the host":
            self._guarded(
                lambda: self._publish_host_reference(trip, event)
            )
        else:
            self._guarded(
                lambda: self._send_tip_for_event(trip, event)
            )

    def _publish_activity_reference(
        self,
        trip: Trip,
        event: HostEvent,
    ) -> None:
        """Collect and publish the participant's activity rating."""
        user: User = self._current_user()

        stars: int = self._ask_valid(
            "Activity rating (1-5 stars): ",
            _parse_reference_stars,
        )

        opinion: str = self._ask_valid(
            "Your opinion about the activity: ",
            lambda text: clean_text("Opinion", text),
        )

        publish_activity_reference(
            trips=self._trips,
            events=self._host_events,
            references=self._event_references,
            trip_id=trip.trip_id,
            event_id=event.event_id,
            author_id=user.user_id,
            stars=stars,
            opinion=opinion,
            now=self._now(),
        )

        self._say("Your activity reference has been published.")

    def _publish_host_reference(
        self,
        trip: Trip,
        event: HostEvent,
    ) -> None:
        """Collect and publish the participant's positive or negative host reference."""
        user: User = self._current_user()

        is_positive: bool = self._ask_yes_no(
            "Was your experience with the host positive? (yes/no): "
        )

        opinion: str = self._ask_valid(
            "Your opinion about the host: ",
            lambda text: clean_text("Opinion", text),
        )

        publish_host_reference(
            trips=self._trips,
            events=self._host_events,
            references=self._event_references,
            users=self._users,
            trip_id=trip.trip_id,
            event_id=event.event_id,
            author_id=user.user_id,
            is_positive=is_positive,
            opinion=opinion,
            now=self._now(),
        )

        self._say("Your host reference has been published.")

    def _send_tip_for_event(
        self,
        trip: Trip,
        event: HostEvent,
    ) -> None:
        """Collect an allowed tip amount and send the tip through the service."""
        allowed_amounts = config.HOST_TIP_ALLOWED_AMOUNTS
        labels: list[str] = [
            f"{amount} EUR"
            for amount in allowed_amounts
        ]

        choice: int | None = self._menu(
            "Choose a tip amount",
            labels,
        )

        if choice is None:
            return

        amount = allowed_amounts[choice]
        user: User = self._current_user()

        tip = send_tip(
            trips=self._trips,
            events=self._host_events,
            references=self._event_references,
            tips=self._tips,
            users=self._users,
            trip_id=trip.trip_id,
            event_id=event.event_id,
            tipper_id=user.user_id,
            amount=amount,
            now=self._now(),
        )

        self._say(
            f"Your tip of {_money(tip.amount)} has been sent successfully."
        )

    def _trip_screen(self, trip: Trip) -> None:
        """Display a trip and offer the actions available to its participants."""
        user: User = self._current_user()

        while True:
            self._show_trip(trip)

            if trip.status is TripStatus.PURCHASED:
                self._say("This trip is purchased and cannot be changed.")

                reviewable_events: list[HostEvent] = self._reviewable_host_events(trip)

                if not reviewable_events:
                    self._say(
                        "There are no completed host events with pending references or tips right now."
                    )
                    self._wait()
                    return

                labels: list[str] = [
                    (
                        f"{event.ends_at:%Y-%m-%d %H:%M} | "
                        f"{event.title} | {event.city}"
                    )
                    for event in reviewable_events
                ]

                choice: int | None = self._menu(
                    "Completed host events",
                    labels,
                    "Back to my trips",
                )

                if choice is None:
                    return

                self._manage_event_references(
                    trip,
                    reviewable_events[choice],
                )

                # Refresh references and tip eligibility after every action.
                continue

            labels: list[str] = [
                "Add an activity",
                "Remove an activity",
                "Add a participant",
                "Remove a participant",
            ]

            handlers: list[Callable[[Trip], None]] = [
                self._add_activity,
                self._remove_activity,
                self._add_participant,
                self._remove_participant,
            ]

            # Only the owner can purchase the trip.
            # Keep this option in position 5 to preserve existing menu scripts.
            if trip.owner_id == user.user_id:
                labels.append("Purchase this trip")
                handlers.append(self._purchase)

            # All participants can access this option, although only activities
            # hosted by someone outside the trip will be available.
            labels.append("Add a host event")
            handlers.append(self._add_host_event)

            choice = self._menu(
                "What do you want to do?",
                labels,
            )

            if choice is None:
                return

            selected_action: Callable[[Trip], None] = handlers[choice]

            self._guarded(
                lambda: selected_action(trip)
            )

    def _add_activity(self, trip: Trip) -> None:
        options: list[Activity] = available_activities(trip, self._catalog)
        if not options:
            self._say("There are no more catalogue activities in this city for these dates.")
            return
        choice: int | None = self._menu("Add an activity", [_activity_line(a) for a in options])
        if choice is None:
            return
        add_activity_checked(trip, options[choice], self._users)
        self._trips.save(trip)
        self._say(f"Added: {options[choice].name}.")

    def _add_host_event(self, trip: Trip) -> None:
        """Display available host events and add the selected occurrence to a trip."""

        options: list[HostEvent] = available_host_events(
            trip,
            self._host_events,
        )

        if not options:
            self._say(
                "There are no saved host events available "
                "in this city for these dates."
            )
            return

        labels: list[str] = []

        for event in options:
            category_name: str = event.category.value.replace("_", " ")

            label: str = (
                f"{event.starts_at:%Y-%m-%d %H:%M} | "
                f"{event.title} ({category_name}) | "
                f"{event.city}, {event.country} | "
                f"{event.location} | "
                f"{_money(event.price)}"
            )

            labels.append(label)

        choice: int | None = self._menu(
            "Add a host event",
            labels,
        )

        if choice is None:
            return

        selected_event: HostEvent = options[choice]

        add_activity_checked(
            trip,
            selected_event,
            self._users,
        )

        self._trips.save(trip)

        self._say(
            f"Added host event: {selected_event.title}."
        )

    def _remove_activity(self, trip: Trip) -> None:
        activities: list[Activity] = trip.activities
        if not activities:
            self._say("The trip has no activities to remove.")
            return
        choice: int | None = self._menu("Remove an activity", [_activity_line(a) for a in activities])
        if choice is None:
            return
        trip.remove_activity(activities[choice])
        self._trips.save(trip)
        self._say(f"Removed: {activities[choice].name}.")

    def _add_participant(self, trip: Trip) -> None:
        profiles, _ = self._users.load_all()
        candidates: list[User] = candidate_participants(trip, profiles)
        if not candidates:
            self._say("There are no other saved profiles to add. Create more profiles first.")
            return
        choice: int | None = self._menu(
            "Add a participant", [f"{p.name} {p.surname} ({p.city})" for p in candidates]
        )
        if choice is None:
            return

        add_participant_with_capacity(
            trip,
            candidates[choice],
            self._trips,
            self._host_events,
        )

        self._trips.save(trip)
        self._say(f"Added: {candidates[choice].name} {candidates[choice].surname}.")

    def _remove_participant(self, trip: Trip) -> None:
        removable: list[str] = [user_id for user_id in trip.participant_ids if user_id != trip.owner_id]
        if not removable:
            self._say("Only the owner is on this trip, and the owner cannot be removed.")
            return
        names: list[str] = participant_names(trip, self._users_directory)
        labels: dict[str, str] = dict(zip(trip.participant_ids, names))
        choice: int | None = self._menu("Remove a participant", [labels[user_id] for user_id in removable])
        if choice is None:
            return
        trip.remove_participant(removable[choice])
        self._trips.save(trip)
        self._say(f"Removed: {labels[removable[choice]]}.")

    def _purchase(self, trip: Trip) -> None:
        """Offer the buyer the discounts they can use, then confirm and save the purchase."""
        user: User = self._current_user()
        if not trip.activities:
            self._say("Add at least one activity before purchasing the trip.")
            return

        voucher: Voucher | None = None
        # A voucher can only be used by a new user. There is no reason to ask for a
        # code when the repository contains no vouchers at all.
        if user.is_new_user(self._today) and self._vouchers.list_codes():
            typed_code: str = self._console.ask("Voucher code (press Enter to skip): ")
            if typed_code.strip():
                voucher = find_voucher(typed_code, self._vouchers)
                voucher.check_redeemable_by(user.user_id, self._today)

        # The service calculates the shared discount limit. The console only displays
        # that result and collects a number; purchase_and_save remains the final authority.
        limits: DiscountLimits = discount_limits(trip, user, voucher)
        points_to_use: int = 0
        if limits.usable_points > 0:
            self._say(
                f"You have {user.travel_points} travel points. "
                f"You can use up to {limits.usable_points} on this trip."
            )
            while True:
                typed_points: str = self._console.ask(
                    f"Travel points to use (0 to {limits.usable_points}, Enter for 0): "
                )
                if not typed_points.strip():
                    break
                try:
                    points_to_use = parse_points(typed_points)
                except InvalidInputError as error:
                    self._say(f"Error: {error}")
                    continue
                if points_to_use <= limits.usable_points:
                    break
                self._say(f"Error: you can use at most {limits.usable_points} points on this trip.")

        points_discount = points_to_use * config.POINT_VALUE
        amount_to_pay = limits.amount_to_pay(points_to_use)
        self._say(f"Trip price: {_money(limits.price)}")
        self._say(f"Voucher discount: {_money(limits.voucher_discount)}")
        self._say(f"Points discount: {_money(points_discount)} ({points_to_use} points)")
        self._say(f"Amount to pay: {_money(amount_to_pay)}")

        answer: str = self._console.ask(
            f"Confirm the payment (simulated) of {_money(amount_to_pay)}? (yes/no): "
        )
        if answer.lower() not in ("y", "yes"):
            self._say("Purchase cancelled.")
            return

        receipt: PurchaseReceipt = purchase_and_save(
            trip,
            user,
            self._trips,
            self._users,
            self._vouchers,
            self._today,
            points_to_use,
            voucher,
            host_events=self._host_events,
            host_earnings=self._host_earnings,
        )

        self._say(f"Trip purchased. Paid: {_money(receipt.amount_paid)}. Travel points earned: {receipt.points_earned}.")
        if voucher is not None and receipt.voucher_discount > 0:
            self._say(f"Voucher redeemed: {voucher.code} ({_money(receipt.voucher_discount)} discount).")
        if receipt.points_redeemed > 0:
            self._say(
                f"Travel points used: {receipt.points_redeemed} "
                f"({_money(receipt.points_discount)} discount)."
            )
        if receipt.points_earned == 0:
            self._say(f"(Trips under {_money(config.MIN_TRIP_PRICE_FOR_POINTS)} do not earn points.)")


def main() -> None:
    """Start the application with the real keyboard, screen and data folders."""
    console: Console = Console()
    try:
        catalog: ActivityCatalog = ActivityCatalog.load()
    except FileNotFoundError:
        console.say("The activity catalogue was not found. Run the application from the project folder.")
        return
    app: App = App(console, USERS_DIR, TripRepository(), VoucherRepository(), catalog, date.today())
    try:
        app.run()
    except KeyboardInterrupt:
        console.say("\nGoodbye.")
    except OSError as error:
        console.say(f"\nThe data files could not be read or written: {error}")
