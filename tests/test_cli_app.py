"""Tests that run the whole console application with a script of typed answers.

Menu numbers used in the scripts:
  start screen:  1 create a profile, 2 choose a profile, 0 exit
  main menu:     1 my profile, 2 catalogue, 3 plan a trip, 4 my trips, 5 switch profile, 0 exit
  trip menu:     1 add an activity, 2 remove an activity, 3 add a participant, 4 remove a participant,
                 5 purchase (owner only), 6 add a host event (5 for non-owners), 0 back
  cities:        1 La Valleta, 2 Lisbon, 3 Rome
"""
import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Callable

import pytest

import cli.app
from cli.app import App
from cli.console import Console
from exceptions.errors import PasswordAlreadySetError, TripLockedError, TripStorageError
from models.activity import GuideTour
from models.host_event import HostEvent, HostEventCategory
from models.trip import Trip, TripStatus
from models.user import User
from repositories.activity_catalog import ActivityCatalog
from repositories.host_earning_repository import HostEarningRepository
from repositories.host_event_repository import HostEventRepository
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository
from repositories.voucher_repository import VoucherRepository
from services.host_profile_service import create_host_profile


PASSWORD: str = "pass-1234"
CREATE_ANA: list = ["1", "Ana", "Lopez", "2000-03-10", "Murcia", "Spain", "es, en", PASSWORD, PASSWORD]


def login(number: int = 1) -> list:
    """Choose the profile in that position of the list and type its password."""
    return ["2", str(number), PASSWORD]


START: date = date(2027, 3, 12)
END: date = date(2027, 3, 16)
TODAY: date = date(2026, 11, 30)


class Session:
    """The result of running the application with a script of answers."""

    def __init__(self, transcript: str, unused_answers: list) -> None:
        self.transcript: str = transcript
        self.unused_answers: list = unused_answers


# run_app(answers, today=..., custom_catalog=...) runs the application and returns a Session
RunApp = Callable[..., Session]

# add_profile(name, surname=..., birth_date=..., ...) saves a profile and returns it
AddProfile = Callable[..., User]


@pytest.fixture
def add_profile(users_repo: UserRepository) -> AddProfile:
    """Save a profile before a test starts, so that it can be chosen or added to a trip.

    By default the profile registered months before the day of the tests, so it is not a new user,
    and its password is PASSWORD. Use password=None to save a profile from before passwords existed.
    """
    def add(name: str, surname: str = "Test", birth_date: date = date(1990, 1, 3), city: str = "Madrid",
            languages: list | None = None, registered_on: date = date(2026, 6, 1),
            user_id: str | None = None, password: str | None = PASSWORD) -> User:
        user: User = User(name, surname, birth_date, city, "Spain", languages or ["es", "en"],
                          user_id=user_id, registered_on=registered_on, password=password)
        users_repo.save(user)
        return user
    return add


@pytest.fixture
def host_events_repo(tmp_path: Path) -> HostEventRepository:
    """Provide an isolated repository for host event occurrences."""
    directory: str = str(tmp_path / "host_events")
    return HostEventRepository(directory)


@pytest.fixture
def host_earnings_repo(tmp_path: Path) -> HostEarningRepository:
    """Provide an isolated repository for host earning records."""
    directory: str = str(tmp_path / "host_earnings")
    return HostEarningRepository(directory)


@pytest.fixture
def run_app(
    users_repo: UserRepository,
    trips_repo: TripRepository,
    vouchers_repo: VoucherRepository,
    catalog: ActivityCatalog,
    host_events_repo: HostEventRepository,
    host_earnings_repo: HostEarningRepository,
) -> RunApp:
    """Run the application typing the given answers, and return what was shown on screen."""

    def run(
        answers: list,
        today: date = TODAY,
        custom_catalog: ActivityCatalog | None = None,
    ) -> Session:
        lines: list = []
        remaining: list = list(answers)

        def fake_input(prompt: str) -> str:
            if not remaining:
                lines.append(prompt)
                raise EOFError
            answer: str = remaining.pop(0)
            lines.append(prompt + answer)
            return answer

        def fake_secret(prompt: str) -> str:
            if not remaining:
                lines.append(prompt)
                raise EOFError
            lines.append(prompt + "<hidden>")
            return remaining.pop(0)

        app: App = App(
            Console(fake_input, lines.append, fake_secret),
            users_repo.directory,
            trips_repo,
            vouchers_repo,
            custom_catalog or catalog,
            today,
            host_events=host_events_repo,
            host_earnings=host_earnings_repo,
        )

        app.run()
        return Session("\n".join(lines), remaining)

    return run


def count(text: str, fragment: str) -> int:
    return text.count(fragment)


def menu_block(transcript: str, title: str) -> str:
    """The text of one menu: from its title to the first question asked after it."""
    return transcript.split(f"--- {title} ---")[1].split("Choose an option:")[0]


# --- the start screen -----------------------------------------------------

def test_the_application_can_be_left_from_the_start_screen(run_app: RunApp) -> None:
    session = run_app(["0"])
    assert "=== Travel&Go ===" in session.transcript
    assert session.transcript.endswith("Goodbye.")
    assert session.unused_answers == []


def test_wrong_menu_answers_are_asked_again(run_app: RunApp) -> None:
    session = run_app(["x", "9", "-1", "", "1.5", "0"])
    assert count(session.transcript, "Please type a number from 0 to 2.") == 5
    assert session.unused_answers == []


def test_choosing_a_profile_when_there_are_none_explains_it(run_app: RunApp) -> None:
    session = run_app(["2", "0"])
    assert "There are no saved profiles yet. Create one first." in session.transcript
    assert session.unused_answers == []


def test_when_the_input_ends_the_application_says_goodbye_without_failing(run_app: RunApp, users_repo: UserRepository) -> None:
    session = run_app(["1", "Ana"])
    assert "There is no more input. Goodbye." in session.transcript
    assert users_repo.list_ids() == []


# --- creating a profile ---------------------------------------------------

def test_a_profile_is_created_saved_and_logged_in(run_app: RunApp, users_repo: UserRepository) -> None:
    session = run_app(CREATE_ANA + ["0"])

    users, _ = users_repo.load_all()
    assert len(users) == 1
    ana: User = users[0]
    assert (ana.name, ana.surname, ana.city, ana.country) == ("Ana", "Lopez", "Murcia", "Spain")
    assert ana.birth_date == date(2000, 3, 10)
    assert ana.languages == ["es", "en"]
    assert ana.registered_on == date(2026, 11, 30)
    assert "Profile created. Welcome, Ana!" in session.transcript
    assert "--- Main menu (Ana) ---" in session.transcript
    assert session.unused_answers == []


def test_every_wrong_value_is_explained_and_asked_again(run_app: RunApp, users_repo: UserRepository) -> None:
    session = run_app([
        "1",
        "", "Ana",
        "Lopez",
        "someday", "2030-01-01", "2000-03-10",
        "Murcia",
        "", "Spain",
        "", ",", "es",
        "short", "short",
        "pass-1234", "pass-4321",
        "", "",
        PASSWORD, PASSWORD,
        "0",
    ])

    assert "Error: Name: it cannot be empty." in session.transcript
    assert "Error: Birth date: 'someday' is not a date, write it as YYYY-MM-DD." in session.transcript
    assert "Error: Birth date: it must be in the past." in session.transcript
    assert "Error: Country: it cannot be empty." in session.transcript
    assert count(session.transcript, "Error: Languages: write at least one") == 2
    assert "Error: Password: it must have at least 8 characters." in session.transcript
    assert "Error: Password: the two passwords are not the same." in session.transcript
    assert count(session.transcript, "Error: Password:") == 3
    assert [u.languages for u in users_repo.load_all()[0]] == [["es"]]
    assert users_repo.load_all()[0][0].check_password(PASSWORD)
    assert session.unused_answers == []


def test_accents_in_a_name_are_kept(run_app: RunApp, users_repo: UserRepository) -> None:
    session = run_app(["1", "Mar\u00eda", "Mu\u00f1oz", "2000-03-10", "M\u00e1laga", "Spain", "es", PASSWORD, PASSWORD, "1", "", "0"])
    assert "Name: Mar\u00eda Mu\u00f1oz" in session.transcript
    assert users_repo.load_all()[0][0].city == "M\u00e1laga"


# --- choosing a profile and logging in ------------------------------------

def test_a_saved_profile_can_be_chosen(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app([*login(1), "0"])
    assert "1. Ana Test (Madrid)" in session.transcript
    assert "Welcome back, Ana!" in session.transcript
    assert session.unused_answers == []


def test_the_profiles_are_listed_by_name(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Luis")
    add_profile("Ana")
    session = run_app(["2", "0", "0"])
    assert session.transcript.index("1. Ana Test") < session.transcript.index("2. Luis Test")


def test_there_are_no_birthday_greetings_or_points(run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository) -> None:
    ana: User = add_profile("Ana", birth_date=date(2000, 11, 30), registered_on=date(2026, 1, 1))
    session = run_app([*login(1), "0"])
    assert "birthday" not in session.transcript.lower()
    assert users_repo.load(ana.user_id).travel_points == 0


def test_a_damaged_profile_file_is_reported_but_the_others_can_be_chosen(run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository) -> None:
    add_profile("Ana")
    (Path(users_repo.directory) / "broken.json").write_text("{ not json", encoding="utf-8")
    session = run_app([*login(1), "0"])
    assert "Warning: 1 saved profile file(s) could not be read and are not listed." in session.transcript
    assert "Welcome back, Ana!" in session.transcript


def test_switching_profile_goes_back_to_the_start_screen(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    add_profile("Luis")
    session = run_app([*login(1), "5", *login(2), "0"])
    assert "--- Main menu (Ana) ---" in session.transcript
    assert "--- Main menu (Luis) ---" in session.transcript
    assert session.unused_answers == []


# --- my profile -----------------------------------------------------------

def test_my_profile_shows_the_loyalty_summary(run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository) -> None:
    ana: User = add_profile("Ana")
    ana.record_purchase("120.00")
    ana.earn_points(40)
    users_repo.save(ana)

    session = run_app([*login(1), "1", "", "0"])

    assert "Name: Ana Test" in session.transcript
    assert "City: Madrid, Spain" in session.transcript
    assert "Languages: es, en" in session.transcript
    assert "Travel points: 40" in session.transcript
    assert "Trips purchased: 1" in session.transcript
    assert "Total paid: 120.00 EUR" in session.transcript
    assert "Host requirements: 1 of 5 trips, 120.00 of 200.00 EUR paid, English: yes" in session.transcript
    assert "You meet the requirements" not in session.transcript


def test_my_profile_says_when_english_is_missing(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana", languages=["es"])
    assert "English: no" in run_app([*login(1), "1", "", "0"]).transcript


def test_my_profile_says_when_the_host_requirements_are_met(run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository) -> None:
    ana: User = add_profile("Ana")
    for _ in range(5):
        ana.record_purchase("40.00")
    users_repo.save(ana)
    session = run_app([*login(1), "1", "", "0"])
    assert "You meet the requirements to become a host" in session.transcript


# --- the catalogue --------------------------------------------------------

def test_the_catalogue_lists_the_cities_and_their_activities(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app([*login(1), "2", "1", "", "0"])
    assert "1. La Valleta" in session.transcript
    assert "2. Lisbon" in session.transcript
    assert "3. Rome" in session.transcript
    assert "2027-03-13 19:30 | Sunset Bar Hop (pub crawl, 18+) | 22.00 EUR" in session.transcript
    assert "2027-03-14 10:00 | Historic Walk (guided tour) | 10.00 EUR" in session.transcript
    assert session.unused_answers == []


def test_leaving_the_catalogue_without_choosing_a_city(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    assert run_app([*login(1), "2", "0", "0"]).unused_answers == []


# --- planning a trip ------------------------------------------------------

def test_a_whole_trip_is_planned_and_purchased(run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository,
                                               trips_repo: TripRepository) -> None:
    luis: User = add_profile("Luis")

    session = run_app(CREATE_ANA + [
        "3", "1",
        "2027-03-12", "2027-03-16", "Malta",
        "1", "1",
        "1", "2",
        "3", "1",
        "5", "yes",
        "",
        "0",
    ])

    assert "Draft trip to La Valleta created and saved." in session.transcript
    assert "Price per person: 47.90 EUR | Total for 2 people: 95.80 EUR" in session.transcript
    assert "Trip purchased. Paid: 95.80 EUR. Travel points earned: 40." in session.transcript
    assert session.unused_answers == []

    (trip_id,) = trips_repo.list_ids()
    trip: Trip = trips_repo.load(trip_id)
    assert trip.status is TripStatus.PURCHASED
    assert trip.amount_paid == Decimal("95.80")
    assert trip.destination_country == "Malta"
    assert len(trip.activities) == 2
    ana: User = [u for u in users_repo.load_all()[0] if u.name == "Ana"][0]
    assert trip.participant_ids == [ana.user_id, luis.user_id]
    assert (ana.trips_purchased, ana.total_paid, ana.travel_points) == (1, Decimal("95.80"), 40)
    assert users_repo.load(luis.user_id).trips_purchased == 0


def test_the_trip_is_saved_after_every_change(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    add_profile("Ana")
    run_app([*login(1), "3", "1", "2027-03-12", "2027-03-16", "Malta", "1", "1", "0", "0"])
    (trip_id,) = trips_repo.list_ids()
    assert [a.name for a in trips_repo.load(trip_id).activities] == ["Sunset Bar Hop"]


def test_the_dates_are_checked_and_asked_again(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    add_profile("Ana")
    session = run_app([
        *login(1), "3", "1",
        "2020-01-01", "2020-01-05",
        "2027-03-16", "2027-03-12",
        "next week", "2027-03-16",
        "",
        "0",
    ])
    assert "There are activities in La Valleta from 2027-03-13 to 2027-03-15." in session.transcript
    assert "Error: Start date: a trip cannot start in the past." in session.transcript
    assert "the trip cannot start after it ends." in session.transcript
    assert "Error: Start date: 'next week' is not a date, write it as YYYY-MM-DD." in session.transcript
    assert "Destination country (optional; leave blank if unknown):" not in session.transcript
    assert trips_repo.list_ids() == []
    assert session.unused_answers == []


def test_planning_can_be_cancelled_at_the_destination(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    add_profile("Ana")
    assert run_app([*login(1), "3", "0", "0"]).unused_answers == []
    assert trips_repo.list_ids() == []


def test_a_trip_can_start_on_the_day_of_the_session(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    add_profile("Ana")
    run_app([*login(1), "3", "1", "2026-11-30", "2026-12-01", "Malta", "0", "0"])
    assert len(trips_repo.list_ids()) == 1


def test_destination_country_can_be_left_unknown(
    run_app: RunApp,
    add_profile: AddProfile,
    trips_repo: TripRepository,
) -> None:
    add_profile("Ana")
    session = run_app([
        *login(1),
        "3", "1",
        "2027-03-12", "2027-03-16",
        "",
        "0", "0",
    ])

    (trip_id,) = trips_repo.list_ids()
    assert trips_repo.load(trip_id).destination_country is None
    assert session.unused_answers == []


# --- editing a draft ------------------------------------------------------

def plan_trip(*actions: str) -> list:
    """Choose profile 1, plan a trip to La Valleta from 12 to 16 March, do the actions, then leave."""
    return [*login(1), "3", "1", "2027-03-12", "2027-03-16", "Malta", *actions, "0", "0"]


def test_only_activities_that_fit_the_dates_are_offered_and_added_ones_disappear(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app([*login(1), "3", "1", "2027-03-14", "2027-03-14", "Malta", "1", "1", "1", "0", "0", "0"])
    assert "1. 2027-03-14 10:00 | Historic Walk (guided tour) | 10.00 EUR" in session.transcript
    assert "2. 2027-03-14 21:00 | Drinkers Night (pub crawl, 18+) | 25.90 EUR" in session.transcript
    assert "Sunset Bar Hop" not in session.transcript
    assert session.unused_answers == []


def test_when_nothing_is_left_to_add_it_says_so(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app([*login(1), "3", "1", "2028-01-01", "2028-01-02", "Malta", "1", "0", "0"])
    assert "There are no more catalogue activities in this city for these dates." in session.transcript
    assert session.unused_answers == []


def test_an_activity_can_be_removed(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    add_profile("Ana")
    session = run_app(plan_trip("1", "1", "1", "1", "2", "1"))
    assert "Removed: Sunset Bar Hop." in session.transcript
    (trip_id,) = trips_repo.list_ids()
    assert [a.name for a in trips_repo.load(trip_id).activities] == ["Historic Walk"]


def test_removing_an_activity_from_an_empty_trip_says_so(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app(plan_trip("2"))
    assert "The trip has no activities to remove." in session.transcript


def test_a_participant_is_chosen_from_the_saved_profiles(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    ana: User = add_profile("Ana")
    luis: User = add_profile("Luis")
    session = run_app(plan_trip("3", "1"))
    candidates: str = menu_block(session.transcript, "Add a participant")
    assert "1. Luis Test (Madrid)" in candidates
    assert "Ana Test" not in candidates
    (trip_id,) = trips_repo.list_ids()
    assert trips_repo.load(trip_id).participant_ids == [ana.user_id, luis.user_id]


def test_with_no_other_profiles_there_is_nobody_to_add(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app(plan_trip("3"))
    assert "There are no other saved profiles to add. Create more profiles first." in session.transcript


def test_a_participant_can_be_removed_but_the_owner_cannot(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    ana: User = add_profile("Ana")
    add_profile("Luis")
    session = run_app(plan_trip("3", "1", "4", "1", "4"))
    assert "Removed: Luis Test." in session.transcript
    assert "Only the owner is on this trip, and the owner cannot be removed." in session.transcript
    (trip_id,) = trips_repo.list_ids()
    assert trips_repo.load(trip_id).participant_ids == [ana.user_id]


def test_the_owner_is_not_in_the_list_of_people_who_can_be_removed(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    add_profile("Luis")
    session = run_app(plan_trip("3", "1", "4", "0"))
    removable: str = menu_block(session.transcript, "Remove a participant")
    assert "1. Luis Test" in removable
    assert "Ana Test" not in removable


# --- purchasing -----------------------------------------------------------

def test_the_payment_can_be_cancelled(run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository, trips_repo: TripRepository) -> None:
    ana: User = add_profile("Ana")
    session = run_app(plan_trip("1", "1", "5", "no"))
    assert "Confirm the payment (simulated) of 22.00 EUR? (yes/no): no" in session.transcript
    assert "Purchase cancelled." in session.transcript
    (trip_id,) = trips_repo.list_ids()
    assert trips_repo.load(trip_id).status is TripStatus.DRAFT
    assert users_repo.load(ana.user_id).trips_purchased == 0


def test_a_trip_without_activities_is_stopped_before_asking_for_the_payment(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app(plan_trip("5"))
    assert "Add at least one activity before purchasing the trip." in session.transcript
    assert "Confirm the payment" not in session.transcript


def test_a_cheap_trip_is_purchased_but_gives_no_points(run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository) -> None:
    ana: User = add_profile("Ana")
    session = run_app([*login(1), "3", "1", "2027-03-14", "2027-03-14", "Malta", "1", "1", "5", "y", "", "0"])
    assert "Price per person: 10.00 EUR | Total for 1 person: 10.00 EUR" in session.transcript
    assert "Trip purchased. Paid: 10.00 EUR. Travel points earned: 0." in session.transcript
    assert "(Trips under 25.00 EUR do not earn points.)" in session.transcript
    saved: User = users_repo.load(ana.user_id)
    assert (saved.trips_purchased, saved.travel_points) == (1, 0)


def test_a_purchased_trip_cannot_be_changed_from_my_trips(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    ana: User = add_profile("Ana")
    walk_trip: Trip = Trip(ana.user_id, "La Valleta", START, END, [], trip_id="bought")
    walk_trip.add_activity(GuideTour("Historic Walk", "La Valleta", "Square", "10.00", datetime(2027, 3, 14, 10, 0), True))
    walk_trip.mark_purchased("10.00")
    trips_repo.save(walk_trip)

    session = run_app([*login(1), "4", "1", "", "0", "0"])

    assert "La Valleta | 2027-03-12 to 2027-03-16 | purchased | owner" in session.transcript
    assert "Amount paid: 10.00 EUR" in session.transcript
    assert "This trip is purchased and cannot be changed." in session.transcript
    assert "--- Trip to La Valleta (purchased) ---" in session.transcript
    assert "What do you want to do?" not in session.transcript
    assert session.unused_answers == []


# --- my trips -------------------------------------------------------------

def test_a_user_without_trips_is_told_so(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app([*login(1), "4", "0"])
    assert "You have no trips yet. Plan one from the main menu." in session.transcript
    assert session.unused_answers == []


def test_a_trip_with_a_country_shows_it_in_the_list_and_trip_screen(
    run_app: RunApp,
    add_profile: AddProfile,
    trips_repo: TripRepository,
) -> None:
    ana: User = add_profile("Ana")
    trip = Trip(
        ana.user_id,
        "La Valleta",
        START,
        END,
        [],
        trip_id="trip-with-country",
        destination_country="Malta",
    )
    trips_repo.save(trip)

    session = run_app([*login(1), "4", "1", "0", "0"])

    assert "1. La Valleta, Malta | 2027-03-12 to 2027-03-16 | draft | owner" in session.transcript
    assert "--- Trip to La Valleta, Malta (draft) ---" in session.transcript
    assert session.unused_answers == []


def test_a_participant_who_is_not_the_owner_can_edit_a_draft_but_not_purchase_it(
    run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository
) -> None:
    ana: User = add_profile("Ana")
    luis: User = add_profile("Luis")
    trips_repo.save(Trip(ana.user_id, "La Valleta", START, END, [], [luis.user_id], trip_id="shared"))

    session = run_app([*login(2), "4", "1", "1", "1", "0", "0", "0"])

    assert "La Valleta | 2027-03-12 to 2027-03-16 | draft\n" in session.transcript
    assert "Purchase this trip" not in session.transcript
    assert [a.name for a in trips_repo.load("shared").activities] == ["Sunset Bar Hop"]
    assert session.unused_answers == []


def test_the_trips_of_other_people_are_not_listed(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    add_profile("Ana")
    luis: User = add_profile("Luis")
    trips_repo.save(Trip(luis.user_id, "Rome", START, END, [], trip_id="luis-trip"))
    session = run_app([*login(1), "4", "0"])
    assert "You have no trips yet." in session.transcript


def test_a_damaged_trip_file_is_reported_but_the_other_trips_are_listed(
    run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository, tmp_path: Path
) -> None:
    ana: User = add_profile("Ana")
    trips_repo.save(Trip(ana.user_id, "Rome", START, END, [], trip_id="good"))
    (tmp_path / "trips" / "broken.json").write_text("{ not json", encoding="utf-8")
    (tmp_path / "trips" / "old.json").write_text(
        json.dumps({"id_number": 1, "destination": "Rome", "activities": []}), encoding="utf-8"
    )

    session = run_app([*login(1), "4", "0", "0"])

    assert "Warning: 2 saved trip file(s) could not be read but the others can be chosen." not in session.transcript
    assert "Warning: 2 saved trip file(s) could not be read and are not listed." in session.transcript
    assert "1. Rome | 2027-03-12 to 2027-03-16 | draft | owner" in session.transcript


def test_a_trip_shows_the_names_of_its_participants_and_not_their_ids(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    ana: User = add_profile("Ana")
    luis: User = add_profile("Luis")
    trips_repo.save(Trip(ana.user_id, "Rome", START, END, [], [luis.user_id], trip_id="t"))

    session = run_app([*login(1), "4", "1", "0", "0", "0"])

    assert "Owner: Ana Test" in session.transcript
    assert "Participants: Ana Test, Luis Test" in session.transcript
    assert ana.user_id not in session.transcript
    assert luis.user_id not in session.transcript


# --- the screen -----------------------------------------------------------

def test_the_screen_only_uses_ascii_characters_so_every_terminal_shows_it_well(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    add_profile("Luis")
    session = run_app(CREATE_ANA + [
        "1", "",
        "2", "1", "",
        "3", "1", "2027-03-12", "2027-03-16", "Malta",
        "1", "1",
        "3", "1",
        "5", "yes", "",
        "4", "1", "",
        "0", "0",
    ])
    assert session.transcript.isascii()
    assert session.unused_answers == []


# --- errors that the rules reject are explained and the program goes on ---------

def test_an_error_from_the_rules_is_shown_and_the_session_goes_on(
    run_app: RunApp, add_profile: AddProfile, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_profile("Ana")

    def rejected(*arguments: object, **kwargs: object) -> None:
        raise TripLockedError("t", "purchase it again")

    monkeypatch.setattr(cli.app, "purchase_and_save", rejected)

    session = run_app([*login(1), "3", "1", "2027-03-14", "2027-03-14", "Malta", "1", "1", "5", "yes", "0", "0"])

    assert "Error: Trip t is already purchased and cannot be changed (purchase it again)." in session.transcript
    assert "--- Main menu (Ana) ---" in session.transcript.split("Error:")[1]
    assert session.unused_answers == []


def test_an_error_in_a_main_menu_action_is_shown_and_the_main_menu_returns(
    run_app: RunApp, add_profile: AddProfile, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_profile("Ana")

    def unreadable(*arguments: object) -> None:
        raise TripStorageError("the trips could not be read")

    monkeypatch.setattr(cli.app, "find_trips_of", unreadable)

    session = run_app([*login(1), "4", "0"])

    assert "Error: the trips could not be read" in session.transcript
    assert session.unused_answers == []


# --- passwords ------------------------------------------------------------

def test_a_wrong_password_is_rejected_and_the_right_one_is_accepted(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app(["2", "1", "wrong-pass-1", PASSWORD, "0"])
    assert "Wrong password. You have 2 more attempt(s)." in session.transcript
    assert "Welcome back, Ana!" in session.transcript
    assert session.unused_answers == []


def test_after_too_many_wrong_passwords_the_start_screen_comes_back(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app(["2", "1", "bad-1", "bad-2", "bad-3", "0"])

    assert "Wrong password. You have 2 more attempt(s)." in session.transcript
    assert "Wrong password. You have 1 more attempt(s)." in session.transcript
    assert count(session.transcript, "Wrong password.") == 3
    assert "Please type a number" not in session.transcript
    assert "Too many wrong passwords. Back to the start screen." in session.transcript
    assert "Welcome back" not in session.transcript
    assert "Main menu" not in session.transcript
    assert session.unused_answers == []


def test_each_profile_has_its_own_password(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana", password="ana-secret-1")
    add_profile("Luis", password="luis-secret-1")
    session = run_app(["2", "2", "ana-secret-1", "luis-secret-1", "0"])
    assert "Wrong password. You have 2 more attempt(s)." in session.transcript
    assert "Welcome back, Luis!" in session.transcript


def test_the_password_is_asked_again_every_time_a_profile_is_chosen(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app([*login(1), "5", *login(1), "0"])
    assert count(session.transcript, "Password: ") == 2


def test_what_is_typed_as_a_password_is_never_shown(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana", password="very-private-9")
    session = run_app(CREATE_ANA[:-2] + ["another-private-1", "another-private-1", "5", "2", "1", "very-private-9", "0"])
    assert "very-private-9" not in session.transcript
    assert "another-private-1" not in session.transcript
    assert "Password: <hidden>" in session.transcript


def test_the_password_of_a_new_profile_is_saved_as_a_hash(run_app: RunApp, users_repo: UserRepository) -> None:
    run_app(CREATE_ANA + ["0"])
    (ana,) = users_repo.load_all()[0]
    assert ana.check_password(PASSWORD)
    saved: str = (Path(users_repo.directory) / f"{ana.user_id}.json").read_text(encoding="utf-8")
    assert PASSWORD not in saved
    assert '"algorithm": "scrypt"' in saved


def test_the_password_chosen_while_creating_a_profile_is_the_one_that_is_saved(run_app: RunApp, users_repo: UserRepository) -> None:
    run_app(["1", "Ana", "Lopez", "2000-03-10", "Murcia", "Spain", "es", "a-different-secret-7", "a-different-secret-7", "0"])
    (ana,) = users_repo.load_all()[0]
    assert ana.check_password("a-different-secret-7")
    assert not ana.check_password(PASSWORD)


def test_a_problem_with_the_first_password_of_an_old_profile_is_explained_and_the_profile_stays_closed(
    run_app: RunApp, add_profile: AddProfile, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_profile("Eva", password=None)

    def refused(*arguments: object) -> None:
        raise PasswordAlreadySetError("eva")

    monkeypatch.setattr(cli.app, "set_first_password", refused)

    session = run_app(["2", "1", "new-pass-99", "new-pass-99", "0"])

    assert "Error: User 'eva' already has a password." in session.transcript
    assert "Main menu" not in session.transcript
    assert session.unused_answers == []


def test_a_profile_from_before_passwords_must_get_one_before_it_can_be_used(
    run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository
) -> None:
    old: User = add_profile("Eva", password=None)

    session = run_app([
        "2", "1",
        "short", "short",
        "new-pass-99", "new-pass-99",
        "0",
    ])

    assert "This profile has no password yet. Choose one to protect it." in session.transcript
    assert "Error: Password: it must have at least 8 characters." in session.transcript
    assert "Password saved." in session.transcript
    assert "Welcome back, Eva!" in session.transcript
    assert users_repo.load(old.user_id).check_password("new-pass-99")
    assert session.unused_answers == []


def test_a_profile_from_before_passwords_is_not_opened_if_the_new_password_is_never_set(
    run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository
) -> None:
    old: User = add_profile("Eva", password=None)
    session = run_app(["2", "1", "new-pass-99"])
    assert "Main menu" not in session.transcript
    assert not users_repo.load(old.user_id).has_password


def test_the_input_can_end_while_asking_for_a_password(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app(["2", "1"])
    assert "There is no more input. Goodbye." in session.transcript


# --- pub crawls are for adults ----------------------------------------------

def test_the_pub_crawls_are_marked_as_for_adults_in_every_list(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app([*login(1), "2", "1", "", "0"])
    assert "Sunset Bar Hop (pub crawl, 18+)" in session.transcript
    assert "(guided tour)" in session.transcript


def test_a_pub_crawl_cannot_be_added_when_a_participant_is_a_minor(
    run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository
) -> None:
    add_profile("Ana")
    add_profile("Pablo", birth_date=date(2012, 6, 1))
    session = run_app(plan_trip("3", "1", "1", "1"))

    assert "Error: Pablo Test will be 14 on the day of 'Sunset Bar Hop', and it is only for people aged 18 or over." in session.transcript
    (trip_id,) = trips_repo.list_ids()
    assert trips_repo.load(trip_id).activities == []


def test_a_minor_cannot_be_added_to_a_trip_that_has_a_pub_crawl(
    run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository
) -> None:
    ana: User = add_profile("Ana")
    add_profile("Pablo", birth_date=date(2012, 6, 1))
    session = run_app(plan_trip("1", "1", "3", "1"))

    assert "Error: Pablo Test will be 14 on the day of 'Sunset Bar Hop'" in session.transcript
    (trip_id,) = trips_repo.list_ids()
    assert trips_repo.load(trip_id).participant_ids == [ana.user_id]


def test_a_minor_can_be_added_to_a_trip_with_only_guided_tours(
    run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository
) -> None:
    ana: User = add_profile("Ana")
    pablo: User = add_profile("Pablo", birth_date=date(2012, 6, 1))
    session = run_app(plan_trip("1", "2", "3", "1"))
    assert "Added: Pablo Test." in session.transcript
    (trip_id,) = trips_repo.list_ids()
    assert trips_repo.load(trip_id).participant_ids == [ana.user_id, pablo.user_id]


def test_someone_who_turns_18_before_the_activity_can_join_it(
    run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository
) -> None:
    add_profile("Ana")
    pablo: User = add_profile("Pablo", birth_date=date(2009, 3, 13))
    session = run_app(plan_trip("3", "1", "1", "1"))
    assert "Added: Sunset Bar Hop." in session.transcript
    (trip_id,) = trips_repo.list_ids()
    assert pablo.user_id in trips_repo.load(trip_id).participant_ids


# --- host profile ---------------------------------------------------------

def test_host_profile_option_is_added_after_my_vouchers(
    run_app: RunApp,
    add_profile: AddProfile,
) -> None:
    add_profile("Ana")
    session = run_app([*login(), "0"])
    main_menu = menu_block(session.transcript, "Main menu (Ana)")

    assert "6. My vouchers" in main_menu
    assert "7. Host profile" in main_menu
    assert session.unused_answers == []


def test_an_eligible_user_can_create_a_host_profile_from_the_main_menu(
    run_app: RunApp,
    add_profile: AddProfile,
    users_repo: UserRepository,
) -> None:
    ana: User = add_profile("Ana")

    for _ in range(5):
        ana.record_purchase("40.00")

    users_repo.save(ana)
    session = run_app([*login(), "7", "AnaTravels", "", "0"])

    saved_user: User = users_repo.load(ana.user_id)
    profile = saved_user.host_profile

    assert profile is not None
    assert profile.public_name == "Ana Test"
    assert profile.nickname == "AnaTravels"
    assert profile.city == "Madrid"
    assert profile.country == "Spain"
    assert profile.languages == ["es", "en"]
    assert "Host profile created successfully." in session.transcript
    assert "Host rating: 0 stars" in session.transcript
    assert session.unused_answers == []


def test_an_ineligible_user_cannot_create_a_host_profile_from_the_cli(
    run_app: RunApp,
    add_profile: AddProfile,
    users_repo: UserRepository,
) -> None:
    ana: User = add_profile("Ana")
    session = run_app([*login(), "7", "", "0"])
    saved_user: User = users_repo.load(ana.user_id)

    assert saved_user.host_profile is None
    assert "You do not yet meet the requirements to become a host." in session.transcript
    assert "Choose your host nickname:" not in session.transcript
    assert session.unused_answers == []


def test_an_existing_host_profile_is_displayed_without_creating_another(
    run_app: RunApp,
    add_profile: AddProfile,
    users_repo: UserRepository,
) -> None:
    ana: User = add_profile("Ana")

    for _ in range(5):
        ana.record_purchase("40.00")

    users_repo.save(ana)
    original = create_host_profile(users_repo, ana, "AnaTravels")
    session = run_app([*login(), "7", "", "0"])

    saved_user: User = users_repo.load(ana.user_id)

    assert saved_user.host_profile is not None
    assert saved_user.host_profile.to_dict() == original.to_dict()
    assert "Public name: Ana Test" in session.transcript
    assert "Nickname: AnaTravels" in session.transcript
    assert "Choose your host nickname:" not in session.transcript
    assert session.unused_answers == []


# --- host events in trips -------------------------------------------------

def make_host_event(
    event_id: str = "host-event-1",
    host_id: str = "host-1",
    category: HostEventCategory = HostEventCategory.GUIDED_CITY_AREA_TOUR,
) -> HostEvent:
    """Build a host event occurrence for CLI tests."""
    return HostEvent(
        title="Historic Host Walk",
        description="A guided walk around the old town.",
        city="La Valleta",
        country="Malta",
        location="Central Square",
        category=category,
        price="15.00",
        starts_at=datetime(2027, 3, 14, 10, 0),
        ends_at=datetime(2027, 3, 14, 12, 0),
        host_id=host_id,
        activity_id=event_id,
    )


def test_a_trip_owner_can_add_a_saved_host_event(
    run_app: RunApp,
    add_profile: AddProfile,
    trips_repo: TripRepository,
    host_events_repo: HostEventRepository,
) -> None:
    ana: User = add_profile("Ana")

    trip: Trip = Trip(
        ana.user_id,
        "La Valleta",
        START,
        END,
        [],
        trip_id="host-event-trip",
    )
    trips_repo.save(trip)

    event: HostEvent = make_host_event()
    host_events_repo.save(event)

    session = run_app([
        *login(),
        "4",
        "1",
        "6",
        "1",
        "0",
        "0",
        "0",
    ])

    saved_trip: Trip = trips_repo.load("host-event-trip")

    assert len(saved_trip.activities) == 1
    assert isinstance(saved_trip.activities[0], HostEvent)
    assert saved_trip.activities[0].event_id == event.event_id
    assert "Added host event: Historic Host Walk." in session.transcript
    assert session.unused_answers == []


def test_a_pub_crawl_host_event_is_rejected_for_an_underage_participant(
    run_app: RunApp,
    add_profile: AddProfile,
    trips_repo: TripRepository,
    host_events_repo: HostEventRepository,
) -> None:
    ana: User = add_profile(
        "Ana",
        birth_date=date(2010, 3, 10),
    )

    trip: Trip = Trip(
        ana.user_id,
        "La Valleta",
        START,
        END,
        [],
        trip_id="underage-host-event-trip",
    )
    trips_repo.save(trip)

    event: HostEvent = make_host_event(
        event_id="host-pub-crawl",
        category=HostEventCategory.NIGHT_PUB_CRAWL,
    )
    host_events_repo.save(event)

    session = run_app([
        *login(),
        "4",
        "1",
        "6",
        "1",
        "0",
        "0",
        "0",
    ])

    saved_trip: Trip = trips_repo.load("underage-host-event-trip")

    assert saved_trip.activities == []
    assert "aged 18 or over" in session.transcript
    assert session.unused_answers == []


def test_a_host_cannot_add_their_own_event_to_their_trip(
    run_app: RunApp,
    add_profile: AddProfile,
    trips_repo: TripRepository,
    host_events_repo: HostEventRepository,
) -> None:
    ana: User = add_profile("Ana")

    trip: Trip = Trip(
        ana.user_id,
        "La Valleta",
        START,
        END,
        [],
        trip_id="own-host-event-trip",
    )
    trips_repo.save(trip)

    event: HostEvent = make_host_event(
        host_id=ana.user_id,
    )
    host_events_repo.save(event)

    session = run_app([
        *login(),
        "4",
        "1",
        "6",
        "0",
        "0",
        "0",
    ])

    saved_trip: Trip = trips_repo.load("own-host-event-trip")

    assert saved_trip.activities == []
    assert "There are no saved host events available" in session.transcript
    assert session.unused_answers == []


# --- host event capacity and earnings in the CLI --------------------------

def make_full_capacity_trip(event: HostEvent) -> Trip:
    """Build a purchased trip that already reserves all 15 guided-tour seats."""
    additional_participants: list[str] = [
        f"booked-participant-{number}"
        for number in range(1, 15)
    ]

    trip: Trip = Trip(
        "previous-owner",
        "La Valleta",
        START,
        END,
        [event],
        additional_participants,
        trip_id="fully-booked-host-event-trip",
    )
    trip.mark_purchased("225.00")
    return trip


def test_a_participant_cannot_be_added_when_global_host_event_capacity_is_full(
    run_app: RunApp,
    add_profile: AddProfile,
    trips_repo: TripRepository,
    host_events_repo: HostEventRepository,
) -> None:
    ana: User = add_profile("Ana")
    add_profile("Luis")

    event: HostEvent = make_host_event()
    host_events_repo.save(event)

    fully_booked_trip: Trip = make_full_capacity_trip(event)
    trips_repo.save(fully_booked_trip)

    draft_trip: Trip = Trip(
        ana.user_id,
        "La Valleta",
        START,
        END,
        [event],
        trip_id="another-host-event-trip",
    )
    trips_repo.save(draft_trip)

    session = run_app([
        *login(),
        "4",
        "1",
        "3",
        "1",
        "0",
        "0",
    ])

    saved_draft: Trip = trips_repo.load("another-host-event-trip")

    assert saved_draft.participant_ids == [ana.user_id]
    assert "Error:" in session.transcript
    assert session.unused_answers == []


def test_a_host_event_purchase_is_rejected_if_global_capacity_was_filled(
    run_app: RunApp,
    add_profile: AddProfile,
    trips_repo: TripRepository,
    host_events_repo: HostEventRepository,
    host_earnings_repo: HostEarningRepository,
) -> None:
    ana: User = add_profile("Ana")

    event: HostEvent = make_host_event()
    host_events_repo.save(event)

    fully_booked_trip: Trip = make_full_capacity_trip(event)
    trips_repo.save(fully_booked_trip)

    draft_trip: Trip = Trip(
        ana.user_id,
        "La Valleta",
        START,
        END,
        [event],
        trip_id="host-event-purchase-at-capacity",
    )
    trips_repo.save(draft_trip)

    session = run_app([
        *login(),
        "4",
        "1",
        "5",
        "yes",
        "0",
        "0",
    ])

    saved_draft: Trip = trips_repo.load("host-event-purchase-at-capacity")

    assert saved_draft.status is TripStatus.DRAFT
    assert saved_draft.amount_paid is None
    assert host_earnings_repo.list_ids() == []
    assert "Error:" in session.transcript
    assert session.unused_answers == []


def test_confirming_a_host_event_purchase_records_host_earnings(
    run_app: RunApp,
    add_profile: AddProfile,
    trips_repo: TripRepository,
    host_events_repo: HostEventRepository,
    host_earnings_repo: HostEarningRepository,
) -> None:
    ana: User = add_profile("Ana")

    event: HostEvent = make_host_event()
    host_events_repo.save(event)

    trip: Trip = Trip(
        ana.user_id,
        "La Valleta",
        START,
        END,
        [event],
        trip_id="host-event-earnings-trip",
    )
    trips_repo.save(trip)

    session = run_app([
        *login(),
        "4",
        "1",
        "5",
        "yes",
        "",
        "0",
        "0",
    ])

    saved_trip: Trip = trips_repo.load("host-event-earnings-trip")
    earning_ids: list[str] = host_earnings_repo.list_ids()

    assert saved_trip.status is TripStatus.PURCHASED
    assert len(earning_ids) == 1

    earning = host_earnings_repo.load(earning_ids[0])

    assert earning.host_id == event.host_id
    assert earning.event_id == event.event_id
    assert earning.trip_id == saved_trip.trip_id
    assert earning.participant_count == 1
    assert earning.amount == Decimal("11.25")
    assert "Trip purchased." in session.transcript
    assert session.unused_answers == []