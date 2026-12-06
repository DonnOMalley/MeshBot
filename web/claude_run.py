"""One Claude Code request started from the web page, and everything it printed."""
from __future__ import annotations

import collections
import json
import os
import signal
import subprocess
import threading
import time
from typing import IO

from common.constants import (
    _CLAUDE_RUN_ERR_EXIT,
    _CLAUDE_RUN_MAX_EVENTS,
    _CLAUDE_RUN_STATUS_DONE,
    _CLAUDE_RUN_STATUS_FAILED,
    _CLAUDE_RUN_STATUS_RUNNING,
    _CLAUDE_RUN_STATUS_STOPPED,
    _CLAUDE_RUN_STATUS_TIMED_OUT,
    _CLAUDE_RUN_STDERR_MAX_LINES,
    _CLAUDE_RUN_STOP_GRACE_SECONDS,
    _CLAUDE_TEXT_MAX_LEN,
)
from web.claude_stream_parser import ClaudeStreamParser

_TRUNCATED_NOTICE: str = "Output was cut off here: this request printed more than the page keeps."
_PROMPT_PREVIEW_LEN: int = 200


class ClaudeRun:
    """Runs ``claude -p`` once in its own process group and collects its events.

    The prompt goes in on stdin, so it never appears in the process list. A
    reader thread turns each line of stream-json output into page events; the
    page polls :meth:`snapshot` with the number of events it already has.
    """

    # region Protected Variables
    _id: str
    _command: list[str]
    _cwd: str
    _env: dict[str, str]
    _prompt: str
    _mode: str
    _resume_id: str | None
    _timeout: float
    _events: list[dict]
    _stderr: collections.deque[str]
    _lock: threading.Lock
    _process: subprocess.Popen | None
    _stderr_thread: threading.Thread | None
    _status: str
    _stop_reason: str | None
    _session_id: str | None
    _started: float
    _finished: float | None
    _truncated: bool
    # endregion Protected Variables

    # region Public Properties
    @property
    def id(self) -> str:
        """The run's random ID, used in its API URLs."""
        return self._id

    @property
    def status(self) -> str:
        """``running``, ``done``, ``failed``, ``stopped`` or ``timed_out``."""
        with self._lock:
            result: str = self._status
        return result

    @property
    def is_running(self) -> bool:
        """Whether the Claude Code process has not finished yet."""
        return self.status == _CLAUDE_RUN_STATUS_RUNNING

    @property
    def finished(self) -> float | None:
        """When the run ended (epoch seconds), or None while it runs."""
        with self._lock:
            result: float | None = self._finished
        return result
    # endregion Public Properties

    # region Constructor
    def __init__(self, run_id: str, command: list[str], cwd: str, env: dict[str, str],
                 prompt: str, mode: str, resume_id: str | None, timeout: float) -> None:
        """Prepares a run; nothing starts until :meth:`start`.

        Args:
            run_id: Random ID for the run.
            command: The full ``claude`` command line, without the prompt.
            cwd: Folder Claude Code works in.
            env: Environment for the process.
            prompt: The admin's request, sent on stdin.
            mode: The permission mode, shown on the page.
            resume_id: The session being continued, or None for a new one.
            timeout: Seconds after which the run is stopped.
        """
        self._id = run_id
        self._command = command
        self._cwd = cwd
        self._env = env
        self._prompt = prompt
        self._mode = mode
        self._resume_id = resume_id
        self._timeout = timeout
        self._events = []
        self._stderr = collections.deque(maxlen=_CLAUDE_RUN_STDERR_MAX_LINES)
        self._lock = threading.Lock()
        self._process = None
        self._stderr_thread = None
        self._status = _CLAUDE_RUN_STATUS_RUNNING
        self._stop_reason = None
        self._session_id = resume_id
        self._started = time.time()
        self._finished = None
        self._truncated = False
    # endregion Constructor

    # region Protected Functions
    def _add(self, events: list[dict]) -> None:
        """Appends events, up to the cap; past it, one notice and nothing more."""
        with self._lock:
            for event in events:
                if event.get("kind") == "init" and event.get("session_id"):
                    self._session_id = str(event["session_id"])
                elif event.get("kind") == "result" and event.get("session_id"):
                    self._session_id = str(event["session_id"])
                if len(self._events) < _CLAUDE_RUN_MAX_EVENTS or event.get("kind") == "result":
                    self._events.append(event)
                elif not self._truncated:
                    self._truncated = True
                    self._events.append({"kind": "notice", "text": _TRUNCATED_NOTICE})

    def _read_stdout(self, stream: IO[str]) -> None:
        """Parses each output line until the process closes it, then records the outcome."""
        for line in stream:
            text: str = line.strip()
            if text:
                try:
                    self._add(ClaudeStreamParser.parse(json.loads(text)))
                except ValueError:
                    self._add([{"kind": "log", "text": text[:_CLAUDE_TEXT_MAX_LEN]}])
        self._finish()

    def _read_stderr(self, stream: IO[str]) -> None:
        """Keeps the last lines of stderr, to explain a failed run."""
        for line in stream:
            if line.strip():
                with self._lock:
                    self._stderr.append(line.rstrip())

    def _finish(self) -> None:
        """Waits for the process to exit and sets the final status.

        Everything after the wait happens under one lock hold, the same lock
        :meth:`_end` takes to record a Stop, so a Stop is either seen here or
        arrives after the status is final (and is then ignored).
        """
        process: subprocess.Popen | None = self._process
        code: int = process.wait() if process is not None else -1
        stderr_thread: threading.Thread | None = self._stderr_thread
        if stderr_thread is not None:
            # Let it read the last lines; a command Claude left running may hold stderr open.
            stderr_thread.join(timeout=_CLAUDE_RUN_STOP_GRACE_SECONDS)
        with self._lock:
            got_result: bool = any(e.get("kind") == "result" for e in self._events)
            failed: bool = any(e.get("kind") == "result" and e.get("is_error") for e in self._events)
            if self._stop_reason is None and (code != 0 or not got_result):
                detail: str = "\n".join(self._stderr) or _CLAUDE_RUN_ERR_EXIT.format(code=code)
                self._events.append({"kind": "error", "text": detail[-_CLAUDE_TEXT_MAX_LEN:]})
                failed = True
            self._status = self._stop_reason or (_CLAUDE_RUN_STATUS_FAILED if failed else _CLAUDE_RUN_STATUS_DONE)
            self._finished = time.time()

    def _signal_group(self, sig: int) -> None:
        """Sends *sig* to the process and the commands it started (its process group)."""
        process: subprocess.Popen | None = self._process
        if process is not None and process.poll() is None:
            try:
                os.killpg(process.pid, sig)
            except (ProcessLookupError, PermissionError):
                pass

    def _end(self, reason: str) -> None:
        """Stops the run for *reason*, escalating to SIGKILL if it does not exit."""
        with self._lock:
            if self._stop_reason is None and self._status == _CLAUDE_RUN_STATUS_RUNNING:
                self._stop_reason = reason
        self._signal_group(signal.SIGTERM)
        timer: threading.Timer = threading.Timer(_CLAUDE_RUN_STOP_GRACE_SECONDS, self._signal_group, args=(signal.SIGKILL,))
        timer.daemon = True
        timer.start()

    def _on_timeout(self) -> None:
        """Ends a run that went past its time limit."""
        if self.is_running:
            self._end(_CLAUDE_RUN_STATUS_TIMED_OUT)
    # endregion Protected Functions

    # region Public Functions
    def start(self) -> None:
        """Starts Claude Code and the threads that read its output.

        Raises:
            OSError: When the process cannot be started.
        """
        process: subprocess.Popen = subprocess.Popen(
            self._command, cwd=self._cwd, env=self._env, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=True,  # own process group, so Stop also ends the commands it runs
        )
        self._process = process
        self._stderr_thread = threading.Thread(target=self._read_stderr, args=(process.stderr,), daemon=True)
        self._stderr_thread.start()
        threading.Thread(target=self._read_stdout, args=(process.stdout,), daemon=True).start()
        timer: threading.Timer = threading.Timer(self._timeout, self._on_timeout)
        timer.daemon = True
        timer.start()
        try:
            if process.stdin is not None:
                process.stdin.write(self._prompt)
                process.stdin.close()
        except OSError:
            pass  # it exited at once; the reader reports why

    def stop(self) -> None:
        """Stops a running request (no effect once it has finished)."""
        if self.is_running:
            self._end(_CLAUDE_RUN_STATUS_STOPPED)

    def summary(self) -> dict:
        """Who, where and how far: everything about the run except its events.

        Returns:
            The run's ID, status, folder, mode, session and times.
        """
        with self._lock:
            result: dict = {
                "id": self._id,
                "status": self._status,
                "cwd": self._cwd,
                "mode": self._mode,
                "resume_id": self._resume_id,
                "session_id": self._session_id,
                "prompt": self._prompt[:_PROMPT_PREVIEW_LEN],
                "started": self._started,
                "finished": self._finished,
                "event_count": len(self._events),
            }
        return result

    def snapshot(self, after: int) -> dict:
        """The run's summary plus the events from index *after* on.

        Args:
            after: How many events the caller already has.

        Returns:
            The summary, the full prompt, the new ``events``, and ``next`` (the
            index to ask for next time).
        """
        result: dict = self.summary()
        with self._lock:
            start: int = max(0, min(after, len(self._events)))
            result["prompt"] = self._prompt
            result["events"] = self._events[start:]
            result["next"] = len(self._events)
        return result
    # endregion Public Functions
