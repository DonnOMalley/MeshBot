"""Which Claude Code sessions the admin has pinned on the Claude page."""
from __future__ import annotations

import json
import os

from common.constants import _CLAUDE_PINS_FILE


class ClaudeSessionPins:
    """Keeps the pinned session IDs in a small JSON file in the bot's data folder.

    Claude Code's own folder is left alone. Callers serialise changes: the web
    server holds its session lock around :meth:`set_pinned`.
    """

    # region Protected Variables
    _path: str
    # endregion Protected Variables

    # region Constructor
    def __init__(self, data_dir: str) -> None:
        """Sets where the pins are stored.

        Args:
            data_dir: The bot's data folder.
        """
        self._path = os.path.join(data_dir, _CLAUDE_PINS_FILE)
    # endregion Constructor

    # region Public Functions
    def pinned(self) -> set[str]:
        """The pinned session IDs.

        Returns:
            Empty when nothing is pinned or the file cannot be read.
        """
        data: object = None
        try:
            with open(self._path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            pass  # no file yet, or a damaged one
        result: set[str] = {v for v in data if isinstance(v, str)} if isinstance(data, list) else set()
        return result

    def set_pinned(self, session_id: str, pinned: bool) -> None:
        """Pins or unpins a session.

        Args:
            session_id: The session's ID.
            pinned: True to pin it, False to unpin it.

        Raises:
            OSError: When the file cannot be written.
        """
        current: set[str] = self.pinned()
        wanted: set[str] = current | {session_id} if pinned else current - {session_id}
        if wanted != current:
            os.makedirs(os.path.dirname(self._path), exist_ok=True)
            temp: str = self._path + ".tmp"
            with open(temp, "w", encoding="utf-8") as f:
                json.dump(sorted(wanted), f)
            os.replace(temp, self._path)  # readers never see half a file
    # endregion Public Functions
