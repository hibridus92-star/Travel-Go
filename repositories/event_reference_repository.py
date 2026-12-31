"""EventReferenceRepository: persists activity and host references independently."""

import json
import os
from typing import TypeAlias

from exceptions.errors import (
    DuplicateEventReferenceError,
    EventReferenceError,
    EventReferenceNotFoundError,
    EventReferenceStorageError,
    InvalidEventReferenceFileError,
    InvalidEventReferenceIdError,
)
from models.activity_reference import ActivityReference
from models.host_reference import HostReference
from models.identifiers import is_safe_id

EVENT_REFERENCES_DIR: str = os.path.join("data", "event_references")

EventReference: TypeAlias = ActivityReference | HostReference


class EventReferenceRepository:
    """Save and query activity and host references as independent JSON records."""

    def __init__(self, directory: str = EVENT_REFERENCES_DIR) -> None:
        self._directory: str = directory

    @property
    def directory(self) -> str:
        return self._directory

    def _path(self, reference_id: str) -> str:
        """Return a safe reference file path."""
        if not is_safe_id(reference_id):
            raise InvalidEventReferenceIdError(reference_id)

        return os.path.join(self._directory, f"{reference_id}.json")

    @staticmethod
    def _reference_type(reference: EventReference) -> str:
        if isinstance(reference, ActivityReference):
            return "activity"
        return "host"

    def save(self, reference: EventReference) -> None:
        """Save a reference, accepting an identical retry but rejecting conflicts."""
        if not isinstance(reference, (ActivityReference, HostReference)):
            raise InvalidEventReferenceFileError(
                "reference",
                "only ActivityReference and HostReference instances can be saved",
            )

        path = self._path(reference.reference_id)

        if os.path.isfile(path):
            existing = self.load(reference.reference_id)

            if existing.to_dict() == reference.to_dict():
                return

            raise DuplicateEventReferenceError(
                reference.event_id,
                reference.author_id,
                self._reference_type(reference),
            )

        os.makedirs(self._directory, exist_ok=True)

        with open(path, "w", encoding="utf-8") as file:
            json.dump(reference.to_dict(), file, indent=4, ensure_ascii=False)

    def load(self, reference_id: str) -> EventReference:
        """Load a reference and reconstruct its concrete model type."""
        path = self._path(reference_id)

        try:
            with open(path, "r", encoding="utf-8") as file:
                data = json.load(file)
        except FileNotFoundError:
            raise EventReferenceNotFoundError(reference_id) from None
        except json.JSONDecodeError:
            raise InvalidEventReferenceFileError(
                "file", "it is not valid JSON"
            ) from None

        if not isinstance(data, dict):
            raise InvalidEventReferenceFileError(
                "reference", "the saved record must be a dictionary"
            )

        try:
            reference_type = data.get("type")

            if reference_type == "ActivityReference":
                reference: EventReference = ActivityReference.from_dict(data)
            elif reference_type == "HostReference":
                reference = HostReference.from_dict(data)
            else:
                raise InvalidEventReferenceFileError(
                    "type", f"unknown reference type {reference_type!r}"
                )

        except EventReferenceError as error:
            raise InvalidEventReferenceFileError(
                "reference", str(error)
            ) from None

        if reference.reference_id != reference_id:
            raise InvalidEventReferenceFileError(
                "reference_id",
                f"the file holds reference {reference.reference_id!r}, "
                f"not {reference_id!r}",
            )

        return reference

    def exists(self, reference_id: str) -> bool:
        return os.path.isfile(self._path(reference_id))

    def list_ids(self) -> list[str]:
        """Return saved reference IDs in alphabetical order."""
        if not os.path.isdir(self._directory):
            return []

        reference_ids: list[str] = []

        for filename in os.listdir(self._directory):
            name, extension = os.path.splitext(filename)

            if extension == ".json" and is_safe_id(name):
                reference_ids.append(name)

        return sorted(reference_ids)

    def load_all(self) -> tuple[list[EventReference], list[str]]:
        """Load readable references and report IDs of files that cannot be read."""
        references: list[EventReference] = []
        unreadable: list[str] = []

        for reference_id in self.list_ids():
            try:
                references.append(self.load(reference_id))
            except EventReferenceStorageError:
                unreadable.append(reference_id)

        return references, unreadable

    def _load_all_checked(self) -> list[EventReference]:
        """Load every reference, refusing incomplete results when files are damaged."""
        references, unreadable = self.load_all()

        if unreadable:
            raise InvalidEventReferenceFileError(
                "files",
                f"these reference files cannot be read: {', '.join(unreadable)}",
            )

        return references

    def list_for_event(self, event_id: str) -> list[EventReference]:
        """Return complete reference records associated with one occurrence."""
        return [
            reference
            for reference in self._load_all_checked()
            if reference.event_id == event_id
        ]

    def list_for_author(self, author_id: str) -> list[EventReference]:
        """Return the references privately associated with one participant."""
        return [
            reference
            for reference in self._load_all_checked()
            if reference.author_id == author_id
        ]

    def list_for_host(self, host_id: str) -> list[HostReference]:
        """Return complete host references received by one host."""
        return [
            reference
            for reference in self._load_all_checked()
            if isinstance(reference, HostReference)
            and reference.host_id == host_id
        ]

    def public_for_event(self, event_id: str) -> list[dict]:
        """Return anonymised activity and host references for one occurrence."""
        return [
            reference.to_public_dict()
            for reference in self.list_for_event(event_id)
        ]

    def public_for_host(self, host_id: str) -> list[dict]:
        """Return anonymised host references received by one host."""
        return [
            reference.to_public_dict()
            for reference in self.list_for_host(host_id)
        ]