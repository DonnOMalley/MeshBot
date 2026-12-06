"""Error raised when a Claude request from the web page cannot be started."""
from __future__ import annotations


class ClaudeRunError(Exception):
    """A request that cannot be started; the message is shown to the admin."""
