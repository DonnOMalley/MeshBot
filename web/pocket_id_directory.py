"""Reads Pocket ID's user list to tell which Drive users are still active."""
from __future__ import annotations

import logging

import requests

from common.constants import (
    _DRIVE_GROUP,
    _DRIVE_INACTIVE_DISABLED,
    _DRIVE_INACTIVE_GROUP,
    _DRIVE_INACTIVE_MISSING,
    _POCKET_ID_API_KEY_HEADER,
    _POCKET_ID_LOG_USERS_FAILED,
    _POCKET_ID_TIMEOUT_SECONDS,
    _POCKET_ID_USERS_MAX_PAGES,
    _POCKET_ID_USERS_PAGE_SIZE,
    _POCKET_ID_USERS_PATH,
)


class PocketIdDirectory:
    """Pocket ID's accounts, read through its admin API.

    Only a complete, well formed list counts. Anything else is "can't tell",
    never "not there", so a fault can't make an active user removable.
    """

    # region Protected Variables
    _issuer: str
    _api_key: str
    # endregion Protected Variables

    # region Constructor
    def __init__(self, issuer: str, api_key: str) -> None:
        """Keeps the API's settings.

        Args:
            issuer: Pocket ID's public address, with no trailing slash.
            api_key: An admin API key that may read users.
        """
        self._issuer = issuer
        self._api_key = api_key
    # endregion Constructor

    # region Protected Functions
    def _accounts(self) -> dict[str, dict]:
        """Every account by ID; raises unless the whole list was read."""
        accounts: dict[str, dict] = {}
        page: int = 0
        pages: int = 1
        total: int = 0
        while page < pages:
            page += 1
            reply: requests.Response = requests.get(
                self._issuer + _POCKET_ID_USERS_PATH,
                params={"pagination[page]": page, "pagination[limit]": _POCKET_ID_USERS_PAGE_SIZE},
                headers={_POCKET_ID_API_KEY_HEADER: self._api_key},
                timeout=_POCKET_ID_TIMEOUT_SECONDS,
                # A redirect would carry the key to wherever it points.
                allow_redirects=False,
            )
            reply.raise_for_status()
            body: dict = reply.json()
            pages = int(body["pagination"]["totalPages"])
            count: int = int(body["pagination"]["totalItems"])
            # A change between pages shifts accounts, so one could be skipped.
            if page > 1 and count != total:
                raise ValueError("the user list changed while it was read")
            total = count
            if pages > _POCKET_ID_USERS_MAX_PAGES:
                raise ValueError("too many pages")
            for account in body["data"]:
                if not isinstance(account["disabled"], bool):
                    raise ValueError("an account has no disabled flag")
                accounts[str(account["id"])] = account
        # The key's owner is an account, so an empty list is a wrong answer.
        if not accounts or len(accounts) < total:
            raise ValueError("the user list is incomplete")
        # Nobody in the group means it is missing or misnamed, not that everyone left.
        if not any(self._in_drive_group(account) for account in accounts.values()):
            raise ValueError("no account is in the drive group")
        return accounts

    @staticmethod
    def _in_drive_group(account: dict) -> bool:
        """Whether *account* is in the Drive's group."""
        # Pocket ID sends null for an empty group list; a missing one raises.
        return _DRIVE_GROUP in [group["name"] for group in account["userGroups"] or []]

    @staticmethod
    def _reason(account: dict | None) -> str:
        """Why *account* is inactive, or "" when it is active."""
        reason: str = ""
        if account is None:
            reason = _DRIVE_INACTIVE_MISSING
        elif account["disabled"]:
            reason = _DRIVE_INACTIVE_DISABLED
        elif not PocketIdDirectory._in_drive_group(account):
            reason = _DRIVE_INACTIVE_GROUP
        return reason
    # endregion Protected Functions

    # region Public Functions
    def inactive_reasons(self, subjects: list[str]) -> dict[str, str] | None:
        """Why each of *subjects* can no longer use the Drive.

        Args:
            subjects: Pocket ID's IDs for the accounts to check.

        Returns:
            By subject, the reason, or "" for an active user. None when the list
            can't be read.
        """
        reasons: dict[str, str] | None = None
        try:
            accounts: dict[str, dict] = self._accounts()
            reasons = {subject: self._reason(accounts.get(subject)) for subject in subjects}
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as error:
            # InvalidHeader quotes the header's value, which is the API key.
            detail: object = type(error).__name__ if isinstance(error, requests.exceptions.InvalidHeader) else error
            logging.warning(_POCKET_ID_LOG_USERS_FAILED.format(error=detail))
        return reasons
    # endregion Public Functions
