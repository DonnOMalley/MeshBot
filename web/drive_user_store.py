"""Remembers who has signed in to the Drive and which folder is each one's home."""
from __future__ import annotations

import json
import os
import threading
import time
from http import HTTPStatus

from common.constants import (
    _DRIVE_HOME_ERR_UNKNOWN_USER,
    _DRIVE_USERS_ERR_UNREADABLE,
    _DRIVE_USERS_TEMP_SUFFIX,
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
    def _default_home(self, username: str) -> str:
        """The username when it works as one folder name, otherwise "" (the admin must choose)."""
        home: str = ""
        try:
            home = FileManager.clean_name(username)
        except FileActionError:
            home = ""
        return home
    # endregion Protected Functions

    # region Public Functions
    def record_sign_in(self, subject: str, username: str, name: str) -> dict:
        """Adds or refreshes a user who has just signed in.

        Args:
            subject: Pocket ID's permanent ID for the account.
            username: The account's username, the home folder of a new user.
            name: The name shown to the admin.

        Returns:
            The user's record: ``username``, ``name``, ``home`` and ``last_sign_in``.
        """
        with self._lock:
            users: dict[str, dict] = self._load()
            user: dict = users.get(subject, {"home": self._default_home(username)})
            user.update(username=username, name=name, last_sign_in=time.time())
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
            home: The folder, relative to Files.

        Raises:
            FileActionError: When that user has never signed in.
        """
        with self._lock:
            users: dict[str, dict] = self._load()
            if subject not in users:
                raise FileActionError(_DRIVE_HOME_ERR_UNKNOWN_USER, HTTPStatus.NOT_FOUND)
            users[subject]["home"] = home
            self._save(users)
    # endregion Public Functions
