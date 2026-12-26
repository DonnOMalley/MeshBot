"""Permanently deletes one Claude Code session and the traces it left on this computer."""
from __future__ import annotations

import glob
import json
import os
import shutil
import tempfile

from common.constants import (
    _CLAUDE_CLI_CACHE_DIR,
    _CLAUDE_HISTORY_FILE,
    _CLAUDE_PASTE_CACHE_DIR,
    _CLAUDE_PURGE_PATTERNS,
    _CLAUDE_TEMP_DIR,
)


class ClaudeSessionPurger:
    """Removes a session's transcripts, checkpoints, prompts and caches.

    Kept on purpose: the files the session created or edited, and the memory
    notes it saved, which later sessions rely on. The caller must check that the
    session is not running and that the ID is well formed.
    """

    # region Protected Variables
    _home: str
    _temp: str
    _cache: str
    # endregion Protected Variables

    # region Constructor
    def __init__(self, home_dir: str, temp_dir: str | None = None, cache_dir: str | None = None) -> None:
        """Sets the folders to delete from.

        Args:
            home_dir: Claude Code's folder, normally ``~/.claude``.
            temp_dir: Claude Code's per-user temporary folder.
            cache_dir: Claude Code's cache folder, which holds MCP logs.
        """
        self._home = os.path.expanduser(home_dir)
        self._temp = temp_dir or _CLAUDE_TEMP_DIR.format(uid=os.getuid())
        self._cache = os.path.expanduser(cache_dir or _CLAUDE_CLI_CACHE_DIR)
    # endregion Constructor

    # region Protected Functions
    def _session_paths(self, session_id: str) -> list[str]:
        """Every file and folder that belongs to this session alone."""
        paths: list[str] = []
        home: str = glob.escape(self._home)
        for pattern in _CLAUDE_PURGE_PATTERNS:
            paths += glob.glob(os.path.join(home, pattern.format(id=session_id)))
        paths += glob.glob(os.path.join(glob.escape(self._temp), "*", session_id))
        # Background jobs and the status files of ended processes name their session inside.
        for path in glob.glob(os.path.join(home, "jobs", "*", "state.json")):
            if self._names_session(path, session_id):
                paths.append(os.path.dirname(path))
        for path in glob.glob(os.path.join(home, "sessions", "*.json")):
            if self._names_session(path, session_id):
                stem: str = path[: -len(".json")]
                paths += [path, *glob.glob(glob.escape(stem) + ".*.key")]
        return paths

    @staticmethod
    def _names_session(path: str, session_id: str) -> bool:
        """Whether the JSON file at *path* says it belongs to the session."""
        result: bool = False
        try:
            with open(path, encoding="utf-8") as f:
                data: object = json.load(f)
            if isinstance(data, dict):
                result = session_id in (data.get("sessionId"), data.get("resumeSessionId"))
        except (OSError, ValueError):
            result = False
        return result

    @staticmethod
    def _remove(path: str) -> None:
        """Deletes a file, link or folder; one that is already gone is fine."""
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
        elif os.path.lexists(path):
            os.remove(path)

    @staticmethod
    def _split_lines(path: str, session_id: str) -> tuple[list[bytes], list[dict]]:
        """A .jsonl file's lines to keep, and the records that belong to the session."""
        kept: list[bytes] = []
        dropped: list[dict] = []
        with open(path, "rb") as f:
            for line in f:
                try:
                    rec: object = json.loads(line)
                except ValueError:
                    rec = None
                if isinstance(rec, dict) and rec.get("sessionId") == session_id:
                    dropped.append(rec)
                else:
                    kept.append(line)
        return kept, dropped

    @staticmethod
    def _rewrite(path: str, lines: list[bytes]) -> None:
        """Replaces *path* in one step, keeping its permissions."""
        handle: int
        temp: str
        handle, temp = tempfile.mkstemp(dir=os.path.dirname(path))
        with os.fdopen(handle, "wb") as f:
            f.writelines(lines)
        shutil.copymode(path, temp)
        os.replace(temp, path)

    @staticmethod
    def _paste_hashes(records: list[dict]) -> set[str]:
        """Names of the pasted-text cache files that history records point to."""
        hashes: set[str] = set()
        for rec in records:
            pasted: object = rec.get("pastedContents")
            for item in pasted.values() if isinstance(pasted, dict) else []:
                name: object = item.get("contentHash") if isinstance(item, dict) else None
                if isinstance(name, str) and name.isalnum():
                    hashes.add(name)
        return hashes

    @staticmethod
    def _records(lines: list[bytes]) -> list[dict]:
        """The JSON objects among *lines*; anything else is skipped."""
        records: list[dict] = []
        for line in lines:
            try:
                rec: object = json.loads(line)
            except ValueError:
                rec = None
            if isinstance(rec, dict):
                records.append(rec)
        return records

    def _purge_history(self, session_id: str) -> int:
        """Removes the session's prompts, and pasted text nothing else uses; returns how many."""
        path: str = os.path.join(self._home, _CLAUDE_HISTORY_FILE)
        count: int = 0
        if os.path.isfile(path):
            kept: list[bytes]
            dropped: list[dict]
            kept, dropped = self._split_lines(path, session_id)
            if dropped:
                unused: set[str] = self._paste_hashes(dropped)
                used: set[str] = self._paste_hashes(self._records(kept))
                for name in unused - used:
                    self._remove(os.path.join(self._home, _CLAUDE_PASTE_CACHE_DIR, name + ".txt"))
                self._rewrite(path, kept)
                count = len(dropped)
        return count

    def _purge_logs(self, session_id: str) -> int:
        """Removes the session's lines from the cached MCP logs; returns how many."""
        count: int = 0
        for path in glob.glob(os.path.join(glob.escape(self._cache), "*", "*", "*.jsonl")):
            kept: list[bytes]
            dropped: list[dict]
            kept, dropped = self._split_lines(path, session_id)
            if dropped:
                if kept:
                    self._rewrite(path, kept)
                else:
                    os.remove(path)
                count += len(dropped)
        return count
    # endregion Protected Functions

    # region Public Functions
    def purge(self, session_id: str) -> int:
        """Permanently deletes the session.

        The transcript goes last, so after a failure the session is still listed
        and the delete can be tried again.

        Args:
            session_id: A well-formed ID of a session that is not running.

        Returns:
            How many files, folders, prompts and log lines were removed.

        Raises:
            OSError: When something could not be deleted or rewritten.
        """
        count: int = self._purge_history(session_id) + self._purge_logs(session_id)
        paths: list[str] = self._session_paths(session_id)
        transcript: str = session_id + ".jsonl"
        for path in sorted(paths, key=lambda p: os.path.basename(p) == transcript):
            self._remove(path)
        return count + len(paths)
    # endregion Public Functions
