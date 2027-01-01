"""Where the browser-friendly copies of the Drive's videos are kept."""
from __future__ import annotations

import hashlib
import os
import time

from common.constants import (
    _VIDEO_COPY_SUFFIX,
    _VIDEO_FAILED_SUFFIX,
    _VIDEO_KEY_SAMPLE_BYTES,
    _VIDEO_NATIVE_SUFFIX,
    _VIDEO_PART_STALE_SECONDS,
    _VIDEO_PART_SUFFIX,
    _VIDEO_STATE_CONVERTING,
    _VIDEO_STATE_FAILED,
    _VIDEO_STATE_NATIVE,
    _VIDEO_STATE_READY,
    _VIDEO_STATE_WAITING,
)


class VideoCopies:
    """Names each video's files in the copies folder and says how far its copy has got.

    Files are named for the video's content and extension, not its path, so moving
    a video or changing its name keeps its copy and two identical videos share
    one. A changed extension is looked at afresh, because whether a browser plays
    a file as it is depends on it. The converter writes them; the web page only
    reads them.
    """

    # region Protected Variables
    _folder: str
    _keys: dict[tuple[str, int, int], str]
    # endregion Protected Variables

    # region Public Properties
    @property
    def folder(self) -> str:
        """The folder the copies are kept in."""
        return self._folder
    # endregion Public Properties

    # region Constructor
    def __init__(self, folder: str) -> None:
        """Initialises the copies.

        Args:
            folder: Where copies are kept. It does not have to exist yet.
        """
        self._folder = folder
        self._keys = {}
    # endregion Constructor

    # region Protected Functions
    def _hash(self, source: str, size: int) -> str:
        """Names *source* from its size, both ends of its contents and its extension."""
        digest: hashlib._Hash = hashlib.sha256(str(size).encode())
        with open(source, "rb") as file:
            digest.update(file.read(_VIDEO_KEY_SAMPLE_BYTES))
            file.seek(max(0, size - _VIDEO_KEY_SAMPLE_BYTES))
            digest.update(file.read(_VIDEO_KEY_SAMPLE_BYTES))
        return digest.hexdigest() + os.path.splitext(source)[1].lower()
    # endregion Protected Functions

    # region Public Functions
    def key(self, source: str) -> str:
        """The name shared by every file kept for *source*.

        Remembered until the video's size or modified time changes, since a
        player asks again for every part of a video it fetches.

        Args:
            source: Absolute path of the video.

        Raises:
            OSError: When the video can't be read.
        """
        info: os.stat_result = os.stat(source)
        seen: tuple[str, int, int] = (source, info.st_size, info.st_mtime_ns)
        result: str | None = self._keys.get(seen)
        if result is None:
            result = self._hash(source, info.st_size)
            self._keys[seen] = result
        return result

    def copy_path(self, key: str) -> str:
        """The finished copy."""
        return os.path.join(self._folder, key + _VIDEO_COPY_SUFFIX)

    def part_path(self, key: str) -> str:
        """The copy while it is being made."""
        return os.path.join(self._folder, key + _VIDEO_PART_SUFFIX)

    def native_path(self, key: str) -> str:
        """The marker for a video that needs no copy."""
        return os.path.join(self._folder, key + _VIDEO_NATIVE_SUFFIX)

    def failed_path(self, key: str) -> str:
        """The note left when a video could not be converted; delete it to try again."""
        return os.path.join(self._folder, key + _VIDEO_FAILED_SUFFIX)

    def state(self, key: str) -> str:
        """One of the ``_VIDEO_STATE_*`` values for the video named *key*."""
        result: str = _VIDEO_STATE_WAITING
        part: str = self.part_path(key)
        if os.path.isfile(self.copy_path(key)):
            result = _VIDEO_STATE_READY
        elif os.path.isfile(self.native_path(key)):
            result = _VIDEO_STATE_NATIVE
        elif os.path.isfile(self.failed_path(key)):
            result = _VIDEO_STATE_FAILED
        else:
            try:
                if time.time() - os.path.getmtime(part) < _VIDEO_PART_STALE_SECONDS:
                    result = _VIDEO_STATE_CONVERTING
            except FileNotFoundError:
                # There was none, or the converter has just renamed it to the finished copy.
                if os.path.isfile(self.copy_path(key)):
                    result = _VIDEO_STATE_READY
        return result
    # endregion Public Functions
