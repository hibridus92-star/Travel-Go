"""HostEventRepository: persists host event occurrences independently of trips."""

import json
import os

from exceptions.errors import (
    ActivityError,
    HostEventNotFoundError,
    HostEventStorageError,
    InvalidHostEventFileError,
    InvalidHostEventIdError,
)
from models.activity import Activity
from models.host_event import HostEvent
from models.identifiers import is_safe_id

HOST_EVENTS_DIR: str = os.path.join("data", "host_events")


class HostEventRepository:
    """Save and load one JSON file per host event occurrence."""

    def __init__(self, directory: str = HOST_EVENTS_DIR) -> None:
        self._directory: str = directory

    @property
    def directory(self) -> str:
        return self._directory

    def _path(self, event_id: str) -> str:
        """Return the event file path after validating its ID."""
        if not is_safe_id(event_id):
            raise InvalidHostEventIdError(event_id)

        return os.path.join(self._directory, f"{event_id}.json")

    def save(self, event: HostEvent) -> None:
        """Save or replace one host event occurrence."""
        if not isinstance(event, HostEvent):
            raise InvalidHostEventFileError(
                "event", "only HostEvent instances can be saved"
            )

        path: str = self._path(event.event_id)
        os.makedirs(self._directory, exist_ok=True)

        with open(path, "w", encoding="utf-8") as file:
            json.dump(event.to_dict(), file, indent=4, ensure_ascii=False)

    def load(self, event_id: str) -> HostEvent:
        """Load an occurrence by ID."""
        path: str = self._path(event_id)

        try:
            with open(path, "r", encoding="utf-8") as file:
                data: object = json.load(file)
        except FileNotFoundError:
            raise HostEventNotFoundError(event_id) from None
        except json.JSONDecodeError:
            raise InvalidHostEventFileError(
                "file", "it is not valid JSON"
            ) from None

        try:
            activity: Activity = Activity.activity_from_dict(data)
        except (ActivityError, KeyError, TypeError, ValueError) as error:
            raise InvalidHostEventFileError(
                "event", str(error)
            ) from None

        if not isinstance(activity, HostEvent):
            raise InvalidHostEventFileError(
                "type", "the saved activity is not a HostEvent"
            )

        if activity.event_id != event_id:
            raise InvalidHostEventFileError(
                "event_id",
                f"the file holds event {activity.event_id!r}, not {event_id!r}",
            )

        return activity

    def exists(self, event_id: str) -> bool:
        """Return whether an occurrence file exists."""
        return os.path.isfile(self._path(event_id))

    def list_ids(self) -> list[str]:
        """Return all valid saved event IDs in alphabetical order."""
        if not os.path.isdir(self._directory):
            return []

        event_ids: list[str] = []

        for filename in os.listdir(self._directory):
            name, extension = os.path.splitext(filename)

            if extension == ".json" and is_safe_id(name):
                event_ids.append(name)

        return sorted(event_ids)

    def load_all(self) -> tuple[list[HostEvent], list[str]]:
        """Load readable occurrences and report IDs of files that cannot be read."""
        events: list[HostEvent] = []
        unreadable: list[str] = []

        for event_id in self.list_ids():
            try:
                events.append(self.load(event_id))
            except HostEventStorageError:
                unreadable.append(event_id)

        return events, unreadable