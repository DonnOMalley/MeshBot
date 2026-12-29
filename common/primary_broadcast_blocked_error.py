"""Error for a send that would have been published on the primary channel."""
from __future__ import annotations


class PrimaryBroadcastBlockedError(Exception):
    """Raised instead of transmitting a broadcast on the public primary channel."""
