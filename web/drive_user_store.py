"""Remembers who has signed in to the Drive and which folder is each one's home."""
from __future__ import annotations

import json
import os
import threading
import time
from http import HTTPStatus

from common.constants import (
    _DRIVE_HOME_FROM_USERNAME,
    _DRIVE_HOME_NAME_REPLACED,
    _DRIVE_HOME_NAME_SUBSTITUTE,
    _DRIVE_HOME_ERR_ROOT,
    _DRIVE_HOME_ERR_UNKNOWN_USER,
    _DRIVE_HOME_ROOT,
    _DRIVE_USERS_ERR_UNREADABLE,
    _DRIVE_USERS_TEMP_SUFFIX,
    _MUSINGS_SUBDIR,
)
from web.file_action_error import FileActionError
from web.file_manager import FileManager


class DriveUserStore:
    """The Drive's users, kept in a JSON file and keyed by their Pocket ID subject.

    The subject never changes, so a renamed account keeps its home folder. A
    file that exists but can't be read is an error, never an empty list: starting
    over would undo the home folders the admin has chosen.
    """

    # region Protected Variables
    _path: str
    _lock: threading.Lock
    # endregion Protected Variables

    # region Constructor
    def __init__(self, path: str) -> None:
        """Initialises the store.

        Args:
            path: The JSON file; it is made on the first sign-in.
        """
        self._path = path
        self._lock = threading.Lock()
    # endregion Constructor

    # region Protected Functions
    def _load(self) -> dict[str, dict]:
        """Every record by subject; raises ``FileActionError`` when the file is damaged."""
        users: dict[str, dict] = {}
        if os.path.exists(self._path):
            try:
                with open(self._path, encoding="utf-8") as file:
                    users = json.load(file)
            except (OSError, ValueError):
                raise FileActionError(
                    _DRIVE_USERS_ERR_UNREADABLE.format(path=self._path), HTTPStatus.INTERNAL_SERVER_ERROR
                )
        return users

    def _save(self, users: dict[str, dict]) -> None:
        """Writes the records to a temporary file and swaps it in."""
        os.makedirs(os.path.dirname(self._path) or os.curdir, exist_ok=True)
        temp: str = self._path + _DRIVE_USERS_TEMP_SUFFIX
        with open(temp, "w", encoding="utf-8") as file:
            json.dump(users, file, indent=2)
        os.replace(temp, self._path)

    def _folder_name(self, username: str) -> str:
        """The username with periods and at signs replaced, or "" when that isn't a folder name."""
        replaced: str = username.translate(
            str.maketrans(dict.fromkeys(_DRIVE_HOME_NAME_REPLACED, _DRIVE_HOME_NAME_SUBSTITUTE))
        )
        name: str = ""
        try:
            name = FileManager.clean_name(replaced)
        except FileActionError:
            name = ""
        return name

    def _username_home(self, username: str, others: list[dict], folders: set[str] | None) -> str:
        """A home folder name from the username that no user or folder already has.

        Another user has a name when it is their home or holds it, or is the one
        their username gives. A number is added until the name is free.

        Returns:
            The name, or "" when the username doesn't work as one, or *folders* is
            None so existing folders can't be ruled out.
        """
        taken: set[str] = {_MUSINGS_SUBDIR.casefold()}
        for other in others:
            taken.add(str(other["home"]).casefold().split("/")[0])
            taken.add(self._folder_name(str(other["username"])).casefold())
        base: str = self._folder_name(username) if folders is not None else ""
        home: str = base
        number: int = 1
        while home and home.casefold() in taken | folders:
            number += 1
            home = self._folder_name(f"{base}{_DRIVE_HOME_NAME_SUBSTITUTE}{number}")
        return home
    # endregion Protected Functions

    # region Public Functions
    def record_sign_in(
        self, subject: str, username: str, name: str, admin: bool, home: str = "",
        folders: set[str] | None = None,
    ) -> dict:
        """Adds or refreshes a user who has just signed in.

        Args:
            subject: Pocket ID's permanent ID for the account.
            username: The account's username.
            name: The name shown to the admin.
            admin: Whether they are in the admin group, as of this sign-in.
            home: The home folder from their claim, "" for none, or "@" for one
                named after the username. Only used while they have none, so it
                never replaces one already set.
            folders: Casefolded names already at the top of the Drive, or None when
                it can't be read. Only used for "@".

        Returns:
            The user's record: ``username``, ``name``, ``admin``, ``home`` and ``last_sign_in``.
        """
        with self._lock:
            users: dict[str, dict] = self._load()
            user: dict = users.get(subject, {"home": ""})
            if not user["home"]:
                # Chosen under the lock, so two first sign-ins can't get the same name.
                if home == _DRIVE_HOME_FROM_USERNAME:
                    others: list[dict] = [other for key, other in users.items() if key != subject]
                    home = self._username_home(username, others, folders)
                user["home"] = home
            user.update(username=username, name=name, admin=admin, last_sign_in=time.time())
            users[subject] = user
            self._save(users)
        return dict(user)

    def user(self, subject: str) -> dict | None:
        """One user's record, or None if they have never signed in.

        Args:
            subject: Pocket ID's ID for the account.
        """
        with self._lock:
            found: dict | None = self._load().get(subject)
        return found

    def users(self) -> list[dict]:
        """Every user who has signed in, by username, each with its ``subject``."""
        with self._lock:
            users: dict[str, dict] = self._load()
        records: list[dict] = [{**user, "subject": subject} for subject, user in users.items()]
        records.sort(key=lambda u: str(u["username"]).casefold())
        return records

    def set_home(self, subject: str, home: str) -> None:
        """Changes a user's home folder. The caller has checked the folder.

        Args:
            subject: Pocket ID's ID for the account.
            home: The folder, relative to Files, or "/" for all of it.

        Raises:
            FileActionError: When that user has never signed in, or for "/" when
                they weren't in the admin group at their last sign-in.
        """
        with self._lock:
            users: dict[str, dict] = self._load()
            if subject not in users:
                raise FileActionError(_DRIVE_HOME_ERR_UNKNOWN_USER, HTTPStatus.NOT_FOUND)
            if home == _DRIVE_HOME_ROOT and not users[subject].get("admin"):
                raise FileActionError(_DRIVE_HOME_ERR_ROOT, HTTPStatus.BAD_REQUEST)
            users[subject]["home"] = home
            self._save(users)

    def remove(self, subject: str) -> None:
        """Forgets a user. Their home folder and files stay where they are.

        The caller has checked that they are no longer active.

        Args:
            subject: Pocket ID's ID for the account.

        Raises:
            FileActionError: When that user has never signed in.
        """
        with self._lock:
            users: dict[str, dict] = self._load()
            if subject not in users:
                raise FileActionError(_DRIVE_HOME_ERR_UNKNOWN_USER, HTTPStatus.NOT_FOUND)
            del users[subject]
            self._save(users)
    # endregion Public Functions
