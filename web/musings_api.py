"""The musings routes of the token-protected app API."""
from __future__ import annotations

from http import HTTPStatus
from typing import Callable

from flask import Blueprint, Response, jsonify, request

from common.constants import (
    _MUSINGS_AGENT_FIELDS,
    _MUSINGS_API_NOT_FOUND,
    _MUSINGS_UNAVAILABLE,
)
from web.musing_widget import MusingWidget
from web.musings_agent_client import MusingsAgentClient
from web.musings_agent_error import MusingsAgentError
from web.musings_reader import MusingsReader


class MusingsApi:
    """Reads musings from their folder and hands every change to the musings-agent."""

    # region Protected Variables
    _folder: Callable[[], str | None]
    _agent: MusingsAgentClient
    # endregion Protected Variables

    # region Constructor
    def __init__(self, folder: Callable[[], str | None], agent: MusingsAgentClient) -> None:
        """Initialises the routes.

        Args:
            folder: Gives the musings folder, or None while it is not set.
            agent: Where changes are sent.
        """
        self._folder = folder
        self._agent = agent
    # endregion Constructor

    # region Public Functions
    def add_routes(self, api: Blueprint) -> None:
        """Adds the routes to *api*, which checks the token.

        Args:
            api: The app API's blueprint.
        """
        api.register_error_handler(MusingsAgentError, self._agent_unavailable)
        api.add_url_rule("/musings", "musing_list", self._list, methods=["GET"])
        api.add_url_rule("/musings", "musing_create", self._create, methods=["POST"])
        api.add_url_rule("/musings/<int:number>", "musing_read", self._read, methods=["GET"])
        api.add_url_rule("/musings/<int:number>", "musing_change", self._change, methods=["PATCH"])
        api.add_url_rule("/musings/<int:number>/context", "musing_context", self._context, methods=["POST"])
        api.add_url_rule("/widget/musings", "widget_musings", self._widget, methods=["POST"])
    # endregion Public Functions

    # region Protected Functions
    def _agent_unavailable(self, error: Exception) -> tuple[Response, int]:
        """The reply while the musings-agent cannot write."""
        return jsonify({"error": str(error)}), HTTPStatus.SERVICE_UNAVAILABLE

    def _topics(self) -> list[dict] | None:
        """Every musing, or None when the folder can't be read."""
        folder: str | None = self._folder()
        return None if not folder else MusingsReader(folder).topics()

    def _widget(self) -> Response | tuple[Response, int]:
        """The dashboard widget's text."""
        topics: list[dict] | None = self._topics()
        result: Response | tuple[Response, int]
        if topics is None:
            result = jsonify({"error": _MUSINGS_UNAVAILABLE}), HTTPStatus.SERVICE_UNAVAILABLE
        else:
            result = jsonify(MusingWidget().view(topics))
        return result

    def _list(self) -> Response | tuple[Response, int]:
        """Open musings; ``?completed=true`` includes the completed ones."""
        topics: list[dict] | None = self._topics()
        everything: bool = request.args.get("completed", "").lower() == "true"
        result: Response | tuple[Response, int]
        if topics is None:
            result = jsonify({"error": _MUSINGS_UNAVAILABLE}), HTTPStatus.SERVICE_UNAVAILABLE
        else:
            result = jsonify({"musings": [t for t in topics if everything or not t["completed"]]})
        return result

    def _read(self, number: int) -> Response | tuple[Response, int]:
        """One musing by its number, completed or not."""
        topics: list[dict] | None = self._topics()
        found: dict | None = next((t for t in topics or [] if t["id"] == number), None)
        result: Response | tuple[Response, int]
        if topics is None:
            result = jsonify({"error": _MUSINGS_UNAVAILABLE}), HTTPStatus.SERVICE_UNAVAILABLE
        elif found is None:
            result = jsonify({"error": _MUSINGS_API_NOT_FOUND}), HTTPStatus.NOT_FOUND
        else:
            result = jsonify(found)
        return result

    def _forward(self, method: str, path: str) -> tuple[Response, int]:
        """Sends the request's known fields to the agent and passes its answer back."""
        body: object = request.get_json(silent=True)
        fields: dict = body if isinstance(body, dict) else {}
        status: int
        reply: dict
        status, reply = self._agent.send(method, path, {k: v for k, v in fields.items() if k in _MUSINGS_AGENT_FIELDS})
        return jsonify(reply), status

    def _create(self) -> tuple[Response, int]:
        """A new musing from ``space`` and ``text``. The agent files it afterwards."""
        return self._forward("POST", "/local/musings")

    def _context(self, number: int) -> tuple[Response, int]:
        """More words, from ``text``, for one musing."""
        return self._forward("POST", f"/local/musings/{number}/context")

    def _change(self, number: int) -> tuple[Response, int]:
        """Changes ``title``, ``priority``, ``completed`` or ``started``."""
        return self._forward("PATCH", f"/local/musings/{number}")
    # endregion Protected Functions
