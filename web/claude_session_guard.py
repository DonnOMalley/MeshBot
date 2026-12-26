"""Decides whether a Claude Code session is safe to delete, i.e. not running."""
from __future__ import annotations

import glob
import math
import os
import time

from common.constants import (
    _CLAUDE_DELETE_ERR_LIVE,
    _CLAUDE_DELETE_ERR_RECENT,
    _CLAUDE_DELETE_QUIET_SECONDS,
    _CLAUDE_PROC_DIR,
    _CLAUDE_PURGE_PATTERNS,
    _CLAUDE_TEMP_DIR,
)
from web.claude_sessions import ClaudeSessionReader

_SECONDS_PER_MINUTE: int = 60


class ClaudeSessionGuard:
    """Errs on the side of "still running".

    A session is refused when a running process has a status file for it or
    names it on its command line, or when any of its files changed recently.
    The last check covers processes the first two cannot see.
    """

    # region Protected Variables
    _home: str
    _temp: str
    _proc: str
    _reader: ClaudeSessionReader
    # endregion Protected Variables

    # region Constructor
    def __init__(self, home_dir: str, temp_dir: str | None = None, proc_dir: str = _CLAUDE_PROC_DIR) -> None:
        """Sets the folders to look in.

        Args:
            home_dir: Claude Code's folder, normally ``~/.claude``.
            temp_dir: Claude Code's per-user temporary folder.
            proc_dir: Where the running processes are listed.
        """
        self._home = os.path.expanduser(home_dir)
        self._temp = temp_dir or _CLAUDE_TEMP_DIR.format(uid=os.getuid())
        self._proc = proc_dir
        self._reader = ClaudeSessionReader(home_dir)
    # endregion Constructor

    # region Protected Functions
    def _has_process(self, session_id: str) -> bool:
        """Whether a status file or a command line ties a running process to the session."""
        found: bool = any(s["session_id"] == session_id for s in self._reader.live_sessions())
        if not found:
            for path in glob.glob(os.path.join(glob.escape(self._proc), "[0-9]*", "cmdline")):
                try:
                    with open(path, "rb") as f:
                        found = session_id.encode() in f.read()
                except OSError:
                    found = False  # the process ended, or is not ours
                if found:
                    break
        return found

    def _last_activity(self, session_id: str) -> float:
        """When anything belonging to the session last changed (epoch seconds, 0 if nothing)."""
        roots: list[str] = glob.glob(os.path.join(glob.escape(self._temp), "*", session_id))
        for pattern in _CLAUDE_PURGE_PATTERNS:
            roots += glob.glob(os.path.join(glob.escape(self._home), pattern.format(id=session_id)))
        paths: list[str] = list(roots)
        for root in roots:
            for folder, folders, files in os.walk(root):
                paths += [os.path.join(folder, name) for name in folders + files]
        latest: float = 0.0
        for path in paths:
            try:
                latest = max(latest, os.lstat(path).st_mtime)
            except OSError:
                pass  # removed while we looked
        return latest
    # endregion Protected Functions

    # region Public Functions
    def blocked_reason(self, session_id: str) -> str:
        """Why the session cannot be deleted now.

        Args:
            session_id: A well-formed session ID.

        Returns:
            The message to show, or an empty string when it can be deleted.
        """
        reason: str = ""
        if self._has_process(session_id):
            reason = _CLAUDE_DELETE_ERR_LIVE
        else:
            wait: float = self._last_activity(session_id) + _CLAUDE_DELETE_QUIET_SECONDS - time.time()
            if wait > 0:
                reason = _CLAUDE_DELETE_ERR_RECENT.format(minutes=math.ceil(wait / _SECONDS_PER_MINUTE))
        return reason
    # endregion Public Functions
