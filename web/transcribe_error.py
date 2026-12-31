"""The error raised when speech cannot be turned into text."""
from __future__ import annotations


class TranscribeError(Exception):
    """Speech-to-text is turned off, or it failed."""
