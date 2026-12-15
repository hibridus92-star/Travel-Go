"""Tests for the age check: pub crawls are only for people aged 18 or over on the day of the activity."""
from datetime import date, datetime
from decimal import Decimal

import pytest

import config
from exceptions.errors import TripError, UnderageParticipantError, UserNotFoundError
from models.activity import GuideTour, Pubcrawl
from models.trip import Trip
from models.user import User
from repositories.user_repository import UserRepository
from services.age_check_service import (
    add_activity_checked,
    add_participant_checked,
    check_age_for,
    check_trip_ages,
    load_participants,
    min_age_for,
)

NIGHT: datetime = datetime(2027, 3, 14, 21, 0)  # the day of the pub crawl


def make_user(user_id: str, born: date, name: str = "Test") -> User:
    return User(name, "Person", born, "Madrid", "Spain", ["es"], user_id=user_id, registered_on=date(2026, 1, 1))


def pub_crawl(starts_at: datetime = NIGHT) -> Pubcrawl:
    return Pubcrawl("Drinkers Night", "La Valleta", "The Dolphin Shire", Decimal("25.90"), starts_at, 2, "drinkers")


def tour() -> GuideTour:
    return GuideTour("Historic Walk", "La Valleta", "Square", Decimal("10.00"), NIGHT, True, "walk")


def make_trip(owner: str, others: list | None = None) -> Trip:
    return Trip(owner, "La Valleta", date(2027, 3, 12), date(2027, 3, 16), [], others, "trip-1")


ADULT: date = date(1990, 1, 1)
MINOR: date = date(2012, 6, 1)  # 14 years old


# --- which activities have a limit ----------------------------------------

def test_only_pub_crawls_have_an_age_limit(walk: GuideTour, pub_night: Pubcrawl) -> None:
    assert min_age_for(pub_night) == config.PUBCRAWL_MIN_AGE == 18
    assert min_age_for(walk) is None


def test_the_limit_comes_from_the_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "PUBCRAWL_MIN_AGE", 21)
    assert min_age_for(pub_crawl()) == 21
    with pytest.raises(UnderageParticipantError):
        check_age_for(pub_crawl(), make_user("u", date(2007, 1, 1)))  # 20 on the day


# --- check_age_for --------------------------------------------------------

def test_an_adult_can_take_part() -> None:
    check_age_for(pub_crawl(), make_user("adult", ADULT))  # does not raise


def test_a_minor_cannot_and_the_error_says_who_what_and_why() -> None:
    with pytest.raises(UnderageParticipantError) as error:
        check_age_for(pub_crawl(), make_user("kid", MINOR, name="Pablo"))
    assert error.value.user_name == "Pablo Person"
    assert (error.value.age, error.value.min_age, error.value.activity_name) == (14, 18, "Drinkers Night")
    assert "18 or over" in str(error.value)


@pytest.mark.parametrize(
    ("born", "allowed"),
    [
        (date(2009, 3, 14), True),  # turns 18 on the very day of the pub crawl
        (date(2009, 3, 15), False),  # turns 18 the day after
        (date(2009, 3, 13), True),
        (date(2009, 12, 31), False),
    ],
)
def test_the_age_that_counts_is_the_one_on_the_day_of_the_activity(born: date, allowed: bool) -> None:
    user: User = make_user("u", born)
    if allowed:
        check_age_for(pub_crawl(), user)
        return
    with pytest.raises(UnderageParticipantError):
        check_age_for(pub_crawl(), user)


def test_it_does_not_matter_how_old_the_user_is_today_but_on_the_day_of_the_activity() -> None:
    # Born in 2009 the user is already 18 or more today (the tests run after 2027-03), but a pub crawl in 2026 would not allow it.
    user: User = make_user("u", date(2009, 6, 1))
    with pytest.raises(UnderageParticipantError):
        check_age_for(pub_crawl(datetime(2026, 12, 20, 21, 0)), user)  # 17 on that day
    check_age_for(pub_crawl(datetime(2027, 6, 20, 21, 0)), user)  # 18 on that day


def test_a_guided_tour_has_no_age_limit() -> None:
    check_age_for(tour(), make_user("kid", MINOR))  # does not raise


# --- load_participants ----------------------------------------------------

def test_the_participants_are_loaded_in_the_order_of_the_trip(users_repo: UserRepository) -> None:
    for user in (make_user("ana", ADULT, "Ana"), make_user("luis", ADULT, "Luis")):
        users_repo.save(user)
    assert [u.name for u in load_participants(make_trip("luis", ["ana"]), users_repo)] == ["Luis", "Ana"]


def test_users_that_are_already_in_memory_are_not_loaded_again(users_repo: UserRepository) -> None:
    ana: User = make_user("ana", ADULT, "Ana")  # not saved
    assert load_participants(make_trip("ana"), users_repo, known=[ana]) == [ana]


def test_a_participant_who_cannot_be_found_stops_the_check(users_repo: UserRepository) -> None:
    with pytest.raises(UserNotFoundError):
        load_participants(make_trip("ghost"), users_repo)


# --- add_activity_checked -------------------------------------------------

def test_a_pub_crawl_is_added_when_everybody_is_an_adult(users_repo: UserRepository) -> None:
    users_repo.save(make_user("ana", ADULT))
    users_repo.save(make_user("luis", ADULT))
    trip: Trip = make_trip("ana", ["luis"])
    add_activity_checked(trip, pub_crawl(), users_repo)
    assert [a.name for a in trip.activities] == ["Drinkers Night"]


def test_a_pub_crawl_is_rejected_when_one_participant_is_a_minor_and_the_trip_is_unchanged(users_repo: UserRepository) -> None:
    users_repo.save(make_user("ana", ADULT))
    users_repo.save(make_user("kid", MINOR, "Pablo"))
    trip: Trip = make_trip("ana", ["kid"])

    with pytest.raises(UnderageParticipantError) as error:
        add_activity_checked(trip, pub_crawl(), users_repo)

    assert error.value.user_name == "Pablo Person"
    assert trip.activities == []


def test_a_minor_who_owns_the_trip_cannot_add_a_pub_crawl_either(users_repo: UserRepository) -> None:
    users_repo.save(make_user("kid", MINOR))
    trip: Trip = make_trip("kid")
    with pytest.raises(UnderageParticipantError):
        add_activity_checked(trip, pub_crawl(), users_repo)
    assert trip.activities == []


def test_a_guided_tour_is_added_even_with_a_minor_and_nobody_is_loaded(users_repo: UserRepository) -> None:
    trip: Trip = make_trip("ghost-1", ["ghost-2"])  # nobody is saved: it would fail if anybody were loaded
    add_activity_checked(trip, tour(), users_repo)
    assert len(trip.activities) == 1


def test_the_age_error_belongs_to_the_trip_error_family(users_repo: UserRepository) -> None:
    users_repo.save(make_user("kid", MINOR))
    with pytest.raises(TripError):
        add_activity_checked(make_trip("kid"), pub_crawl(), users_repo)


# --- add_participant_checked ----------------------------------------------

def test_an_adult_can_join_a_trip_with_a_pub_crawl() -> None:
    trip: Trip = make_trip("ana")
    trip.add_activity(pub_crawl())
    add_participant_checked(trip, make_user("luis", ADULT))
    assert trip.participant_ids == ["ana", "luis"]


def test_a_minor_cannot_join_a_trip_with_a_pub_crawl_and_the_trip_is_unchanged() -> None:
    trip: Trip = make_trip("ana")
    trip.add_activity(pub_crawl())

    with pytest.raises(UnderageParticipantError):
        add_participant_checked(trip, make_user("kid", MINOR))

    assert trip.participant_ids == ["ana"]


def test_a_minor_can_join_a_trip_with_only_guided_tours() -> None:
    trip: Trip = make_trip("ana")
    trip.add_activity(tour())
    add_participant_checked(trip, make_user("kid", MINOR))
    assert trip.participant_ids == ["ana", "kid"]


def test_a_minor_can_join_an_empty_trip() -> None:
    trip: Trip = make_trip("ana")
    add_participant_checked(trip, make_user("kid", MINOR))
    assert trip.participant_ids == ["ana", "kid"]


# --- check_trip_ages (before purchasing) -----------------------------------

def test_a_trip_where_everybody_is_old_enough_passes(users_repo: UserRepository) -> None:
    users_repo.save(make_user("luis", ADULT))
    trip: Trip = make_trip("ana", ["luis"])
    trip.add_activity(pub_crawl())
    check_trip_ages(trip, users_repo, known=[make_user("ana", ADULT)])  # does not raise


def test_a_minor_found_when_purchasing_stops_the_purchase(users_repo: UserRepository) -> None:
    users_repo.save(make_user("kid", MINOR))
    trip: Trip = make_trip("ana", ["kid"])
    trip.add_activity(pub_crawl())
    with pytest.raises(UnderageParticipantError):
        check_trip_ages(trip, users_repo, known=[make_user("ana", ADULT)])


def test_a_trip_without_restricted_activities_is_not_checked_at_all(users_repo: UserRepository) -> None:
    trip: Trip = make_trip("ghost")  # nobody is saved: it would fail if anybody were loaded
    trip.add_activity(tour())
    check_trip_ages(trip, users_repo)  # does not raise
