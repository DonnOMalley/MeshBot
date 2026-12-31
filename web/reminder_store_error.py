"""The error raised when the reminders file cannot be used."""
from __future__ import annotations


class ReminderStoreError(Exception):
    """The reminders file exists but cannot be read (e.g. wrong key).

    Writes are refused in that state so an unreadable file is never
    overwritten with an empty list.
    """
