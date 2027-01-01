"""Immutable participant references about a host."""

from dataclasses import dataclass
from datetime import datetime

from exceptions.errors import InvalidEventReferenceError

from models.activity_reference import (
    _validate_id,
    _validate_opinion,
    _validate_published_at,
)


def _validate_positive(value: object) -> bool:
    if not isinstance(value, bool):
        raise InvalidEventReferenceError(
            "is_positive", value, "must be a boolean"
        )
    return value


@dataclass(frozen=True)
class HostReference:
    """One participant's immutable positive or negative host reference."""

    reference_id: str
    trip_id: str
    event_id: str
    author_id: str
    host_id: str
    is_positive: bool
    opinion: str
    published_at: datetime

    def __post_init__(self) -> None:
        _validate_id("reference_id", self.reference_id)
        _validate_id("trip_id", self.trip_id)
        _validate_id("event_id", self.event_id)
        _validate_id("author_id", self.author_id)
        _validate_id("host_id", self.host_id)

        if self.author_id == self.host_id:
            raise InvalidEventReferenceError(
                "author_id",
                self.author_id,
                "a host cannot reference themselves",
            )

        object.__setattr__(
            self, "is_positive", _validate_positive(self.is_positive)
        )
        object.__setattr__(self, "opinion", _validate_opinion(self.opinion))
        object.__setattr__(
            self, "published_at", _validate_published_at(self.published_at)
        )

    def to_dict(self) -> dict:
        """Return the complete private record for persistence."""
        return {
            "type": "HostReference",
            "reference_id": self.reference_id,
            "trip_id": self.trip_id,
            "event_id": self.event_id,
            "author_id": self.author_id,
            "host_id": self.host_id,
            "is_positive": self.is_positive,
            "opinion": self.opinion,
            "published_at": self.published_at.isoformat(),
        }

    def to_public_dict(self) -> dict:
        """Return public content without exposing the author's identity."""
        return {
            "reference_id": self.reference_id,
            "event_id": self.event_id,
            "is_positive": self.is_positive,
            "opinion": self.opinion,
            "published_at": self.published_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "HostReference":
        """Rebuild a reference from its saved dictionary."""
        if not isinstance(data, dict):
            raise InvalidEventReferenceError(
                "data", data, "must be a dictionary"
            )

        if data.get("type") != "HostReference":
            raise InvalidEventReferenceError(
                "type", data.get("type"), "must be 'HostReference'"
            )

        try:
            published_at = datetime.fromisoformat(data["published_at"])
            return cls(
                reference_id=data["reference_id"],
                trip_id=data["trip_id"],
                event_id=data["event_id"],
                author_id=data["author_id"],
                host_id=data["host_id"],
                is_positive=data["is_positive"],
                opinion=data["opinion"],
                published_at=published_at,
            )
        except InvalidEventReferenceError:
            raise
        except (KeyError, TypeError, ValueError) as error:
            raise InvalidEventReferenceError(
                "file", data, str(error)
            ) from None