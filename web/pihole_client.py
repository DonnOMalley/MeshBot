"""Reads a summary from the Pi-hole v6 API for the admin dashboard."""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

import requests

from common.constants import (
    _PIHOLE_ADMIN_SUFFIX,
    _PIHOLE_API_SUFFIX,
    _PIHOLE_CACHE_SECONDS,
    _PIHOLE_ERR_BAD_REPLY,
    _PIHOLE_ERR_LOGIN,
    _PIHOLE_ERR_NOT_SET,
    _PIHOLE_ERR_PASSWORD,
    _PIHOLE_ERR_UNREACHABLE,
    _PIHOLE_PATH_AUTH,
    _PIHOLE_PATH_BLOCKING,
    _PIHOLE_PATH_SUMMARY,
    _PIHOLE_SID_HEADER,
    _PIHOLE_TIMEOUT_SECONDS,
)

_HTTP_UNAUTHORIZED: int = 401


class PiholeClient:
    """Fetches and caches the Pi-hole query summary and blocking status.

    Pi-hole v6 only allows a few API sessions at once, so a session ID from a
    password login is kept and reused until Pi-hole rejects it. With no
    password set on the Pi-hole, no login is needed.
    """

    # region Protected Variables
    _cache_seconds: float
    _lock: threading.Lock
    _sid: str | None
    _sid_key: tuple[str, str] | None
    _result: dict | None
    _result_key: tuple[str, str] | None
    _result_time: float
    # endregion Protected Variables

    # region Constructor
    def __init__(self, cache_seconds: float = _PIHOLE_CACHE_SECONDS) -> None:
        """Initialises an empty client.

        Args:
            cache_seconds: How long one answer is reused before asking Pi-hole again.
        """
        self._cache_seconds = cache_seconds
        self._lock = threading.Lock()
        self._sid = None
        self._sid_key = None
        self._result = None
        self._result_key = None
        self._result_time = 0.0
    # endregion Constructor

    # region Protected Functions
    def _login(self, api_url: str, password: str) -> str:
        """Signs in to Pi-hole and returns the new session ID.

        Raises:
            PermissionError: When Pi-hole does not accept the password.
            requests.RequestException: When Pi-hole cannot be reached.
            ValueError: When the reply is not what the v6 API sends.
        """
        reply: requests.Response = requests.post(
            api_url + _PIHOLE_PATH_AUTH, json={"password": password}, timeout=_PIHOLE_TIMEOUT_SECONDS,
        )
        session: dict = (reply.json() or {}).get("session") or {}
        sid: str = str(session.get("sid") or "")
        if reply.status_code == _HTTP_UNAUTHORIZED or not session.get("valid") or not sid:
            raise PermissionError(_PIHOLE_ERR_LOGIN)
        return sid

    def _get(self, api_url: str, password: str, path: str) -> dict:
        """GETs *path* from the API, signing in (once) when Pi-hole asks for it.

        Raises:
            PermissionError: When Pi-hole needs a password that is missing or wrong.
            requests.RequestException: When Pi-hole cannot be reached or answers with an error.
            ValueError: When the reply is not JSON.
        """
        key: tuple[str, str] = (api_url, password)
        if self._sid_key != key:
            self._sid, self._sid_key = None, key
        headers: dict[str, str] = {_PIHOLE_SID_HEADER: self._sid} if self._sid else {}
        reply: requests.Response = requests.get(api_url + path, headers=headers, timeout=_PIHOLE_TIMEOUT_SECONDS)
        if reply.status_code == _HTTP_UNAUTHORIZED:
            if not password:
                raise PermissionError(_PIHOLE_ERR_PASSWORD)
            self._sid = self._login(api_url, password)
            reply = requests.get(api_url + path, headers={_PIHOLE_SID_HEADER: self._sid}, timeout=_PIHOLE_TIMEOUT_SECONDS)
            if reply.status_code == _HTTP_UNAUTHORIZED:
                raise PermissionError(_PIHOLE_ERR_LOGIN)
        reply.raise_for_status()
        data: dict = reply.json()
        if not isinstance(data, dict):
            raise ValueError(_PIHOLE_ERR_BAD_REPLY)
        return data

    def _fetch(self, api_url: str, password: str) -> dict:
        """Asks Pi-hole for the summary and blocking status; never raises."""
        result: dict = {"configured": True, "ok": False, "error": None}
        try:
            summary: dict = self._get(api_url, password, _PIHOLE_PATH_SUMMARY)
            blocking: dict = self._get(api_url, password, _PIHOLE_PATH_BLOCKING)
            queries: dict = summary.get("queries") or {}
            clients: dict = summary.get("clients") or {}
            gravity: dict = summary.get("gravity") or {}
            updated: object = gravity.get("last_update")
            result.update({
                "ok": True,
                "blocking": blocking.get("blocking"),
                "queries": int(queries.get("total") or 0),
                "blocked": int(queries.get("blocked") or 0),
                "percent_blocked": float(queries.get("percent_blocked") or 0.0),
                "unique_domains": int(queries.get("unique_domains") or 0),
                "domains_blocked": int(gravity.get("domains_being_blocked") or 0),
                "clients_active": int(clients.get("active") or 0),
                "clients_total": int(clients.get("total") or 0),
                "gravity_updated": datetime.fromtimestamp(float(updated), timezone.utc).isoformat()
                if isinstance(updated, (int, float)) and updated > 0 else None,
            })
        except PermissionError as exc:
            result["error"] = str(exc)
        except requests.RequestException as exc:
            result["error"] = _PIHOLE_ERR_UNREACHABLE.format(error=type(exc).__name__)
        except (ValueError, TypeError, AttributeError):
            result["error"] = _PIHOLE_ERR_BAD_REPLY
        return result
    # endregion Protected Functions

    # region Public Functions
    @staticmethod
    def admin_url(api_url: str) -> str | None:
        """The Pi-hole admin page URL, made from the API URL.

        Pi-hole v6 serves its API at ``<host>/api`` and its admin page at
        ``<host>/admin``, so the trailing ``/api`` is swapped for ``/admin``.

        Args:
            api_url: The Pi-hole v6 API base URL (ending in ``/api``).

        Returns:
            The admin page URL, or None when *api_url* is empty.
        """
        url: str = api_url.strip().rstrip("/")
        if url.endswith(_PIHOLE_API_SUFFIX):
            url = url[: -len(_PIHOLE_API_SUFFIX)]
        result: str | None = url + _PIHOLE_ADMIN_SUFFIX if url else None
        return result

    def overview(self, api_url: str, password: str | None) -> dict:
        """The Pi-hole summary for the dashboard, cached for a few seconds.

        Args:
            api_url: The Pi-hole v6 API base URL (ending in ``/api``); empty when not set up.
            password: The Pi-hole password, or None when the Pi-hole has none.

        Returns:
            ``configured``, ``ok`` and ``error``, plus (when ``ok``) the blocking
            status, query and blocked counts, percent blocked, blocklist size,
            active clients and when the blocklist was last updated.
        """
        url: str = api_url.strip().rstrip("/")
        result: dict
        if not url:
            result = {"configured": False, "ok": False, "error": _PIHOLE_ERR_NOT_SET}
        else:
            key: tuple[str, str] = (url, password or "")
            with self._lock:
                fresh: bool = self._result is not None and self._result_key == key \
                    and time.monotonic() - self._result_time <= self._cache_seconds
                if not fresh:
                    self._result = self._fetch(url, password or "")
                    self._result_key = key
                    self._result_time = time.monotonic()
                result = dict(self._result or {})
        return result
    # endregion Public Functions
