"""Calls to the musings-agent on this computer, the only writer of musings."""
from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from http import HTTPStatus
from typing import Callable

from common.constants import (
    _MUSINGS_AGENT_FAILED,
    _MUSINGS_AGENT_OFF,
    _MUSINGS_AGENT_REPLIES,
    _MUSINGS_AGENT_TIMEOUT_SECONDS,
)
from web.musings_agent_error import MusingsAgentError


class MusingsAgentClient:
    """Sends one call to the musings-agent's ``/local/`` routes.

    The agent answers those only when called directly on this computer, so no
    proxy is used and no ``X-Forwarded-For`` header is sent.
    """

    # region Protected Variables
    _url: str
    _token_file: Callable[[], str | None]
    _opener: urllib.request.OpenerDirector
    # endregion Protected Variables

    # region Constructor
    def __init__(self, url: str, token_file: Callable[[], str | None]) -> None:
        """Initialises the client.

        Args:
            url: Where the agent listens, without a path.
            token_file: Gives the path of the agent's token file, or None while
                        writing musings is turned off.
        """
        self._url = url
        self._token_file = token_file
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    # endregion Constructor

    # region Public Functions
    def send(self, method: str, path: str, body: dict) -> tuple[int, dict]:
        """Makes one call.

        Args:
            method: The HTTP method.
            path: The agent's route.
            body: What to send as JSON.

        Returns:
            The agent's status and reply.

        Raises:
            MusingsAgentError: Writing is off, or the agent could not do it.
        """
        request: urllib.request.Request = urllib.request.Request(
            self._url + path,
            data=json.dumps(body).encode("utf-8"),
            method=method,
            headers={"Authorization": f"Bearer {self._token()}", "Content-Type": "application/json"},
        )
        status: int
        reply: object
        try:
            try:
                with self._opener.open(request, timeout=_MUSINGS_AGENT_TIMEOUT_SECONDS) as response:
                    status, reply = response.status, json.load(response)
            except urllib.error.HTTPError as exc:
                with exc:
                    status, reply = exc.code, json.load(exc)
        except (OSError, ValueError) as exc:
            logging.warning("The musings-agent call failed: %s", exc)
            raise MusingsAgentError(_MUSINGS_AGENT_FAILED) from exc
        if status not in _MUSINGS_AGENT_REPLIES or not isinstance(reply, dict):
            logging.warning("The musings-agent answered %s", HTTPStatus(status).value)
            raise MusingsAgentError(_MUSINGS_AGENT_FAILED)
        return status, reply
    # endregion Public Functions

    # region Protected Functions
    def _token(self) -> str:
        """The agent's token, read fresh from its file."""
        path: str | None = self._token_file()
        token: str = ""
        if path:
            try:
                with open(os.path.expanduser(path), encoding="utf-8") as file:
                    token = file.read().strip()
            except (OSError, UnicodeDecodeError) as exc:
                logging.warning("The musings-agent token file can't be read: %s", exc)
        if not token:
            raise MusingsAgentError(_MUSINGS_AGENT_OFF)
        return token
    # endregion Protected Functions
