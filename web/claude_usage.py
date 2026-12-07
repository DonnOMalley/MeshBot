"""Plan usage for the signed-in Claude account: the session (5 hour) and weekly limits.

Claude Code's ``/usage`` screen reads these from an account endpoint that is
not documented and can change, so anything unexpected is reported as
"unavailable" rather than raising. The sign-in token stays on the server: only
percentages and reset times are returned. The token is never refreshed here
(Claude Code does that); an expired one just reports that.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.request

from common.constants import (
    _CLAUDE_CREDENTIALS_FILE,
    _CLAUDE_USAGE_BETA_HEADER,
    _CLAUDE_USAGE_CACHE_SECONDS,
    _CLAUDE_USAGE_ERR_EXPIRED,
    _CLAUDE_USAGE_ERR_FETCH,
    _CLAUDE_USAGE_ERR_NO_LOGIN,
    _CLAUDE_USAGE_TIMEOUT_SECONDS,
    _CLAUDE_USAGE_URL,
    _CLAUDE_USAGE_USER_AGENT,
)

_MS_PER_SECOND: float = 1000.0
_LIMIT_KEYS: tuple[tuple[str, str], ...] = (("session", "five_hour"), ("week", "seven_day"))


class ClaudeUsage:
    """Reads (and briefly caches) the session and weekly usage of the Claude account."""

    _home: str
    _cached: dict | None
    _cached_at: float
    _lock: threading.Lock

    def __init__(self, home_dir: str) -> None:
        self._home = os.path.expanduser(home_dir)
        self._cached = None
        self._cached_at = 0.0
        self._lock = threading.Lock()

    # region Protected Functions
    def _read_token(self) -> tuple[str | None, str]:
        """The access token, or None with the reason it cannot be used."""
        token: str | None = None
        error: str = _CLAUDE_USAGE_ERR_NO_LOGIN
        try:
            with open(os.path.join(self._home, _CLAUDE_CREDENTIALS_FILE), encoding="utf-8") as handle:
                login: object = json.load(handle).get("claudeAiOauth")
            if isinstance(login, dict) and isinstance(login.get("accessToken"), str) and login["accessToken"]:
                expires: object = login.get("expiresAt")
                if isinstance(expires, (int, float)) and expires / _MS_PER_SECOND <= time.time():
                    error = _CLAUDE_USAGE_ERR_EXPIRED
                else:
                    token = login["accessToken"]
        except (OSError, ValueError, AttributeError):
            token = None
        return token, error

    @staticmethod
    def _limit(raw: object) -> dict | None:
        """``{"percent", "resets_at"}`` for one limit of the endpoint's reply, else None."""
        result: dict | None = None
        if isinstance(raw, dict):
            percent: object = raw.get("utilization_precise", raw.get("utilization"))
            if isinstance(percent, (int, float)) and not isinstance(percent, bool):
                resets: object = raw.get("resets_at")
                result = {"percent": float(percent), "resets_at": resets if isinstance(resets, str) else None}
        return result

    def _fetch(self) -> dict:
        """Asks Anthropic for the current usage."""
        token: str | None
        error: str
        token, error = self._read_token()
        result: dict = {"available": False, "error": error, "session": None, "week": None}
        if token is not None:
            request: urllib.request.Request = urllib.request.Request(
                _CLAUDE_USAGE_URL,
                headers={
                    "Authorization": "Bearer " + token,
                    "anthropic-beta": _CLAUDE_USAGE_BETA_HEADER,
                    "User-Agent": _CLAUDE_USAGE_USER_AGENT,
                },
            )
            result["error"] = _CLAUDE_USAGE_ERR_FETCH
            try:
                with urllib.request.urlopen(request, timeout=_CLAUDE_USAGE_TIMEOUT_SECONDS) as response:
                    body: object = json.loads(response.read().decode("utf-8"))
                if isinstance(body, dict):
                    for name, key in _LIMIT_KEYS:
                        result[name] = self._limit(body.get(key))
                    if result["session"] is not None or result["week"] is not None:
                        result["available"] = True
                        result["error"] = ""
            except (OSError, ValueError):
                pass  # keep the "could not be read" message
        return result
    # endregion Protected Functions

    # region Public Functions
    def get(self) -> dict:
        """Usage as ``{"available", "error", "session", "week"}``; each limit is ``{"percent", "resets_at"}`` or None.

        The reading is reused for a minute, so the dashboard's refresh does not
        hit the account endpoint every time.
        """
        with self._lock:
            now: float = time.monotonic()
            fresh: bool = self._cached is not None and now - self._cached_at < _CLAUDE_USAGE_CACHE_SECONDS
            if not fresh:
                self._cached = self._fetch()  # a failure is kept too, so a broken link is not retried on every refresh
                self._cached_at = now
            result: dict = dict(self._cached or {})
        return result
    # endregion Public Functions
