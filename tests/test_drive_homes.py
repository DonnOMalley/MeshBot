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
    assert store.record_sign_in("s1", "ann", "Ann", False)["home"] == "ann"
    store.set_home("s1", "family")
    assert store.record_sign_in("s1", "annie", "Ann", False)["home"] == "family"
    assert [u["username"] for u in store.users()] == ["annie"]


def test_unknown_user_cannot_be_assigned(tmp_path: Path) -> None:
    with pytest.raises(FileActionError):
        DriveUserStore(str(tmp_path / "users.json")).set_home("nobody", "ann")


@pytest.mark.parametrize("username", ["", "a/b", "what?"])
def test_unusable_username_gets_no_home(tmp_path: Path, username: str) -> None:
    store: DriveUserStore = DriveUserStore(str(tmp_path / "users.json"))
    assert store.record_sign_in("s1", username, "Ann", False)["home"] == ""


def test_default_home_replaces_periods_and_at_signs(tmp_path: Path) -> None:
    store: DriveUserStore = DriveUserStore(str(tmp_path / "users.json"))
    assert store.record_sign_in("s1", "ann.lee@x.com", "Ann", False)["home"] == "ann_lee_x_com"


def test_clashing_default_homes_are_numbered(tmp_path: Path) -> None:
    store: DriveUserStore = DriveUserStore(str(tmp_path / "users.json"))
    assert store.record_sign_in("s1", "a.b@x.com", "A", False)["home"] == "a_b_x_com"
    store.set_home("s1", "family")
    assert store.record_sign_in("s2", "A_b@x.com", "B", False)["home"] == "A_b_x_com_2"
    assert store.record_sign_in("s3", "a_b.x.com", "C", False)["home"] == "a_b_x_com_3"
    assert store.record_sign_in("s1", "a.b@x.com", "A", False)["home"] == "family"


def test_only_an_admin_can_have_the_whole_drive(homes: DriveHomes, tmp_path: Path) -> None:
    store: DriveUserStore = DriveUserStore(str(tmp_path / "users.json"))
    store.record_sign_in("s1", "ann", "Ann", True)
    store.record_sign_in("s2", "bob", "Bob", False)
    assert homes.existing("/") == "/"
    store.set_home("s1", "/")
    with pytest.raises(FileActionError):
        store.set_home("s2", "/")
    assert store.user("s2")["home"] == "bob"
    for opener in (homes.space, homes.create):
        with pytest.raises(FileActionError):
            opener("/")


def test_numbered_home_skips_existing_folders(homes: DriveHomes, tmp_path: Path) -> None:
    (tmp_path / "Files/A_B_2").mkdir()
    store: DriveUserStore = DriveUserStore(str(tmp_path / "users.json"))
    store.record_sign_in("s1", "a.b", "A", False, homes.folder_names())
    assert store.record_sign_in("s2", "a_b", "B", False, homes.folder_names())["home"] == "a_b_3"


def test_numbered_home_needs_a_readable_drive(tmp_path: Path) -> None:
    store: DriveUserStore = DriveUserStore(str(tmp_path / "users.json"))
    store.record_sign_in("s1", "a.b", "A", False, None)
    assert store.record_sign_in("s2", "a_b", "B", False, None)["home"] == ""


def test_new_user_does_not_get_the_parent_of_a_home(tmp_path: Path) -> None:
    store: DriveUserStore = DriveUserStore(str(tmp_path / "users.json"))
    store.record_sign_in("s1", "ann", "Ann", False)
    store.set_home("s1", "Family/ann")
    assert store.record_sign_in("s2", "family", "F", False)["home"] == "family_2"


def test_assigned_home_keeps_outer_spaces(homes: DriveHomes, tmp_path: Path) -> None:
    (tmp_path / "Files/bob ").mkdir()
    assert homes.existing("bob ") == "bob "


def test_damaged_user_file_is_not_overwritten(tmp_path: Path) -> None:
    path: Path = tmp_path / "users.json"
    path.write_text("{broken")
    with pytest.raises(FileActionError):
        DriveUserStore(str(path)).record_sign_in("s1", "ann", "Ann", False)
    assert path.read_text() == "{broken"
