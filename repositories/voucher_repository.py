"""VoucherRepository: saves and loads vouchers, one JSON file per voucher, named after its code."""
import json
import os

from exceptions.errors import (
    InvalidVoucherCodeError,
    InvalidVoucherFileError,
    VoucherNotFoundError,
    VoucherStorageError,
)
from models.identifiers import is_safe_id
from models.voucher import Voucher

VOUCHERS_DIR: str = os.path.join("data", "vouchers")


class VoucherRepository:
    def __init__(self, directory: str = VOUCHERS_DIR) -> None:
        self._directory: str = directory

    def _path(self, code: str) -> str:
        """Return the file of a voucher, rejecting codes that could escape the directory."""
        if not is_safe_id(code):
            raise InvalidVoucherCodeError(code)
        return os.path.join(self._directory, f"{code}.json")

    def save(self, voucher: Voucher) -> None:
        path: str = self._path(voucher.code)  # validate before touching the disk
        os.makedirs(self._directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(voucher.to_dict(), f, indent=4)

    def load(self, code: str) -> Voucher:
        """Load a voucher by code. An unknown code raises VoucherNotFoundError."""
        path: str = self._path(code)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data: dict = json.load(f)
        except FileNotFoundError:
            raise VoucherNotFoundError(code) from None
        except json.JSONDecodeError:
            raise InvalidVoucherFileError("file", "it is not valid JSON") from None

        voucher: Voucher = Voucher.from_dict(data)
        if voucher.code != code:
            raise InvalidVoucherFileError("code", f"the file holds voucher {voucher.code!r}, not {code!r}")
        return voucher

    def exists(self, code: str) -> bool:
        return os.path.isfile(self._path(code))

    def list_codes(self) -> list[str]:
        """Return the codes of all saved vouchers, in alphabetical order."""
        if not os.path.isdir(self._directory):
            return []
        codes: list[str] = []
        for filename in os.listdir(self._directory):
            name, extension = os.path.splitext(filename)
            if extension == ".json" and is_safe_id(name):
                codes.append(name)
        return sorted(codes)

    def load_all(self) -> tuple[list[Voucher], list[str]]:
        """Return every voucher that can be read and the codes of the files that cannot."""
        vouchers: list[Voucher] = []
        unreadable: list[str] = []
        for code in self.list_codes():
            try:
                vouchers.append(self.load(code))
            except (VoucherStorageError, KeyError, ValueError):
                unreadable.append(code)
        return vouchers, unreadable
