"""Immutable participant references about a completed host activity."""

from dataclasses import dataclass
from datetime import datetime

from exceptions.errors import InvalidEventReferenceError
from models.identifiers import is_safe_id


def _validate_id(field: str, value: object) -> str:
    if not is_safe_id(value):
        raise InvalidEventReferenceError(
            field, value, "must contain only letters, digits, '-' and '_'"
        )
    return value


def _validate_opinion(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InvalidEventReferenceError(
            "opinion", value, "must be non-empty text"
        )
    return value.strip()


def _validate_stars(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
        raise InvalidEventReferenceError(
            "stars", value, "must be an integer between 1 and 5"
        )
    return value


def _validate_published_at(value: object) -> datetime:
    if not isinstance(value, datetime):
        raise InvalidEventReferenceError(
            "published_at", value, "must be a datetime"
        )
    if value.tzinfo is not None:
        raise InvalidEventReferenceError(
            "published_at", value, "must not have a timezone"
        )
    return value


@dataclass(frozen=True)
class ActivityReference:
    """One participant's immutable rating and opinion of an event occurrence."""

    reference_id: str
    trip_id: str
    event_id: str
    author_id: str
    stars: int
    opinion: str
    published_at: datetime

    def __post_init__(self) -> None:
        _validate_id("reference_id", self.reference_id)
        _validate_id("trip_id", self.trip_id)
        _validate_id("event_id", self.event_id)
        _validate_id("author_id", self.author_id)

        object.__setattr__(self, "stars", _validate_stars(self.stars))
        object.__setattr__(self, "opinion", _validate_opinion(self.opinion))
        object.__setattr__(
            self, "published_at", _validate_published_at(self.published_at)
        )

    def to_dict(self) -> dict:
        """Return the complete private record for persistence."""
        return {
            "type": "ActivityReference",
            "reference_id": self.reference_id,
            "trip_id": self.trip_id,
            "event_id": self.event_id,
            "author_id": self.author_id,
            "stars": self.stars,
            "opinion": self.opinion,
            "published_at": self.published_at.isoformat(),
        }

    def to_public_dict(self) -> dict:
        """Return public content without exposing the author's identity."""
        return {
            "reference_id": self.reference_id,
            "event_id": self.event_id,
            "stars": self.stars,
            "opinion": self.opinion,
            "published_at": self.published_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ActivityReference":
        """Rebuild a reference from its saved dictionary."""
        if not isinstance(data, dict):
            raise InvalidEventReferenceError(
                "data", data, "must be a dictionary"
            )

        if data.get("type") != "ActivityReference":
            raise InvalidEventReferenceError(
                "type", data.get("type"), "must be 'ActivityReference'"
            )

        try:
            published_at = datetime.fromisoformat(data["published_at"])
            return cls(
                reference_id=data["reference_id"],
                trip_id=data["trip_id"],
                event_id=data["event_id"],
                author_id=data["author_id"],
                stars=data["stars"],
                opinion=data["opinion"],
                published_at=published_at,
            )
        except InvalidEventReferenceError:
            raise
        except (KeyError, TypeError, ValueError) as error:
            raise InvalidEventReferenceError(
                "file", data, str(error)
            ) from None