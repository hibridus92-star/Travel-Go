"""TipRepository: persists tips independently of trips and users."""

import json
import os

from decimal import Decimal

from exceptions.errors import (
    DuplicateTipError,
    InvalidTipFileError,
    InvalidTipIdError,
    TipError,
    TipNotFoundError,
    TipStorageError,
)
from models.identifiers import is_safe_id
from models.tip import Tip

TIPS_DIR: str = os.path.join("data", "tips")


class TipRepository:
    """Save and query one independent JSON file per tip."""

    def __init__(self, directory: str = TIPS_DIR) -> None:
        self._directory: str = directory

    @property
    def directory(self) -> str:
        return self._directory

    def _path(self, tip_id: str) -> str:
        if not is_safe_id(tip_id):
            raise InvalidTipIdError(tip_id)
        return os.path.join(self._directory, f"{tip_id}.json")

    def save(self, tip: Tip) -> None:
        """Save a tip, treating an identical retry as successful."""
        if not isinstance(tip, Tip):
            raise InvalidTipFileError("tip", "only Tip instances can be saved")

        path = self._path(tip.tip_id)

        if os.path.isfile(path):
            existing = self.load(tip.tip_id)
            if existing == tip:
                return
            raise DuplicateTipError(tip.event_id, tip.tipper_id)

        # Enforce one tip per participant and occurrence, even if a different
        # tip ID is supplied by another caller.
        for existing in self._load_all_checked():
            if (
                existing.event_id == tip.event_id
                and existing.tipper_id == tip.tipper_id
            ):
                raise DuplicateTipError(tip.event_id, tip.tipper_id)

        os.makedirs(self._directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as file:
            json.dump(tip.to_dict(), file, indent=4, ensure_ascii=False)

    def load(self, tip_id: str) -> Tip:
        """Load a tip by its ID."""
        path = self._path(tip_id)

        try:
            with open(path, "r", encoding="utf-8") as file:
                data = json.load(file)
        except FileNotFoundError:
            raise TipNotFoundError(tip_id) from None
        except json.JSONDecodeError:
            raise InvalidTipFileError("file", "it is not valid JSON") from None

        try:
            tip = Tip.from_dict(data)
        except TipError as error:
            raise InvalidTipFileError("tip", str(error)) from None

        if tip.tip_id != tip_id:
            raise InvalidTipFileError(
                "tip_id",
                f"the file holds tip {tip.tip_id!r}, not {tip_id!r}",
            )

        return tip

    def exists(self, tip_id: str) -> bool:
        return os.path.isfile(self._path(tip_id))

    def list_ids(self) -> list[str]:
        """Return saved tip IDs in alphabetical order."""
        if not os.path.isdir(self._directory):
            return []

        tip_ids: list[str] = []
        for filename in os.listdir(self._directory):
            name, extension = os.path.splitext(filename)
            if extension == ".json" and is_safe_id(name):
                tip_ids.append(name)

        return sorted(tip_ids)

    def load_all(self) -> tuple[list[Tip], list[str]]:
        """Load readable tips and report IDs of files that cannot be read."""
        tips: list[Tip] = []
        unreadable: list[str] = []

        for tip_id in self.list_ids():
            try:
                tips.append(self.load(tip_id))
            except TipStorageError:
                unreadable.append(tip_id)

        return tips, unreadable

    def _load_all_checked(self) -> list[Tip]:
        """Require complete readable data for financial summaries and uniqueness."""
        tips, unreadable = self.load_all()

        if unreadable:
            raise InvalidTipFileError(
                "files",
                f"these tip files cannot be read: {', '.join(unreadable)}",
            )

        return tips

    def list_for_tipper(self, tipper_id: str) -> list[Tip]:
        """Return the private tip history for one participant."""
        return [
            tip
            for tip in self._load_all_checked()
            if tip.tipper_id == tipper_id
        ]

    def summary_for_host(self, host_id: str) -> tuple[int, Decimal]:
        """Return only tip count and host total, never the tippers' identities."""
        host_tips = [
            tip
            for tip in self._load_all_checked()
            if tip.host_id == host_id
        ]

        total = sum(
            (tip.host_amount for tip in host_tips),
            Decimal("0.00"),
        )

        return len(host_tips), total