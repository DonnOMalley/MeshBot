"""Removes what is left of Claude Code sessions whose transcript is gone."""
from __future__ import annotations

import glob
import json
import os
import threading
import time
from typing import Callable

from common.constants import (
    _CLAUDE_CLEANUP_ERR_LOG,
    _CLAUDE_CLEANUP_FIRST_DELAY_SECONDS,
    _CLAUDE_CLEANUP_INTERVAL_SECONDS,
    _CLAUDE_CLEANUP_LOG,
    _CLAUDE_CLEANUP_MIN_AGE_SECONDS,
    _CLAUDE_CLI_CACHE_DIR,
    _CLAUDE_HISTORY_FILE,
    _CLAUDE_PURGE_PATTERNS,
    _CLAUDE_TEMP_DIR,
)
from web.claude_session_purger import ClaudeSessionPurger
from web.claude_sessions import ClaudeSessionReader

_MS_PER_SECOND: float = 1000.0
_SESSION_ID_LEN: int = 36


class ClaudeOrphanCleaner:
    """Once a day, purges sessions that left traces but no longer have a transcript.

    Claude Code deletes old transcripts itself, but keeps the prompts typed in
    those sessions and can leave other files behind. A session with a transcript
    is never touched.
    """

    # region Protected Variables
    _home: str
    _temp: str
    _cache: str
    _purger: ClaudeSessionPurger
    _blocked: Callable[[str], str]
    _forget: Callable[[str], None]
    _lock: threading.Lock
    _stopped: threading.Event
    _thread: threading.Thread | None
    # endregion Protected Variables

    # region Constructor
    def __init__(self, home_dir: str, blocked: Callable[[str], str], forget: Callable[[str], None],
                 lock: threading.Lock, temp_dir: str | None = None, cache_dir: str | None = None) -> None:
        """Sets where to look and how to check a session before deleting it.

        Args:
            home_dir: Claude Code's folder, normally ``~/.claude``.
            blocked: Why a session cannot be deleted now, or an empty string.
            forget: Drops whatever the caller still holds in memory for a session.
            lock: Held while a session is checked and deleted.
            temp_dir: Claude Code's per-user temporary folder.
            cache_dir: Claude Code's cache folder, which holds MCP logs.
        """
        self._home = os.path.expanduser(home_dir)
        self._temp = temp_dir or _CLAUDE_TEMP_DIR.format(uid=os.getuid())
        self._cache = os.path.expanduser(cache_dir or _CLAUDE_CLI_CACHE_DIR)
        self._purger = ClaudeSessionPurger(self._home, self._temp, self._cache)
        self._blocked = blocked
        self._forget = forget
        self._lock = lock
        self._stopped = threading.Event()
        self._thread = None
    # endregion Constructor

    # region Protected Functions
    @staticmethod
    def _json_records(path: str) -> list[dict]:
        """The JSON objects in a file, one per line; unreadable content is skipped."""
        records: list[dict] = []
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    try:
                        rec: object = json.loads(line)
                    except ValueError:
                        rec = None
                    if isinstance(rec, dict):
                        records.append(rec)
        except OSError:
            records = []
        return records

    @staticmethod
    def _mtime(path: str) -> float:
        """When the file last changed; now if it cannot be read, so its sessions are left alone."""
        result: float
        try:
            result = os.path.getmtime(path)
        except OSError:
            result = time.time()
        return result

    def _traces(self) -> dict[str, float]:
        """Every session ID found anywhere, with the time it was last known to be active (0 if unknown)."""
        found: dict[str, float] = {}
        home: str = glob.escape(self._home)
        patterns: list[str] = [os.path.join(home, p) for p in _CLAUDE_PURGE_PATTERNS]
        patterns.append(os.path.join(glob.escape(self._temp), "*", "{id}"))
        for pattern in patterns:
            # Every pattern's last part begins with the ID, whatever follows it.
            for path in glob.glob(pattern.format(id="*")):
                found.setdefault(os.path.basename(path)[:_SESSION_ID_LEN], 0.0)
        logs: list[str] = glob.glob(os.path.join(glob.escape(self._cache), "*", "*", "*.jsonl"))
        history: str = os.path.join(self._home, _CLAUDE_HISTORY_FILE)
        for path in [history, *logs]:
            # Every prompt rewrites the history file, so its own time only counts
            # for a record that has no usable timestamp.
            changed: float = ClaudeOrphanCleaner._mtime(path) if os.path.exists(path) else 0.0
            for rec in self._json_records(path):
                session_id: object = rec.get("sessionId")
                if isinstance(session_id, str):
                    stamp: object = rec.get("timestamp")
                    # bool is an int to Python; it, zero, negatives and NaN are not times.
                    timed: bool = type(stamp) in (int, float) and stamp > 0
                    used: float = stamp / _MS_PER_SECOND if timed else changed
                    if path != history:
                        used = max(used, changed)
                    found[session_id] = max(found.get(session_id, 0.0), used)
        for path in [*glob.glob(os.path.join(home, "jobs", "*", "state.json")),
                     *glob.glob(os.path.join(home, "sessions", "*.json"))]:
            try:
                with open(path, encoding="utf-8") as f:
                    data: object = json.load(f)
            except (OSError, ValueError):
                data = None
            if isinstance(data, dict):
                for key in ("sessionId", "resumeSessionId"):
                    if isinstance(data.get(key), str):
                        found.setdefault(data[key], 0.0)
        return found

    def _transcripts(self) -> set[str]:
        """IDs of the sessions that still have a transcript, their own or a subagent's."""
        projects: str = os.path.join(glob.escape(self._home), "projects", "*")
        paths: list[str] = glob.glob(os.path.join(projects, "*.jsonl"))
        names: set[str] = {os.path.basename(p)[: -len(".jsonl")] for p in paths}
        # projects/<folder>/<sessionId>/subagents/...: keeping the session keeps these.
        subagents: list[str] = glob.glob(os.path.join(projects, "*", "subagents", "**", "*.jsonl"), recursive=True)
        root: str = os.path.join(self._home, "projects")
        names.update(os.path.relpath(p, root).split(os.sep)[1] for p in subagents)
        # Other files must not count, or they would switch off the "no transcripts" safeguard.
        return {name for name in names if ClaudeSessionReader.is_valid_id(name)}

    def _is_recent(self, session_id: str, last_prompt: float) -> bool:
        """Whether a prompt or a file of the session is newer than the minimum age."""
        latest: float = last_prompt
        for root in self._purger.session_paths(session_id):
            for path in [root, *glob.glob(os.path.join(glob.escape(root), "**"), recursive=True)]:
                try:
                    latest = max(latest, os.lstat(path).st_mtime)
                except OSError:
                    pass  # removed while we looked
        return time.time() - latest < _CLAUDE_CLEANUP_MIN_AGE_SECONDS

    def _run(self, stopped: threading.Event) -> None:
        """Cleans shortly after the start and then daily, until *stopped* is set."""
        delay: float = _CLAUDE_CLEANUP_FIRST_DELAY_SECONDS
        while not stopped.wait(delay):
            try:
                self.clean()
            except Exception as exc:  # the next day's run must still happen
                print(_CLAUDE_CLEANUP_ERR_LOG.format(error=exc))
            delay = _CLAUDE_CLEANUP_INTERVAL_SECONDS
    # endregion Protected Functions

    # region Public Functions
    def use_lock(self, lock: threading.Lock) -> None:
        """Replaces the lock held while a session is checked and deleted."""
        self._lock = lock

    def orphans(self) -> list[str]:
        """Sessions with traces but no transcript, quiet long enough to delete.

        Returns:
            Their IDs. Empty when no transcript at all can be found, since that
            more likely means the folder moved than that every session expired.
        """
        result: list[str] = []
        transcripts: set[str] = self._transcripts()
        if transcripts:
            for session_id, last_prompt in self._traces().items():
                if (ClaudeSessionReader.is_valid_id(session_id) and session_id not in transcripts
                        and not self._is_recent(session_id, last_prompt)):
                    result.append(session_id)
        return sorted(result)

    def clean(self) -> int:
        """Purges every orphaned session that is not running.

        Returns:
            How many sessions were purged.
        """
        sessions: int = 0
        removed: int = 0
        stopped: threading.Event = self._stopped
        for session_id in self.orphans():
            if stopped.is_set():
                break
            with self._lock:
                # Scanned again under the lock: the session may have been used since.
                if session_id in self.orphans() and not self._blocked(session_id):
                    try:
                        removed += self._purger.purge(session_id)
                        self._forget(session_id)
                        sessions += 1
                    except OSError as exc:
                        print(_CLAUDE_CLEANUP_ERR_LOG.format(error=exc))
        if sessions:
            print(_CLAUDE_CLEANUP_LOG.format(sessions=sessions, removed=removed))
        return sessions

    def start(self) -> None:
        """Starts the daily cleanup on a background thread."""
        self._stopped = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(self._stopped,), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Ends the daily cleanup and waits for one in progress. Safe to call twice.

        A clean in progress stops after the session it is on, so a replacement
        server never purges alongside this one.
        """
        self._stopped.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None
    # endregion Public Functions
