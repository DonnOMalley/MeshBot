from __future__ import annotations
import threading
import time


class AttemptLimiter:
    """Sliding-window count of wrong tries per client. Thread-safe."""

    # region Protected Variables
    _limit: int
    _window: float
    _failures: dict[str, list[float]]
    _lock: threading.Lock
    # endregion Protected Variables

    # region Constructor
    def __init__(self, limit: int, window: float) -> None:
        """Initialises an empty log.

        Args:
            limit: Wrong tries allowed inside the window.
            window: Length of the window in seconds.
        """
        self._limit = limit
        self._window = window
        self._failures = {}
        self._lock = threading.Lock()
    # endregion Constructor

    # region Public Functions
    def wait_seconds(self, client: str) -> float:
        """Seconds until *client* may try again (0 when allowed now)."""
        now: float = time.time()
        result: float = 0.0
        with self._lock:
            recent: list[float] = [t for t in self._failures.get(client, []) if now - t < self._window]
            self._failures[client] = recent
            if len(recent) >= self._limit:
                result = self._window - (now - recent[0])
        return result

    def record_failure(self, client: str) -> None:
        """Counts one wrong try by *client*."""
        with self._lock:
            self._failures.setdefault(client, []).append(time.time())
    # endregion Public Functions
