"""TripRepository: saves and loads trips, one JSON file per trip."""
import json
import os

from exceptions.errors import InvalidTripFileError, InvalidTripIdError, TripNotFoundError
from models.identifiers import is_safe_id
from models.trip import Trip

TRIPS_DIR: str = os.path.join("data", "trips")


class TripRepository:
    def __init__(self, directory: str = TRIPS_DIR) -> None:
        self._directory: str = directory

    def _path(self, trip_id: str) -> str:
        """Return the file of a trip, rejecting IDs that could escape the directory."""
        if not is_safe_id(trip_id):
            raise InvalidTripIdError(trip_id)
        return os.path.join(self._directory, f"{trip_id}.json")

    def save(self, trip: Trip) -> None:
        """Save a trip in <directory>/<trip_id>.json, replacing the previous version."""
        path: str = self._path(trip.trip_id)  # validate before touching the disk
        os.makedirs(self._directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(trip.to_dict(), f, indent=4)

    def load(self, trip_id: str) -> Trip:
        """Load a trip by ID. An unknown ID raises TripNotFoundError."""
        path: str = self._path(trip_id)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data: dict = json.load(f)
        except FileNotFoundError:
            raise TripNotFoundError(trip_id) from None
        except json.JSONDecodeError:
            raise InvalidTripFileError("file", "it is not valid JSON") from None

        trip: Trip = Trip.from_dict(data)
        if trip.trip_id != trip_id:
            raise InvalidTripFileError("trip_id", f"the file holds trip {trip.trip_id!r}, not {trip_id!r}")
        return trip

    def exists(self, trip_id: str) -> bool:
        return os.path.isfile(self._path(trip_id))

    def list_ids(self) -> list[str]:
        """Return the IDs of all saved trips, in alphabetical order."""
        if not os.path.isdir(self._directory):
            return []
        ids: list[str] = []
        for filename in os.listdir(self._directory):
            name, extension = os.path.splitext(filename)
            if extension == ".json" and is_safe_id(name):
                ids.append(name)
        return sorted(ids)
