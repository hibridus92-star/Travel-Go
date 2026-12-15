"""Passwords: only a salted hash is ever stored, never the password."""
from __future__ import annotations

import hashlib
import hmac
import os
import unicodedata

import config
from exceptions.errors import InvalidPasswordError

_KEY_LENGTH: int = 32  # bytes of the hash
_SALT_LENGTH: int = 16  # bytes of random salt
_MAX_MEMORY: int = 64 * 1024 * 1024  # scrypt needs about 128 * n * r bytes: refuse costs above this


def check_password_rules(password: str) -> str:
    """Return the password if it follows the rules, or raise InvalidPasswordError."""
    if not isinstance(password, str):
        raise InvalidPasswordError("it must be text")
    if len(password) < config.PASSWORD_MIN_LENGTH:
        raise InvalidPasswordError(f"it must have at least {config.PASSWORD_MIN_LENGTH} characters")
    if len(password) > config.PASSWORD_MAX_LENGTH:
        raise InvalidPasswordError(f"it cannot have more than {config.PASSWORD_MAX_LENGTH} characters")
    if not password.strip():
        raise InvalidPasswordError("it cannot be only spaces")
    return password


def _derive(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    # NFKC makes the same text compare equal even if a keyboard types an accent in another form.
    secret: bytes = unicodedata.normalize("NFKC", password).encode("utf-8")
    return hashlib.scrypt(secret, salt=salt, n=n, r=r, p=p, dklen=_KEY_LENGTH, maxmem=_MAX_MEMORY)


class PasswordHash:
    """A salted scrypt hash, with the parameters used to make it so it can be checked later.

    Keeping the parameters next to the hash means that the cost can be raised in config.py
    without breaking the passwords that already exist.
    """

    def __init__(self, salt: bytes, digest: bytes, n: int, r: int, p: int) -> None:
        self._salt: bytes = salt
        self._digest: bytes = digest
        self._n: int = n
        self._r: int = r
        self._p: int = p

    @classmethod
    def create(cls, password: str) -> PasswordHash:
        """Hash a new password with a new random salt. The rules are checked first."""
        check_password_rules(password)
        salt: bytes = os.urandom(_SALT_LENGTH)
        n, r, p = config.PASSWORD_SCRYPT_N, config.PASSWORD_SCRYPT_R, config.PASSWORD_SCRYPT_P
        return cls(salt, _derive(password, salt, n, r, p), n, r, p)

    def matches(self, password: str) -> bool:
        """True if the password is the one that was hashed. The comparison takes the same time either way."""
        if not isinstance(password, str):
            return False
        candidate: bytes = _derive(password, self._salt, self._n, self._r, self._p)
        return hmac.compare_digest(candidate, self._digest)

    def to_dict(self) -> dict:
        return {
            'algorithm': 'scrypt',
            'n': self._n, 'r': self._r, 'p': self._p,
            'salt': self._salt.hex(),
            'hash': self._digest.hex(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> PasswordHash:
        """Read a saved hash. Raises ValueError (or KeyError) if it cannot be a hash made by this program."""
        if data['algorithm'] != 'scrypt':
            raise ValueError(f"unknown algorithm {data['algorithm']!r}")
        n, r, p = data['n'], data['r'], data['p']
        for value in (n, r, p):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError("the cost values must be positive whole numbers")
        if n < 2 or n & (n - 1):
            raise ValueError("n must be a power of two")
        if 128 * n * r > _MAX_MEMORY:
            raise ValueError("the cost is too high")
        salt: bytes = bytes.fromhex(data['salt'])
        digest: bytes = bytes.fromhex(data['hash'])
        if len(salt) < 8 or len(digest) != _KEY_LENGTH:
            raise ValueError("the salt or the hash have the wrong size")
        return cls(salt, digest, n, r, p)
