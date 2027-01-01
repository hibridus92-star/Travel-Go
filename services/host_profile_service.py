"""Services for creating and managing host profiles."""

from exceptions.errors import HostNotEligibleError
from models.host_profile import HostProfile
from models.user import User
from repositories.user_repository import UserRepository
from services.profile_service import host_progress


def create_host_profile(
    users: UserRepository,
    user: User,
    nickname: str,
) -> HostProfile:
    """Create, attach and save a host profile when the user is eligible.

    Eligibility is checked dynamically from the user's current purchase history,
    amount actually paid and registered languages.

    The public name, city and country are copied from the user at creation time.
    Later changes to the user's personal profile do not change these host details.
    """
    progress = host_progress(user)

    if not progress.meets_requirements:
        raise HostNotEligibleError(user.user_id, progress)

    profile = HostProfile(
        user_id=user.user_id,
        public_name=f"{user.name} {user.surname}",
        nickname=nickname,
        city=user.city,
        country=user.country,
        languages=user.languages,
    )

    user.attach_host_profile(profile)
    users.save(user)

    return profile