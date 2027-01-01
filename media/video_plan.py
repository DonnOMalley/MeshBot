"""Decides what ffmpeg has to do so a browser can play a video."""
from __future__ import annotations

import json
import os
import subprocess

from common.constants import (
    _VIDEO_AUDIO_ARGS,
    _VIDEO_COPYABLE_AUDIO,
    _VIDEO_COPYABLE_VIDEO,
    _VIDEO_ENCODE_ARGS,
    _VIDEO_FFMPEG,
    _VIDEO_FFMPEG_ARGS,
    _VIDEO_FFPROBE,
    _VIDEO_FILTER,
    _VIDEO_HD_RATE_ARGS,
    _VIDEO_INPUT_LIMITS,
    _VIDEO_NATIVE_CONTAINERS,
    _VIDEO_OUTPUT_ARGS,
    _VIDEO_PIXEL_FORMATS,
    _VIDEO_PROBE_ARGS,
    _VIDEO_PROBE_TIMEOUT_SECONDS,
    _VIDEO_SD_MAX_HEIGHT,
    _VIDEO_SD_RATE_ARGS,
)


class VideoPlan:
    """What one video needs: nothing, repackaging, or re-encoding.

    Streams a browser already plays are copied untouched, which takes seconds;
    only the others are re-encoded.
    """

    # region Protected Variables
    _source: str
    _video: dict | None
    _audio: dict | None
    # endregion Protected Variables

    # region Public Properties
    @property
    def native(self) -> bool:
        """True when a browser plays the file as it is (or it holds no picture at all)."""
        extension: str = os.path.splitext(self._source)[1].lower()
        result: bool = self._video is None
        if self._video is not None and extension in _VIDEO_NATIVE_CONTAINERS:
            videos: frozenset[str]
            audios: frozenset[str]
            videos, audios = _VIDEO_NATIVE_CONTAINERS[extension]
            result = (
                self._video.get("codec_name") in videos
                and self._video.get("pix_fmt") in _VIDEO_PIXEL_FORMATS
                and (self._audio is None or self._audio.get("codec_name") in audios)
            )
        return result
    # endregion Public Properties

    # region Constructor
    def __init__(self, source: str, streams: list[dict]) -> None:
        """Initialises the plan.

        Args:
            source: Absolute path of the video.
            streams: Its streams as ffprobe reports them.
        """
        self._source = source
        self._video = next(
            (s for s in streams
             if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")),
            None,
        )
        self._audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    # endregion Constructor

    # region Public Functions
    @staticmethod
    def probe(source: str) -> VideoPlan:
        """Reads *source* with ffprobe.

        Args:
            source: Absolute path of the video.

        Returns:
            The plan for it.

        Raises:
            subprocess.SubprocessError: When ffprobe can't read the file.
        """
        done: subprocess.CompletedProcess = subprocess.run(
            [_VIDEO_FFPROBE, *_VIDEO_PROBE_ARGS, *_VIDEO_INPUT_LIMITS, source],
            capture_output=True, check=True, timeout=_VIDEO_PROBE_TIMEOUT_SECONDS,
        )
        return VideoPlan(source, json.loads(done.stdout).get("streams", []))

    def command(self, target: str) -> list[str]:
        """The ffmpeg command that writes the browser-friendly copy to *target*."""
        video: dict = self._video or {}
        args: list[str] = [_VIDEO_FFMPEG, *_VIDEO_FFMPEG_ARGS, *_VIDEO_INPUT_LIMITS, "-i", self._source]
        args += ["-map", f"0:{video.get('index', 0)}"]
        if video.get("codec_name") == _VIDEO_COPYABLE_VIDEO and video.get("pix_fmt") in _VIDEO_PIXEL_FORMATS:
            args += ["-c:v", "copy"]
        else:
            small: bool = int(video.get("height", 0)) <= _VIDEO_SD_MAX_HEIGHT
            args += ["-vf", _VIDEO_FILTER, *_VIDEO_ENCODE_ARGS, *(_VIDEO_SD_RATE_ARGS if small else _VIDEO_HD_RATE_ARGS)]
        if self._audio is not None:
            args += ["-map", f"0:{self._audio['index']}"]
            copy: bool = self._audio.get("codec_name") in _VIDEO_COPYABLE_AUDIO
            args += ["-c:a", "copy"] if copy else [*_VIDEO_AUDIO_ARGS]
        return [*args, *_VIDEO_OUTPUT_ARGS, target]
    # endregion Public Functions
