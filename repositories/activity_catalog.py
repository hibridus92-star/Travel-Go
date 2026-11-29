"""ActivityCatalog: the activities that the platform offers, read from a JSON file."""
from __future__ import annotations

import json
import os

from exceptions.errors import (
    ActivityNotFoundError,
    DuplicateActivityIdError,
    InvalidCatalogFileError,
)
from models.activity import Activity

CATALOG_FILE: str = os.path.join("catalog", "activities.json")


class ActivityCatalog:
    def __init__(self, activities: list[Activity]) -> None:
        self._activities: dict[str, Activity] = {}
        for activity in activities:
            if activity.activity_id in self._activities:
                raise DuplicateActivityIdError(activity.activity_id)
            self._activities[activity.activity_id] = activity

    @classmethod
    def load(cls, filename: str = CATALOG_FILE) -> ActivityCatalog:
        """Read the catalogue from a JSON file. Every entry needs a fixed 'activity_id'."""
        with open(filename, "r", encoding="utf-8") as f:
            try:
                data: object = json.load(f)
            except json.JSONDecodeError:
                raise InvalidCatalogFileError("it is not valid JSON") from None

        if not isinstance(data, dict) or not isinstance(data.get('activities'), list):
            raise InvalidCatalogFileError("the field 'activities' must be a list")

        activities: list[Activity] = []
        for position, entry in enumerate(data['activities'], start=1):
            if not isinstance(entry, dict):
                raise InvalidCatalogFileError(f"entry {position} is not an object")
            if 'activity_id' not in entry:
                raise InvalidCatalogFileError(f"entry {position}: the field 'activity_id' is missing")
            try:
                activities.append(Activity.activity_from_dict(entry))
            except KeyError as error:
                raise InvalidCatalogFileError(f"entry {position}: the field {error.args[0]!r} is missing") from None
        return cls(activities)

    def all(self) -> list[Activity]:
        """Return all the activities, in the order of the file."""
        return list(self._activities.values())

    def get(self, activity_id: str) -> Activity:
        """Return the activity with that ID, or raise ActivityNotFoundError."""
        try:
            return self._activities[activity_id]
        except KeyError:
            raise ActivityNotFoundError(activity_id) from None

    def by_city(self, city: str) -> list[Activity]:
        """Return the activities of a city. Capitals and spaces around the name are ignored."""
        wanted: str = city.strip().casefold()
        return [a for a in self._activities.values() if a.city.casefold() == wanted]

    def cities(self) -> list[str]:
        """Return the cities that have activities, in alphabetical order and without repeats."""
        return sorted({a.city for a in self._activities.values()})
