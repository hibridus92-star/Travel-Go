"""UserRepository: saves, loads and lists users.

It wraps User.save and User.load, which keep working, and adds what they cannot do:
listing every saved user.
"""
import os

from exceptions.errors import InvalidTravelPointsBalanceError, UserStorageError
from models.identifiers import is_safe_id
from models.user import USERS_DIR, User


class UserRepository:
    def __init__(self, directory: str = USERS_DIR) -> None:
        self._directory: str = directory

    @property
    def directory(self) -> str:
        return self._directory

    def save(self, user: User) -> None:
        user.save(self._directory)

    def load(self, user_id: str) -> User:
        return User.load(user_id, self._directory)

    def list_ids(self) -> list[str]:
        """Return the IDs of all saved users, in alphabetical order."""
        if not os.path.isdir(self._directory):
            return []
        ids: list[str] = []
        for filename in os.listdir(self._directory):
            name, extension = os.path.splitext(filename)
            if extension == ".json" and is_safe_id(name):
                ids.append(name)
        return sorted(ids)

    def load_all(self) -> tuple[list[User], list[str]]:
        """Return every user that can be read, ordered by name, and the IDs of the files that cannot.

        A damaged file must not stop the others from being listed, but it must not be silent
        either, so the caller gets its ID and can warn about it.
        """
        users: list[User] = []
        unreadable: list[str] = []
        for user_id in self.list_ids():
            try:
                users.append(self.load(user_id))
            except (UserStorageError, InvalidTravelPointsBalanceError, KeyError, ValueError):
                unreadable.append(user_id)
        users.sort(key=lambda user: (user.name.casefold(), user.surname.casefold()))
        return users, unreadable
