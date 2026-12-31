"""Speech-to-text for the O'MalleyLand apps, run as a separate program."""
from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
from typing import Callable

from common.constants import _SPEECH_FAILED, _SPEECH_OFF, _SPEECH_SCRIPT, _SPEECH_TIMEOUT_SECONDS
from web.transcribe_error import TranscribeError


class Transcriber:
    """Hands audio to ``speech/transcribe.py``, one recording at a time."""

    # region Protected Variables
    _python: Callable[[], str | None]
    _lock: threading.Lock
    # endregion Protected Variables

    # region Constructor
    def __init__(self, python: Callable[[], str | None]) -> None:
        """Initialises the transcriber.

        Args:
            python: Gives the Python that has the speech library, or None while
                    speech-to-text is turned off.
        """
        self._python = python
        self._lock = threading.Lock()
    # endregion Constructor

    # region Public Functions
    def text(self, audio: bytes) -> str:
        """The words spoken in *audio*.

        Args:
            audio: Raw 16 kHz mono signed 16-bit little-endian samples.

        Returns:
            The words, or "" when nothing was said.

        Raises:
            TranscribeError: Speech-to-text is off or failed.
        """
        python: str | None = self._python()
        if not python:
            raise TranscribeError(_SPEECH_OFF)
        script: str = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), _SPEECH_SCRIPT)
        try:
            # One at a time: each run uses every processor core.
            with self._lock:
                done: subprocess.CompletedProcess = subprocess.run(
                    [os.path.expanduser(python), "-I", script], input=audio, capture_output=True,
                    timeout=_SPEECH_TIMEOUT_SECONDS, check=True,
                )
            result: str = str(json.loads(done.stdout)["text"])
        except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
            logging.warning("Speech-to-text failed: %s", exc)
            raise TranscribeError(_SPEECH_FAILED) from exc
        return result
    # endregion Public Functions
