"""Server-side record of which browser sessions are using which MFA passkey."""
from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable

from common.constants import _MFA_SESSION_IDLE_SECONDS, _MFA_SESSION_TOKEN_BYTES


class MfaSessions:
    """Keeps each passkey on the server only while an active session is using it.

    A visitor who enters a passkey joins it and gets a random session token for
    the browser cookie; the passkey's ID stays on the server. Each request from
    that session marks it active. A session that leaves, or is not seen for
    ``idle_seconds``, is dropped, and a passkey with no sessions left is deleted.
    Entering the passkey again creates it again. Thread-safe; memory only.
    """

    # region Private Variables
    __lock: threading.Lock
    __clock: Callable[[], float]
    __idle_seconds: float
    __passkeys: dict[str, set[str]]
    __sessions: dict[str, tuple[str, float]]
    # endregion Private Variables

    # region Public Properties
    @property
    def passkey_count(self) -> int:
        """How many passkeys are kept on the server now (after dropping idle sessions)."""
        count: int = 0
        with self.__lock:
            self.__prune()
            count = len(self.__passkeys)
        return count

    @property
    def session_count(self) -> int:
        """How many active sessions are kept on the server now."""
        count: int = 0
        with self.__lock:
            self.__prune()
            count = len(self.__sessions)
        return count
    # endregion Public Properties

    # region Constructor
    def __init__(self, idle_seconds: float = _MFA_SESSION_IDLE_SECONDS, clock: Callable[[], float] = time.monotonic) -> None:
        """Initialises an empty registry.

        Args:
            idle_seconds: How long a session may go unseen before it is dropped.
            clock: Monotonic time source in seconds (replaceable in tests).
        """
        self.__lock = threading.Lock()
        self.__clock = clock
        self.__idle_seconds = idle_seconds
        self.__passkeys = {}
        self.__sessions = {}
    # endregion Constructor

    # region Private Functions
    def __prune(self) -> None:
        """Drops sessions not seen within the idle limit. Caller holds the lock."""
        cutoff: float = self.__clock() - self.__idle_seconds
        idle: list[str] = [token for token, (_, seen) in self.__sessions.items() if seen < cutoff]
        for token in idle:
            self.__drop(token)

    def __drop(self, token: str) -> None:
        """Removes *token*, and its passkey once no session uses it. Caller holds the lock."""
        entry: tuple[str, float] | None = self.__sessions.pop(token, None)
        if entry is not None:
            users: set[str] = self.__passkeys.get(entry[0], set())
            users.discard(token)
            if not users:
                self.__passkeys.pop(entry[0], None)
    # endregion Private Functions

    # region Public Functions
    def join(self, passkey_id: bytes) -> str:
        """Starts a session on *passkey_id*, creating the passkey if it is not kept yet.

        Args:
            passkey_id: The passkey's ID from ``MfaCode.secret_for``.

        Returns:
            A new random session token for the browser cookie.
        """
        token: str = secrets.token_urlsafe(_MFA_SESSION_TOKEN_BYTES)
        key: str = passkey_id.hex()
        with self.__lock:
            self.__prune()
            self.__passkeys.setdefault(key, set()).add(token)
            self.__sessions[token] = (key, self.__clock())
        return token

    def touch(self, token: str) -> bytes | None:
        """Marks *token* active and returns its passkey ID.

        Args:
            token: The session token from the browser cookie.

        Returns:
            The passkey ID, or None when the session is unknown or was idle too long.
        """
        result: bytes | None = None
        with self.__lock:
            self.__prune()
            entry: tuple[str, float] | None = self.__sessions.get(token)
            if entry is not None:
                self.__sessions[token] = (entry[0], self.__clock())
                result = bytes.fromhex(entry[0])
        return result

    def leave(self, token: str) -> None:
        """Ends *token*'s session; its passkey is deleted if no other session uses it.

        Args:
            token: The session token from the browser cookie.
        """
        with self.__lock:
            self.__drop(token)
            self.__prune()

    def snapshot(self) -> dict[str, tuple[str, float]]:
        """Plain copy of the active sessions (token -> (passkey ID hex, last seen)) for a hot reload."""
        copy: dict[str, tuple[str, float]] = {}
        with self.__lock:
            self.__prune()
            copy = dict(self.__sessions)
        return copy

    def restore(self, sessions: dict[str, tuple[str, float]]) -> None:
        """Adopts sessions from ``snapshot`` of the registry being replaced.

        Args:
            sessions: Token -> (passkey ID hex, last seen) as returned by ``snapshot``.
        """
        with self.__lock:
            for token, (key, seen) in sessions.items():
                self.__passkeys.setdefault(key, set()).add(token)
                self.__sessions[token] = (key, seen)
            self.__prune()
    # endregion Public Functions
