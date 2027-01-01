"""Makes browser-friendly copies of the Drive's videos, one at a time."""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time

from common.constants import (
    _VIDEO_CONVERT_TIMEOUT_SECONDS,
    _VIDEO_ERROR_KEEP_CHARS,
    _VIDEO_EXTENSIONS,
    _VIDEO_LOG_CONVERTING,
    _VIDEO_LOG_DONE,
    _VIDEO_LOG_FAILED,
    _VIDEO_LOG_SPACE,
    _VIDEO_MIN_FREE_BYTES,
    _VIDEO_SETTLE_SECONDS,
    _VIDEO_STATE_CONVERTING,
    _VIDEO_STATE_WAITING,
)
from media.video_plan import VideoPlan
from web.video_copies import VideoCopies


class VideoConverter:
    """Finds videos with no copy yet under one folder and converts them, smallest first.

    The originals are only ever read. Smallest first makes the most videos
    playable soonest.
    """

    # region Protected Variables
    _root: str
    _copies: VideoCopies
    _keys: dict[tuple[str, int, int], str]
    # endregion Protected Variables

    # region Constructor
    def __init__(self, root: str, copies: VideoCopies) -> None:
        """Initialises the converter.

        Args:
            root: The folder whose videos are converted.
            copies: Where their copies go.
        """
        self._root = root
        self._copies = copies
        self._keys = {}
    # endregion Constructor

    # region Protected Functions
    def _videos(self) -> list[tuple[int, str, int]]:
        """(size, path, modified ns) of every settled video under the root, smallest first; no symlinks."""
        found: list[tuple[int, str, int]] = []
        folder: str
        names: list[str]
        for folder, _, names in os.walk(self._root):
            for name in names:
                path: str = os.path.join(folder, name)
                if os.path.splitext(name)[1].lower() in _VIDEO_EXTENSIONS and not os.path.islink(path):
                    try:
                        info: os.stat_result = os.stat(path)
                        if info.st_size and time.time() - info.st_mtime >= _VIDEO_SETTLE_SECONDS:
                            found.append((info.st_size, path, info.st_mtime_ns))
                    except OSError:
                        continue
        return sorted(found)

    def _next(self) -> tuple[str, str] | None:
        """(path, key) of the first video still waiting for its copy."""
        result: tuple[str, str] | None = None
        for size, path, modified in self._videos():
            try:
                seen: tuple[str, int, int] = (path, size, modified)
                if seen not in self._keys:
                    self._keys[seen] = self._copies.key(path)
            except OSError:
                continue
            # "Converting" here is a part file this only converter left when it was stopped.
            if self._copies.state(self._keys[seen]) in (_VIDEO_STATE_WAITING, _VIDEO_STATE_CONVERTING):
                result = (path, self._keys[seen])
                break
        return result

    def _convert(self, path: str, key: str) -> None:
        """Makes the copy of one video, or notes why it needs none or could not be made."""
        part: str = self._copies.part_path(key)
        try:
            plan: VideoPlan = VideoPlan.probe(path)
            if plan.native:
                self._note(self._copies.native_path(key), "")
            else:
                logging.info(_VIDEO_LOG_CONVERTING.format(path=path))
                started: float = time.monotonic()
                subprocess.run(plan.command(part), capture_output=True, check=True,
                               timeout=_VIDEO_CONVERT_TIMEOUT_SECONDS)
                os.replace(part, self._copies.copy_path(key))
                logging.info(_VIDEO_LOG_DONE.format(path=path, seconds=time.monotonic() - started))
        except (subprocess.SubprocessError, ValueError, KeyError) as exc:
            stderr: bytes = getattr(exc, "stderr", None) or b""
            error: str = stderr.decode(errors="replace")[-_VIDEO_ERROR_KEEP_CHARS:] or str(exc)
            logging.warning(_VIDEO_LOG_FAILED.format(path=path, error=error))
            if os.path.isfile(part):
                os.remove(part)
            # A drive pulled out mid-way is not the video's fault.
            if os.path.isfile(path):
                self._note(self._copies.failed_path(key), error)

    def _note(self, path: str, text: str) -> None:
        """Writes a marker file."""
        with open(path, "w", encoding="utf-8") as file:
            file.write(text)
    # endregion Protected Functions

    # region Public Functions
    def convert_next(self) -> bool:
        """Deals with one waiting video.

        Returns:
            False when there was nothing to do, or no room to do it.
        """
        os.makedirs(self._copies.folder, exist_ok=True)
        worked: bool = False
        if shutil.disk_usage(self._copies.folder).free < _VIDEO_MIN_FREE_BYTES:
            logging.warning(_VIDEO_LOG_SPACE.format(gigabytes=_VIDEO_MIN_FREE_BYTES // 1000 ** 3))
        else:
            waiting: tuple[str, str] | None = self._next()
            if waiting is not None:
                self._convert(*waiting)
                worked = True
        return worked
    # endregion Public Functions
