"""Keeps each Drive user's file tools inside their home folder."""
from __future__ import annotations

import logging
import os
import threading
from http import HTTPStatus

from common.constants import (
    _DRIVE_HOME_CLAIM_NOT_TEXT,
    _DRIVE_HOME_CLAIM_OFFLINE,
    _DRIVE_HOME_CLAIM_REFUSED,
    _DRIVE_HOME_ERR_FOLDER,
    _DRIVE_HOME_ERR_RESERVED,
    _DRIVE_HOME_FROM_USERNAME,
    _DRIVE_HOME_ROOT,
    _MUSINGS_SUBDIR,
)
from web.drive_home_space import DriveHomeSpace
from web.file_action_error import FileActionError
from web.file_browser import FileBrowser
from web.file_manager import FileManager
from web.file_zipper import FileZipper


class DriveHomes:
    """Checks home folders and hands out the file tools scoped to each.

    A home is a folder below Files: never Files itself, never the musings folder,
    and never reached through a symlink. Deleted items and unfinished uploads are
    kept apart per home, so one user can't touch another's.
    """

    # region Protected Variables
    _files: FileBrowser
    _trash_dir: str
    _uploads_dir: str
    _lock: threading.Lock
    _spaces: dict[str, DriveHomeSpace]
    # endregion Protected Variables

    # region Constructor
    def __init__(self, files: FileBrowser, trash_dir: str, uploads_dir: str) -> None:
        """Initialises with no homes opened.

        Args:
            files: The browser for the whole of Files.
            trash_dir: Where the Drive moves deleted items.
            uploads_dir: Where the Drive keeps unfinished uploads.
        """
        self._files = files
        self._trash_dir = trash_dir
        self._uploads_dir = uploads_dir
        self._lock = threading.Lock()
        self._spaces = {}
    # endregion Constructor

    # region Public Functions
    def folder_names(self) -> set[str] | None:
        """Lists what is already at the top of Files.

        Returns:
            The casefolded names, or None while Files can't be read.
        """
        names: set[str] | None = None
        if self._files.available:
            try:
                names = {name.casefold() for name in os.listdir(self._files.root)}
            except OSError:
                names = None
        return names

    def clean(self, home: str) -> str:
        """Checks that *home* may be a home folder and returns it tidied.

        The folder does not have to exist.

        Args:
            home: Folder relative to Files.

        Raises:
            FileActionError: For Files itself, the musings folder, or a path that
                leaves Files or goes through a symlink.
        """
        cleaned: str = home.strip("/")
        parts: list[str] = cleaned.split("/")
        path: str | None = self._files.resolve(cleaned)
        if (
            any(part in ("", os.curdir, os.pardir) for part in parts)
            or parts[0].casefold() == _MUSINGS_SUBDIR.casefold()
            or path != os.path.join(self._files.root, *parts)
        ):
            raise FileActionError(_DRIVE_HOME_ERR_RESERVED, HTTPStatus.BAD_REQUEST)
        return cleaned

    def existing(self, home: str) -> str:
        """Like ``clean``, for a folder the admin assigns, which must already exist.

        "/", for all of Files, is also passed through. ``DriveUserStore.set_home``
        limits who can have it, and ``clean`` still refuses it, so it opens nothing
        for anyone outside the admin group.

        Args:
            home: Folder relative to Files.

        Raises:
            FileActionError: When it may not be a home folder or isn't there.
        """
        cleaned: str = home if home == _DRIVE_HOME_ROOT else self.clean(home)
        if not os.path.isdir(os.path.join(self._files.root, cleaned.strip("/"))):
            raise FileActionError(_DRIVE_HOME_ERR_FOLDER, HTTPStatus.BAD_REQUEST)
        return cleaned

    def create(self, home: str) -> None:
        """Makes a new user's home folder if it isn't there.

        Nothing is made while the drive is unplugged.

        Args:
            home: Folder relative to Files.

        Raises:
            FileActionError: When it may not be a home folder.
        """
        cleaned: str = self.clean(home)
        if self._files.available:
            os.makedirs(os.path.join(self._files.root, cleaned), exist_ok=True)

    def claimed(self, claim: object, admin: bool) -> str:
        """The home folder a ``drive_home`` claim names, making it if it isn't there.

        Args:
            claim: The claim's value, or None when the account has none. Pocket ID
                sends an all-digits value as a number.
            admin: Whether the user is in the admin group, who alone may have "/".

        Returns:
            The home, "@" unchanged for ``DriveUserStore`` to name from the
            username, or "" when the claim is missing or can't be used.
        """
        text: bool = type(claim) in (str, int)
        wanted: str = str(claim).strip() if text else ""
        # Stray spaces and slashes are typos, never part of the name: "@/" means "@".
        trimmed: str = wanted.strip("/ ")
        home: str = ""
        refused: str = ""
        if claim is not None and not text:
            refused = _DRIVE_HOME_CLAIM_NOT_TEXT
        elif trimmed == _DRIVE_HOME_FROM_USERNAME:
            home = trimmed
        elif wanted == _DRIVE_HOME_ROOT and admin:
            home = wanted
        elif wanted and not self._files.available:
            refused = _DRIVE_HOME_CLAIM_OFFLINE
        elif wanted:
            try:
                self.create(trimmed)
                home = self.clean(trimmed)
            except (FileActionError, OSError) as exc:
                refused = str(exc)
        if refused:
            logging.warning(_DRIVE_HOME_CLAIM_REFUSED.format(claim=claim, error=refused))
        return home

    def space(self, home: str) -> DriveHomeSpace:
        """The file tools for one home folder.

        They are kept, so uploads in progress and the search index carry over
        between requests. A missing folder gives tools that report unavailable.

        Args:
            home: Folder relative to Files.

        Raises:
            FileActionError: When it may not be a home folder.
        """
        cleaned: str = self.clean(home)
        with self._lock:
            space: DriveHomeSpace | None = self._spaces.get(cleaned)
            if space is None:
                browser: FileBrowser = FileBrowser(os.path.join(self._files.root, cleaned))
                manager: FileManager = FileManager(
                    browser, os.path.join(self._trash_dir, cleaned), os.path.join(self._uploads_dir, cleaned)
                )
                space = DriveHomeSpace(browser, manager, FileZipper(browser))
                self._spaces[cleaned] = space
        return space
    # endregion Public Functions
