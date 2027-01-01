"""Tests for Drive users and their home folders."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from web.drive_homes import DriveHomes
from web.drive_user_store import DriveUserStore
from web.file_action_error import FileActionError
from web.file_browser import FileBrowser


@pytest.fixture
def homes(tmp_path: Path) -> DriveHomes:
    for folder in ("Files/ann", "Files/bob", "Files/musings"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "Files/bob/secret.txt").write_text("bob")
    files: FileBrowser = FileBrowser(str(tmp_path / "Files"))
    return DriveHomes(files, str(tmp_path / "trash"), str(tmp_path / "uploads"))


@pytest.mark.parametrize("home", ["", "/", ".", "..", "ann/..", "ann/../bob", "musings", "Musings/work"])
def test_reserved_homes_are_refused(homes: DriveHomes, home: str) -> None:
    with pytest.raises(FileActionError):
        homes.clean(home)


def test_symlinked_home_is_refused(homes: DriveHomes, tmp_path: Path) -> None:
    os.symlink(tmp_path / "Files/bob", tmp_path / "Files/link")
    with pytest.raises(FileActionError):
        homes.space("link")


def test_space_cannot_reach_another_home(homes: DriveHomes) -> None:
    browser: FileBrowser = homes.space("ann").browser
    assert browser.listing("")["entries"] == []
    assert browser.listing("../bob") is None
    assert browser.file_path("../bob/secret.txt") is None
    assert browser.search("secret")["total"] == 0


def test_delete_goes_to_the_homes_own_trash(homes: DriveHomes, tmp_path: Path) -> None:
    homes.space("bob").manager.delete("secret.txt")
    assert len(list((tmp_path / "trash/bob").glob("*/secret.txt"))) == 1


def test_assigned_home_must_exist(homes: DriveHomes) -> None:
    assert homes.existing("/bob/") == "bob"
    with pytest.raises(FileActionError):
        homes.existing("nobody")


def test_create_makes_a_new_home(homes: DriveHomes, tmp_path: Path) -> None:
    homes.create("cat")
    assert (tmp_path / "Files/cat").is_dir()


def test_sign_in_keeps_the_assigned_home(tmp_path: Path) -> None:
    store: DriveUserStore = DriveUserStore(str(tmp_path / "users.json"))
    assert store.record_sign_in("s1", "ann", "Ann", False, "ann")["home"] == "ann"
    store.set_home("s1", "family")
    assert store.record_sign_in("s1", "annie", "Ann", False)["home"] == "family"
    assert [u["username"] for u in store.users()] == ["annie"]


def test_unknown_user_cannot_be_assigned(tmp_path: Path) -> None:
    with pytest.raises(FileActionError):
        DriveUserStore(str(tmp_path / "users.json")).set_home("nobody", "ann")


def test_claim_names_and_makes_the_home(homes: DriveHomes, tmp_path: Path) -> None:
    assert homes.claimed("/Family/cat/", False) == "Family/cat"
    assert (tmp_path / "Files/Family/cat").is_dir()
    assert homes.claimed(2027, False) == "2027"


@pytest.mark.parametrize("claim", ["@ ", " @", "@/", "/@"])
def test_a_mistyped_at_claim_still_means_at(homes: DriveHomes, tmp_path: Path, claim: str) -> None:
    assert homes.claimed(claim, False) == "@"
    assert not (tmp_path / "Files/@").exists()


def test_claim_is_trimmed(homes: DriveHomes, tmp_path: Path) -> None:
    assert homes.claimed(" ann /", False) == "ann"
    assert not (tmp_path / "Files/ann ").exists()


def test_claim_waits_for_the_drive(tmp_path: Path) -> None:
    files: FileBrowser = FileBrowser(str(tmp_path / "unplugged"))
    homes: DriveHomes = DriveHomes(files, str(tmp_path / "trash"), str(tmp_path / "uploads"))
    assert homes.claimed("ann", False) == ""


def test_claim_of_the_wrong_type_is_logged(homes: DriveHomes, caplog: pytest.LogCaptureFixture) -> None:
    assert homes.claimed(["ann"], False) == ""
    assert "drive_home" in caplog.text


@pytest.mark.parametrize("claim", [None, "", "  ", "/", "..", "musings", "bob/secret.txt", True, ["ann"]])
def test_unusable_claim_gives_no_home(homes: DriveHomes, claim: object) -> None:
    assert homes.claimed(claim, False) == ""


def test_only_an_admin_claim_can_name_the_whole_drive(homes: DriveHomes) -> None:
    assert homes.claimed("/", True) == "/"


def test_claim_only_fills_an_empty_home(tmp_path: Path) -> None:
    store: DriveUserStore = DriveUserStore(str(tmp_path / "users.json"))
    assert store.record_sign_in("s1", "ann", "Ann", False)["home"] == ""
    assert store.record_sign_in("s1", "ann", "Ann", False, "ann")["home"] == "ann"
    assert store.record_sign_in("s1", "ann", "Ann", False, "other")["home"] == "ann"


def _from_username(store: DriveUserStore, subject: str, username: str, folders: set[str] | None) -> str:
    return store.record_sign_in(subject, username, "N", False, "@", folders)["home"]


def test_at_claim_replaces_periods_and_at_signs(tmp_path: Path) -> None:
    store: DriveUserStore = DriveUserStore(str(tmp_path / "users.json"))
    assert _from_username(store, "s1", "ann.lee@x.com", set()) == "ann_lee_x_com"


def test_at_claim_never_reuses_a_folder_or_a_name(homes: DriveHomes, tmp_path: Path) -> None:
    (tmp_path / "Files/A_B_2").mkdir()
    (tmp_path / "Files/a_b").mkdir()
    store: DriveUserStore = DriveUserStore(str(tmp_path / "users.json"))
    assert _from_username(store, "s1", "a.b", homes.folder_names()) == "a_b_3"
    assert _from_username(store, "s2", "a_b", homes.folder_names()) == "a_b_4"
    assert _from_username(store, "s3", "musings", set()) == "musings_2"


def test_at_claim_does_not_count_the_users_own_record(tmp_path: Path) -> None:
    store: DriveUserStore = DriveUserStore(str(tmp_path / "users.json"))
    store.record_sign_in("s1", "ann", "Ann", False)
    assert _from_username(store, "s1", "ann", set()) == "ann"


@pytest.mark.parametrize("username,folders", [("", set()), ("a/b", set()), ("ann", None)])
def test_at_claim_without_a_safe_name_gives_no_home(
    tmp_path: Path, username: str, folders: set[str] | None
) -> None:
    store: DriveUserStore = DriveUserStore(str(tmp_path / "users.json"))
    assert _from_username(store, "s1", username, folders) == ""


def test_only_an_admin_can_have_the_whole_drive(homes: DriveHomes, tmp_path: Path) -> None:
    store: DriveUserStore = DriveUserStore(str(tmp_path / "users.json"))
    store.record_sign_in("s1", "ann", "Ann", True)
    store.record_sign_in("s2", "bob", "Bob", False, "bob")
    assert homes.existing("/") == "/"
    store.set_home("s1", "/")
    with pytest.raises(FileActionError):
        store.set_home("s2", "/")
    assert store.user("s2")["home"] == "bob"
    for opener in (homes.space, homes.create):
        with pytest.raises(FileActionError):
            opener("/")


def test_assigned_home_keeps_outer_spaces(homes: DriveHomes, tmp_path: Path) -> None:
    (tmp_path / "Files/bob ").mkdir()
    assert homes.existing("bob ") == "bob "


def test_damaged_user_file_is_not_overwritten(tmp_path: Path) -> None:
    path: Path = tmp_path / "users.json"
    path.write_text("{broken")
    with pytest.raises(FileActionError):
        DriveUserStore(str(path)).record_sign_in("s1", "ann", "Ann", False)
    assert path.read_text() == "{broken"
