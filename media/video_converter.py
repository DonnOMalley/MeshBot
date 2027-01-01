"""Makes browser-friendly copies of the Drive's videos, one at a time."""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import threading
import time
from typing import IO

from common.constants import (
    _VIDEO_CONVERT_TIMEOUT_SECONDS,
    _VIDEO_ERROR_KEEP_CHARS,
    _VIDEO_EXTENSIONS,
    _VIDEO_FFPROBE,
    _VIDEO_LOG_CONVERTING,
    _VIDEO_LOG_DONE,
    _VIDEO_LOG_FAILED,
    _VIDEO_LOG_NO_ROOM,
    _VIDEO_LOG_SPACE,
    _VIDEO_MIN_FREE_BYTES,
    _VIDEO_MORE_SPACE_BYTES,
    _VIDEO_NATIVE_CONTAINERS,
    _VIDEO_NO_PICTURE,
    _VIDEO_NO_SPACE_ERROR,
    _VIDEO_PASSING_ERRORS,
    _VIDEO_RETRY_MAX_SECONDS,
    _VIDEO_RETRY_SECONDS,
    _VIDEO_SCAN_SECONDS,
    _VIDEO_SETTLE_SECONDS,
    _VIDEO_STATE_CONVERTING,
    _VIDEO_STATE_WAITING,
    _VIDEO_STOPPED_EXIT_CODE,
    _VIDEO_WATCH_SECONDS,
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
    _failures: dict[str, int]
    _retry_at: dict[str, float]
    _space_needed: dict[str, int]
    _found: list[tuple[int, str]]
    _found_at: float | None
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
        self._failures = {}
        self._retry_at = {}
        self._space_needed = {}
        self._found = []
        self._found_at = None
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

    def _candidates(self) -> list[tuple[int, str]]:
        """The videos from the last look at the drive, looking again once that is old.

        Every video found is named then, so the web page can find the copy of one
        that was moved without waiting for the converter to reach it.
        """
        if self._found_at is None or time.monotonic() - self._found_at >= _VIDEO_SCAN_SECONDS:
            self._found = self._videos()
            path: str
            for _, path in self._found:
                try:
                    self._copies.key(path)
                except OSError:
                    continue
            self._found_at = time.monotonic()
        return self._found

    def _next(self) -> tuple[str, str] | None:
        """(path, key) of the video to do next: the smallest untried one, else the smallest due a retry."""
        result: tuple[str, str] | None = None
        free: int = shutil.disk_usage(self._copies.folder).free
        for size, path in self._candidates():
            try:
                # It may have started changing again since the drive was looked at.
                if time.time() - os.path.getmtime(path) < _VIDEO_SETTLE_SECONDS:
                    continue
                key: str = self._copies.key(path)
            except OSError:
                continue
            # "Converting" here is a part file this only converter left when it was stopped.
            waiting: bool = self._copies.state(key) in (_VIDEO_STATE_WAITING, _VIDEO_STATE_CONVERTING)
            if not waiting or self._retry_at.get(key, 0.0) > time.monotonic():
                continue
            if free < self._space_needed.get(key, 0):
                continue
            # A copy can be as big as its video, and must still leave the reserve free.
            if size + _VIDEO_MIN_FREE_BYTES > free:
                logging.warning(_VIDEO_LOG_NO_ROOM.format(path=path))
                self._retry_at[key] = time.monotonic() + _VIDEO_RETRY_SECONDS
                continue
            if key not in self._failures:
                result = (path, key)
                break
            result = result or (path, key)
        return result

    def _put_off(self, key: str) -> None:
        """Leaves a video alone after a failure, for twice as long each time."""
        failures: int = self._failures.get(key, 0) + 1
        self._failures[key] = failures
        wait: float = min(_VIDEO_RETRY_SECONDS * 2 ** (failures - 1), _VIDEO_RETRY_MAX_SECONDS)
        self._retry_at[key] = time.monotonic() + wait

    def _passing(self, exc: Exception, error: str) -> bool:
        """True when the machine, not the video, stopped the work, so it is worth trying again."""
        # ffmpeg exits with 255 when it is told to stop; a negative code means it was killed.
        stopped: bool = isinstance(exc, subprocess.CalledProcessError) and (
            exc.returncode < 0 or exc.returncode == _VIDEO_STOPPED_EXIT_CODE
        )
        slow_probe: bool = isinstance(exc, subprocess.TimeoutExpired) and exc.cmd[0] == _VIDEO_FFPROBE
        return stopped or slow_probe or any(text in error for text in _VIDEO_PASSING_ERRORS)

    def _convert(self, path: str, key: str) -> None:
        """Makes the copy of one video, or notes why it needs none or could not be made."""
        part: str = self._copies.part_path(key)
        free: int = shutil.disk_usage(self._copies.folder).free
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
            # A copy that filled the drive would only fill it again without more room.
            if _VIDEO_NO_SPACE_ERROR in error:
                self._space_needed[key] = free + _VIDEO_MORE_SPACE_BYTES
            if self._passing(exc, error):
                self._put_off(key)
            # Nor is a drive pulled out mid-way the video's fault.
            elif os.path.isfile(path):
                self._note(self._copies.failed_path(key), error)

    def _keep_end(self, stream: IO[bytes], tail: bytearray) -> None:
        """Reads *stream* to its end, holding only the last of it in *tail*."""
        for chunk in iter(lambda: stream.read(_VIDEO_ERROR_KEEP_CHARS), b""):
            tail.extend(chunk)
            del tail[:-_VIDEO_ERROR_KEEP_CHARS]

    def _watch(self, process: subprocess.Popen) -> bool:
        """Waits for ffmpeg, looking at the free space as it goes.

        Returns:
            True when its copy has eaten into the space kept free, so it has to be stopped.

        Raises:
            subprocess.TimeoutExpired: When it runs for too long.
        """
        deadline: float = time.monotonic() + _VIDEO_CONVERT_TIMEOUT_SECONDS
        full: bool = False
        while not full and process.returncode is None:
            try:
                process.wait(timeout=_VIDEO_WATCH_SECONDS)
            except subprocess.TimeoutExpired:
                if time.monotonic() >= deadline:
                    raise
                full = shutil.disk_usage(self._copies.folder).free < _VIDEO_MIN_FREE_BYTES
        return full

    def _run(self, command: list[str]) -> None:
        """Runs ffmpeg, keeping only the end of its error output: a damaged tape can print for hours.

        Raises:
            subprocess.SubprocessError: When it fails or is stopped, with that output as ``stderr``
                (or the reason, when it was stopped for filling the drive).
        """
        tail: bytearray = bytearray()
        full: bool = False
        with subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as process:
            reader: threading.Thread = threading.Thread(target=self._keep_end, args=(process.stderr, tail))
            reader.start()
            try:
                full = self._watch(process)
            except subprocess.TimeoutExpired as exc:
                process.kill()
                reader.join()
                exc.stderr = bytes(tail)
                raise
            finally:
                # Also when the converter itself is stopped; the reader ends once ffmpeg has.
                process.kill()
                reader.join()
        if full or process.returncode:
            output: bytes = _VIDEO_NO_SPACE_ERROR.encode() if full else bytes(tail)
            raise subprocess.CalledProcessError(process.returncode, command, stderr=output)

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
