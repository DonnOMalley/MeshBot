"""The token-protected API for the O'MalleyLand apps and agents."""
from __future__ import annotations

import hmac
from http import HTTPStatus
from typing import Callable

from flask import Blueprint, Flask, Response, jsonify, request

from common.constants import (
    _APP_API_AUTH_SCHEME,
    _APP_API_BAD_AUDIO,
    _APP_API_BAD_BODY,
    _APP_API_CORS_HEADERS,
    _APP_API_NOT_DONE,
    _APP_API_NOT_FOUND,
    _APP_API_PREFIX,
    _APP_API_UNAUTHORIZED,
    _APP_API_WIDGET_ENDPOINTS,
    _REMINDER_MAX_LEN,
    _SPEECH_MAX_BYTES,
)
from web.musings_api import MusingsApi
from web.reminder_store import ReminderStore
from web.reminder_store_error import ReminderStoreError
from web.reminder_widget import ReminderWidget
from web.transcribe_error import TranscribeError
from web.transcriber import Transcriber


class AppApi:
    """Routes under ``/api/v1/``. Each needs ``Authorization: Bearer <token>``."""

    # region Protected Variables
    _token: Callable[[], str | None]
    _reminders: ReminderStore
    _transcriber: Transcriber
    _musings: MusingsApi
    # endregion Protected Variables

    # region Constructor
    def __init__(self, token: Callable[[], str | None], reminders: ReminderStore, transcriber: Transcriber,
                 musings: MusingsApi) -> None:
        """Initialises the API.

        Args:
            token: Gives the current token, or None while the API is turned off.
            reminders: Where reminders are kept.
            transcriber: Turns recorded speech into text.
            musings: The musings routes.
        """
        self._token = token
        self._reminders = reminders
        self._transcriber = transcriber
        self._musings = musings
    # endregion Constructor

    # region Public Functions
    def register(self, app: Flask) -> None:
        """Adds the routes to *app*.

        Args:
            app: The web server's application.
        """
        api: Blueprint = Blueprint("app_api", __name__, url_prefix=_APP_API_PREFIX.rstrip("/"))
        api.before_request(self._require_token)
        api.after_request(self._allow_apps)
        api.register_error_handler(ReminderStoreError, self._unavailable)
        api.register_error_handler(TranscribeError, self._unavailable)
        api.add_url_rule("/reminders", "list", self._list, methods=["GET"])
        api.add_url_rule("/reminders", "create", self._create, methods=["POST"])
        api.add_url_rule("/reminders/purge", "purge", self._purge, methods=["POST"])
        api.add_url_rule("/reminders/<reminder_id>", "read", self._read, methods=["GET"])
        api.add_url_rule("/reminders/<reminder_id>", "change", self._change, methods=["PATCH"])
        api.add_url_rule("/reminders/<reminder_id>", "delete", self._delete, methods=["DELETE"])
        api.add_url_rule("/widget/reminders", "widget_reminders", self._widget_reminders, methods=["POST"])
        api.add_url_rule("/transcribe", "transcribe", self._transcribe, methods=["POST"])
        self._musings.add_routes(api)
        app.register_blueprint(api)
    # endregion Public Functions

    # region Protected Functions
    def _require_token(self) -> tuple[Response, int] | None:
        """Refuses a call without the token. A browser's preflight carries none."""
        token: str | None = self._token()
        sent: str = request.headers.get("Authorization", "")
        if request.endpoint in _APP_API_WIDGET_ENDPOINTS:
            sent = _APP_API_AUTH_SCHEME + str(self._body().get("token", ""))
        expected: str = _APP_API_AUTH_SCHEME + (token or "")
        allowed: bool = request.method == "OPTIONS" or (
            bool(token) and hmac.compare_digest(sent.encode("utf-8"), expected.encode("utf-8"))
        )
        return None if allowed else self._error(_APP_API_UNAUTHORIZED, HTTPStatus.UNAUTHORIZED)

    def _allow_apps(self, response: Response) -> Response:
        """Lets the apps' web view read the reply, and stops it being cached."""
        response.headers.update(_APP_API_CORS_HEADERS)
        return response

    def _unavailable(self, error: Exception) -> tuple[Response, int]:
        """The reply while the reminders file or speech-to-text cannot be used."""
        return self._error(str(error), HTTPStatus.SERVICE_UNAVAILABLE)

    def _error(self, message: str, status: HTTPStatus) -> tuple[Response, int]:
        """A JSON error reply."""
        return jsonify({"error": message}), status

    def _body(self) -> dict:
        """The request's JSON object, or an empty one."""
        body: object = request.get_json(silent=True)
        return body if isinstance(body, dict) else {}

    def _text(self, value: object) -> str | None:
        """*value* as reminder text, or None when it cannot be one."""
        text: str = value.strip() if isinstance(value, str) else ""
        return text if 0 < len(text) <= _REMINDER_MAX_LEN else None

    def _transcribe(self) -> Response | tuple[Response, int]:
        """The words in the recording sent as the body."""
        length: int = request.content_length or 0
        audio: bytes = request.get_data() if 0 < length <= _SPEECH_MAX_BYTES else b""
        result: Response | tuple[Response, int]
        if not audio or len(audio) % 2:
            result = self._error(_APP_API_BAD_AUDIO, HTTPStatus.BAD_REQUEST)
        else:
            result = jsonify({"text": self._transcriber.text(audio)})
        return result

    def _widget_reminders(self) -> Response:
        """The dashboard widget's text."""
        return jsonify(ReminderWidget().view(self._reminders.all()))

    def _list(self) -> Response:
        """Every reminder."""
        return jsonify({"reminders": self._reminders.all()})

    def _create(self) -> tuple[Response, int]:
        """Adds a reminder from ``text``."""
        text: str | None = self._text(self._body().get("text"))
        result: tuple[Response, int]
        if text is None:
            result = self._error(_APP_API_BAD_BODY, HTTPStatus.BAD_REQUEST)
        else:
            result = jsonify(self._reminders.add(text)), HTTPStatus.CREATED
        return result

    def _read(self, reminder_id: str) -> Response | tuple[Response, int]:
        """One reminder."""
        found: dict | None = self._reminders.get(reminder_id)
        return self._error(_APP_API_NOT_FOUND, HTTPStatus.NOT_FOUND) if found is None else jsonify(found)

    def _change(self, reminder_id: str) -> Response | tuple[Response, int]:
        """Changes ``text``, ``done`` or both."""
        body: dict = self._body()
        text: str | None = self._text(body.get("text"))
        done: object = body.get("done")
        valid: bool = (
            ("text" in body or "done" in body)
            and ("text" not in body or text is not None)
            and ("done" not in body or isinstance(done, bool))
        )
        result: Response | tuple[Response, int]
        if not valid:
            result = self._error(_APP_API_BAD_BODY, HTTPStatus.BAD_REQUEST)
        else:
            found: dict | None = self._reminders.update(reminder_id, text, done if isinstance(done, bool) else None)
            result = self._error(_APP_API_NOT_FOUND, HTTPStatus.NOT_FOUND) if found is None else jsonify(found)
        return result

    def _delete(self, reminder_id: str) -> Response | tuple[Response, int]:
        """Deletes a reminder that is marked done."""
        found: dict | None = self._reminders.get(reminder_id)
        result: Response | tuple[Response, int]
        if found is None:
            result = self._error(_APP_API_NOT_FOUND, HTTPStatus.NOT_FOUND)
        elif not found["done"]:
            result = self._error(_APP_API_NOT_DONE, HTTPStatus.CONFLICT)
        else:
            self._reminders.delete(reminder_id)
            result = jsonify({"deleted": reminder_id})
        return result

    def _purge(self) -> Response:
        """Deletes every reminder marked done: the app was left or refreshed."""
        return jsonify({"deleted": self._reminders.purge_done()})
    # endregion Protected Functions
