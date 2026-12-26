"""Starts, keeps and stops the Claude Code requests an admin makes from the web page."""
from __future__ import annotations

import os
import re
import secrets
import shutil
import threading

from common.constants import (
    _CLAUDE_EXECUTABLE_FALLBACKS,
    _CLAUDE_EXECUTABLE_NAME,
    _CLAUDE_RUN_BASE_ARGS,
    _CLAUDE_RUN_ENV_DROP,
    _CLAUDE_RUN_ERR_BUSY,
    _CLAUDE_RUN_ERR_EMPTY,
    _CLAUDE_RUN_ERR_FOLDER,
    _CLAUDE_RUN_ERR_MODE,
    _CLAUDE_RUN_ERR_NO_EXECUTABLE,
    _CLAUDE_RUN_ERR_START,
    _CLAUDE_RUN_ERR_TOO_LONG,
    _CLAUDE_RUN_ID_BYTES,
    _CLAUDE_RUN_KEEP_FINISHED,
    _CLAUDE_RUN_MAX_ACTIVE,
    _CLAUDE_RUN_MODE_ARG,
    _CLAUDE_RUN_PROMPT_MAX_LEN,
    _CLAUDE_RUN_RESUME_ARG,
    _CLAUDE_RUN_STATUS_RUNNING,
    _CLAUDE_RUN_TIMEOUT_SECONDS,
)
from web.claude_run import ClaudeRun
from web.claude_run_error import ClaudeRunError

_RUN_ID_RE: re.Pattern[str] = re.compile(r"[0-9a-f]{%d}" % (_CLAUDE_RUN_ID_BYTES * 2))


class ClaudeRunner:
    """Keeps the running and recently finished Claude requests.

    At most ``_CLAUDE_RUN_MAX_ACTIVE`` run at once; the newest
    ``_CLAUDE_RUN_KEEP_FINISHED`` finished ones stay readable. Runs live in
    memory only. Their transcripts are also saved by Claude Code itself, so
    they show up in the session list like any other session.
    """

    # region Protected Variables
    _runs: dict[str, ClaudeRun]
    _lock: threading.Lock
    _timeout: float
    # endregion Protected Variables

    # region Constructor
    def __init__(self, timeout: float = _CLAUDE_RUN_TIMEOUT_SECONDS) -> None:
        """Creates an empty runner.

        Args:
            timeout: Seconds after which a run is stopped.
        """
        self._runs = {}
        self._lock = threading.Lock()
        self._timeout = timeout
    # endregion Constructor

    # region Protected Functions
    def _prune(self) -> None:
        """Forgets the oldest finished runs beyond the number kept. Call with the lock held."""
        finished: list[ClaudeRun] = sorted(
            (r for r in self._runs.values() if not r.is_running), key=lambda r: r.finished or 0.0, reverse=True
        )
        for old in finished[_CLAUDE_RUN_KEEP_FINISHED:]:
            del self._runs[old.id]

    @staticmethod
    def _environment() -> dict[str, str]:
        """This process's environment minus what a parent Claude Code session set."""
        env: dict[str, str] = {k: v for k, v in os.environ.items() if k not in _CLAUDE_RUN_ENV_DROP}
        return env
    # endregion Protected Functions

    # region Public Functions
    @staticmethod
    def is_valid_id(run_id: str) -> bool:
        """Whether *run_id* has the shape of a run ID.

        Args:
            run_id: Text from a URL.

        Returns:
            True for a well-formed ID.
        """
        return bool(_RUN_ID_RE.fullmatch(run_id or ""))

    @staticmethod
    def find_executable(configured: str | None) -> str | None:
        """Where the ``claude`` command is.

        Args:
            configured: ``ClaudePath`` from the config, or None.

        Returns:
            The path of an executable file, or None when there is none.
        """
        result: str | None = None
        candidates: list[str | None] = [configured] if configured else [
            shutil.which(_CLAUDE_EXECUTABLE_NAME), *_CLAUDE_EXECUTABLE_FALLBACKS
        ]
        for candidate in candidates:
            path: str = os.path.expanduser(candidate or "")
            if result is None and path and os.path.isfile(path) and os.access(path, os.X_OK):
                result = path
        return result

    def start(self, executable: str | None, prompt: str, cwd: str, mode: str,
              allowed_modes: list[str], resume_id: str | None) -> ClaudeRun:
        """Checks a request and starts Claude Code for it.

        Args:
            executable: Path of ``claude``, or None when it was not found.
            prompt: The admin's request.
            cwd: Folder to run in (``~`` is expanded).
            mode: Permission mode.
            allowed_modes: Modes the config allows.
            resume_id: Session to continue, or None for a new session.

        Returns:
            The started run.

        Raises:
            ClaudeRunError: When the request is not valid, too many runs are
                active, or the process cannot start.
        """
        text: str = prompt.strip()
        folder: str = os.path.expanduser(cwd.strip())
        error: str | None = None
        if executable is None:
            error = _CLAUDE_RUN_ERR_NO_EXECUTABLE
        elif not text:
            error = _CLAUDE_RUN_ERR_EMPTY
        elif len(text) > _CLAUDE_RUN_PROMPT_MAX_LEN:
            error = _CLAUDE_RUN_ERR_TOO_LONG
        elif not os.path.isabs(folder) or not os.path.isdir(folder):
            error = _CLAUDE_RUN_ERR_FOLDER
        elif mode not in allowed_modes:
            error = _CLAUDE_RUN_ERR_MODE
        if error is not None:
            raise ClaudeRunError(error)
        command: list[str] = [str(executable), *_CLAUDE_RUN_BASE_ARGS, _CLAUDE_RUN_MODE_ARG, mode]
        if resume_id:
            command += [_CLAUDE_RUN_RESUME_ARG, resume_id]
        run: ClaudeRun = ClaudeRun(
            secrets.token_hex(_CLAUDE_RUN_ID_BYTES), command, folder, self._environment(),
            text, mode, resume_id, self._timeout,
        )
        with self._lock:
            active: int = sum(1 for r in self._runs.values() if r.is_running)
            if active >= _CLAUDE_RUN_MAX_ACTIVE:
                raise ClaudeRunError(_CLAUDE_RUN_ERR_BUSY.format(count=active))
            try:
                run.start()
            except OSError as exc:
                raise ClaudeRunError(_CLAUDE_RUN_ERR_START.format(error=exc)) from exc
            self._runs[run.id] = run
            self._prune()
        return run

    def get(self, run_id: str) -> ClaudeRun | None:
        """The run with *run_id*, or None when it is unknown or was pruned.

        Args:
            run_id: The run's ID.

        Returns:
            The run, or None.
        """
        with self._lock:
            result: ClaudeRun | None = self._runs.get(run_id)
        return result

    def is_session_running(self, session_id: str) -> bool:
        """Whether a request that is still running belongs to the session.

        Args:
            session_id: A Claude session ID.

        Returns:
            True while such a request runs.
        """
        return any(
            s["status"] == _CLAUDE_RUN_STATUS_RUNNING and session_id in (s["session_id"], s["resume_id"])
            for s in self.list_runs()
        )

    def forget_session(self, session_id: str) -> None:
        """Drops the finished requests of a session, with their prompts and output.

        Args:
            session_id: A Claude session ID.
        """
        with self._lock:
            for run in list(self._runs.values()):
                summary: dict = run.summary()
                if not run.is_running and session_id in (summary["session_id"], summary["resume_id"]):
                    del self._runs[run.id]

    def adopt(self, other: ClaudeRunner) -> None:
        """Takes over the requests of the runner from before a web reload.

        The old object keeps its old class, so newer methods would be missing on it.

        Args:
            other: The runner being replaced.
        """
        self._runs = other._runs
        self._lock = other._lock

    def list_runs(self) -> list[dict]:
        """Summaries of the kept runs, newest first.

        Returns:
            One summary dict per run.
        """
        with self._lock:
            runs: list[ClaudeRun] = list(self._runs.values())
        result: list[dict] = sorted((r.summary() for r in runs), key=lambda s: s["started"], reverse=True)
        return result
    # endregion Public Functions
