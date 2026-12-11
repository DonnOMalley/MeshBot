"""Error raised when a change on the Files page (upload, new folder, rename, delete) can't be made."""
from __future__ import annotations


class FileActionError(Exception):
    """A refused file change; the message is shown to the admin and *status* is the HTTP status to send."""

    # region Public Variables
    status: int
    # endregion Public Variables

    # region Constructor
    def __init__(self, message: str, status: int) -> None:
        """Initialises the error.

        Args:
            message: Plain-English reason shown on the page.
            status: HTTP status code for the response (400, 404, 409, 507, ...).
        """
        super().__init__(message)
        self.status = status
    # endregion Constructor
