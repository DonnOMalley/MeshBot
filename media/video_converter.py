"""Makes browser-friendly copies of the Drive's videos, one at a time."""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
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
    _VIDEO_NATIVE_CONTAINERS,
    _VIDEO_NO_PICTURE,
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
    # endregion Constructor

    # region Protected Functions
    def _videos(self) -> list[tuple[int, str]]:
        """(size, path) of every settled video under the root, smallest first; no symlinks."""
        found: list[tuple[int, str]] = []
        folder: str
        names: list[str]
        for folder, _, names in os.walk(self._root):
            for name in names:
                path: str = os.path.join(folder, name)
                if os.path.splitext(name)[1].lower() in _VIDEO_EXTENSIONS and not os.path.islink(path):
                    try:
                        info: os.stat_result = os.stat(path)
                        if info.st_size and time.time() - info.st_mtime >= _VIDEO_SETTLE_SECONDS:
                            found.append((info.st_size, path))
                    except OSError:
                        continue
        return sorted(found)

    def _next(self) -> tuple[str, str] | None:
        """(path, key) of the first video still waiting for its copy."""
        result: tuple[str, str] | None = None
        for _, path in self._videos():
            try:
                key: str = self._copies.key(path)
            except OSError:
                continue
            # "Converting" here is a part file this only converter left when it was stopped.
            if self._copies.state(key) in (_VIDEO_STATE_WAITING, _VIDEO_STATE_CONVERTING):
                result = (path, key)
                break
        return result

    def _convert(self, path: str, key: str) -> None:
        """Makes the copy of one video, or notes why it needs none or could not be made."""
        part: str = self._copies.part_path(key)
        try:
            plan: VideoPlan = VideoPlan.probe(path)
            # A file with no picture needs no copy, but only a browser's own kind of file will play as it is.
            if plan.native and os.path.splitext(path)[1].lower() in _VIDEO_NATIVE_CONTAINERS:
                self._note(self._copies.native_path(key), "")
            elif plan.native:
                self._note(self._copies.failed_path(key), _VIDEO_NO_PICTURE)
            else:
                logging.info(_VIDEO_LOG_CONVERTING.format(path=path))
                started: float = time.monotonic()
                self._run(plan.command(part))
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

    def _run(self, command: list[str]) -> None:
        """Runs ffmpeg, keeping its error output on disk: a damaged tape can print for hours.

        Raises:
            subprocess.SubprocessError: When it fails, with the end of that output as ``stderr``.
        """
        with tempfile.TemporaryFile() as log:
            try:
                subprocess.run(command, stdout=subprocess.DEVNULL, stderr=log, check=True,
                               timeout=_VIDEO_CONVERT_TIMEOUT_SECONDS)
            except subprocess.SubprocessError as exc:
                log.seek(max(0, log.seek(0, os.SEEK_END) - _VIDEO_ERROR_KEEP_CHARS))
                exc.stderr = log.read()
                raise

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
