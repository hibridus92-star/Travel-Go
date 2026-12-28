"""Tests for VoucherRepository: one JSON file per voucher, named after its code."""
import json
import os
from datetime import date
from pathlib import Path

import pytest

from exceptions.errors import (
    InvalidVoucherCodeError,
    InvalidVoucherFileError,
    VoucherNotFoundError,
    VoucherStorageError,
)
from models.voucher import Voucher
from repositories.voucher_repository import VoucherRepository


def make_voucher(code: str = "K7M2Q9XA") -> Voucher:
    return Voucher(code, "ana", 100, date(2026, 12, 1))


def test_a_saved_voucher_can_be_loaded_by_its_code(vouchers_repo: VoucherRepository, tmp_path: Path) -> None:
    vouchers_repo.save(make_voucher())

    assert [p.name for p in (tmp_path / "vouchers").iterdir()] == ["K7M2Q9XA.json"]  # the folder is created
    assert vouchers_repo.load("K7M2Q9XA").to_dict() == make_voucher().to_dict()


def test_a_used_voucher_is_still_used_after_loading(vouchers_repo: VoucherRepository) -> None:
    voucher: Voucher = make_voucher()
    voucher.redeem("luis", date(2026, 12, 2))
    vouchers_repo.save(voucher)

    loaded: Voucher = vouchers_repo.load("K7M2Q9XA")

    assert (loaded.redeemed_by, loaded.redeemed_on) == ("luis", date(2026, 12, 2))


def test_saving_again_replaces_the_previous_version(vouchers_repo: VoucherRepository) -> None:
    voucher: Voucher = make_voucher()
    vouchers_repo.save(voucher)
    voucher.redeem("luis", date(2026, 12, 2))
    vouchers_repo.save(voucher)

    assert vouchers_repo.load("K7M2Q9XA").redeemed_by == "luis"
    assert vouchers_repo.list_codes() == ["K7M2Q9XA"]


def test_an_unknown_code_is_not_found(vouchers_repo: VoucherRepository) -> None:
    with pytest.raises(VoucherNotFoundError) as error:
        vouchers_repo.load("ZZZZ2222")
    assert error.value.code == "ZZZZ2222"


@pytest.mark.parametrize("bad_code", ["../secret", "..\\secret", "a/b", "a b", "a.b", "", "abc\n"])
def test_an_unsafe_code_is_rejected_before_touching_the_disk(vouchers_repo: VoucherRepository, tmp_path: Path, bad_code: str) -> None:
    with pytest.raises(InvalidVoucherCodeError):
        vouchers_repo.load(bad_code)
    with pytest.raises(InvalidVoucherCodeError):
        vouchers_repo.exists(bad_code)
    assert not (tmp_path / "vouchers").exists()


def test_a_file_that_belongs_to_another_voucher_is_rejected(vouchers_repo: VoucherRepository, tmp_path: Path) -> None:
    vouchers_repo.save(make_voucher("AAAA2222"))
    (tmp_path / "vouchers" / "AAAA2222.json").rename(tmp_path / "vouchers" / "BBBB3333.json")

    with pytest.raises(InvalidVoucherFileError) as error:
        vouchers_repo.load("BBBB3333")

    assert error.value.field == "code"


def test_a_file_that_is_not_json_is_rejected_with_a_clear_error(vouchers_repo: VoucherRepository, tmp_path: Path) -> None:
    (tmp_path / "vouchers").mkdir()
    (tmp_path / "vouchers" / "BROKEN22.json").write_text("{ not json", encoding="utf-8")
    with pytest.raises(InvalidVoucherFileError):
        vouchers_repo.load("BROKEN22")


def test_exists(vouchers_repo: VoucherRepository) -> None:
    vouchers_repo.save(make_voucher())
    assert vouchers_repo.exists("K7M2Q9XA")
    assert not vouchers_repo.exists("ZZZZ2222")


# --- listing --------------------------------------------------------------

def test_there_is_nothing_to_list_before_the_first_voucher(vouchers_repo: VoucherRepository) -> None:
    assert vouchers_repo.list_codes() == []
    assert vouchers_repo.load_all() == ([], [])


def test_codes_are_listed_in_order(vouchers_repo: VoucherRepository, monkeypatch: pytest.MonkeyPatch) -> None:
    for code in ("BBBB3333", "CCCC4444", "AAAA2222"):
        vouchers_repo.save(make_voucher(code))
    # The operating system lists files in any order, so force a jumbled one.
    monkeypatch.setattr(os, "listdir", lambda directory: ["CCCC4444.json", "AAAA2222.json", "BBBB3333.json"])
    assert vouchers_repo.list_codes() == ["AAAA2222", "BBBB3333", "CCCC4444"]


def test_files_that_are_not_vouchers_are_not_listed(vouchers_repo: VoucherRepository, tmp_path: Path) -> None:
    vouchers_repo.save(make_voucher())
    (tmp_path / "vouchers" / "notes.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "vouchers" / "bad name.json").write_text("{}", encoding="utf-8")
    assert vouchers_repo.list_codes() == ["K7M2Q9XA"]


def test_a_damaged_file_does_not_hide_the_others_but_is_reported(vouchers_repo: VoucherRepository, tmp_path: Path) -> None:
    vouchers_repo.save(make_voucher())
    (tmp_path / "vouchers" / "BROKEN22.json").write_text("{ not json", encoding="utf-8")
    (tmp_path / "vouchers" / "INCOMPLE.json").write_text(json.dumps({"code": "INCOMPLE"}), encoding="utf-8")

    vouchers, unreadable = vouchers_repo.load_all()

    assert [v.code for v in vouchers] == ["K7M2Q9XA"]
    assert sorted(unreadable) == ["BROKEN22", "INCOMPLE"]


def test_storage_errors_share_a_base_exception(vouchers_repo: VoucherRepository) -> None:
    with pytest.raises(VoucherStorageError):
        vouchers_repo.load("ZZZZ2222")
    with pytest.raises(VoucherStorageError):
        vouchers_repo.load("../x")
