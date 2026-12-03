"""Tests that run the whole console application with a script of typed answers.

Menu numbers used in the scripts:
  start screen:  1 create a profile, 2 choose a profile, 0 exit
  main menu:     1 my profile, 2 catalogue, 3 plan a trip, 4 my trips, 5 switch profile, 0 exit
  trip menu:     1 add an activity, 2 remove an activity, 3 add a participant, 4 remove a participant,
                 5 purchase (owner only), 0 back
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
from exceptions.errors import TripLockedError, TripStorageError
from models.activity import GuideTour
from models.trip import Trip, TripStatus
from models.user import User
from repositories.activity_catalog import ActivityCatalog
from repositories.trip_repository import TripRepository
from repositories.user_repository import UserRepository

CREATE_ANA: list = ["1", "Ana", "Lopez", "2000-03-10", "Murcia", "Spain", "es, en"]
START: date = date(2027, 3, 12)
END: date = date(2027, 3, 16)


TODAY: date = date(2026, 11, 30)


class Session:
    """The result of running the application with a script of answers."""

    def __init__(self, transcript: str, unused_answers: list) -> None:
        self.transcript: str = transcript  # everything shown on the screen, prompts and answers included
        self.unused_answers: list = unused_answers  # answers the application never asked for


# run_app(answers, today=..., custom_catalog=...) runs the application and returns a Session
RunApp = Callable[..., Session]

# add_profile(name, surname=..., birth_date=..., ...) saves a profile and returns it
AddProfile = Callable[..., User]


@pytest.fixture
def add_profile(users_repo: UserRepository) -> AddProfile:
    """Save a profile before a test starts, so that it can be chosen or added to a trip.

    By default the birthday (3 January) falls before the registration day, so logging in on
    the day of the tests gives no birthday points unless a test asks for them.
    """
    def add(name: str, surname: str = "Test", birth_date: date = date(1990, 1, 3), city: str = "Madrid",
            languages: list | None = None, registered_on: date = date(2026, 6, 1),
            user_id: str | None = None) -> User:
        user: User = User(name, surname, birth_date, city, "Spain", languages or ["es", "en"],
                          user_id=user_id, registered_on=registered_on)
        users_repo.save(user)
        return user
    return add


@pytest.fixture
def run_app(users_repo: UserRepository, trips_repo: TripRepository, catalog: ActivityCatalog) -> RunApp:
    """Run the application typing the given answers, and return what was shown on screen."""
    def run(answers: list, today: date = TODAY, custom_catalog: ActivityCatalog | None = None) -> Session:
        lines: list = []
        remaining: list = list(answers)

        def fake_input(prompt: str) -> str:
            if not remaining:
                lines.append(prompt)
                raise EOFError
            answer: str = remaining.pop(0)
            lines.append(prompt + answer)
            return answer

        app: App = App(Console(fake_input, lines.append), users_repo.directory, trips_repo,
                       custom_catalog or catalog, today)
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
    session = run_app(["1", "Ana"])  # the person closes the input in the middle of a form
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
    assert ana.registered_on == date(2026, 11, 30)  # the day the session was given, not the real day
    assert "Profile created. Welcome, Ana!" in session.transcript
    assert "--- Main menu (Ana) ---" in session.transcript
    assert session.unused_answers == []


def test_every_wrong_value_is_explained_and_asked_again(run_app: RunApp, users_repo: UserRepository) -> None:
    session = run_app([
        "1",
        "", "Ana",  # name
        "Lopez",
        "someday", "2030-01-01", "2000-03-10",  # birth date
        "Murcia",
        "", "Spain",  # country
        "", ",", "es",  # languages
        "0",
    ])

    assert "Error: Name: it cannot be empty." in session.transcript
    assert "Error: Birth date: 'someday' is not a date, write it as YYYY-MM-DD." in session.transcript
    assert "Error: Birth date: it must be in the past." in session.transcript
    assert "Error: Country: it cannot be empty." in session.transcript
    assert count(session.transcript, "Error: Languages: write at least one") == 2
    assert [u.languages for u in users_repo.load_all()[0]] == [["es"]]
    assert session.unused_answers == []


def test_accents_in_a_name_are_kept(run_app: RunApp, users_repo: UserRepository) -> None:
    session = run_app(["1", "Mar\u00eda", "Mu\u00f1oz", "2000-03-10", "M\u00e1laga", "Spain", "es", "1", "", "0"])
    assert "Name: Mar\u00eda Mu\u00f1oz" in session.transcript
    assert users_repo.load_all()[0][0].city == "M\u00e1laga"


# --- choosing a profile and logging in ------------------------------------

def test_a_saved_profile_can_be_chosen(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app(["2", "1", "0"])
    assert "1. Ana Test (Madrid)" in session.transcript
    assert "Welcome back, Ana!" in session.transcript
    assert session.unused_answers == []


def test_the_profiles_are_listed_by_name(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Luis")
    add_profile("Ana")
    session = run_app(["2", "0", "0"])
    assert session.transcript.index("1. Ana Test") < session.transcript.index("2. Luis Test")


def test_logging_in_on_the_birthday_greets_and_saves_the_points(run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository) -> None:
    ana: User = add_profile("Ana", birth_date=date(2000, 11, 30), registered_on=date(2026, 1, 1))  # 30 November: today

    session = run_app(["2", "1", "0"])

    assert "Happy birthday! You earned 20 travel points." in session.transcript
    assert users_repo.load(ana.user_id).travel_points == 20


def test_there_is_no_greeting_on_a_normal_day(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana", birth_date=date(2000, 3, 10), registered_on=date(2026, 6, 1))
    assert "Happy birthday" not in run_app(["2", "1", "0"]).transcript


def test_a_birthday_that_passed_since_registering_is_given_late_on_the_next_login(run_app: RunApp, add_profile: AddProfile,
                                                                                  users_repo: UserRepository) -> None:
    ana: User = add_profile("Ana", birth_date=date(2000, 3, 10), registered_on=date(2026, 1, 1))  # 10 March has passed

    session = run_app(["2", "1", "0"])

    assert "Happy birthday! You earned 20 travel points." in session.transcript
    assert users_repo.load(ana.user_id).last_birthday_award_year == 2026


def test_a_damaged_profile_file_is_reported_but_the_others_can_be_chosen(run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository) -> None:
    add_profile("Ana")
    (Path(users_repo.directory) / "broken.json").write_text("{ not json", encoding="utf-8")
    session = run_app(["2", "1", "0"])
    assert "Warning: 1 saved profile file(s) could not be read and are not listed." in session.transcript
    assert "Welcome back, Ana!" in session.transcript


def test_switching_profile_goes_back_to_the_start_screen(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    add_profile("Luis")
    session = run_app(["2", "1", "5", "2", "2", "0"])
    assert "--- Main menu (Ana) ---" in session.transcript
    assert "--- Main menu (Luis) ---" in session.transcript
    assert session.unused_answers == []


# --- my profile -----------------------------------------------------------

def test_my_profile_shows_the_loyalty_summary(run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository) -> None:
    ana: User = add_profile("Ana")
    ana.record_purchase("120.00")
    ana.earn_points(40)
    users_repo.save(ana)

    session = run_app(["2", "1", "1", "", "0"])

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
    assert "English: no" in run_app(["2", "1", "1", "", "0"]).transcript


def test_my_profile_says_when_the_host_requirements_are_met(run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository) -> None:
    ana: User = add_profile("Ana")
    for _ in range(5):
        ana.record_purchase("40.00")
    users_repo.save(ana)
    session = run_app(["2", "1", "1", "", "0"])
    assert "You meet the requirements to become a host" in session.transcript


# --- the catalogue --------------------------------------------------------

def test_the_catalogue_lists_the_cities_and_their_activities(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app(["2", "1", "2", "1", "", "0"])
    assert "1. La Valleta" in session.transcript
    assert "2. Lisbon" in session.transcript
    assert "3. Rome" in session.transcript
    assert "2027-03-13 19:30 | Sunset Bar Hop (pub crawl) | 22.00 EUR" in session.transcript
    assert "2027-03-14 10:00 | Historic Walk (guided tour) | 10.00 EUR" in session.transcript
    assert session.unused_answers == []


def test_leaving_the_catalogue_without_choosing_a_city(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    assert run_app(["2", "1", "2", "0", "0"]).unused_answers == []


# --- planning a trip ------------------------------------------------------

def test_a_whole_trip_is_planned_and_purchased(run_app: RunApp, add_profile: AddProfile, users_repo: UserRepository,
                                               trips_repo: TripRepository) -> None:
    luis: User = add_profile("Luis")

    session = run_app(CREATE_ANA + [
        "3", "1",  # plan a trip to La Valleta
        "2027-03-12", "2027-03-16",
        "1", "1",  # add an activity: Sunset Bar Hop (22.00)
        "1", "2",  # add another: Drinkers Night (25.90)
        "3", "1",  # add a participant: Luis
        "5", "yes",  # purchase
        "",  # Enter on the purchased trip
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
    assert len(trip.activities) == 2
    ana: User = [u for u in users_repo.load_all()[0] if u.name == "Ana"][0]
    assert trip.participant_ids == [ana.user_id, luis.user_id]
    assert (ana.trips_purchased, ana.total_paid, ana.travel_points) == (1, Decimal("95.80"), 40)
    assert users_repo.load(luis.user_id).trips_purchased == 0  # only the owner pays and earns


def test_the_trip_is_saved_after_every_change(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    add_profile("Ana")
    run_app(["2", "1", "3", "1", "2027-03-12", "2027-03-16", "1", "1", "0", "0"])  # plan, add one activity, leave
    (trip_id,) = trips_repo.list_ids()
    assert [a.name for a in trips_repo.load(trip_id).activities] == ["Sunset Bar Hop"]


def test_the_dates_are_checked_and_asked_again(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    add_profile("Ana")
    session = run_app([
        "2", "1", "3", "1",
        "2020-01-01", "2020-01-05",  # in the past
        "2027-03-16", "2027-03-12",  # the end before the start
        "next week", "2027-03-16",  # not a date
        "",  # cancel
        "0",
    ])
    assert "There are activities in La Valleta from 2027-03-13 to 2027-03-15." in session.transcript
    assert "Error: Start date: a trip cannot start in the past." in session.transcript
    assert "the trip cannot start after it ends." in session.transcript
    assert "Error: Start date: 'next week' is not a date, write it as YYYY-MM-DD." in session.transcript
    assert trips_repo.list_ids() == []
    assert session.unused_answers == []


def test_planning_can_be_cancelled_at_the_destination(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    add_profile("Ana")
    assert run_app(["2", "1", "3", "0", "0"]).unused_answers == []
    assert trips_repo.list_ids() == []


def test_a_trip_can_start_on_the_day_of_the_session(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    add_profile("Ana")
    run_app(["2", "1", "3", "1", "2026-11-30", "2026-12-01", "0", "0"])
    assert len(trips_repo.list_ids()) == 1


# --- editing a draft ------------------------------------------------------

def plan_trip(*actions: str) -> list:
    """Choose profile 1, plan a trip to La Valleta from 12 to 16 March, do the actions, then leave."""
    return ["2", "1", "3", "1", "2027-03-12", "2027-03-16", *actions, "0", "0"]


def test_only_activities_that_fit_the_dates_are_offered_and_added_ones_disappear(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app(["2", "1", "3", "1", "2027-03-14", "2027-03-14", "1", "1", "1", "0", "0", "0"])
    # On the 14th there are two activities: after adding one, only the other is offered
    assert "1. 2027-03-14 10:00 | Historic Walk (guided tour) | 10.00 EUR" in session.transcript
    assert "2. 2027-03-14 21:00 | Drinkers Night (pub crawl) | 25.90 EUR" in session.transcript
    assert "Sunset Bar Hop" not in session.transcript
    assert session.unused_answers == []


def test_when_nothing_is_left_to_add_it_says_so(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app(["2", "1", "3", "1", "2028-01-01", "2028-01-02", "1", "0", "0"])
    assert "There are no more catalogue activities in this city for these dates." in session.transcript
    assert session.unused_answers == []


def test_an_activity_can_be_removed(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    add_profile("Ana")
    session = run_app(plan_trip("1", "1", "1", "1", "2", "1"))  # add two, remove the first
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
    session = run_app(plan_trip("3", "1"))  # the only candidate is Luis, because Ana is the owner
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
    session = run_app(plan_trip("3", "1", "4", "1", "4"))  # add Luis, remove him, try to remove again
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
    session = run_app(["2", "1", "3", "1", "2027-03-14", "2027-03-14", "1", "1", "5", "y", "", "0"])  # Historic Walk, 10.00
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

    session = run_app(["2", "1", "4", "1", "", "0", "0"])

    assert "La Valleta | 2027-03-12 to 2027-03-16 | purchased | owner" in session.transcript
    assert "Amount paid: 10.00 EUR" in session.transcript
    assert "This trip is purchased and cannot be changed." in session.transcript
    assert "What do you want to do?" not in session.transcript
    assert session.unused_answers == []


# --- my trips -------------------------------------------------------------

def test_a_user_without_trips_is_told_so(run_app: RunApp, add_profile: AddProfile) -> None:
    add_profile("Ana")
    session = run_app(["2", "1", "4", "0"])
    assert "You have no trips yet. Plan one from the main menu." in session.transcript
    assert session.unused_answers == []


def test_a_participant_who_is_not_the_owner_can_edit_a_draft_but_not_purchase_it(
    run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository
) -> None:
    ana: User = add_profile("Ana")
    luis: User = add_profile("Luis")
    trips_repo.save(Trip(ana.user_id, "La Valleta", START, END, [], [luis.user_id], trip_id="shared"))

    session = run_app(["2", "2", "4", "1", "1", "1", "0", "0", "0"])  # Luis: my trips, open it, add an activity

    assert "La Valleta | 2027-03-12 to 2027-03-16 | draft\n" in session.transcript  # no "owner" label for Luis
    assert "Purchase this trip" not in session.transcript
    assert [a.name for a in trips_repo.load("shared").activities] == ["Sunset Bar Hop"]
    assert session.unused_answers == []


def test_the_trips_of_other_people_are_not_listed(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    add_profile("Ana")
    luis: User = add_profile("Luis")
    trips_repo.save(Trip(luis.user_id, "Rome", START, END, [], trip_id="luis-trip"))
    session = run_app(["2", "1", "4", "0"])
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

    session = run_app(["2", "1", "4", "0", "0"])

    assert "Warning: 2 saved trip file(s) could not be read and are not listed." in session.transcript
    assert "1. Rome | 2027-03-12 to 2027-03-16 | draft | owner" in session.transcript


def test_a_trip_shows_the_names_of_its_participants_and_not_their_ids(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    ana: User = add_profile("Ana")
    luis: User = add_profile("Luis")
    trips_repo.save(Trip(ana.user_id, "Rome", START, END, [], [luis.user_id], trip_id="t"))

    session = run_app(["2", "1", "4", "1", "0", "0", "0"])

    assert "Owner: Ana Test" in session.transcript
    assert "Participants: Ana Test, Luis Test" in session.transcript
    assert ana.user_id not in session.transcript
    assert luis.user_id not in session.transcript


# --- the screen -----------------------------------------------------------

def test_the_screen_only_uses_ascii_characters_so_every_terminal_shows_it_well(run_app: RunApp, add_profile: AddProfile, trips_repo: TripRepository) -> None:
    add_profile("Luis")
    session = run_app(CREATE_ANA + [
        "1", "",  # my profile
        "2", "1", "",  # the catalogue of La Valleta
        "3", "1", "2027-03-12", "2027-03-16",  # plan a trip
        "1", "1",  # add an activity
        "3", "1",  # add Luis
        "5", "yes", "",  # purchase it
        "4", "1", "",  # my trips: open it
        "0", "0",
    ])
    assert session.transcript.isascii()
    assert session.unused_answers == []


# --- errors that the rules reject are explained and the program goes on ---------

def test_an_error_from_the_rules_is_shown_and_the_session_goes_on(
    run_app: RunApp, add_profile: AddProfile, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_profile("Ana")

    def rejected(*arguments: object) -> None:
        raise TripLockedError("t", "purchase it again")

    monkeypatch.setattr(cli.app, "purchase_and_save", rejected)

    session = run_app(["2", "1", "3", "1", "2027-03-14", "2027-03-14", "1", "1", "5", "yes", "0", "0"])

    assert "Error: Trip t is already purchased and cannot be changed (purchase it again)." in session.transcript
    assert "--- Main menu (Ana) ---" in session.transcript.split("Error:")[1]  # the application is still running
    assert session.unused_answers == []


def test_an_error_in_a_main_menu_action_is_shown_and_the_main_menu_returns(
    run_app: RunApp, add_profile: AddProfile, monkeypatch: pytest.MonkeyPatch
) -> None:
    add_profile("Ana")

    def unreadable(*arguments: object) -> None:
        raise TripStorageError("the trips could not be read")

    monkeypatch.setattr(cli.app, "find_trips_of", unreadable)

    session = run_app(["2", "1", "4", "0"])

    assert "Error: the trips could not be read" in session.transcript
    assert session.unused_answers == []
