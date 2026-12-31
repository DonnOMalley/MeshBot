"""Raised when the musings-agent cannot be asked to write."""
from __future__ import annotations


class MusingsAgentError(Exception):
    """The musings-agent is not set up, not running or refused the call."""
