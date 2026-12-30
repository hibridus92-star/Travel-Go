"""Host profile data and its calculated public rating."""

from exceptions.errors import InvalidHostProfileError
from models.identifiers import is_safe_id


class HostProfile:
    """Public profile for a registered user who can host activities."""

    def __init__(
        self,
        user_id: object,
        public_name: object,
        nickname: object,
        city: object,
        country: object,
        languages: object,
        positive_reference_count: object = 0,
        negative_reference_count: object = 0,
    ) -> None:
        if not isinstance(user_id, str) or not is_safe_id(user_id):
            raise InvalidHostProfileError(
                "user_id",
                user_id,
                "must contain only letters, digits, '-' and '_'",
            )

        self._user_id: str = user_id
        self._public_name: str = self._required_text("public_name", public_name)
        self._nickname: str = self._required_text("nickname", nickname)
        self._city: str = self._required_text("city", city)
        self._country: str = self._required_text("country", country)
        self._languages: list[str] = self._normalise_languages(languages)
        self._positive_reference_count: int = self._validate_reference_count(
            "positive_reference_count", positive_reference_count
        )
        self._negative_reference_count: int = self._validate_reference_count(
            "negative_reference_count", negative_reference_count
        )

    @staticmethod
    def _required_text(field: str, value: object) -> str:
        """Return stripped text or raise a host profile validation error."""
        if not isinstance(value, str) or not value.strip():
            raise InvalidHostProfileError(
                field, value, "must be non-empty text"
            )
        return value.strip()

    @staticmethod
    def _normalise_languages(languages: object) -> list[str]:
        """Validate, lowercase and deduplicate language codes."""
        if not isinstance(languages, (list, tuple)):
            raise InvalidHostProfileError(
                "languages", languages, "must be a list or tuple of language codes"
            )

        normalised: list[str] = []

        for index, language in enumerate(languages):
            if not isinstance(language, str) or not language.strip():
                raise InvalidHostProfileError(
                    f"languages[{index}]",
                    language,
                    "must be non-empty text",
                )

            code: str = language.strip().lower()
            if code not in normalised:
                normalised.append(code)

        return normalised

    @staticmethod
    def _validate_reference_count(field: str, value: object) -> int:
        """Return a non-negative integer reference counter."""
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise InvalidHostProfileError(
                field, value, "must be a non-negative integer"
            )
        return value

    @property
    def user_id(self) -> str:
        """ID of the registered user who owns this profile."""
        return self._user_id

    @property
    def public_name(self) -> str:
        """Name copied from the user's registered first and last name."""
        return self._public_name

    @property
    def nickname(self) -> str:
        """Host's independently chosen public nickname."""
        return self._nickname

    @nickname.setter
    def nickname(self, value: object) -> None:
        self._nickname = self._required_text("nickname", value)

    @property
    def city(self) -> str:
        """City copied when the host profile is created."""
        return self._city

    @property
    def country(self) -> str:
        """Country copied when the host profile is created."""
        return self._country

    @property
    def languages(self) -> list[str]:
        """Return a copy so callers cannot change the stored list indirectly."""
        return self._languages.copy()

    @languages.setter
    def languages(self, value: object) -> None:
        self._languages = self._normalise_languages(value)

    @property
    def positive_reference_count(self) -> int:
        """Number of positive references received by this host."""
        return self._positive_reference_count

    @property
    def negative_reference_count(self) -> int:
        """Number of negative references received by this host."""
        return self._negative_reference_count

    @property
    def stars(self) -> int:
        """Calculate the host's public star rating from its reference counters."""
        rating: int = (
            self._positive_reference_count // 10
            - self._negative_reference_count // 5
        )
        return max(0, min(5, rating))

    def record_positive_reference(self) -> None:
        """Increase the positive host reference counter by one."""
        self._positive_reference_count += 1

    def record_negative_reference(self) -> None:
        """Increase the negative host reference counter by one."""
        self._negative_reference_count += 1

    def to_dict(self) -> dict:
        """Return an independent JSON-compatible representation of the profile."""
        return {
            "user_id": self.user_id,
            "public_name": self.public_name,
            "nickname": self.nickname,
            "city": self.city,
            "country": self.country,
            "languages": self.languages,
            "positive_reference_count": self.positive_reference_count,
            "negative_reference_count": self.negative_reference_count,
        }

    @classmethod
    def from_dict(cls, data: object) -> "HostProfile":
        """Build a host profile from saved data."""
        if not isinstance(data, dict):
            raise InvalidHostProfileError(
                "profile", data, "must be a dictionary"
            )

        return cls(
            user_id=data.get("user_id"),
            public_name=data.get("public_name"),
            nickname=data.get("nickname"),
            city=data.get("city"),
            country=data.get("country"),
            languages=data.get("languages"),
            positive_reference_count=data.get("positive_reference_count", 0),
            negative_reference_count=data.get("negative_reference_count", 0),
        )