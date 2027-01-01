"""Where the browser-friendly copies of the Drive's videos are kept."""
from __future__ import annotations

import hashlib
import os
import time

from common.constants import (
    _VIDEO_COPY_SUFFIX,
    _VIDEO_FAILED_SUFFIX,
    _VIDEO_INDEX_SUFFIX,
    _VIDEO_NATIVE_SUFFIX,
    _VIDEO_NEW_SUFFIX,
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

    Files are named for the video's whole content and extension, not its path, so
    moving a video or changing its name keeps its copy and two identical videos
    share one. A changed extension is looked at afresh, because whether a browser
    plays a file as it is depends on it. The converter writes them, including an
    index from each video to its name, so the web page only reads: hashing a long
    video is too slow for a page request.
    """

    # region Protected Variables
    _folder: str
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
    # endregion Constructor

    # region Protected Functions
    def _hash(self, source: str) -> str:
        """Names *source* from all of its contents and its extension."""
        with open(source, "rb") as file:
            digest: str = hashlib.file_digest(file, "sha256").hexdigest()
        return digest + os.path.splitext(source)[1].lower()

    def _index_path(self, source: str) -> str:
        """Where the name of *source*, as it is now, is recorded.

        Raises:
            OSError: When the video can't be read.
        """
        info: os.stat_result = os.stat(source)
        seen: tuple[str, int, int, int, int] = (
            source, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino
        )
        return os.path.join(self._folder, hashlib.sha256(repr(seen).encode()).hexdigest() + _VIDEO_INDEX_SUFFIX)

    def _read(self, path: str) -> str:
        """The text of an index file, or nothing when there is none."""
        result: str = ""
        try:
            with open(path, encoding="utf-8") as file:
                result = file.read()
        except FileNotFoundError:
            pass
        return result
    # endregion Protected Functions

    # region Public Functions
    def known_key(self, source: str) -> str:
        """The name shared by every file kept for *source*, if it has been worked out.

        Args:
            source: Absolute path of the video.

        Returns:
            The name, or nothing when the converter has not looked at this video yet.

        Raises:
            OSError: When the video can't be read.
        """
        return self._read(self._index_path(source))

    def key(self, source: str) -> str:
        """Like ``known_key``, but works the name out, and records it, when it isn't known.

        Reads the whole video the first time, so only the converter should ask.

        Args:
            source: Absolute path of the video.

        Raises:
            OSError: When the video can't be read or the name can't be recorded.
        """
        index: str = self._index_path(source)
        result: str = self._read(index)
        if not result:
            result = self._hash(source)
            os.makedirs(self._folder, exist_ok=True)
            with open(index + _VIDEO_NEW_SUFFIX, "w", encoding="utf-8") as file:
                file.write(result)
            os.replace(index + _VIDEO_NEW_SUFFIX, index)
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
        """One of the ``_VIDEO_STATE_*`` values for the video named *key* (waiting when not yet named)."""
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
