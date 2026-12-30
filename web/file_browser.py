"""Read-only browser for the personal files kept on the external drive (the Files page)."""
from __future__ import annotations

import os
import threading
import time

from common.constants import _FILES_INDEX_CACHE_SECONDS, _FILES_SEARCH_MAX_RESULTS, _MUSINGS_SUBDIR


class FileBrowser:
    """Lists folders, finds files by name and resolves download paths under one root folder.

    Every path a caller passes in is relative to the root and uses ``/`` between
    folders. A path that would end up outside the root (``..``, an absolute path,
    or a symlink pointing elsewhere) is refused, and symlinks are never listed or
    walked, so nothing outside the root can be seen or downloaded.
    """

    # region Protected Variables
    _root: str
    _cache_seconds: float
    _lock: threading.Lock
    _index: list[dict]
    _index_time: float
    # endregion Protected Variables

    # region Public Properties
    @property
    def root(self) -> str:
        """The folder whose contents are browsed."""
        return self._root

    @property
    def available(self) -> bool:
        """True when the root folder exists, i.e. the drive is plugged in and mounted."""
        return os.path.isdir(self._root)
    # endregion Public Properties

    # region Constructor
    def __init__(self, root: str, cache_seconds: float = _FILES_INDEX_CACHE_SECONDS) -> None:
        """Initialises the browser for one root folder.

        Args:
            root: The folder to browse. It may be missing (drive unplugged); the
                browser then reports itself unavailable until it appears.
            cache_seconds: How long the name index used by ``search`` is reused
                before the folder tree is walked again.
        """
        self._root = os.path.realpath(root)
        self._cache_seconds = cache_seconds
        self._lock = threading.Lock()
        self._index = []
        self._index_time = 0.0
    # endregion Constructor

    # region Protected Functions
    def _relative(self, path: str) -> str:
        """Root-relative form of an absolute *path* inside the root ("" for the root itself)."""
        rel: str = os.path.relpath(path, self._root)
        return "" if rel == os.curdir else rel.replace(os.sep, "/")

    def _scan(self, folder: str) -> list[dict] | None:
        """Entries of one folder, folders first then by name; None if it cannot be read.

        Symlinks are skipped. Each entry has ``name``, root-relative ``path``,
        ``dir``, ``size`` (0 for folders) and ``modified`` (Unix time).
        """
        entries: list[dict] | None = []
        try:
            with os.scandir(folder) as found:
                for item in found:
                    if not item.is_symlink():
                        entries.append(self._entry(item))
        except OSError:
            entries = None
        if entries is not None:
            entries.sort(key=lambda e: (not e["dir"], str(e["name"]).casefold()))
        return entries

    def _entry(self, item: os.DirEntry) -> dict:
        """The listing entry for one scanned file or folder."""
        is_dir: bool = item.is_dir(follow_symlinks=False)
        info: os.stat_result = item.stat(follow_symlinks=False)
        entry: dict = {
            "name": item.name,
            "path": self._relative(item.path),
            "dir": is_dir,
            "size": 0 if is_dir else info.st_size,
            "modified": info.st_mtime,
        }
        return entry

    def _walk(self) -> list[dict]:
        """Every file and folder under the root, without following symlinks."""
        found: list[dict] = []
        pending: list[str] = [self._root]
        while pending:
            folder: str = pending.pop()
            for entry in self._scan(folder) or []:
                found.append(entry)
                if entry["dir"]:
                    pending.append(os.path.join(self._root, str(entry["path"])))
        return found

    def _snapshot(self) -> list[dict]:
        """The name index, rebuilt when older than the cache time (never cached while the drive is away)."""
        with self._lock:
            if not self.available:
                self._index, self._index_time = [], 0.0
            elif not self._index_time or time.monotonic() - self._index_time >= self._cache_seconds:
                self._index = self._walk()
                self._index_time = time.monotonic()
            index: list[dict] = self._index
        return index
    # endregion Protected Functions

    # region Public Functions
    def resolve(self, rel: str) -> str | None:
        """Absolute path for a root-relative path, or None when it would point outside the root.

        Symlinks are resolved first, so one that leads out of the root is refused too.
        The path does not have to exist.

        Args:
            rel: Root-relative path; "" is the root.

        Returns:
            The absolute path inside the root, or None.
        """
        cleaned: str = rel.strip("/")
        resolved: str | None = None
        if "\x00" not in cleaned:
            candidate: str = os.path.realpath(os.path.join(self._root, cleaned))
            if candidate == self._root or candidate.startswith(self._root + os.sep):
                resolved = candidate
        return resolved

    def relative(self, path: str) -> str:
        """Root-relative form of an absolute *path* inside the root ("" for the root itself).

        Args:
            path: Absolute path inside the root.
        """
        return self._relative(path)

    def invalidate(self) -> None:
        """Forgets the search index so the next search sees changes made through the page."""
        with self._lock:
            self._index, self._index_time = [], 0.0

    def is_protected(self, rel: str) -> bool:
        """True when *rel* is the musings folder or anything inside it.

        Symlinks are resolved first, so a link into the folder counts too.

        Args:
            rel: Root-relative path.
        """
        path: str | None = self.resolve(rel)
        top: str = "" if path is None else self._relative(path).split("/")[0]
        return top.casefold() == _MUSINGS_SUBDIR.casefold()

    def listing(self, rel: str, show_protected: bool = False) -> dict | None:
        """Contents of one folder.

        Args:
            rel: Root-relative folder path; "" is the root.
            show_protected: Include the musings folder.

        Returns:
            ``{"path": <root-relative path>, "entries": [...]}``, or None when the
            folder does not exist, cannot be read, or lies outside the root.
        """
        folder: str | None = self.resolve(rel)
        result: dict | None = None
        if folder is not None and os.path.isdir(folder) and (show_protected or not self.is_protected(rel)):
            entries: list[dict] | None = self._scan(folder)
            if entries is not None:
                if not show_protected:
                    entries = [e for e in entries if not self.is_protected(str(e["path"]))]
                result = {"path": self._relative(folder), "entries": entries}
        return result

    def file_path(self, rel: str, show_protected: bool = False) -> str | None:
        """Absolute path of a regular file inside the root, or None if there is no such file.

        Args:
            rel: Root-relative file path.
            show_protected: Allow files in the musings folder.
        """
        path: str | None = self.resolve(rel) if show_protected or not self.is_protected(rel) else None
        return path if path is not None and os.path.isfile(path) else None

    def search(self, query: str, show_protected: bool = False) -> dict:
        """Files and folders whose name contains *query* (ignoring case).

        Args:
            query: Text to look for in names.
            show_protected: Include the musings folder.

        Returns:
            ``{"results": [...], "total": <all matches>, "truncated": bool}``, with
            folders first and at most ``_FILES_SEARCH_MAX_RESULTS`` results.
        """
        needle: str = query.strip().casefold()
        matches: list[dict] = [e for e in self._snapshot() if needle in str(e["name"]).casefold()]
        if not show_protected:
            matches = [e for e in matches if not self.is_protected(str(e["path"]))]
        matches.sort(key=lambda e: (not e["dir"], str(e["path"]).casefold()))
        result: dict = {
            "results": matches[:_FILES_SEARCH_MAX_RESULTS],
            "total": len(matches),
            "truncated": len(matches) > _FILES_SEARCH_MAX_RESULTS,
        }
        return result
    # endregion Public Functions
