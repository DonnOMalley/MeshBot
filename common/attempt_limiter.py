from __future__ import annotations
import threading
import time
import weakref
from common.constants import _LIMITER_PURGE_SECONDS


class AttemptLimiter:
    """Sliding-window count of tries per client. Thread-safe.

    A background thread clears out entries older than each limiter's window, so
    a client who never comes back isn't remembered.
    """

    # region Protected Variables
    _instances: weakref.WeakSet = weakref.WeakSet()
    _purger: threading.Thread | None = None
    _registry_lock: threading.Lock = threading.Lock()
    _limit: int
    _window: float
    _failures: dict[str, list[float]]
    _lock: threading.Lock
    # endregion Protected Variables

    # region Constructor
    def __init__(self, limit: int, window: float) -> None:
        """Initialises an empty log and starts the shared purge thread if needed.

        Args:
            limit: Tries allowed inside the window.
            window: Length of the window in seconds.
        """
        self._limit = limit
        self._window = window
        self._failures = {}
        self._lock = threading.Lock()
        with AttemptLimiter._registry_lock:
            AttemptLimiter._instances.add(self)
            if AttemptLimiter._purger is None:
                AttemptLimiter._purger = threading.Thread(target=AttemptLimiter._purge_forever, daemon=True)
                AttemptLimiter._purger.start()
    # endregion Constructor

    # region Protected Functions
    def _recent(self, client: str, now: float) -> list[float]:
        """The client's tries still inside the window. Call with the lock held."""
        return [t for t in self._failures.get(client, []) if now - t < self._window]

    @staticmethod
    def _purge_forever() -> None:
        """Purges every live limiter at a regular interval."""
        while True:
            time.sleep(_LIMITER_PURGE_SECONDS)
            with AttemptLimiter._registry_lock:
                limiters: list[AttemptLimiter] = list(AttemptLimiter._instances)
            for limiter in limiters:
                limiter.purge()
    # endregion Protected Functions

    # region Public Functions
    def attempt(self, client: str, correct: bool) -> float:
        """Checks the lockout and counts a wrong try in one step.

        Doing both under one lock stops simultaneous requests from all slipping in
        under the limit.

        Args:
            client: Who is trying.
            correct: Whether the password they sent is right.

        Returns:
            Seconds left in the lockout, in which case the try is ignored, or 0
            when the try was accepted for checking.
        """
        now: float = time.time()
        result: float = 0.0
        with self._lock:
            recent: list[float] = self._recent(client, now)
            if len(recent) >= self._limit:
                result = self._window - (now - recent[0])
            elif not correct:
                recent.append(now)
            self._failures[client] = recent
        return result

    def wait_seconds(self, client: str) -> float:
        """Seconds until *client* may act again (0 when allowed now). Counts nothing."""
        return self.attempt(client, True)

    def record(self, client: str) -> None:
        """Counts one use by *client*, for limits on actions that succeeded."""
        now: float = time.time()
        with self._lock:
            self._failures[client] = self._recent(client, now) + [now]

    def purge(self) -> None:
        """Drops tries older than the window, and clients with none left."""
        now: float = time.time()
        with self._lock:
            kept: dict[str, list[float]] = {client: self._recent(client, now) for client in self._failures}
            self._failures = {client: tries for client, tries in kept.items() if tries}
    # endregion Public Functions
