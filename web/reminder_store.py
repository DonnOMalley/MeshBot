"""The to-do reminders kept for the O'MalleyLand Reminders app."""
from __future__ import annotations

import json
import os
import threading
import uuid
from datetime import datetime

from cryptography.fernet import Fernet, InvalidToken

from common.constants import _REMINDERS_FILE, _REMINDERS_UNREADABLE
from web.reminder_store_error import ReminderStoreError


class ReminderStore:
    """Reminders in one JSON file, encrypted like the event files.

    A reminder is ``id``, ``text``, ``done`` and ``created``. Marking one done
    keeps it until it is deleted or purged. Thread-safe.
    """

    # region Protected Variables
    _path: str
    _fernet: Fernet | None
    _lock: threading.RLock
    # endregion Protected Variables

    # region Constructor
    def __init__(self, folder: str, key: bytes | None = None) -> None:
        """Initialises the store.

        Args:
            folder: Folder for the file; created on the first write.
            key: Fernet key to encrypt the file with, or None for plain JSON.
        """
        self._path = os.path.join(folder, _REMINDERS_FILE)
        self._fernet = Fernet(key) if key else None
        self._lock = threading.RLock()
    # endregion Constructor

    # region Public Functions
    def all(self) -> list[dict]:
        """Every reminder, oldest first.

        Returns:
            The reminders.

        Raises:
            ReminderStoreError: The file cannot be read.
        """
        with self._lock:
            return self._load()

    def get(self, reminder_id: str) -> dict | None:
        """One reminder.

        Args:
            reminder_id: Its id.

        Returns:
            The reminder, or None when there is none with that id.
        """
        return next((item for item in self.all() if item["id"] == reminder_id), None)

    def add(self, text: str) -> dict:
        """Adds a reminder.

        Args:
            text: What to remember.

        Returns:
            The new reminder.
        """
        reminder: dict = {
            "id": uuid.uuid4().hex,
            "text": text,
            "done": False,
            "created": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        with self._lock:
            self._save([*self._load(), reminder])
        return reminder

    def update(self, reminder_id: str, text: str | None = None, done: bool | None = None) -> dict | None:
        """Changes a reminder's text, its done mark, or both.

        Args:
            reminder_id: Its id.
            text: New text, or None to keep it.
            done: New mark, or None to keep it.

        Returns:
            The changed reminder, or None when there is none with that id.
        """
        with self._lock:
            reminders: list[dict] = self._load()
            found: dict | None = next((item for item in reminders if item["id"] == reminder_id), None)
            if found is not None:
                found["text"] = found["text"] if text is None else text
                found["done"] = found["done"] if done is None else done
                self._save(reminders)
        return found

    def delete(self, reminder_id: str) -> None:
        """Deletes a reminder for good, if it is there.

        Args:
            reminder_id: Its id.
        """
        with self._lock:
            self._save([item for item in self._load() if item["id"] != reminder_id])

    def purge_done(self) -> int:
        """Deletes every reminder marked done.

        Returns:
            How many were deleted.
        """
        with self._lock:
            reminders: list[dict] = self._load()
            kept: list[dict] = [item for item in reminders if not item["done"]]
            removed: int = len(reminders) - len(kept)
            if removed:
                self._save(kept)
        return removed
    # endregion Public Functions

    # region Protected Functions
    def _load(self) -> list[dict]:
        """The reminders on disk; empty while there is no file yet."""
        result: list[dict] = []
        if os.path.exists(self._path):
            try:
                with open(self._path, "rb") as file:
                    data: bytes = file.read()
                result = json.loads(self._fernet.decrypt(data) if self._fernet else data)
            except (OSError, InvalidToken, ValueError) as exc:
                raise ReminderStoreError(_REMINDERS_UNREADABLE) from exc
        return result

    def _save(self, reminders: list[dict]) -> None:
        """Replaces the file in one step."""
        data: bytes = json.dumps(reminders).encode("utf-8")
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        part: str = self._path + ".part"
        with open(part, "wb") as file:
            file.write(self._fernet.encrypt(data) if self._fernet else data)
        os.replace(part, self._path)
    # endregion Protected Functions
