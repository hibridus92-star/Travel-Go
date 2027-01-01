"""HostEarningRepository: persists host income independently of trips."""

import json
import os

from exceptions.errors import (
    HostEarningAlreadyExistsError,
    HostEarningError,
    HostEarningNotFoundError,
    HostEarningStorageError,
    InvalidHostEarningFileError,
    InvalidHostEarningIdError,
)
from models.host_earning import HostEarning
from models.identifiers import is_safe_id

HOST_EARNINGS_DIR: str = os.path.join("data", "host_earnings")


class HostEarningRepository:
    """Save and load one independent JSON file per host earning entry."""

    def __init__(self, directory: str = HOST_EARNINGS_DIR) -> None:
        self._directory: str = directory

    @property
    def directory(self) -> str:
        return self._directory

    def _path(self, earning_id: str) -> str:
        if not is_safe_id(earning_id):
            raise InvalidHostEarningIdError(earning_id)
        return os.path.join(self._directory, f"{earning_id}.json")

    def save(self, earning: HostEarning) -> None:
        """Save an earning; an identical existing entry is treated as a retry."""
        if not isinstance(earning, HostEarning):
            raise InvalidHostEarningFileError(
                "earning", "only HostEarning instances can be saved"
            )

        path = self._path(earning.earning_id)

        if os.path.isfile(path):
            existing = self.load(earning.earning_id)
            if existing.to_dict() != earning.to_dict():
                raise HostEarningAlreadyExistsError(earning.earning_id)
            return

        os.makedirs(self._directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as file:
            json.dump(earning.to_dict(), file, indent=4, ensure_ascii=False)

    def load(self, earning_id: str) -> HostEarning:
        """Load an earning by ID."""
        path = self._path(earning_id)

        try:
            with open(path, "r", encoding="utf-8") as file:
                data = json.load(file)
        except FileNotFoundError:
            raise HostEarningNotFoundError(earning_id) from None
        except json.JSONDecodeError:
            raise InvalidHostEarningFileError(
                "file", "it is not valid JSON"
            ) from None

        try:
            earning = HostEarning.from_dict(data)
        except HostEarningError as error:
            raise InvalidHostEarningFileError(
                "earning", str(error)
            ) from None

        if earning.earning_id != earning_id:
            raise InvalidHostEarningFileError(
                "earning_id",
                f"the file holds earning {earning.earning_id!r}, not {earning_id!r}",
            )

        return earning

    def exists(self, earning_id: str) -> bool:
        return os.path.isfile(self._path(earning_id))

    def list_ids(self) -> list[str]:
        """Return saved earning IDs in alphabetical order."""
        if not os.path.isdir(self._directory):
            return []

        earning_ids: list[str] = []
        for filename in os.listdir(self._directory):
            name, extension = os.path.splitext(filename)
            if extension == ".json" and is_safe_id(name):
                earning_ids.append(name)

        return sorted(earning_ids)

    def load_all(self) -> tuple[list[HostEarning], list[str]]:
        """Load readable earnings and report IDs of files that cannot be read."""
        earnings: list[HostEarning] = []
        unreadable: list[str] = []

        for earning_id in self.list_ids():
            try:
                earnings.append(self.load(earning_id))
            except HostEarningStorageError:
                unreadable.append(earning_id)

        return earnings, unreadable