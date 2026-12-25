"""Background scans of the external drives for the Storage page."""
from __future__ import annotations

import os
import threading
import time

from common.constants import _STORAGE_DRIVE_CACHE_SECONDS
from web.storage_scanner import StorageScanner, default_drives


class DriveStorage:
    """Keeps a scan of each external drive, made on a background thread.

    A large drive takes minutes to walk, so no request ever waits for a scan:
    until the first one finishes the drive is reported as not ready, and later
    scans replace the previous result only when they are complete. Only the
    configured drives can be asked for, and only while they are mounted.
    """

    # region Protected Variables
    _drives: dict[str, str]
    _max_age: float
    _lock: threading.Lock
    _scanners: dict[str, StorageScanner]
    _scanned_at: dict[str, float]
    _devices: dict[str, int]
    _unmounts: dict[str, int]
    _threads: dict[str, threading.Thread]
    # endregion Protected Variables

    # region Constructor
    def __init__(
        self,
        drives: tuple[tuple[str, str], ...] | None = None,
        max_age: float = _STORAGE_DRIVE_CACHE_SECONDS,
    ) -> None:
        """Initialises with no scans; the first request for a drive starts one.

        Args:
            drives: (label, mount point) pairs; the configured drives when None.
            max_age: Seconds a finished scan is used before the drive is scanned again.
        """
        self._drives = dict(default_drives() if drives is None else drives)
        self._max_age = max_age
        self._lock = threading.Lock()
        self._scanners = {}
        self._scanned_at = {}
        self._devices = {}
        self._unmounts = {}
        self._threads = {}
    # endregion Constructor

    # region Protected Functions
    def _device(self, name: str) -> int | None:
        """The device number of a configured drive, or None if it is not mounted."""
        device: int | None = None
        path: str = self._drives.get(name, "")
        if path and os.path.ismount(path):
            try:
                device = os.stat(path).st_dev
            except OSError:
                device = None
        return device

    def _mounted(self, name: str) -> bool:
        """True for a mounted drive; forgets a scan that no longer belongs to what is mounted."""
        device: int | None = self._device(name)
        with self._lock:
            if device is None:
                self._unmounts[name] = self._unmounts.get(name, 0) + 1
            if device is None or self._devices.get(name, device) != device:
                self._scanners.pop(name, None)
                self._scanned_at.pop(name, None)
                self._devices.pop(name, None)
        return device is not None

    def _scan(self, name: str) -> None:
        """Walks one drive and publishes the result, unless the drive went away meanwhile."""
        device: int | None = self._device(name)
        unmounts: int = self._unmounts.get(name, 0)
        # No expiry of its own: only this thread replaces a drive's scan.
        scanner: StorageScanner = StorageScanner({name: self._drives[name]}, cache_seconds=float("inf"), drives=())
        scanner.refresh()
        unchanged: bool = device is not None and self._device(name) == device
        with self._lock:
            if unchanged and self._unmounts.get(name, 0) == unmounts:
                self._scanners[name] = scanner
                self._scanned_at[name] = time.monotonic()
                self._devices[name] = device

    def _start_if_due(self, name: str, rescan: bool) -> bool:
        """Starts a scan when one is wanted and returns whether one is running."""
        with self._lock:
            thread: threading.Thread | None = self._threads.get(name)
            running: bool = thread is not None and thread.is_alive()
            due: bool = rescan or name not in self._scanners or time.monotonic() - self._scanned_at[name] > self._max_age
            if due and not running:
                thread = threading.Thread(target=self._scan, args=(name,), name=f"drive-scan-{name}", daemon=True)
                self._threads[name] = thread
                thread.start()
                running = True
        return running

    def _ready(self, name: str) -> StorageScanner | None:
        """The finished scan of a mounted drive, if there is one."""
        return self._scanners.get(name) if self._mounted(name) else None
    # endregion Protected Functions

    # region Public Functions
    def summary(self, name: str, rescan: bool = False) -> dict | None:
        """The drive's overview, starting a scan when it has none or an old one.

        Args:
            name: The drive's volume label.
            rescan: Scan again even if the last scan is recent.

        Returns:
            None for an unknown drive. Otherwise ``connected``, ``ready`` and
            ``scanning``, plus the scanner's summary once ``ready`` is true.
        """
        result: dict | None = None
        if name in self._drives:
            result = {"connected": self._mounted(name), "ready": False, "scanning": False}
            if result["connected"]:
                result["scanning"] = self._start_if_due(name, rescan)
                scanner: StorageScanner | None = self._scanners.get(name)
                if scanner is not None:
                    result.update(scanner.summary(), ready=True)
        return result

    def folder(self, name: str, path: str) -> dict | None:
        """One folder of a scanned drive.

        Args:
            name: The drive's volume label.
            path: The folder's path as listed in the summary, starting with the label.

        Returns:
            The folder's details, or None if the drive or folder is not available.
        """
        scanner: StorageScanner | None = self._ready(name)
        return None if scanner is None else scanner.folder(path)

    def file_type(self, name: str, category: str | None = None, ext: str | None = None) -> dict | None:
        """One file-type group of a scanned drive.

        Args:
            name: The drive's volume label.
            category: A type group, used when ``ext`` is not given.
            ext: A single extension.

        Returns:
            The group's details, or None if the drive or group is not available.
        """
        scanner: StorageScanner | None = self._ready(name)
        return None if scanner is None else scanner.file_type(category, ext)
    # endregion Public Functions
