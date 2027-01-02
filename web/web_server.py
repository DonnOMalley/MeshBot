from __future__ import annotations
import hashlib
import hmac
import importlib
import json
import logging
import os
import random
import re
import secrets
import tempfile
import threading
import time
import zipfile
from dataclasses import replace
from urllib.parse import quote
from datetime import datetime, timezone
from collections.abc import Callable
from http import HTTPStatus
from typing import cast

from flask import Flask, Response, abort, jsonify, redirect, render_template, request, send_file, send_from_directory, session
from google.protobuf.json_format import MessageToDict
from meshtastic import channel_pb2
from meshtastic.mesh_interface import MeshInterface
from pubsub import pub
from werkzeug.serving import BaseWSGIServer, make_server

from commands.user_commands import UserCommands
from common.attempt_limiter import AttemptLimiter
from common.chat_history import ChatHistory
from common.client_ip import ClientIp
from common.config_reader import ConfigReader
from common.secret_redactor import SecretRedactor
from common.survival_tips import SurvivalTips
from common.console_logger import ConsoleLogger
from common.constants import (
    _SURVIVAL_MANUALS_SUBDIR,
    CHANNEL_NAME_PRIMARY,
    _CHAT_HISTORY_BOT_SENDER,
    _DEFAULT_BOT_DESCRIPTION,
    _DM_RESPONSE_WAIT_SECS,
    _EXCLAMATION_PREFIX,
    _README_FILENAME,
    _EVENT_TRACEROUTE,
    _FAVORITES_FILE,
    _GITHUB_REPO_URL,
    _NODE_DB_DIR,
    _NODE_DB_SALT_FILE,
    _PACKET_KEY_DECODED,
    _PACKET_KEY_FROM_ID,
    _PACKET_KEY_TO_ID,
    _PACKET_KEY_TRACEROUTE,
    _PACKET_KEY_TRACE_ROUTE,
    _PACKET_KEY_TRACE_ROUTE_BACK,
    _PACKET_KEY_TRACE_SNR_TOWARDS,
    _PACKET_KEY_TRACE_SNR_BACK,
    _PACKET_KEY_WEB_RESPONSES,
    _TRACE_HOP_LIMIT,
    _TRACE_LABEL_BOT,
    _TRACE_SNR_SCALE,
    _WEB_SERVER_DISPLAY_HOST,
    _WEB_SERVER_HOST,
    _WEB_SERVER_MAX_SEND_LENGTH,
    _WEB_SERVER_HISTORY_LIMIT,
    _WEB_SERVER_PORT,
    _WEB_SERVER_STARTED,
    _WEB_USER_LONG_NAME_DEFAULT,
    _WEB_USER_LONG_NAME_MAX_LEN,
    _WEB_USER_MESSAGE_PREFIX_FORMAT,
    _WEB_USER_NODE_ID_BYTE,
    _WEB_USER_SHORT_NAME_DEFAULT,
    _WEB_USER_SHORT_NAME_MAX_LEN,
    _WEB_USER_SHORT_NAME_PREFIX,
    _WEB_USER_ERR_LONG_NAME,
    _WEB_USER_ERR_SHORT_NAME,
)
from common.constants import (
    _RELOAD_STATE_SECRET_KEY,
    _RELOAD_STATE_WEB_USERS,
    _RELOAD_STATE_MFA_SESSIONS,
    _WEB_SERVER_STOP_TIMEOUT_SECONDS,
    _AFFIRM_CACHE_FILE,
    _JOKE_CACHE_FILE,
    _TILE_MAX_ZOOM,
    _TODAY_IN_HISTORY_FILE_FORMAT,
    _TODAY_IN_HISTORY_KEY_TEXT,
    _TODAY_IN_HISTORY_KEY_WIKIPEDIA,
    _TODAY_IN_HISTORY_KEY_YEAR,
    _TODAY_IN_HISTORY_SUBDIR,
    _ZEN_QUOTES_CACHE_FILE,
    _ZEN_QUOTES_KEY_AUTHOR,
    _ZEN_QUOTES_KEY_QUOTE,
)
from common.constants import (
    _ADMIN_AUTH_DISABLED,
    _ADMIN_AUTH_REQUIRED,
    _ADMIN_AUTH_WRONG,
    _ADMIN_LOGIN_PAGE_ID,
    _ADMIN_LOGIN_PATH,
    _ADMIN_LOGIN_TEXT,
    _ADMIN_LOGIN_TITLE,
    _ADMIN_PASSWORD_CONFIG_KEY,
    _ADMIN_SESSION_KEY,
    _ADMIN_USERNAME_CONFIG_KEY,
    _PACKET_KEY_USER,
    _USER_KEY_ID,
    _MESH_ADMIN_AUTH_DISABLED,
    _MESH_ADMIN_AUTH_REQUIRED,
    _MESH_ADMIN_DEFAULT_NEXT,
    _MESH_ADMIN_ERR_BOT_UNKNOWN,
    _MESH_ADMIN_ERR_NO_NODE,
    _BOT_NODE_ID_FORMAT,
    _MESH_ADMIN_ERR_OWN_NODE,
    _MESH_ADMIN_ERR_WRITE_HEADER,
    _MESH_ADMIN_FINGERPRINT_PURPOSE,
    _MESH_ADMIN_LOGIN_PAGE_ID,
    _MESH_ADMIN_LOGIN_PATH,
    _MESH_ADMIN_LOGIN_TEXT,
    _MESH_ADMIN_LOGIN_TITLE,
    _MESH_ADMIN_LOGOUT_PATH,
    _MESH_ADMIN_PASSWORD_CONFIG_KEY,
    _MESH_ADMIN_PURGE_LOG,
    _MESH_ADMIN_RADIO_FAILED,
    _MESH_ADMIN_RADIO_REMOVED,
    _MESH_ADMIN_SESSION_KEY,
    _MESH_ADMIN_USERNAME_CONFIG_KEY,
    _MESH_ADMIN_WRITE_HEADER,
    _MESH_ADMIN_WRITE_HEADER_VALUE,
    _FILE_ACCESS_AUTH_DISABLED,
    _FILE_ACCESS_AUTH_REQUIRED,
    _FILE_ACCESS_DEFAULT_NEXT,
    _FILE_ACCESS_DISABLED_REDIRECT,
    _FILE_ACCESS_LOGIN_PAGE_ID,
    _FILE_ACCESS_LOGIN_PATH,
    _FILE_ACCESS_LOGIN_TEXT,
    _FILE_ACCESS_LOGIN_TITLE,
    _FILE_ACCESS_LOGOUT_PATH,
    _FILE_ACCESS_SIGNED_OUT_PATH,
    _FILE_ACCESS_SIGNED_OUT_REDIRECT,
    _FILE_ACCESS_SIGNED_OUT_TEXT,
    _FILE_ACCESS_SIGNED_OUT_HOME_LABEL,
    _PHOTOS_URL,
    _DRIVE_HOST,
    _MESHBOT_PROFILE_CLAIMS,
    _MESHBOT_PROFILE_PATH,
    _POCKET_ID_ACCOUNT_URL,
    _DRIVE_VIEW_PATHS,
    _DRIVE_VIEW_PATH_PREFIXES,
    _DRIVE_HOST_HOME,
    _LIMITED_VIEW_PATH_PREFIXES,
    _LIMITED_VIEW_PATHS,
    _LIMITED_VIEW_REFUSED,
    _MAIN_HOST,
    _MESHBOT_CALLBACK_PATH,
    _MESHBOT_FULL_ACCESS_GROUP,
    _SELBTORIA_GROUP,
    _SELBTORIA_PATHS,
    _SELBTORIA_PATH_PREFIXES,
    _OMALLEY_LAND_GROUP,
    _MESHBOT_HOME,
    _MESHBOT_LOGIN_PAGE_ID,
    _MESHBOT_LOGIN_PATH,
    _MESHBOT_LOGIN_TEXT,
    _MESHBOT_LOGIN_TITLE,
    _MESHBOT_LOGOUT_PATH,
    _MESHBOT_SIGNED_OUT_REDIRECT,
    _MESHBOT_OIDC_CLIENT_ID_CONFIG_KEY,
    _MESHBOT_OIDC_CLIENT_SECRET_CONFIG_KEY,
    _MESHBOT_PENDING_KEY,
    _MESHBOT_SCOPES,
    _MESHBOT_SESSION_KEY,
    _DRIVE_HOST_PATHS,
    _DRIVE_HOST_PATH_PREFIXES,
    _POCKET_ID_CALLBACK_PATH,
    _POCKET_ID_CLIENT_ID_CONFIG_KEY,
    _POCKET_ID_CLIENT_SECRET_CONFIG_KEY,
    _POCKET_ID_ERR_FAILED,
    _POCKET_ID_ERR_UNREACHABLE,
    _POCKET_ID_FINGERPRINT_PURPOSE,
    _POCKET_ID_ISSUER,
    _POCKET_ID_LOGIN_PATH,
    _POCKET_ID_SIGN_OUT_KEY,
    _POCKET_ID_SILENT_PROMPT,
    _POCKET_ID_NAME_CLAIMS,
    _POCKET_ID_PENDING_KEY,
    _POCKET_ID_SESSION_KEY,
    _POCKET_ID_SESSION_SECONDS,
    _CLAUDE_ALLOW_BYPASS_CONFIG_KEY,
    _CLAUDE_DELETE_ERR_FAILED,
    _CLAUDE_DELETE_ERR_LIVE,
    _CLAUDE_DELETE_ERR_NOT_FOUND,
    _CLAUDE_DELETE_LOG,
    _CLAUDE_HOME_DIR,
    _CLAUDE_MODE_BYPASS,
    _CLAUDE_PATH_CONFIG_KEY,
    _CLAUDE_PIN_ERR_SAVE,
    _CLAUDE_PIN_ERR_VALUE,
    _CLAUDE_RUN_ERR_JSON,
    _CLAUDE_RUN_ERR_NOT_FOUND,
    _CLAUDE_RUN_ERR_SESSION,
    _CLAUDE_RUN_FINISHED_LOG,
    _CLAUDE_RUN_DEFAULT_FOLDER,
    _CLAUDE_RUN_MODES,
    _CLAUDE_RUN_STARTED_LOG,
    _CONFIG_TRUE_VALUES,
    _RELOAD_STATE_CLAUDE_RUNNER,
    _RELOAD_STATE_CLAUDE_LOCK,
    _RELOAD_STATE_SIGN_IN_WAS_ON,
    _LOG_DIR,
    _CONFIG_SECTION,
    _DEFAULT_CONFIG_FILE,
    _CHAT_LOCKED,
    _HEADER_CLOUDFLARE_IP,
    _HEADER_FORWARDED_FOR,
    _PACKET_KEY_CLIENT_IP,
    _CHAT_PASSWORD_CONFIG_KEY,
    _CHAT_UNLOCK_DISABLED,
    _CHAT_UNLOCK_SESSION_KEY,
    _CHAT_UNLOCK_WRONG,
    _PASSWORD_LOCKED,
    _PASSWORD_MAX_FAILURES,
    _PASSWORD_WINDOW_SECONDS,
    _READ_ONLY_METHODS,
    _EVENTS_NOT_APPROVED,
    _EVENTS_ADMIN_ONLY,
    _EVENTS_API_PREFIX,
    _EVENTS_ERR_WRITE_HEADER,
    _EVENTS_ERR_NOT_FOUND,
    _EVENTS_WRITE_HEADER,
    _EVENTS_WRITE_HEADER_VALUE,
    _EVENTS_NOT_YOURS,
    _EVENTS_PHOTOS_CLOSED,
    _EVENTS_REMINDER_TEXT,
    _EVENTS_REMINDER_FAILED_LOG,
    _EVENTS_REMINDER_UNKNOWN_MEMBER,
    _EVENTS_SIGN_IN_REQUIRED,
    _EVENTS_IMAGE_EXTENSIONS,
    _EVENTS_MEDIA_DRIVE_LABEL,
    _EVENTS_MEDIA_EVENTS_SUBDIR,
    _EVENTS_MEDIA_OFFLINE,
    _EVENTS_MEDIA_ROOT_SUBDIR,
    _EVENTS_MEDIA_SUBDIRS,
    _EVENTS_MAX_IMAGE_BYTES,
    _EVENTS_MAX_PHOTOS_PER_UPLOAD,
    _EVENTS_MAX_UPLOAD_BYTES,
    _EVENTS_STATUS_ACTIVE,
    _EVENTS_SUBDIR,
    _EVENTS_UPLOADER_MAX_LEN,
)
from common.constants import (
    PIHOLE_API_URL,
    _ADMIN_DASHBOARD_PATH,
    _PIHOLE_ENABLED_CONFIG_KEY,
    _PIHOLE_ERR_DISABLED,
    _PRIMARY_CHANNEL_INDEX,
    _WEB_ERR_PRIMARY_SEND,
    _PIHOLE_PASSWORD_CONFIG_KEY,
)
from common.constants import (
    _MFA_ACTION_CLEAR,
    _MFA_AUTH_REQUIRED,
    _MFA_CODE_DIGITS,
    _MFA_CODE_PERIOD_SECONDS,
    _MFA_FORM_ACTION,
    _MFA_FORM_TOKEN,
    _MFA_FORM_WORD,
    _MFA_HEARTBEAT_SECONDS,
    _MFA_NEXT_CODE_LEAD_SECONDS,
    _MFA_PREFETCH_SECONDS,
    _MFA_SECRET_FINGERPRINT_PURPOSE,
    _MFA_SESSION_FRESH_KEY,
    _MFA_SESSION_KEY,
    _MFA_SESSION_SECRET_KEY,
    _MFA_SUBMIT_LIMITED,
    _MFA_SUBMIT_MAX_PER_WINDOW,
    _MFA_SUBMIT_WINDOW_SECONDS,
    _MFA_WORD_EMPTY,
    _MFA_WORD_MAX_LEN,
    _MFA_WORD_TOO_LONG,
    _FILES_CACHE_CONTROL,
    _MUSINGS_FOLDER_CONFIG_KEY,
    _MUSINGS_UNAVAILABLE,
    _MUSINGS_AGENT_TOKEN_FILE_CONFIG_KEY,
    _MUSINGS_AGENT_URL,
    _APP_API_TOKEN_CONFIG_KEY,
    _SPEECH_PYTHON_CONFIG_KEY,
    _REMINDERS_SUBDIR,
    _FILES_DRIVE_LABEL,
    _FILES_LINK_DISABLED_TITLE,
    _FILES_LINK_ENABLED,
    _FILES_INLINE_TYPES,
    _FILES_NOSNIFF,
    _FILES_NOT_FOUND,
    _FILES_OFFLINE,
    _FILES_QUERY_INLINE,
    _FILES_QUERY_PATH,
    _FILES_QUERY_SEARCH,
    _FILES_QUERY_TRUE,
    _FILES_ROOT_SUBDIR,
    _FILES_SANDBOX_CSP,
    _FILES_ZIP_DISPOSITION,
    _VIDEO_COPIES_SUBDIR,
    _VIDEO_EXTENSIONS,
    _VIDEO_STATE_READY,
    _FILES_ZIP_MIME,
    _FILES_SEARCH_MIN_CHARS,
    _FILES_SEARCH_TOO_SHORT,
    _FILES_UNSANDBOXED_TYPES,
    _FILES_ERR_BAD_REQUEST,
    _FILES_ERR_BAD_UPLOAD,
    _FILES_ERR_DELETE_ADMIN,
    _FILES_ERR_EDIT_ADMIN,
    _FILES_ERR_UPLOAD_OFFSET,
    _FILES_ERR_WRITE_HEADER,
    _FILES_QUERY_ID,
    _FILES_QUERY_NAME,
    _FILES_QUERY_OFFSET,
    _FILES_QUERY_SIZE,
    _FILES_TRASH_SUBDIR,
    _FILES_UPLOADS_SUBDIR,
    _FILES_WRITE_HEADER,
    _FILES_WRITE_HEADER_VALUE,
    _DRIVE_ADMIN_DATE_FORMAT,
    _DRIVE_ADMIN_HOME_PATH,
    _DRIVE_ADMIN_PATH,
    _DRIVE_ADMIN_REFUSED,
    _DRIVE_ADMIN_REMOVE_PATH,
    _DRIVE_REMOVE_ERR_ACTIVE,
    _DRIVE_REMOVE_ERR_NO_KEY,
    _DRIVE_REMOVE_ERR_UNCHECKED,
    _POCKET_ID_API_KEY_CONFIG_KEY,
    _DRIVE_HOME_ERR_NONE,
    _DRIVE_HOME_ERR_ROOT,
    _DRIVE_HOME_CLAIM,
    _DRIVE_HOME_FROM_USERNAME,
    _DRIVE_UNCONFIGURED_TEXT,
    _DRIVE_USERNAME_CLAIM,
    _DRIVE_USERS_FILE,
    _DRIVE_USERS_LOG_FAILED,
)
from common.encryption_helper import EncryptionHelper
from common.meshtastic_helper import MeshtasticHelper
from common.node_database import NodeDatabase, NodeRecord
from common.web_dashboard_url import build_web_dashboard_url
from configuration.node_configuration import NodeConfiguration
from messaging.command_register import CommandRegister
from web.tile_cache import TileCache
import web.event_store as _event_store_module
import web.claude_sessions as _claude_sessions_module
import web.claude_session_pins as _claude_session_pins_module
import web.claude_session_purger as _claude_session_purger_module
import web.claude_session_guard as _claude_session_guard_module
import web.claude_orphan_cleaner as _claude_orphan_cleaner_module
import web.claude_stream_parser as _claude_stream_parser_module
import web.claude_usage as _claude_usage_module
import web.claude_run_error as _claude_run_error_module
import web.claude_run as _claude_run_module
import web.claude_runner as _claude_runner_module
import web.storage_scanner as _storage_scanner_module
import web.file_browser as _file_browser_module
import web.musings_reader as _musings_reader_module
import web.reminder_store_error as _reminder_store_error_module
import web.reminder_store as _reminder_store_module
import web.transcribe_error as _transcribe_error_module
import web.transcriber as _transcriber_module
import web.musings_agent_error as _musings_agent_error_module
import web.musings_agent_client as _musings_agent_client_module
import web.musing_widget as _musing_widget_module
import web.musings_api as _musings_api_module
import web.widget_text as _widget_text_module
import web.reminder_widget as _reminder_widget_module
import web.app_api as _app_api_module
import web.file_action_error as _file_action_error_module
import web.file_manager as _file_manager_module
import web.file_zipper as _file_zipper_module
import web.drive_user_store as _drive_user_store_module
import web.drive_home_space as _drive_home_space_module
import web.drive_homes as _drive_homes_module
import web.pocket_id_directory as _pocket_id_directory_module
import web.mfa_code as _mfa_code_module
import web.mfa_sessions as _mfa_sessions_module
import web.pihole_client as _pihole_client_module
import web.pocket_id as _pocket_id_module
import web.pocket_id_app as _pocket_id_app_module

# Re-read helper modules from disk whenever this module is (hot) reloaded.
importlib.reload(_event_store_module)
importlib.reload(_claude_sessions_module)
importlib.reload(_claude_session_pins_module)
importlib.reload(_claude_session_purger_module)
importlib.reload(_claude_session_guard_module)
importlib.reload(_claude_orphan_cleaner_module)
importlib.reload(_claude_stream_parser_module)
importlib.reload(_claude_usage_module)
importlib.reload(_claude_run_error_module)
importlib.reload(_claude_run_module)
importlib.reload(_claude_runner_module)
importlib.reload(_storage_scanner_module)
import web.drive_storage as _drive_storage_module
importlib.reload(_drive_storage_module)
importlib.reload(_file_browser_module)
importlib.reload(_musings_reader_module)
importlib.reload(_reminder_store_error_module)
importlib.reload(_reminder_store_module)
importlib.reload(_transcribe_error_module)
importlib.reload(_transcriber_module)
importlib.reload(_musings_agent_error_module)
importlib.reload(_musings_agent_client_module)
importlib.reload(_widget_text_module)
importlib.reload(_musing_widget_module)
importlib.reload(_musings_api_module)
importlib.reload(_reminder_widget_module)
importlib.reload(_app_api_module)
importlib.reload(_file_action_error_module)
importlib.reload(_file_manager_module)
importlib.reload(_file_zipper_module)
importlib.reload(_drive_user_store_module)
importlib.reload(_drive_home_space_module)
importlib.reload(_drive_homes_module)
importlib.reload(_mfa_code_module)
importlib.reload(_mfa_sessions_module)
importlib.reload(_pihole_client_module)
importlib.reload(_pocket_id_module)
importlib.reload(_pocket_id_app_module)
importlib.reload(_pocket_id_directory_module)
from web.claude_sessions import ClaudeSessionReader  # noqa: E402  (after the reload on purpose)
from web.claude_session_pins import ClaudeSessionPins  # noqa: E402  (after the reload on purpose)
from web.claude_session_purger import ClaudeSessionPurger  # noqa: E402  (after the reload on purpose)
from web.claude_session_guard import ClaudeSessionGuard  # noqa: E402  (after the reload on purpose)
from web.claude_orphan_cleaner import ClaudeOrphanCleaner  # noqa: E402  (after the reload on purpose)
from web.claude_usage import ClaudeUsage  # noqa: E402  (after the reload on purpose)
from web.claude_run import ClaudeRun  # noqa: E402  (after the reload on purpose)
from web.claude_run_error import ClaudeRunError  # noqa: E402  (after the reload on purpose)
from web.claude_runner import ClaudeRunner  # noqa: E402  (after the reload on purpose)
from web.storage_scanner import StorageScanner, drive_mount_path  # noqa: E402  (after the reload on purpose)
from web.drive_storage import DriveStorage  # noqa: E402
from web.file_browser import FileBrowser  # noqa: E402  (after the reload on purpose)
import web.video_copies as _video_copies_module  # noqa: E402

importlib.reload(_video_copies_module)
from web.video_copies import VideoCopies  # noqa: E402  (after the reload on purpose)
from web.musings_reader import MusingsReader  # noqa: E402  (after the reload on purpose)
from web.reminder_store import ReminderStore  # noqa: E402  (after the reload on purpose)
from web.reminder_store_error import ReminderStoreError  # noqa: E402
from web.musings_agent_client import MusingsAgentClient  # noqa: E402  (after the reload on purpose)
from web.musings_api import MusingsApi  # noqa: E402  (after the reload on purpose)
from web.app_api import AppApi  # noqa: E402  (after the reload on purpose)
from web.transcriber import Transcriber  # noqa: E402  (after the reload on purpose)
from web.file_action_error import FileActionError  # noqa: E402  (after the reload on purpose)
from web.file_manager import FileManager  # noqa: E402  (after the reload on purpose)
from web.file_zipper import FileZipper  # noqa: E402  (after the reload on purpose)
from web.drive_user_store import DriveUserStore  # noqa: E402  (after the reload on purpose)
from web.drive_home_space import DriveHomeSpace  # noqa: E402  (after the reload on purpose)
from web.drive_homes import DriveHomes  # noqa: E402  (after the reload on purpose)
from web.mfa_code import MfaCode  # noqa: E402  (after the reload on purpose)
from web.mfa_sessions import MfaSessions  # noqa: E402  (after the reload on purpose)
from web.pihole_client import PiholeClient  # noqa: E402  (after the reload on purpose)
from web.pocket_id import PocketIdClient  # noqa: E402  (after the reload on purpose)
from web.pocket_id_app import PocketIdApp  # noqa: E402  (after the reload on purpose)
from web.pocket_id_directory import PocketIdDirectory  # noqa: E402  (after the reload on purpose)
from web.event_store import EventStore, EventStoreError, build_ics, upcoming_occurrences  # noqa: E402  (after the reload on purpose)

_dm_response_tl: threading.local = threading.local()


class _CapturingIface:
    """Proxy around a real MeshInterface that captures sendText calls.

    Instead of transmitting messages over the mesh, each call to ``sendText``
    appends the message text to the per-request list stored in
    ``_dm_response_tl.responses``.  All other attribute access is forwarded
    transparently to the underlying real interface.
    """

    # region Protected Variables
    _real: MeshInterface
    # endregion Protected Variables

    # region Constructor
    def __init__(self, real_iface: MeshInterface) -> None:
        """Wraps a real MeshInterface for response capture.

        Args:
            real_iface: The underlying active MeshInterface to proxy.
        """
        self._real = real_iface
    # endregion Constructor

    # region Public Functions
    def sendText(self, text: str, **kwargs) -> None:
        """Captures the message text instead of transmitting over the mesh.

        Args:
            text: The message text that would have been sent.
            **kwargs: Ignored keyword arguments (destinationId, channelIndex, etc.).
        """
        if hasattr(_dm_response_tl, "responses"):
            _dm_response_tl.responses.append(str(text))

    def __getattr__(self, name: str) -> object:
        """Forwards all other attribute lookups to the real interface.

        Args:
            name: The attribute name to look up on the real interface.

        Returns:
            The attribute value from the underlying real interface.
        """
        return getattr(self._real, name)
    # endregion Public Functions


class WebUser:
    """Represents a web portal user with a fake Meshtastic-style identity.

    Each browser session is assigned a unique node ID derived from the session
    token, a default long name, and a default short name. Users may customise
    their long and short names within the constraints enforced by the server.
    """

    # region Private Variables
    _node_id: str
    _long_name: str
    _short_name: str
    # endregion Private Variables

    # region Public Properties
    @property
    def node_id(self) -> str:
        """The fake Meshtastic node ID assigned to this web user."""
        return self._node_id

    @property
    def long_name(self) -> str:
        """The display long name for this web user."""
        return self._long_name

    @property
    def short_name(self) -> str:
        """The short name (2–4 chars, must start with W) for this web user."""
        return self._short_name

    @property
    def display_name(self) -> str:
        """The full display name in the format 'Long Name (SHORT)'."""
        return f"{self._long_name} ({self._short_name})"
    # endregion Public Properties

    # region Constructor
    def __init__(self, session_id: str) -> None:
        """Initialises a new web user from a session ID.

        Args:
            session_id: The unique browser session token. Used to derive a
                        deterministic fake node ID.
        """
        hash_hex: str = hashlib.sha256(session_id.encode()).hexdigest()
        self._node_id = f"!{_WEB_USER_NODE_ID_BYTE}{hash_hex[2:8]}"
        self._long_name = _WEB_USER_LONG_NAME_DEFAULT
        self._short_name = _WEB_USER_SHORT_NAME_DEFAULT
    # endregion Constructor

    # region Public Functions
    def update(self, long_name: str, short_name: str) -> None:
        """Updates the user's long and short names.

        Args:
            long_name: The new long name (already validated by the caller).
            short_name: The new short name (already validated by the caller).
        """
        self._long_name = long_name
        self._short_name = short_name

    def to_dict(self) -> dict:
        """Serialises this web user to a JSON-friendly dict.

        Returns:
            A dict with ``node_id``, ``long_name``, ``short_name``, and ``display_name``.
        """
        return {
            "node_id": self._node_id,
            "long_name": self._long_name,
            "short_name": self._short_name,
            "display_name": self.display_name,
        }
    # endregion Public Functions


class WebServer:
    """Lightweight Flask web server running on a background daemon thread.

    Exposes REST API endpoints for the node list, channel chat history, and
    sending messages to the bot's active channel. Static assets and the
    single-page HTML template are served from the ``web/`` folder.
    """

    # region Protected Variables
    _bot_description: str
    _bot_name: str
    _capturing_iface: _CapturingIface
    _case_sensitive: bool
    _config: NodeConfiguration
    _verbose: bool = False
    _hide_secondary_channels: bool
    _display_host: str
    _node_db: NodeDatabase
    _iface: MeshInterface
    _channel: channel_pb2.Channel
    _channel_name: str
    _data_dir: str
    _passphrase: str | None
    _fernet_key: bytes | None
    _favorites: set[str]
    _event_store: EventStore
    _reminders: ReminderStore
    _config_file: str
    _sign_in_was_on: bool
    _login_limiter: AttemptLimiter
    _chat_limiter: AttemptLimiter
    _mfa_limiter: AttemptLimiter
    _mfa_sessions: MfaSessions
    _claude_runner: ClaudeRunner
    _claude_usage: ClaudeUsage
    _claude_pins: ClaudeSessionPins
    _claude_purger: ClaudeSessionPurger
    _claude_guard: ClaudeSessionGuard
    _claude_cleaner: ClaudeOrphanCleaner
    _claude_session_lock: threading.Lock  # a session cannot be continued while it is deleted
    _drive_app: PocketIdApp
    _meshbot_app: PocketIdApp
    _pihole: PiholeClient
    _files: FileBrowser
    _file_manager: FileManager
    _pending_web_traces: dict[str, tuple[dict, float]]
    _port: int
    _tile_cache: TileCache
    _web_dir: str
    _web_users: dict[str, WebUser]
    _chat_history: ChatHistory | None
    _console_logger: ConsoleLogger | None
    _dm_command_register: CommandRegister
    _app: Flask
    _http_server: BaseWSGIServer | None
    _server_thread: threading.Thread | None
    # endregion Protected Variables

    # region Constructor
    def __init__(
        self,
        node_db: NodeDatabase,
        iface: MeshInterface,
        channel: channel_pb2.Channel,
        config: NodeConfiguration,
        bot_name: str,
        tile_cache: TileCache,
        bot_description: str = _DEFAULT_BOT_DESCRIPTION,
        case_sensitive: bool = False,
        data_dir: str = _NODE_DB_DIR,
        host: str = _WEB_SERVER_DISPLAY_HOST,
        passphrase: str | None = None,
        port: int = _WEB_SERVER_PORT,
        chat_history: ChatHistory | None = None,
        console_logger: ConsoleLogger | None = None,
        hide_secondary_channels: bool = False,
        verbose: bool = False,
        config_file: str = _DEFAULT_CONFIG_FILE,
    ) -> None:
        """Initialises the web server.

        Args:
            node_db: The node database used to serve the node list.
            iface: The active MeshInterface used to send messages.
            channel: The channel the bot is monitoring. Outgoing messages are
                     sent on this channel.
            config: The local node configuration used to build the DM command
                    register and identify the bot when constructing synthetic packets.
            bot_name: The runtime name of the bot, shown in the dashboard.
            tile_cache: The tile cache used to serve and refresh map tiles.
            bot_description: Short description shown alongside the bot name in the header.
            case_sensitive: When True the bot requires exact capitalisation for command names.
            data_dir: Directory containing chat history files. Defaults to the
                      shared ``data`` directory.
            host: Hostname displayed in the console startup message. Defaults to
                  'localhost'. This does not affect the network interface Flask
                  binds to; the server always listens on all interfaces.
            passphrase: Optional passphrase used to decrypt chat history files.
            port: Port number the web portal listens on. Defaults to
                  ``_WEB_SERVER_PORT``.
            chat_history: When provided, messages sent via the web dashboard are
                          appended to the log under the ``[BOT]`` sender label.
            console_logger: When provided, the ``/console`` page and ``/api/console``
                            endpoint serve live bot console output.
            hide_secondary_channels: When True, secondary channels are hidden from
                                     the chat, dashboard, and settings pages.
            config_file: The bot's config file. Web passwords and sign-in clients are
                         read from it on each check, so changing one needs no restart.
        """
        self._bot_name = bot_name
        self._bot_description = bot_description
        self._case_sensitive = case_sensitive
        self._config = config
        self._verbose = verbose
        self._node_db = node_db
        self._iface = iface
        self._channel = channel
        self._tile_cache = tile_cache
        self._channel_name = self._web_channel_name(channel)
        self._data_dir = data_dir
        self._display_host = host
        self._port = port
        self._passphrase = passphrase
        self._fernet_key = EncryptionHelper.resolve_key(
            passphrase, os.path.join(data_dir, _NODE_DB_SALT_FILE)
        ) if passphrase else None
        self._favorites = self._load_favorites()
        media_mount, images_dir = self._events_media_location(data_dir)
        extra_dirs: tuple[str, ...] = tuple(
            os.path.join(media_mount, _EVENTS_MEDIA_ROOT_SUBDIR, subdir)
            for subdir in _EVENTS_MEDIA_SUBDIRS
            if media_mount is not None and subdir != _EVENTS_MEDIA_EVENTS_SUBDIR
        )
        self._event_store = EventStore(
            os.path.join(data_dir, _EVENTS_SUBDIR),
            self._fernet_key,
            images_dir=images_dir,
            media_mount=media_mount,
            extra_dirs=extra_dirs,
        )
        self._config_file = config_file
        self._sign_in_was_on = False
        self._reminders = ReminderStore(os.path.join(data_dir, _REMINDERS_SUBDIR), self._fernet_key)
        self._app_api = AppApi(
            lambda: self._config_passcode(_APP_API_TOKEN_CONFIG_KEY),
            self._reminders,
            Transcriber(lambda: self._config_passcode(_SPEECH_PYTHON_CONFIG_KEY)),
            MusingsApi(
                lambda: self._config_passcode(_MUSINGS_FOLDER_CONFIG_KEY),
                MusingsAgentClient(
                    _MUSINGS_AGENT_URL, lambda: self._config_passcode(_MUSINGS_AGENT_TOKEN_FILE_CONFIG_KEY)
                ),
            ),
        )
        self._login_limiter = AttemptLimiter(_PASSWORD_MAX_FAILURES, _PASSWORD_WINDOW_SECONDS)
        self._chat_limiter = AttemptLimiter(_PASSWORD_MAX_FAILURES, _PASSWORD_WINDOW_SECONDS)
        self._mfa_limiter = AttemptLimiter(_MFA_SUBMIT_MAX_PER_WINDOW, _MFA_SUBMIT_WINDOW_SECONDS)
        self._mfa_sessions = MfaSessions()
        self._claude_reader = ClaudeSessionReader(_CLAUDE_HOME_DIR)
        self._claude_usage = ClaudeUsage(_CLAUDE_HOME_DIR)
        self._claude_runner = ClaudeRunner()
        self._claude_pins = ClaudeSessionPins(data_dir)
        self._claude_purger = ClaudeSessionPurger(_CLAUDE_HOME_DIR)
        self._claude_guard = ClaudeSessionGuard(_CLAUDE_HOME_DIR)
        self._claude_session_lock = threading.Lock()
        self._claude_cleaner = ClaudeOrphanCleaner(
            _CLAUDE_HOME_DIR, self._claude_delete_blocked,
            lambda session_id: self._claude_runner.forget_session(session_id), self._claude_session_lock,
        )
        log_dir: str = os.path.dirname(console_logger.log_path) if console_logger is not None else _LOG_DIR
        self._storage = StorageScanner({"data": data_dir, "log": log_dir})
        self._drive_storage = DriveStorage()
        files_drive: str = drive_mount_path(_FILES_DRIVE_LABEL)
        self._files = FileBrowser(os.path.join(files_drive, _FILES_ROOT_SUBDIR))
        self._file_manager = FileManager(
            self._files, os.path.join(files_drive, _FILES_TRASH_SUBDIR), os.path.join(files_drive, _FILES_UPLOADS_SUBDIR)
        )
        self._videos = VideoCopies(os.path.join(files_drive, _VIDEO_COPIES_SUBDIR))
        self._drive_users = DriveUserStore(os.path.join(data_dir, _DRIVE_USERS_FILE))
        self._drive_homes = DriveHomes(
            self._files, os.path.join(files_drive, _FILES_TRASH_SUBDIR), os.path.join(files_drive, _FILES_UPLOADS_SUBDIR)
        )
        self._pihole = PiholeClient()
        self._pending_web_traces = {}
        self._chat_history = chat_history
        self._console_logger = console_logger
        self._hide_secondary_channels = hide_secondary_channels
        pub.subscribe(self._on_web_traceroute_response, _EVENT_TRACEROUTE)

        self._capturing_iface = _CapturingIface(iface)
        
        self._dm_command_register = CommandRegister(
            iface=cast(MeshInterface, self._capturing_iface),
            config=config,
            channel=channel,
            passphrase=passphrase,
            chat_history=None,
            config_file=config_file,
            password_limiter=self._chat_limiter,
            web_url=build_web_dashboard_url(host, port),
            user_defined_commands=UserCommands(iface, config, channel, verbose=self._verbose, data_dir=data_dir, passphrase=passphrase).get_commands(),
        )
        
        #print("Command Register built with commands:", self._dm_command_register._commands.keys())

        _base = os.path.dirname(os.path.abspath(__file__))
        self._web_dir = _base
        self._app = Flask(
            __name__,
            template_folder=os.path.join(_base, "templates"),
            static_folder=os.path.join(_base, "static"),
        )
        self._app.secret_key = secrets.token_hex(32)
        # Pick up template edits on the next page load and stop browsers caching
        # static JS/CSS, so front-end changes need no reload at all.
        self._app.config["TEMPLATES_AUTO_RELOAD"] = True
        self._app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
        self._app.config["MAX_CONTENT_LENGTH"] = _EVENTS_MAX_UPLOAD_BYTES
        # Not sent on cross-site form posts, so other sites can't act as a signed-in organizer.
        self._app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
        self._app.jinja_env.auto_reload = True
        self._http_server = None
        self._server_thread = None
        self._web_users = {}
        logging.getLogger("werkzeug").setLevel(logging.WARNING)
        self._drive_app = PocketIdApp(
            client_id_key=_POCKET_ID_CLIENT_ID_CONFIG_KEY, client_secret_key=_POCKET_ID_CLIENT_SECRET_CONFIG_KEY,
            host=_DRIVE_HOST, login_path=_POCKET_ID_LOGIN_PATH, callback_path=_POCKET_ID_CALLBACK_PATH,
            session_key=_POCKET_ID_SESSION_KEY, pending_key=_POCKET_ID_PENDING_KEY,
            default_next=_FILE_ACCESS_DEFAULT_NEXT, off_path=_FILE_ACCESS_LOGIN_PATH,
            elsewhere_url=_FILE_ACCESS_LOGIN_PATH, title=_FILE_ACCESS_LOGIN_TITLE,
            text=_FILE_ACCESS_LOGIN_TEXT, page_id=_FILE_ACCESS_LOGIN_PAGE_ID, scopes=_MESHBOT_SCOPES,
            signed_out_url=_FILE_ACCESS_SIGNED_OUT_REDIRECT,
        )
        self._meshbot_app = PocketIdApp(
            client_id_key=_MESHBOT_OIDC_CLIENT_ID_CONFIG_KEY, client_secret_key=_MESHBOT_OIDC_CLIENT_SECRET_CONFIG_KEY,
            host=_MAIN_HOST, login_path=_MESHBOT_LOGIN_PATH, callback_path=_MESHBOT_CALLBACK_PATH,
            session_key=_MESHBOT_SESSION_KEY, pending_key=_MESHBOT_PENDING_KEY,
            default_next=_MESHBOT_HOME, off_path=_MESHBOT_HOME,
            elsewhere_url=f"https://{_MAIN_HOST}{_MESHBOT_LOGIN_PATH}", title=_MESHBOT_LOGIN_TITLE,
            text=_MESHBOT_LOGIN_TEXT, page_id=_MESHBOT_LOGIN_PAGE_ID, scopes=_MESHBOT_SCOPES,
            signed_out_url=_MESHBOT_SIGNED_OUT_REDIRECT,
        )
        # Notes at startup whether sign-in is on, before the config file can be damaged.
        self._sso_enabled()
        self._app.context_processor(self._template_context)
        self._register_routes()
    # endregion Constructor

    # region Public Functions
    def start(self) -> None:
        """Starts the web server on a daemon background thread.

        Binds the port immediately, so a bind failure raises here (letting a
        hot reload fall back to the previous server). Can be called again
        after :meth:`stop`.
        """
        self._http_server = make_server(_WEB_SERVER_HOST, self._port, self._app, threaded=True)
        self._server_thread = threading.Thread(target=self._http_server.serve_forever, daemon=True)
        self._server_thread.start()
        self._claude_cleaner.start()
        print(_WEB_SERVER_STARTED.format(web_url=build_web_dashboard_url(self._display_host, self._port)))

    def stop(self) -> None:
        """Stops serving requests and releases the port. Safe to call twice."""
        self._claude_cleaner.stop()
        if self._http_server is not None:
            self._http_server.shutdown()
            self._http_server.server_close()
            self._http_server = None
        if self._server_thread is not None:
            self._server_thread.join(timeout=_WEB_SERVER_STOP_TIMEOUT_SECONDS)
            self._server_thread = None

    def detach(self) -> None:
        """Unsubscribes from mesh events once this server is permanently replaced."""
        try:
            pub.unsubscribe(self._on_web_traceroute_response, _EVENT_TRACEROUTE)
        except Exception:
            pass

    def export_reload_state(self) -> dict:
        """Returns the in-memory state a reloaded server should inherit.

        Keeps browser sessions valid (same cookie signing key), keeps each
        session's web-user names and the active MFA passkey sessions, so a
        reload is invisible to dashboard users.
        """
        return {
            _RELOAD_STATE_SECRET_KEY: self._app.secret_key,
            _RELOAD_STATE_WEB_USERS: {
                sid: (user.long_name, user.short_name) for sid, user in self._web_users.items()
            },
            _RELOAD_STATE_MFA_SESSIONS: self._mfa_sessions.snapshot(),
            _RELOAD_STATE_CLAUDE_RUNNER: self._claude_runner,
            _RELOAD_STATE_CLAUDE_LOCK: self._claude_session_lock,
            _RELOAD_STATE_SIGN_IN_WAS_ON: self._sign_in_was_on,
        }

    def import_reload_state(self, state: dict) -> None:
        """Adopts state exported by the server being replaced."""
        # A reload while the config file has lost its sign-in lines must not open the site.
        self._sign_in_was_on = self._sign_in_was_on or bool(state.get(_RELOAD_STATE_SIGN_IN_WAS_ON))
        secret_key: object = state.get(_RELOAD_STATE_SECRET_KEY)
        if secret_key:
            self._app.secret_key = secret_key
        web_users: dict = state.get(_RELOAD_STATE_WEB_USERS, {}) or {}
        for sid, names in web_users.items():
            user: WebUser = WebUser(sid)
            user.update(names[0], names[1])
            self._web_users[sid] = user
        self._mfa_sessions.restore(state.get(_RELOAD_STATE_MFA_SESSIONS, {}) or {})
        runner: object = state.get(_RELOAD_STATE_CLAUDE_RUNNER)
        if runner is not None:
            # Keep the same requests, so ones still running stay visible and stoppable.
            self._claude_runner.adopt(cast(ClaudeRunner, runner))
        lock: object = state.get(_RELOAD_STATE_CLAUDE_LOCK)
        if lock is not None:
            # Requests still running on the old server hold this lock, so share it.
            self._claude_session_lock = cast(threading.Lock, lock)
            self._claude_cleaner.use_lock(self._claude_session_lock)

    def update_iface(self, iface: MeshInterface, channel: channel_pb2.Channel) -> None:
        """Replaces the active interface and channel after a reconnect.

        Updates the interface and channel references used by all route handlers.
        Any in-flight traceroute requests from the previous session are discarded
        because they can never complete after a disconnect.

        Args:
            iface: The newly connected MeshInterface.
            channel: The channel resolved from the new interface.
        """
        self._iface = iface
        self._channel = channel
        self._channel_name = self._web_channel_name(channel)
        self._pending_web_traces.clear()
        self._capturing_iface._real = iface
    # endregion Public Functions

    # region Protected Functions
    @staticmethod
    def _web_channel_name(channel: channel_pb2.Channel) -> str:
        """The web's name for *channel*: the primary one is "primary" whatever it is called."""
        is_primary: bool = channel.index == _PRIMARY_CHANNEL_INDEX
        return CHANNEL_NAME_PRIMARY if is_primary else channel.settings.name or CHANNEL_NAME_PRIMARY

    @staticmethod
    def _sort_events_newest_first(events: list[dict]) -> list[dict]:
        """Sorts Today in History events by year, most recent first.

        Years are numeric strings (negative for BC). Events with a missing or
        non-numeric year are placed at the end, keeping their original order.
        """
        def year_key(event: dict) -> tuple[int, int]:
            year_text: str = str(event.get("year", "")).strip()
            result: tuple[int, int] = (1, 0)
            if year_text.lstrip("-").isdigit():
                result = (0, -int(year_text))
            return result
        return sorted(events, key=year_key)

    @staticmethod
    def _read_cache_list(path: str) -> list:
        """Reads a JSON array cache file; an empty list if missing or unreadable."""
        result: list = []
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data: object = json.load(f)
                if isinstance(data, list):
                    result = data
            except Exception:
                pass
        return result

    def _read_random_cache_item(self, path: str) -> object | None:
        """Reads a JSON array from a cache file and returns a randomly selected element.

        Args:
            path: Absolute path to the JSON cache file.

        Returns:
            A randomly chosen element from the array, or None if the file does not
            exist, cannot be read, or is empty.
        """
        result: object | None = None
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data: object = json.load(f)
                if isinstance(data, list) and data:
                    result = random.choice(data)
            except Exception:
                pass
        return result

    def _label_node_num(self, num: int) -> str:
        """Resolves a node number to its short name, or falls back to the node ID string.

        Args:
            num: The integer node number to resolve.

        Returns:
            The node's short name if available, otherwise the hex node ID string.
        """
        nid: str = MeshtasticHelper.get_node_id_from_node_num(num)
        nodes: dict = self._iface.nodes or {}
        nd: dict | None = nodes.get(nid)
        sn: str = (nd or {}).get("user", {}).get("shortName", "")
        return sn if sn else nid

    def _on_web_traceroute_response(self, packet: dict, interface: MeshInterface) -> None:
        """Handles a traceroute response received via pubsub for a web-initiated trace.

        If the responding node has a pending web trace request, parses the packet
        and populates the result container so the polling endpoint can return it.

        Args:
            packet: The raw Meshtastic traceroute response packet.
            interface: The MeshInterface that received the packet (unused).
        """
        from_id: str = MeshtasticHelper.get_node_id_from_packet(packet)
        entry: tuple[dict, float] | None = self._pending_web_traces.get(from_id)
        if entry is not None:
            result, start_time = entry
            elapsed: float = time.time() - start_time
            result.update(self._parse_traceroute_packet(packet, from_id, elapsed))

    def _parse_traceroute_packet(self, packet: dict, node_id: str, elapsed: float) -> dict:
        """Parses a raw traceroute response packet into a structured dict for the web API.

        Resolves relay node numbers to short names where available, and scales
        raw SNR integer values to dB.

        Args:
            packet: The raw Meshtastic traceroute response packet.
            node_id: The target node ID string (e.g. ``'!deadbeef'``).
            elapsed: Elapsed time in seconds since the traceroute was sent.

        Returns:
            A status-``'ok'`` dict containing route labels, SNR readings, relay count,
            elapsed time, and a UTC ISO timestamp.
        """
        traceroute: dict = packet.get(_PACKET_KEY_DECODED, {}).get(_PACKET_KEY_TRACEROUTE, {})
        route_nums: list[int] = traceroute.get(_PACKET_KEY_TRACE_ROUTE, [])
        route_back_nums: list[int] = traceroute.get(_PACKET_KEY_TRACE_ROUTE_BACK, [])
        snr_towards_raw: list[int] = traceroute.get(_PACKET_KEY_TRACE_SNR_TOWARDS, [])
        snr_back_raw: list[int] = traceroute.get(_PACKET_KEY_TRACE_SNR_BACK, [])

        own_label: str = _TRACE_LABEL_BOT
        try:
            local_num: int = self._iface.localNode.nodeNum
            local_node_id: str = MeshtasticHelper.get_node_id_from_node_num(local_num)
            local_nd: dict | None = (self._iface.nodes or {}).get(local_node_id)
            sn: str = (local_nd or {}).get("user", {}).get("shortName", "")
            if sn:
                own_label = sn
        except AttributeError:
            pass

        nodes_d: dict = self._iface.nodes or {}
        target_nd: dict | None = nodes_d.get(node_id)
        target_label: str = (target_nd or {}).get("user", {}).get("shortName", "") or node_id
        route: list[str] = [own_label] + [self._label_node_num(n) for n in route_nums] + [target_label]
        route_back: list[str] = ([target_label] + [self._label_node_num(n) for n in route_back_nums] + [own_label]) if route_back_nums else []
        snr_towards: list[float] = [round(v / _TRACE_SNR_SCALE, 1) for v in snr_towards_raw]
        snr_back: list[float] = [round(v / _TRACE_SNR_SCALE, 1) for v in snr_back_raw]
        return {
            "status": "ok",
            "node_id": node_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "elapsed": round(elapsed, 1),
            "direct": not route_nums and not route_back_nums,
            "route": route,
            "route_back": route_back,
            "snr_towards": snr_towards,
            "snr_back": snr_back,
            "relay_count": len(route_nums),
        }

    def _load_favorites(self) -> set[str]:
        """Loads the favourites list from disk, decrypting if a passphrase is configured.

        Returns:
            A set of node ID strings marked as favourites, or an empty set if the
            file does not exist or cannot be parsed.
        """
        path: str = os.path.join(self._data_dir, _FAVORITES_FILE)
        result: set[str] = set()
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                raw: str = f.read().strip()
            if self._fernet_key:
                raw = EncryptionHelper.decrypt(raw, self._fernet_key) or "[]"
            result = set(json.loads(raw))
        return result

    def _save_favorites(self) -> None:
        """Persists the current favourites set to disk, encrypting if a passphrase is configured."""
        path: str = os.path.join(self._data_dir, _FAVORITES_FILE)
        raw: str = json.dumps(sorted(self._favorites))
        if self._fernet_key:
            raw = EncryptionHelper.encrypt(raw, self._fernet_key)
        os.makedirs(self._data_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(raw)

    def _get_or_create_web_user(self) -> WebUser:
        """Returns the WebUser for the current browser session, creating it if needed.

        A session ID is generated on first access and stored in the Flask session
        cookie. The corresponding WebUser object is kept in memory for the server's
        lifetime.

        Returns:
            The WebUser object associated with the current browser session.
        """
        if "web_session_id" not in session:
            session["web_session_id"] = secrets.token_hex(16)
        sid: str = session["web_session_id"]
        if sid not in self._web_users:
            self._web_users[sid] = WebUser(sid)
        return self._web_users[sid]

    def _validate_web_short_name(self, name: str) -> bool:
        """Returns True if the short name meets web-user constraints.

        Valid short names are 2–4 characters, start with 'W' (case-insensitive),
        and contain only alphanumeric characters.

        Args:
            name: The candidate short name.

        Returns:
            True if valid, False otherwise.
        """
        return (
            2 <= len(name) <= _WEB_USER_SHORT_NAME_MAX_LEN
            and name[0].upper() == _WEB_USER_SHORT_NAME_PREFIX
            and name.isalnum()
        )

    def _validate_web_long_name(self, name: str) -> bool:
        """Returns True if the long name meets web-user constraints.

        Valid long names are 1–20 characters.

        Args:
            name: The candidate long name.

        Returns:
            True if valid, False otherwise.
        """
        return 1 <= len(name) <= _WEB_USER_LONG_NAME_MAX_LEN

    def _config_passcode(self, key: str) -> str | None:
        """Reads passcode *key* from the config file; None when unset or unreadable."""
        return ConfigReader.value(self._config_file, key)

    def _admin_login(self) -> tuple[str, str] | None:
        """Reads ``AdminUsername``/``AdminPassword`` from the config file; None unless both are set."""
        username: str | None = self._config_passcode(_ADMIN_USERNAME_CONFIG_KEY)
        password: str | None = self._config_passcode(_ADMIN_PASSWORD_CONFIG_KEY)
        return (username, password) if username and password else None

    def _is_admin(self) -> bool:
        """True when this browser session may use Administration.

        While the MeshBot Pocket ID client is set up, only a sign-in by a member
        of the admin group counts; the admin password is ignored. Without the
        client, the session must have signed in with the current admin login.
        Both settings are read from the config file on every check.
        """
        result: bool
        if self._sso_enabled():
            result = self._has_pocket_id_session(self._meshbot_app) and bool(session[_MESHBOT_SESSION_KEY].get("full_access"))
        else:
            login: tuple[str, str] | None = self._admin_login()
            stored: str = str(session.get(_ADMIN_SESSION_KEY, ""))
            result = login is not None and bool(stored) and hmac.compare_digest(stored, self._admin_fingerprint(login))
        return result

    def _sso_enabled(self) -> bool:
        """True while the main site's Pocket ID client is set up.

        A secret or config file that can't be read still counts. Once on, it
        turns off only when the client ID is written blank, so a lost file or
        line leaves the site limited instead of open to everyone.
        """
        result: bool
        broken: bool = ConfigReader.is_broken(self._config_file)
        configured: bool = (
            self._config_passcode(self._meshbot_app.client_id_key) is not None
            and ConfigReader.is_configured(self._config_file, self._meshbot_app.client_secret_key))
        if configured:
            self._sign_in_was_on = True
            result = True
        elif ConfigReader.is_blank(self._config_file, self._meshbot_app.client_id_key):
            self._sign_in_was_on = False
            result = broken
        else:
            result = broken or self._sign_in_was_on
        return result

    def _admin_fingerprint(self, login: tuple[str, str]) -> str:
        """Value kept in the session cookie for a signed-in admin."""
        return self._passcode_fingerprint(login[0] + "\n" + login[1], "meshbot-admin:")

    def _mesh_admin_login(self) -> tuple[str, str] | None:
        """Reads ``MeshAdminUsername``/``MeshAdminPassword`` from the config file; None unless both are set."""
        username: str | None = self._config_passcode(_MESH_ADMIN_USERNAME_CONFIG_KEY)
        password: str | None = self._config_passcode(_MESH_ADMIN_PASSWORD_CONFIG_KEY)
        return (username, password) if username and password else None

    def _mesh_admin_fingerprint(self, login: tuple[str, str]) -> str:
        """Value kept in the session cookie for a signed-in mesh admin."""
        return self._passcode_fingerprint(login[0] + "\n" + login[1], _MESH_ADMIN_FINGERPRINT_PURPOSE)

    def _is_mesh_admin(self) -> bool:
        """True when this browser session may manage the mesh.

        A signed-in site admin always may. Otherwise the session must have signed
        in with the current mesh admin login, which is read from the config file on
        every check, so changing it signs every mesh admin out.
        """
        login: tuple[str, str] | None = self._mesh_admin_login()
        stored: str = str(session.get(_MESH_ADMIN_SESSION_KEY, ""))
        signed_in: bool = login is not None and bool(stored) and hmac.compare_digest(stored, self._mesh_admin_fingerprint(login))
        return signed_in or self._is_admin()

    def _mesh_admin_auth_error(self) -> tuple[Response, int]:
        """The 403 returned when a mesh admin API request is not signed in."""
        message: str = _MESH_ADMIN_AUTH_REQUIRED if self._mesh_admin_login() or self._admin_login() else _MESH_ADMIN_AUTH_DISABLED
        return self._no_store(jsonify({"error": message, "auth_required": True})), 403

    def _mesh_admin_change_refusal(self) -> tuple[Response, int] | None:
        """Why a mesh admin change can't go ahead, as an error response; None when it may.

        A change needs the mesh admin (or site admin) sign-in and the Nodes page's
        own ``X-MeshBot-Mesh`` header, which other sites can't send.
        """
        refusal: tuple[Response, int] | None = None
        if not self._is_mesh_admin():
            refusal = self._mesh_admin_auth_error()
        elif request.headers.get(_MESH_ADMIN_WRITE_HEADER) != _MESH_ADMIN_WRITE_HEADER_VALUE:
            refusal = self._no_store(jsonify({"error": _MESH_ADMIN_ERR_WRITE_HEADER})), 403
        return refusal

    def _pocket_id(self, app: PocketIdApp) -> tuple[str, str] | None:
        """Reads *app*'s client ID and secret from the config file; None unless both are set."""
        client_id: str | None = self._config_passcode(app.client_id_key)
        secret: str | None = self._config_passcode(app.client_secret_key)
        return (client_id, secret) if client_id and secret else None

    def _drive_inactive_reasons(self, subjects: list[str]) -> tuple[dict[str, str] | None, str]:
        """Why each Drive user is inactive, by subject.

        Returns:
            The reasons ("" for an active user) and "", or None and why they
            couldn't be checked.
        """
        reasons: dict[str, str] | None = None
        problem: str = _DRIVE_REMOVE_ERR_NO_KEY
        key: str | None = self._config_passcode(_POCKET_ID_API_KEY_CONFIG_KEY)
        if key:
            reasons = PocketIdDirectory(_POCKET_ID_ISSUER, key).inactive_reasons(subjects)
            problem = "" if reasons is not None else _DRIVE_REMOVE_ERR_UNCHECKED
        return reasons, problem

    def _drive_admin_refusal(self, body: object) -> tuple[Response, int] | None:
        """Why a Drive admin change is refused, or None when it may go ahead."""
        refusal: tuple[Response, int] | None = None
        if not self._may_see_musings():
            refusal = self._no_store(jsonify({"error": _DRIVE_ADMIN_REFUSED})), 403
        elif request.headers.get(_FILES_WRITE_HEADER) != _FILES_WRITE_HEADER_VALUE:
            refusal = self._no_store(jsonify({"error": _FILES_ERR_WRITE_HEADER})), 403
        elif not isinstance(body, dict):
            refusal = self._no_store(jsonify({"error": _FILES_ERR_BAD_REQUEST})), 400
        return refusal

    def _pocket_id_client(self, app: PocketIdApp, settings: tuple[str, str]) -> PocketIdClient:
        """A sign-in client for *app*'s callback address."""
        redirect_uri: str = f"https://{app.host}{app.callback_path}"
        return PocketIdClient(_POCKET_ID_ISSUER, settings[0], settings[1], redirect_uri, app.scopes)

    def _pocket_id_fingerprint(self, settings: tuple[str, str]) -> str:
        """Kept in the session cookie, so changing the client signs its users out."""
        return self._passcode_fingerprint(settings[0] + "\n" + settings[1], _POCKET_ID_FINGERPRINT_PURPOSE)

    def _has_pocket_id_session(self, app: PocketIdApp) -> bool:
        """True while this browser's sign-in to *app* is current and not too old."""
        settings: tuple[str, str] | None = self._pocket_id(app)
        stored: object = session.get(app.session_key)
        return (
            settings is not None
            and isinstance(stored, dict)
            and float(stored.get("expires", 0)) > time.time()
            and hmac.compare_digest(str(stored.get("client", "")), self._pocket_id_fingerprint(settings))
        )

    def _pocket_id_name(self, app: PocketIdApp) -> str:
        """The name of *app*'s signed-in user; "" when signed out or Pocket ID gave none."""
        name: str = ""
        if self._has_pocket_id_session(app):
            name = str(session[app.session_key].get("name", ""))
        return name

    def _is_omalley_land_member(self) -> bool:
        """True when this browser session signed in to MeshBot as a member of the O'MalleyLand group."""
        return self._has_pocket_id_session(self._meshbot_app) and bool(session[self._meshbot_app.session_key].get("omalley_land"))

    def _is_selbtoria_member(self) -> bool:
        """True when this browser session signed in to MeshBot as a member of the Selbtoria group."""
        return self._has_pocket_id_session(self._meshbot_app) and bool(session[self._meshbot_app.session_key].get("selbtoria"))

    def _has_mesh_events_access(self) -> bool:
        """True when this browser session may use the Mesh and Events menus.

        Members of the Selbtoria group may, and so may anyone with the full view.
        """
        return self._has_full_view() or self._is_selbtoria_member()

    def _has_full_view(self) -> bool:
        """True when this browser session may see every page of the main site.

        A site admin may. While the MeshBot client is not set up there is no
        sign-in to ask for, so everyone may.
        """
        return not self._sso_enabled() or self._is_admin()

    def _limit_view(self) -> Response | tuple[Response, int] | None:
        """Refuses what the limited view leaves out, for those without full access.

        The Drive's host name is left to ``_limit_drive_host``.

        Returns:
            None to carry on with the request; otherwise a redirect to the
            Dashboard for a page visit, or a 403 for API calls and changes.
        """
        result: Response | tuple[Response, int] | None = None
        path: str = request.path
        allowed: bool
        if path in _SELBTORIA_PATHS or path.startswith(_SELBTORIA_PATH_PREFIXES):
            allowed = self._has_mesh_events_access()
        else:
            allowed = (
                path in _LIMITED_VIEW_PATHS
                or path.startswith(_LIMITED_VIEW_PATH_PREFIXES)
                or self._has_full_view()
                or (
                    (path in _DRIVE_VIEW_PATHS or path.startswith(_DRIVE_VIEW_PATH_PREFIXES))
                    and self._has_file_access()
                )
            )
        if not allowed and not self._is_drive_host():
            if request.method in ("GET", "HEAD") and not path.startswith("/api/"):
                result = self._no_store(redirect(_MESHBOT_HOME))
            else:
                result = self._no_store(jsonify({"error": _LIMITED_VIEW_REFUSED, "auth_required": True})), 403
        return result

    def _drive_enabled(self) -> bool:
        """True when the Drive's Pocket ID client is set up, the only way to sign in to the Drive."""
        return self._pocket_id(self._drive_app) is not None

    def _drive_app_for_host(self) -> PocketIdApp:
        """The Drive's sign-in for the host name this request came in by.

        It runs on the Drive's own host name there, and on the main site
        everywhere else, so a visitor to the main site stays on it.
        """
        app: PocketIdApp = self._drive_app
        if not self._is_drive_host():
            app = replace(
                app, host=_MAIN_HOST, elsewhere_url=f"https://{_MAIN_HOST}{_FILE_ACCESS_LOGIN_PATH}",
                signed_out_url=_MESHBOT_SIGNED_OUT_REDIRECT,
            )
        return app

    def _pocket_id_sign_in_error(self, app: PocketIdApp, error: str, status: int) -> Response:
        """Explains why a Pocket ID sign-in didn't go through, with a button to try again.

        A page rather than another redirect, so a failing sign-in can't loop.
        """
        html: str = render_template(
            "admin_login.html", bot_name=self._bot_name, bot_description=self._bot_description,
            enabled=False, error=error, username="", next_path=app.default_next,
            login_title=app.title, login_text=app.text,
            login_action=app.login_path, login_page=app.page_id,
            sso_url=app.login_path,
        )
        return self._no_store(Response(html, status=status, mimetype="text/html"))

    def _pocket_id_start(self, app: PocketIdApp) -> Response:
        """Sends the browser to Pocket ID, remembering what its answer must match."""
        result: Response
        settings: tuple[str, str] | None = self._pocket_id(app)
        next_path: str = self._safe_next(request.args.get("next"), app.default_next)
        if settings is None:
            result = redirect(app.off_path)
        elif self._request_host() != app.host:
            result = redirect(f"{app.elsewhere_url}?next={quote(next_path, safe='/')}")
        else:
            pending: dict[str, str] = {
                "state": secrets.token_urlsafe(32),
                "nonce": secrets.token_urlsafe(32),
                "verifier": secrets.token_urlsafe(64),
            }
            url: str | None = self._pocket_id_client(app, settings).authorization_url(**pending)
            if url is None:
                result = self._pocket_id_sign_in_error(app, _POCKET_ID_ERR_UNREACHABLE, 502)
            else:
                session[app.pending_key] = {**pending, "next": next_path}
                result = self._no_store(redirect(url))
        return result

    def _pocket_id_finish(self, app: PocketIdApp) -> Response:
        """Checks Pocket ID's answer, signs the browser in and returns to the page it started from."""
        result: Response
        settings: tuple[str, str] | None = self._pocket_id(app)
        # Used once, whether or not it works.
        pending: object = session.pop(app.pending_key, None)
        state: str = request.args.get("state", "")
        code: str = request.args.get("code", "")
        claims: dict[str, object] | None = None
        signing_out: bool = isinstance(pending, dict) and _POCKET_ID_SIGN_OUT_KEY in pending
        expected: bool = (
            settings is not None and isinstance(pending, dict) and bool(code)
            and hmac.compare_digest(state.encode("utf-8"), str(pending.get("state", "")).encode("utf-8"))
        )
        if expected and not signing_out:
            client: PocketIdClient = self._pocket_id_client(app, settings)
            claims = client.claims(code, str(pending["verifier"]), str(pending["nonce"]))
        if signing_out:
            # No code means Pocket ID is already signed out, so there's nothing to end.
            url: str | None = None
            if expected:
                url = self._pocket_id_client(app, settings).sign_out_url(
                    code, str(pending["verifier"]), str(pending["nonce"]), app.signed_out_url
                )
            result = self._no_store(redirect(url or app.signed_out_url))
        elif settings is None or claims is None:
            result = self._pocket_id_sign_in_error(app, _POCKET_ID_ERR_FAILED, 401)
        else:
            groups: object = claims.get("groups")
            result = redirect(str(pending.get("next", app.default_next)))
            session[app.session_key] = {
                "client": self._pocket_id_fingerprint(settings),
                "expires": time.time() + _POCKET_ID_SESSION_SECONDS,
                "name": next((str(claims[key]) for key in _POCKET_ID_NAME_CLAIMS if claims.get(key)), ""),
                "full_access": isinstance(groups, list) and _MESHBOT_FULL_ACCESS_GROUP in groups,
                "omalley_land": isinstance(groups, list) and _OMALLEY_LAND_GROUP in groups,
                "selbtoria": isinstance(groups, list) and _SELBTORIA_GROUP in [str(g).casefold() for g in groups],
            }
            if app.session_key == _MESHBOT_SESSION_KEY:
                session[app.session_key]["subject"] = str(claims.get("sub") or "")
                session[app.session_key]["profile"] = {
                    **{key: str(claims[key]) for key in _MESHBOT_PROFILE_CLAIMS if claims.get(key)},
                    "groups": sorted(str(g) for g in groups) if isinstance(groups, list) else [],
                }
            elif app.session_key == _POCKET_ID_SESSION_KEY:
                stored: dict = session[app.session_key]
                user: dict | None = self._remember_drive_user(claims, stored["name"], stored["full_access"])
                stored["subject"] = ""
                if user is None:
                    # Without a record there is no home folder; an error page avoids a sign-in loop.
                    session.pop(app.session_key)
                    result = self._pocket_id_sign_in_error(app, _POCKET_ID_ERR_FAILED, 401)
                elif stored["full_access"] or user["home"]:
                    stored["subject"] = str(claims["sub"])
                else:
                    # No subject means no file access, but the session stays so Sign out ends Pocket ID's too.
                    result = self._drive_unconfigured_page()
        return result

    def _drive_unconfigured_page(self) -> Response:
        """Tells a signed-in user that the admin still has to set their home folder."""
        html: str = render_template(
            "drive_unconfigured.html", title=_FILE_ACCESS_LOGIN_TITLE, text=_DRIVE_UNCONFIGURED_TEXT,
            retry_url=_FILE_ACCESS_LOGIN_PATH, sign_out_url=_FILE_ACCESS_LOGOUT_PATH,
        )
        return self._no_store(Response(html, status=403, mimetype="text/html"))

    def _remember_drive_user(self, claims: dict[str, object], name: str, full_access: bool) -> dict | None:
        """Records a Drive sign-in, taking the home folder from the claim while the user has none.

        Returns:
            The user's record, or None when the sign-in couldn't be recorded.
        """
        subject: str = str(claims.get("sub") or "")
        user: dict | None = None
        if subject:
            try:
                known: dict | None = self._drive_users.user(subject)
                home: str = ""
                if known is None or not known["home"]:
                    home = self._drive_homes.claimed(claims.get(_DRIVE_HOME_CLAIM), full_access)
                user = self._drive_users.record_sign_in(
                    subject, str(claims.get(_DRIVE_USERNAME_CLAIM) or ""), name, full_access, home,
                    self._drive_homes.folder_names(),
                )
                # An admin's "@" folder too, so nobody else can take the name before they need it.
                if user["home"] and (not full_access or home == _DRIVE_HOME_FROM_USERNAME):
                    self._drive_homes.create(str(user["home"]))
            except (FileActionError, OSError) as exc:
                logging.warning(_DRIVE_USERS_LOG_FAILED.format(error=exc))
        return user

    def _pocket_id_sign_out(self, app: PocketIdApp) -> Response:
        """Starts signing out of Pocket ID too, without showing any of its screens.

        Asks Pocket ID silently for a code first; ``_pocket_id_finish`` then ends
        the session, or goes to the app's signed-out address when there is none left to end.
        """
        settings: tuple[str, str] | None = self._pocket_id(app)
        url: str | None = None
        pending: dict[str, str] = {
            "state": secrets.token_urlsafe(32),
            "nonce": secrets.token_urlsafe(32),
            "verifier": secrets.token_urlsafe(64),
        }
        if settings is not None:
            url = self._pocket_id_client(app, settings).authorization_url(**pending, prompt=_POCKET_ID_SILENT_PROMPT)
        if url is not None:
            session[app.pending_key] = {**pending, _POCKET_ID_SIGN_OUT_KEY: True}
        return self._no_store(redirect(url or app.signed_out_url))

    def _has_file_access(self) -> bool:
        """True when this browser session may use the Drive (the Files page and its API).

        Without Pocket ID set up nobody may, not even a site admin. Otherwise a
        signed-in site admin may, or a session that signed in through Pocket ID.
        The client is read from the config file on every check, so changing it
        signs its users out of the Drive. A sign-in from before home folders has
        no subject, so it has to sign in again unless it is an admin's.
        """
        signed_in: bool = False
        if self._has_pocket_id_session(self._drive_app):
            stored: dict = session[self._drive_app.session_key]
            signed_in = bool(stored.get("full_access") or stored.get("subject"))
        return self._drive_enabled() and (signed_in or self._is_admin())

    def _open_drive(self) -> tuple[DriveHomeSpace | None, tuple[Response, int] | None]:
        """The file tools a signed-in browser may use: all of Files for the Drive admin, else its home.

        Returns:
            The tools and None, or None and the reply that refuses the request.
        """
        space: DriveHomeSpace | None = None
        refusal: tuple[Response, int] | None = None
        if self._may_see_musings():
            space = DriveHomeSpace(self._files, self._file_manager, FileZipper(self._files))
        else:
            try:
                user: dict | None = self._drive_users.user(str(session[self._drive_app.session_key]["subject"]))
                if user is not None:
                    self._drive_homes.create(str(user["home"]))
                    space = self._drive_homes.space(str(user["home"]))
            except (FileActionError, OSError) as exc:
                logging.warning(_DRIVE_USERS_LOG_FAILED.format(error=exc))
        if space is None:
            refusal = self._no_store(jsonify({"error": _DRIVE_HOME_ERR_NONE})), 403
        elif not space.browser.available:
            space, refusal = None, (self._no_store(jsonify({"error": _FILES_OFFLINE, "offline": True})), 503)
        return space, refusal

    def _may_see_musings(self) -> bool:
        """True for a site admin, and for a Drive sign-in by a member of the admin group."""
        return self._is_admin() or (
            self._has_pocket_id_session(self._drive_app)
            and bool(session[self._drive_app.session_key].get("full_access"))
        )

    def _file_access_auth_error(self) -> tuple[Response, int]:
        """The 403 returned when a Drive API request is not signed in (or the Drive is off)."""
        message: str = _FILE_ACCESS_AUTH_REQUIRED if self._drive_enabled() else _FILE_ACCESS_AUTH_DISABLED
        return self._no_store(jsonify({"error": message, "auth_required": True})), 403

    def _drive_closed_redirect(self) -> Response:
        """Sends a visitor of a Drive page home (off this site) while the Drive is turned off."""
        return redirect(_FILE_ACCESS_DISABLED_REDIRECT)

    def _bot_node_id(self) -> str:
        """The bot's own node ID (e.g. ``'!deadbeef'``), or "" when the radio can't say."""
        result: str = ""
        try:
            my_info: dict = self._iface.getMyNodeInfo() or {}
            result = str(my_info.get(_PACKET_KEY_USER, {}).get(_USER_KEY_ID, "") or "")
        except Exception:
            pass
        return result

    def _bot_id_for_purge(self) -> str:
        """The bot's own node ID, from its node info or else the radio's node number; "" when neither is known."""
        result: str = self._bot_node_id()
        if not result:
            try:
                my_node_num: int = int(self._iface.myInfo.my_node_num) if self._iface.myInfo is not None else 0
                if my_node_num:
                    result = _BOT_NODE_ID_FORMAT.format(num=my_node_num)
            except Exception:
                pass
        return result

    def _remove_from_radio(self, node_id: str) -> str:
        """Asks the bot's radio to forget *node_id* and drops it from the interface's node table.

        The bot's own radio sends no ack for this admin request, so success means
        the request was sent, not that the radio confirmed it.

        Returns:
            A short result for the log and the API: sent, or failed with the reason.
        """
        result: str = _MESH_ADMIN_RADIO_REMOVED
        try:
            node_num: int = int(node_id.lstrip("!"), 16)
            self._iface.localNode.removeNode(node_num)
            nodes: dict | None = self._iface.nodes
            if isinstance(nodes, dict):
                nodes.pop(node_id, None)
            nodes_by_num: dict | None = self._iface.nodesByNum
            if isinstance(nodes_by_num, dict):
                nodes_by_num.pop(node_num, None)
        except Exception as error:
            result = _MESH_ADMIN_RADIO_FAILED.format(error=error)
        return result

    def _purge_node(self, node_id: str) -> tuple[Response, int]:
        """Removes one node from the bot's node list and the radio's NodeDB (mesh admin only)."""
        response: tuple[Response, int]
        refusal: tuple[Response, int] | None = self._mesh_admin_change_refusal()
        bot_id: str = self._bot_id_for_purge()
        if refusal is not None:
            response = refusal
        elif not bot_id:
            response = self._no_store(jsonify({"error": _MESH_ADMIN_ERR_BOT_UNKNOWN})), 503
        elif node_id == bot_id:
            response = self._no_store(jsonify({"error": _MESH_ADMIN_ERR_OWN_NODE})), 400
        else:
            removed: NodeRecord | None = self._node_db.remove(node_id)
            if removed is None:
                response = self._no_store(jsonify({"error": _MESH_ADMIN_ERR_NO_NODE})), 404
            else:
                radio: str = self._remove_from_radio(node_id)
                name: str = removed.long_name or removed.short_name or node_id
                print(_MESH_ADMIN_PURGE_LOG.format(node_id=node_id, name=name, radio=radio))
                response = self._no_store(jsonify({"ok": True, "node_id": node_id, "radio": radio})), 200
        return response

    def _login_page(
        self,
        login: tuple[str, str] | None,
        limiter: AttemptLimiter,
        on_success: Callable[[tuple[str, str]], None],
        target: str,
        disabled_message: str,
        page: dict[str, str],
    ) -> Response:
        """Shows a username/password sign-in page and checks a posted login.

        Args:
            login: The configured username and password, or None when this login is off.
            limiter: Counts wrong tries for the sliding-window lockout.
            on_success: Called with *login* when the posted username and password match.
            target: Where to go after signing in.
            disabled_message: Shown when *login* is None.
            page: Template text: ``login_title``, ``login_text``, ``login_action`` and ``login_page``.

        Returns:
            A redirect to *target* after a good sign-in, or the sign-in page.
        """
        result: Response | None = None
        enabled: bool = login is not None
        error: str = "" if enabled else disabled_message
        username: str = ""
        status: int = 200
        if request.method == "POST" and login is not None:
            username = str(request.form.get("username", "")).strip()[:100]
            password: str = str(request.form.get("password", ""))
            # Compare both parts every time so a wrong username takes as long as a wrong password.
            user_ok: bool = hmac.compare_digest(username.encode("utf-8"), login[0].encode("utf-8"))
            pass_ok: bool = hmac.compare_digest(password.encode("utf-8"), login[1].encode("utf-8"))
            wait: float = limiter.attempt(self._client_ip(), user_ok and pass_ok)
            if wait > 0:
                error, status = _PASSWORD_LOCKED.format(minutes=max(1, int(wait // 60) + 1)), 429
            elif user_ok and pass_ok:
                on_success(login)
                result = redirect(target)
            else:
                error, status = _ADMIN_AUTH_WRONG, 401
        if result is None:
            html: str = render_template(
                "admin_login.html", bot_name=self._bot_name, bot_description=self._bot_description,
                enabled=enabled, error=error, username=username, next_path=target, **page,
            )
            result = self._no_store(Response(html, status=status, mimetype="text/html"))
        return result

    def _mfa_server_secret(self) -> str | None:
        """The bot's ``EncryptionKey``, used as the MFA server secret; None when unset."""
        return self._passphrase or None

    def _mfa_secret(self, server_secret: str) -> bytes | None:
        """The ID for the passkey this browser session entered; None when it has none.

        The cookie holds only a random session token; the passkey's ID lives on
        the server (``MfaSessions``) for as long as a session is using it, and
        each call marks this session active. The cookie also remembers which
        ``EncryptionKey`` made the ID, so changing the key sends every visitor
        back to the passkey prompt. A session that has gone idle, or a token the
        server no longer knows, is cleared from the cookie.
        """
        result: bytes | None = None
        token: str = str(session.get(_MFA_SESSION_KEY, ""))
        made_with: str = str(session.get(_MFA_SESSION_SECRET_KEY, ""))
        current: str = self._passcode_fingerprint(server_secret, _MFA_SECRET_FINGERPRINT_PURPOSE)
        if token and made_with and hmac.compare_digest(made_with, current):
            result = self._mfa_sessions.touch(token)
        if result is None and token:
            self._mfa_clear()
        return result

    def _mfa_clear(self) -> None:
        """Ends this browser session's passkey session, on the server and in the cookie."""
        token: str = str(session.pop(_MFA_SESSION_KEY, ""))
        session.pop(_MFA_SESSION_SECRET_KEY, None)
        if token:
            self._mfa_sessions.leave(token)

    @staticmethod
    def _mfa_code_payload(secret: bytes) -> dict[str, str | float | int]:
        """The current MFA code split into two halves, and seconds until it changes.

        In the last ``_MFA_NEXT_CODE_LEAD_SECONDS`` of a period the next code is
        included too, so an open page can switch to it on time.
        """
        now: float = time.time()
        code: str = MfaCode.code_at(secret, now)
        remaining: float = MfaCode.seconds_left(now)
        half: int = _MFA_CODE_DIGITS // 2
        payload: dict[str, str | float | int] = {
            "first": code[:half],
            "second": code[half:],
            "seconds_left": round(remaining, 3),
            "period": _MFA_CODE_PERIOD_SECONDS,
        }
        if remaining <= _MFA_NEXT_CODE_LEAD_SECONDS:
            following: str = MfaCode.code_at(secret, now + _MFA_CODE_PERIOD_SECONDS)
            payload["next_first"] = following[:half]
            payload["next_second"] = following[half:]
        return payload

    def _pihole_enabled(self) -> bool:
        """True when ``PiholeEnabled`` in the config file is yes/true/on/1 (read on every check)."""
        value: str = (self._config_passcode(_PIHOLE_ENABLED_CONFIG_KEY) or "").lower()
        return value in _CONFIG_TRUE_VALUES

    @staticmethod
    def _request_host() -> str:
        """The host name this request came in by, lower case, with no port."""
        return request.host.split(":")[0].rstrip(".").lower()

    def _is_drive_host(self) -> bool:
        """True when this request came in by the Drive's own host name."""
        return self._request_host() == _DRIVE_HOST

    def _limit_drive_host(self) -> Response | tuple[str, int] | None:
        """On the Drive's host name, refuses everything that is not part of the Drive.

        Returns:
            None to carry on with the request; otherwise a redirect to the Files
            page for a page visit, or "not found" for API calls and changes.
        """
        result: Response | tuple[str, int] | None = None
        path: str = request.path
        allowed: bool = path in _DRIVE_HOST_PATHS or path.startswith(_DRIVE_HOST_PATH_PREFIXES)
        if self._is_drive_host() and not allowed:
            if request.method in ("GET", "HEAD") and not path.startswith("/api/"):
                result = redirect(_DRIVE_HOST_HOME)
            else:
                result = ("", HTTPStatus.NOT_FOUND)
        return result

    def _template_context(self) -> dict[str, object]:
        """Values every page template gets: admin sign-in state and the Pi-hole link.

        ``pihole_admin_url`` is None when the Pi-hole is turned off or has no
        API URL, which hides the Pi-hole menu item and dashboard panel.
        """
        pihole_url: str | None = PiholeClient.admin_url(PIHOLE_API_URL) if self._pihole_enabled() else None
        context: dict[str, object] = {
            "is_admin": self._is_admin(),
            "full_view": self._has_full_view(),
            "mesh_events": self._has_mesh_events_access(),
            "is_omalley_land_member": self._is_omalley_land_member(),
            "is_mesh_admin": self._is_mesh_admin(),
            "mesh_admin_enabled": self._mesh_admin_login() is not None,
            "has_file_access": self._has_file_access(),
            "file_access_enabled": self._drive_enabled(),
            "meshbot_sign_in_enabled": self._pocket_id(self._meshbot_app) is not None,
            "meshbot_signed_in": self._has_pocket_id_session(self._meshbot_app),
            "meshbot_user_name": self._pocket_id_name(self._meshbot_app),
            "files_link_enabled": _FILES_LINK_ENABLED,
            "files_link_disabled_title": _FILES_LINK_DISABLED_TITLE,
            "photos_url": _PHOTOS_URL,
            "drive_only": self._is_drive_host(),
            "pihole_admin_url": pihole_url,
            "pocket_id_url": _POCKET_ID_ISSUER,
            "mfa_enabled": self._mfa_server_secret() is not None,
        }
        return context

    def _admin_auth_error(self):
        """The 403 returned when an admin-only API request is not signed in."""
        message: str = _ADMIN_AUTH_REQUIRED if self._sso_enabled() or self._admin_login() else _ADMIN_AUTH_DISABLED
        return self._no_store(jsonify({"error": message, "auth_required": True})), 403

    def _claude_allowed_modes(self) -> list[str]:
        """Permission modes an admin may pick; "Allow everything" only when the config says so."""
        allow_bypass: bool = (self._config_passcode(_CLAUDE_ALLOW_BYPASS_CONFIG_KEY) or "").lower() in _CONFIG_TRUE_VALUES
        modes: list[str] = [value for value, _label, _info in _CLAUDE_RUN_MODES if allow_bypass or value != _CLAUDE_MODE_BYPASS]
        return modes

    def _claude_executable(self) -> str | None:
        """Path of the ``claude`` command (``ClaudePath`` in the config wins), or None."""
        return ClaudeRunner.find_executable(self._config_passcode(_CLAUDE_PATH_CONFIG_KEY))

    @staticmethod
    def _claude_default_folder() -> str:
        """The folder every new request runs in (the Claude folder in the home directory)."""
        result: str = os.path.expanduser(_CLAUDE_RUN_DEFAULT_FOLDER)
        return result

    def _claude_run_options(self) -> dict:
        """What the page needs to build its request form: modes, folder shown, availability."""
        allowed: list[str] = self._claude_allowed_modes()
        options: dict = {
            "available": self._claude_executable() is not None,
            "modes": [{"value": v, "label": label, "description": info} for v, label, info in _CLAUDE_RUN_MODES if v in allowed],
            "default_folder": self._claude_default_folder(),
        }
        return options

    def _claude_start_run(self, body: dict) -> ClaudeRun:
        """Starts the request in *body* (prompt, mode, resume_id) and logs it.

        A new request always runs in the Claude folder; any ``cwd`` in *body* is
        ignored. A continued session always runs in the session's own folder, because
        Claude Code stores (and finds) sessions per folder.

        Raises:
            ClaudeRunError: When the request is not valid or cannot start.
        """
        resume_id: str | None = str(body.get("resume_id") or "") or None
        cwd: str = self._claude_default_folder()
        if resume_id is not None:
            detail: dict | None = self._claude_reader.get_session(resume_id)
            if detail is None or not detail["session"].get("cwd"):
                raise ClaudeRunError(_CLAUDE_RUN_ERR_SESSION)
            cwd = str(detail["session"]["cwd"])
        else:
            try:
                os.makedirs(cwd, exist_ok=True)  # a fresh install has no ~/claude yet
            except OSError as exc:
                raise ClaudeRunError(_CLAUDE_RUN_ERR_FOLDER) from exc
        run: ClaudeRun = self._claude_runner.start(
            self._claude_executable(), str(body.get("prompt") or ""), cwd,
            str(body.get("mode") or ""), self._claude_allowed_modes(), resume_id,
        )
        summary: dict = run.summary()
        print(_CLAUDE_RUN_STARTED_LOG.format(
            run_id=run.id, cwd=summary["cwd"], mode=summary["mode"],
            resume=f", continuing {resume_id}" if resume_id else "",
        ))
        threading.Thread(target=self._claude_log_finish, args=(run,), daemon=True).start()
        return run

    def _claude_delete_blocked(self, session_id: str) -> str:
        """Why the session cannot be deleted now, or an empty string when it can."""
        running: bool = self._claude_runner.is_session_running(session_id)
        return _CLAUDE_DELETE_ERR_LIVE if running else self._claude_guard.blocked_reason(session_id)

    def _claude_pin_session(self, session_id: str, body: object) -> tuple[Response, int]:
        """Pins or unpins a session, as the request's ``pinned`` value says."""
        pinned: object = body.get("pinned") if isinstance(body, dict) else None
        error: str = ""
        status: int = 200
        if not isinstance(pinned, bool):
            error, status = _CLAUDE_PIN_ERR_VALUE, 400
        elif self._claude_reader.get_session(session_id) is None:
            error, status = _CLAUDE_DELETE_ERR_NOT_FOUND, 404
        else:
            try:
                self._claude_pins.set_pinned(session_id, pinned)
            except OSError as exc:
                error, status = _CLAUDE_PIN_ERR_SAVE.format(error=exc), 500
        response: Response = self._no_store(jsonify({"error": error} if error else {"pinned": pinned}))
        return response, status

    def _claude_delete_session(self, session_id: str) -> tuple[Response, int]:
        """Permanently deletes a session that is not running, and replies with the outcome."""
        error: str = ""
        status: int = 200
        removed: int = 0
        if self._claude_reader.get_session(session_id) is None:
            error, status = _CLAUDE_DELETE_ERR_NOT_FOUND, 404
        else:
            error = self._claude_delete_blocked(session_id)
            status = 409 if error else 200
        if not error:
            try:
                removed = self._claude_purger.purge(session_id)
                self._claude_runner.forget_session(session_id)
                self._claude_pins.set_pinned(session_id, False)
                print(_CLAUDE_DELETE_LOG.format(session_id=session_id, removed=removed))
            except OSError as exc:
                error, status = _CLAUDE_DELETE_ERR_FAILED.format(error=exc), 500
        body: dict = {"error": error} if error else {"deleted": session_id, "removed": removed}
        return self._no_store(jsonify(body)), status

    @staticmethod
    def _claude_log_finish(run: ClaudeRun) -> None:
        """Waits for *run* to end, then writes its outcome to the console log."""
        while run.is_running:
            time.sleep(1.0)
        print(_CLAUDE_RUN_FINISHED_LOG.format(run_id=run.id, status=run.status))

    @staticmethod
    def _safe_next(target: str | None, default: str = _ADMIN_DASHBOARD_PATH) -> str:
        """A same-site path to return to after signing in (never another site or a sign-in page)."""
        value: str = str(target or "")
        ok: bool = (
            value.startswith("/") and not value.startswith("//") and "\\" not in value
            and not value.startswith("/admin/") and not value.startswith("/mesh-admin/")
            and not value.startswith("/drive/") and not value.startswith("/oidc/")
        )
        return value if ok else default

    def _admin_login_redirect(self):
        """Sends a signed-out visitor of an admin page to the sign-in page."""
        return redirect("/admin/login?next=" + quote(request.path, safe="/"))

    @staticmethod
    def _no_store(response: Response) -> Response:
        """Keeps browsers and proxies from caching a private response."""
        response.headers["Cache-Control"] = "no-store"
        return response

    @staticmethod
    def _passcode_fingerprint(passcode: str, purpose: str) -> str:
        """Value kept in the session cookie; changes when the passcode changes."""
        return hashlib.sha256((purpose + passcode).encode("utf-8")).hexdigest()[:32]

    def _client_ip(self) -> str:
        """The current visitor's own address, seen through the proxies."""
        return ClientIp.resolve(
            request.remote_addr,
            request.headers.get(_HEADER_FORWARDED_FOR, ""),
            request.headers.get(_HEADER_CLOUDFLARE_IP, ""),
        )

    def _chat_password(self) -> str | None:
        """Reads ``ChatPassword`` from the config file; None when unset or unreadable."""
        return self._config_passcode(_CHAT_PASSWORD_CONFIG_KEY)

    def _chat_fingerprint(self, password: str) -> str:
        """Value kept in the session cookie once the chat password was entered.

        Keyed with the cookie signing key, so the cookie can't be used to guess the password.
        """
        return hmac.new(
            str(self._app.secret_key).encode("utf-8"), password.encode("utf-8"), hashlib.sha256
        ).hexdigest()

    def _is_chat_locked(self, channel_name: str) -> bool:
        """True when this browser session may not use *channel_name*.

        The primary channel is public. The bot's own channel needs the
        ``ChatPassword``, and stays locked when none is set. No other channel opens. The password is read on every check, so
        changing it locks everyone out again.
        """
        stored: str = str(session.get(_CHAT_UNLOCK_SESSION_KEY, ""))
        password: str | None = self._chat_password()
        unlocked: bool = password is not None and hmac.compare_digest(stored, self._chat_fingerprint(password))
        opened: bool = unlocked and channel_name.lower() == self._channel_name.lower()
        return channel_name.lower() != CHANNEL_NAME_PRIMARY and not opened

    def _member_subject(self) -> str:
        """Pocket ID user ID of the signed-in Selbtoria member; "" for anyone else."""
        subject: str = ""
        if self._is_selbtoria_member():
            subject = str(session[self._meshbot_app.session_key].get("subject", ""))
        return subject

    def _can_create_events(self) -> bool:
        """True for an admin or a signed-in Selbtoria member."""
        return self._is_admin() or bool(self._member_subject())

    def _can_manage_event(self, event: dict) -> bool:
        """True when this session may change *event*: an admin, or the member who added it."""
        subject: str = self._member_subject()
        return self._is_admin() or (bool(subject) and event.get("creator") == subject)

    def _event_for_client(self, event: dict) -> dict:
        """*event* as sent to the browser: ``can_edit`` in place of the creator's user ID."""
        result: dict = {key: value for key, value in event.items() if key != "creator"}
        result["can_edit"] = self._can_manage_event(event)
        return result

    def _visible_event(self, event_id: str) -> dict | None:
        """The event if it exists and this session may see it (approved, or an admin).

        Raises:
            EventStoreError: When the event files cannot be read.
        """
        event: dict | None = self._event_store.get(event_id) if EventStore.is_valid_id(event_id) else None
        if event is not None and not EventStore.is_approved(event) and not self._is_admin():
            event = None
        return event

    def _event_change_refusal(self, event_id: str) -> tuple[Response, int] | None:
        """Why this session may not manage the event, as an error response; None when it may."""
        refusal: tuple[Response, int] | None = None
        if not self._can_create_events():
            refusal = jsonify({"error": _EVENTS_SIGN_IN_REQUIRED}), 403
        else:
            try:
                event: dict | None = self._visible_event(event_id)
                if event is None:
                    refusal = jsonify({"error": _EVENTS_ERR_NOT_FOUND}), 404
                elif not self._can_manage_event(event):
                    refusal = jsonify({"error": _EVENTS_NOT_YOURS}), 403
            except EventStoreError as exc:
                refusal = jsonify({"error": str(exc)}), 503
        return refusal

    @staticmethod
    def _filename_part(text: str, fallback: str, max_len: int = 60) -> str:
        """*text* reduced to letters, digits and dashes for use in a download file name."""
        return re.sub(r"[^A-Za-z0-9]+", "-", str(text or "")).strip("-")[:max_len].strip("-") or fallback

    def _photo_download_name(self, photo: dict, number: int, mime: str) -> str:
        """File name for one participant photo: ``<number>-<uploader>-<id>.<ext>``."""
        uploader: str = self._filename_part(photo.get("uploader", ""), "Anonymous", 30)
        return f"{number:03d}-{uploader}-{photo.get('id', '')}{_EVENTS_IMAGE_EXTENSIONS[mime]}"

    def _read_upload(self, field: str) -> tuple[bytes | None, str | None]:
        """Reads one uploaded image from the current multipart request.

        Args:
            field: The form field name of the file.

        Returns:
            ``(data, error)``: ``data`` is None when no file was sent or it was
            rejected; ``error`` explains a rejection.
        """
        data: bytes | None = None
        error: str | None = None
        upload = request.files.get(field)
        if upload is not None and upload.filename is not None:
            raw: bytes = upload.read(_EVENTS_MAX_IMAGE_BYTES + 1)
            if not raw:
                pass
            elif len(raw) > _EVENTS_MAX_IMAGE_BYTES:
                error = f"Image is larger than {_EVENTS_MAX_IMAGE_BYTES // (1024 * 1024)} MB."
            elif EventStore.detect_image_type(raw) is None:
                error = "Only JPEG, PNG, GIF or WebP images are accepted."
            else:
                data = raw
        return data, error

    def _remind_of_new_event(self, event: dict) -> None:
        """Leaves a reminder naming a member's new *event* and who added it.

        A reminder that cannot be saved is logged; the event stays.
        """
        member: dict = session[self._meshbot_app.session_key]
        who: str = str(member.get("name") or _EVENTS_REMINDER_UNKNOWN_MEMBER)
        try:
            self._reminders.add(_EVENTS_REMINDER_TEXT.format(name=event["name"], who=who))
        except (ReminderStoreError, OSError) as exc:
            logging.warning(_EVENTS_REMINDER_FAILED_LOG, exc)

    def _save_event_from_request(self, event_id: str | None) -> tuple[Response, int]:
        """Creates (event_id None) or updates an event from a multipart form post.

        The form carries the event fields plus optional ``image`` and
        ``image_thumb`` files and an optional ``remove_image`` flag.
        """
        clean, errors = EventStore.validate(request.form.to_dict())
        image, image_error = self._read_upload("image")
        thumb, thumb_error = self._read_upload("image_thumb")
        if image_error or thumb_error:
            errors["image"] = image_error or thumb_error
        if image is not None and thumb is None:
            thumb = image
        remove_image: bool = request.form.get("remove_image", "") in ("1", "true", "on")
        if (image is not None or remove_image) and not self._event_store.media_available():
            return jsonify({"error": _EVENTS_MEDIA_OFFLINE}), 503
        response = None
        if errors:
            response = (jsonify({"error": "Please fix the highlighted fields.", "fields": errors}), 400)
        else:
            try:
                event: dict | None
                if event_id is None:
                    event = self._event_store.create(clean, has_image=image is not None, creator=self._member_subject())
                    if not self._is_admin():
                        self._remind_of_new_event(event)
                elif image is not None:
                    event = self._event_store.update(event_id, clean, has_image=True)
                elif remove_image:
                    event = self._event_store.update(event_id, clean, has_image=False)
                else:
                    event = self._event_store.update(event_id, clean)
                if event is None:
                    response = (jsonify({"error": _EVENTS_ERR_NOT_FOUND}), 404)
                else:
                    if image is not None and thumb is not None:
                        self._event_store.save_cover(event["id"], image, thumb)
                    elif remove_image:
                        self._event_store.remove_cover(event["id"])
                    response = (jsonify(self._event_for_client(event)), 201 if event_id is None else 200)
            except EventStoreError as exc:
                response = (jsonify({"error": str(exc)}), 503)
        return response

    def _events_media_location(self, data_dir: str) -> tuple[str | None, str]:
        """Where event pictures live: the external drive's mount point and the images folder on it.

        Args:
            data_dir: The bot's data folder (unused here; lets tests keep images inside it).

        Returns:
            The mount point that must be mounted, and ``<mount>/1TB_1-copy/media/events``.
        """
        mount: str = drive_mount_path(_EVENTS_MEDIA_DRIVE_LABEL)
        return mount, os.path.join(mount, _EVENTS_MEDIA_ROOT_SUBDIR, _EVENTS_MEDIA_EVENTS_SUBDIR)

    def _file_response(self, path: str, inline_requested: bool) -> Response:
        """Sends one file from the Files page, safely.

        Only the types in ``_FILES_INLINE_TYPES`` may open in the browser, and only
        when *inline_requested*; everything else downloads. Text-like files go out as
        plain text, every response except a PDF is sandboxed so nothing in it can run
        as part of this site, and no proxy (Cloudflare included) may keep a copy.
        Range requests work, so videos can be skipped through.

        Args:
            path: Absolute path of the file, already checked to be inside the Files root.
            inline_requested: True when the browser asked to show the file rather than save it.

        Returns:
            The file response.
        """
        inline_type: str | None = _FILES_INLINE_TYPES.get(os.path.splitext(path)[1].lower()) if inline_requested else None
        response: Response = send_file(
            path,
            mimetype=inline_type,
            as_attachment=inline_type is None,
            download_name=os.path.basename(path),
            conditional=True,
            max_age=0,
        )
        response.headers["Cache-Control"] = _FILES_CACHE_CONTROL
        response.headers["X-Content-Type-Options"] = _FILES_NOSNIFF
        if inline_type not in _FILES_UNSANDBOXED_TYPES:
            response.headers["Content-Security-Policy"] = _FILES_SANDBOX_CSP
        return response

    def _folder_zip_response(self, zipper: FileZipper, folder: str, show_protected: bool) -> Response:
        """Sends one folder from the Files page as a ZIP, built while it downloads.

        Args:
            zipper: The zipper for the files this browser may see.
            folder: Root-relative path of the folder, already checked to exist.
            show_protected: Include the musings folder.

        Returns:
            The download response; no proxy may keep a copy.
        """
        response: Response = Response(zipper.stream(folder, show_protected), mimetype=_FILES_ZIP_MIME)
        name: str = quote(zipper.folder_name(folder), safe="", errors="replace")
        response.headers["Content-Disposition"] = _FILES_ZIP_DISPOSITION.format(name=name)
        response.headers["Cache-Control"] = _FILES_CACHE_CONTROL
        response.headers["X-Content-Type-Options"] = _FILES_NOSNIFF
        return response

    def _open_drive_file(self) -> tuple[str | None, tuple[Response, int] | None]:
        """The file named by the request's ``path``, if the signed-in browser may read it.

        Returns:
            Its absolute path and None, or None and the reply that refuses the request.
        """
        path: str | None = None
        space: DriveHomeSpace | None = None
        refusal: tuple[Response, int] | None = None
        if not self._has_file_access():
            refusal = self._file_access_auth_error()
        else:
            space, refusal = self._open_drive()
        if space is not None:
            path = space.browser.file_path(request.args.get(_FILES_QUERY_PATH, ""), self._may_see_musings())
            if path is None:
                refusal = self._no_store(jsonify({"error": _FILES_NOT_FOUND})), 404
        return path, refusal

    def _open_drive_video(self) -> tuple[str | None, tuple[Response, int] | None]:
        """The copies' name for the video named by the request, if the signed-in browser may read it.

        Returns:
            The key (empty until the converter has named the video) and None, or None and
            the reply that refuses the request.
        """
        key: str | None = None
        path: str | None
        refusal: tuple[Response, int] | None
        path, refusal = self._open_drive_file()
        if path is not None:
            if os.path.splitext(path)[1].lower() in _VIDEO_EXTENSIONS:
                try:
                    key = self._videos.known_key(path)
                except OSError:
                    key = None
            if key is None:
                refusal = self._no_store(jsonify({"error": _FILES_NOT_FOUND})), 404
        return key, refusal

    def _open_drive_for_change(self) -> tuple[DriveHomeSpace | None, tuple[Response, int] | None]:
        """Like ``_open_drive``, for a change on the Files page.

        A change needs the Drive (or site admin) sign-in, the page's own ``X-MeshBot-Files`` header
        (another site can't send it without the browser asking this server first, so
        forged cross-site changes are stopped), and the drive to be plugged in.
        """
        space: DriveHomeSpace | None = None
        refusal: tuple[Response, int] | None = None
        if not self._has_file_access():
            refusal = self._file_access_auth_error()
        elif request.headers.get(_FILES_WRITE_HEADER) != _FILES_WRITE_HEADER_VALUE:
            refusal = self._no_store(jsonify({"error": _FILES_ERR_WRITE_HEADER})), 403
        else:
            space, refusal = self._open_drive()
        return space, refusal

    def _files_change(self, action: Callable[[FileManager, dict], dict]) -> Response | tuple[Response, int]:
        """Runs one JSON change from the Files page (new folder, rename, delete) after the checks.

        Args:
            action: Gets the file manager and the request's JSON body and returns
                the reply; raises ``FileActionError`` to refuse.

        Returns:
            The JSON reply, or the error with its status.
        """
        space: DriveHomeSpace | None
        result: Response | tuple[Response, int] | None
        space, result = self._open_drive_for_change()
        if space is not None:
            body: object = request.get_json(force=True, silent=True)
            if not isinstance(body, dict):
                result = self._no_store(jsonify({"error": _FILES_ERR_BAD_REQUEST})), 400
            else:
                try:
                    result = self._no_store(jsonify(action(space.manager, body)))
                except FileActionError as exc:
                    result = self._no_store(jsonify({"error": str(exc)})), exc.status
        return result

    def _delete_file(self, manager: FileManager, body: dict) -> dict:
        """Moves the item the Files page names to the trash, for a Drive admin only.

        Args:
            manager: The file manager for what the signed-in browser may use.
            body: The request's JSON body, holding the item's ``path``.

        Returns:
            Where the item went.

        Raises:
            FileActionError: When the browser is not a Drive admin's, or the delete can't be done.
        """
        if not self._may_see_musings():
            raise FileActionError(_FILES_ERR_DELETE_ADMIN, HTTPStatus.FORBIDDEN)
        return {"trash": manager.delete(str(body.get("path", "")))}

    def _save_file(self, manager: FileManager, body: dict) -> dict:
        """Replaces a text file's contents with the Files page's editor text, for a Drive admin only.

        Args:
            manager: The file manager for what the signed-in browser may use.
            body: The request's JSON body, holding the file's ``path`` and new ``text``.

        Returns:
            The file's new size.

        Raises:
            FileActionError: When the browser is not a Drive admin's, or the file can't be saved.
        """
        if not self._may_see_musings():
            raise FileActionError(_FILES_ERR_EDIT_ADMIN, HTTPStatus.FORBIDDEN)
        return {"size": manager.save_text(str(body.get("path", "")), str(body.get("text", "")))}

    def _files_upload_chunk(self) -> Response | tuple[Response, int]:
        """Stores one chunk of an upload from the Files page (query string says where it goes)."""
        space: DriveHomeSpace | None
        result: Response | tuple[Response, int] | None
        space, result = self._open_drive_for_change()
        upload_id: str = request.args.get(_FILES_QUERY_ID, "")
        if space is not None:
            try:
                offset: int = int(request.args.get(_FILES_QUERY_OFFSET, ""))
                size: int = int(request.args.get(_FILES_QUERY_SIZE, ""))
                if request.content_length is None:
                    raise FileActionError(_FILES_ERR_BAD_UPLOAD, HTTPStatus.LENGTH_REQUIRED)
                reply: dict = space.manager.receive_chunk(
                    request.args.get(_FILES_QUERY_PATH, ""), request.args.get(_FILES_QUERY_NAME, ""),
                    upload_id, offset, size, request.stream, request.content_length,
                )
                result = self._no_store(jsonify(reply))
            except ValueError:
                result = self._no_store(jsonify({"error": _FILES_ERR_BAD_UPLOAD})), 400
            except FileActionError as exc:
                error: dict = {"error": str(exc)}
                if str(exc) == _FILES_ERR_UPLOAD_OFFSET:
                    error["received"] = space.manager.received(upload_id)
                result = self._no_store(jsonify(error)), exc.status
        return result

    def _require_events_header(self) -> tuple[Response, int] | None:
        """Refuses a change to events that the Events page did not send.

        The session cookie goes along with requests from sibling subdomains, but
        they cannot add a custom header without the server's permission.
        """
        refusal: tuple[Response, int] | None = None
        changes: bool = request.method not in _READ_ONLY_METHODS
        if changes and request.path.startswith(_EVENTS_API_PREFIX) and request.headers.get(_EVENTS_WRITE_HEADER) != _EVENTS_WRITE_HEADER_VALUE:
            refusal = jsonify({"error": _EVENTS_ERR_WRITE_HEADER}), 403
        return refusal

    def _register_routes(self) -> None:
        """Registers all URL routes on the Flask application."""
        self._app.before_request(self._limit_drive_host)
        self._app.before_request(self._limit_view)
        self._app.before_request(self._require_events_header)
        self._app_api.register(self._app)

        @self._app.route("/")
        def index():
            return render_template(
                "index.html", bot_name=self._bot_name, bot_description=self._bot_description,
                survival_topics=SurvivalTips().topics(),
            )

        @self._app.route("/mesh")
        def mesh_dashboard():
            return render_template("mesh.html", bot_name=self._bot_name, bot_description=self._bot_description)

        @self._app.route("/nodes")
        def nodes():
            return render_template("nodes.html", bot_name=self._bot_name, bot_description=self._bot_description)

        @self._app.route("/map")
        def map_page():
            return render_template("map.html", bot_name=self._bot_name, bot_description=self._bot_description)

        @self._app.route("/chat")
        def chat():
            return render_template("chat.html", bot_name=self._bot_name, bot_description=self._bot_description)

        @self._app.route("/about")
        def about():
            return render_template(
                "about.html",
                bot_name=self._bot_name,
                bot_description=self._bot_description,
                github_url=_GITHUB_REPO_URL,
                case_sensitive=self._case_sensitive,
            )

        @self._app.route("/tiles/<int:z>/<int:x>/<int:y>.png")
        def serve_tile(z: int, x: int, y: int):
            tile_data: bytes | None = None
            if z < 0 or z > _TILE_MAX_ZOOM or x < 0 or y < 0:
                abort(400)
            else:
                tile_data = self._tile_cache.get_tile(z, x, y)
                if tile_data is None:
                    abort(404)
            return Response(tile_data, mimetype="image/png")

        @self._app.route("/images/<path:filename>")
        def serve_image(filename: str):
            return send_from_directory(os.path.join(self._web_dir, "images"), filename)

        @self._app.route("/api/readme")
        def api_readme():
            readme_path: str = os.path.normpath(os.path.join(self._web_dir, "..", _README_FILENAME))
            if not os.path.isfile(readme_path):
                abort(404)
            else:
                with open(readme_path, "r", encoding="utf-8") as f:
                    content: str = f.read()
                return content, 200, {"Content-Type": "text/plain; charset=utf-8"}

        @self._app.route("/api/release-notes")
        def api_release_notes():
            readme_path: str = os.path.normpath(os.path.join(self._web_dir, "..", _README_FILENAME))
            if not os.path.isfile(readme_path):
                abort(404)
            else:
                with open(readme_path, "r", encoding="utf-8") as f:
                    content: str = f.read()
                marker: str = "## Release Notes"
                idx: int = content.find(marker)
                if idx == -1:
                    abort(404)
                else:
                    release_notes: str = content[idx:]
                    return release_notes, 200, {"Content-Type": "text/plain; charset=utf-8"}

        @self._app.route("/api/nodes")
        def api_nodes():
            return jsonify([n.to_dict() for n in self._node_db.nodes])

        @self._app.route("/api/map-nodes")
        def api_map_nodes():
            all_nodes: list = self._node_db.nodes
            nodes_with_pos: list = [n for n in all_nodes if n.latitude is not None and n.longitude is not None]
            return jsonify({
                "bot_node_id": self._bot_node_id(),
                "nodes": [n.to_dict() for n in nodes_with_pos],
                "positioned_count": len(nodes_with_pos),
                "total_count": len(all_nodes),
            })

        @self._app.route("/api/today-in-history")
        def api_today_in_history():
            now: datetime = datetime.now(timezone.utc)
            try:
                req_month: int = int(request.args.get("month", 0))
                req_day: int = int(request.args.get("day", 0))
                local_month: int = req_month if 1 <= req_month <= 12 else now.month
                local_day: int = req_day if 1 <= req_day <= 31 else now.day
            except (ValueError, TypeError):
                local_month = now.month
                local_day = now.day
            path: str = os.path.join(
                self._data_dir,
                _TODAY_IN_HISTORY_SUBDIR,
                _TODAY_IN_HISTORY_FILE_FORMAT.format(month=local_month, day=local_day),
            )
            events: list[dict] = []
            if os.path.isfile(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        raw: object = json.load(f)
                    if isinstance(raw, list):
                        events = [
                            {
                                "year": str(e.get(_TODAY_IN_HISTORY_KEY_YEAR, "")),
                                "text": str(e.get(_TODAY_IN_HISTORY_KEY_TEXT, "")),
                                "wikipedia": str(e.get(_TODAY_IN_HISTORY_KEY_WIKIPEDIA, "")),
                            }
                            for e in raw
                            if isinstance(e, dict) and e.get(_TODAY_IN_HISTORY_KEY_TEXT)
                        ]
                except Exception:
                    pass
            events = WebServer._sort_events_newest_first(events)
            return jsonify({"events": events, "month": local_month, "day": local_day})

        @self._app.route("/joy")
        def joy_page():
            return render_template("joy.html", bot_name=self._bot_name, bot_description=self._bot_description)

        @self._app.route("/api/joy/lists")
        def api_joy_lists():
            # Joy page: every affirmation, plus a random handful of quotes and jokes.
            def count(name: str, default: int) -> int:
                try:
                    return max(1, min(50, int(request.args.get(name, default))))
                except (TypeError, ValueError):
                    return default

            def sample(filename: str, how_many: int | None) -> list:
                items: list = self._read_cache_list(os.path.join(self._data_dir, filename))
                if how_many is None or len(items) <= how_many:
                    return items
                return random.sample(items, how_many)

            affirmations: list[str] = [a for a in sample(_AFFIRM_CACHE_FILE, None) if isinstance(a, str) and a.strip()]
            quotes: list[dict] = []
            for raw in sample(_ZEN_QUOTES_CACHE_FILE, count("quotes", 10)):
                if isinstance(raw, dict) and str(raw.get(_ZEN_QUOTES_KEY_QUOTE, "")).strip():
                    quotes.append({
                        "quote": str(raw.get(_ZEN_QUOTES_KEY_QUOTE, "")).strip(),
                        "author": str(raw.get(_ZEN_QUOTES_KEY_AUTHOR, "")).strip(),
                    })
            jokes: list[str] = [j for j in sample(_JOKE_CACHE_FILE, count("jokes", 5)) if isinstance(j, str) and j.strip()]
            return jsonify({"affirmations": affirmations, "quotes": quotes, "jokes": jokes})

        @self._app.route("/api/joy")
        def api_joy():
            affirmation_raw: object = self._read_random_cache_item(
                os.path.join(self._data_dir, _AFFIRM_CACHE_FILE)
            )
            zen_raw: object = self._read_random_cache_item(
                os.path.join(self._data_dir, _ZEN_QUOTES_CACHE_FILE)
            )
            joke_raw: object = self._read_random_cache_item(
                os.path.join(self._data_dir, _JOKE_CACHE_FILE)
            )
            zen_quote: dict | None = None
            if isinstance(zen_raw, dict):
                q: str = str(zen_raw.get(_ZEN_QUOTES_KEY_QUOTE, ""))
                a: str = str(zen_raw.get(_ZEN_QUOTES_KEY_AUTHOR, ""))
                if q:
                    zen_quote = {"quote": q, "author": a}
            return jsonify({
                "affirmation": affirmation_raw if isinstance(affirmation_raw, str) else None,
                "zen_quote": zen_quote,
                "joke": joke_raw if isinstance(joke_raw, str) else None,
            })

        @self._app.route("/api/favorites", methods=["GET", "POST"])
        def api_favorites():
            if request.method == "POST":
                body = request.get_json(force=True, silent=True) or {}
                node_id: str = str(body.get("node_id", "")).strip()
                if not node_id:
                    abort(400)
                else:
                    if node_id in self._favorites:
                        self._favorites.discard(node_id)
                    else:
                        self._favorites.add(node_id)
                    self._save_favorites()
            return jsonify(sorted(self._favorites))

        @self._app.route("/api/channel")
        def api_channel():
            return jsonify({"name": self._channel_name, "index": self._channel.index})

        @self._app.route("/api/chat-channels")
        def api_chat_channels():
            result: list[dict] = [{"key": CHANNEL_NAME_PRIMARY, "label": "Primary", "can_send": False}]
            if not self._hide_secondary_channels and self._channel_name != CHANNEL_NAME_PRIMARY:
                locked: bool = self._is_chat_locked(self._channel_name)
                result.append({"key": self._channel_name, "label": self._channel_name, "can_send": not locked, "locked": locked})
            return self._no_store(jsonify(result))

        @self._app.route("/api/chat-unlock", methods=["POST"])
        def api_chat_unlock():
            body: dict = request.get_json(force=True, silent=True) or {}
            attempt: str = str(body.get("password", ""))
            error: str = ""
            status: int = 200
            password: str | None = self._chat_password()
            if password is None:
                error, status = _CHAT_UNLOCK_DISABLED, 503
            else:
                correct: bool = hmac.compare_digest(attempt.encode("utf-8"), password.encode("utf-8"))
                wait: float = self._chat_limiter.attempt(self._client_ip(), correct)
                if wait > 0:
                    error, status = _PASSWORD_LOCKED.format(minutes=max(1, int(wait // 60) + 1)), 429
                elif not correct:
                    error, status = _CHAT_UNLOCK_WRONG, 401
                else:
                    session[_CHAT_UNLOCK_SESSION_KEY] = self._chat_fingerprint(password)
            return self._no_store(jsonify({"error": error} if error else {"ok": True})), status

        @self._app.route("/api/channels")
        def api_channels():
            result: list[str] = []
            if os.path.isdir(self._data_dir):
                for fname in sorted(os.listdir(self._data_dir)):
                    if fname.endswith(".txt"):
                        result.append(fname[:-4])
            return jsonify(result)

        @self._app.route("/api/history/<channel_name>")
        def api_history(channel_name: str):
            response: Response
            status: int = 200
            if self._is_chat_locked(channel_name):
                response, status = jsonify({"error": _CHAT_LOCKED, "locked": True}), 403
            else:
                messages: list[dict] = ChatHistory.read_last(
                    channel_name=channel_name,
                    count=_WEB_SERVER_HISTORY_LIMIT,
                    data_dir=self._data_dir,
                    passphrase=self._passphrase,
                )
                response = jsonify(list(reversed(messages)))
            return self._no_store(response), status

        @self._app.route("/admin/login", methods=["GET", "POST"])
        def admin_login():
            target: str = self._safe_next(request.values.get("next"))
            if self._is_admin():
                return redirect(target)
            if self._sso_enabled():
                return redirect(f"{_MESHBOT_LOGIN_PATH}?next={quote(target, safe='/')}")

            def sign_in(login: tuple[str, str]) -> None:
                session[_ADMIN_SESSION_KEY] = self._admin_fingerprint(login)

            return self._login_page(
                self._admin_login(), self._login_limiter, sign_in, target, _ADMIN_AUTH_DISABLED,
                {"login_title": _ADMIN_LOGIN_TITLE, "login_text": _ADMIN_LOGIN_TEXT, "login_action": _ADMIN_LOGIN_PATH, "login_page": _ADMIN_LOGIN_PAGE_ID},
            )

        @self._app.route(_MESH_ADMIN_LOGIN_PATH, methods=["GET", "POST"])
        def mesh_admin_login():
            target: str = self._safe_next(request.values.get("next"), _MESH_ADMIN_DEFAULT_NEXT)
            if self._is_mesh_admin():
                return redirect(target)

            def sign_in(login: tuple[str, str]) -> None:
                session[_MESH_ADMIN_SESSION_KEY] = self._mesh_admin_fingerprint(login)

            return self._login_page(
                self._mesh_admin_login(), self._login_limiter, sign_in, target, _MESH_ADMIN_AUTH_DISABLED,
                {"login_title": _MESH_ADMIN_LOGIN_TITLE, "login_text": _MESH_ADMIN_LOGIN_TEXT, "login_action": _MESH_ADMIN_LOGIN_PATH, "login_page": _MESH_ADMIN_LOGIN_PAGE_ID},
            )

        @self._app.route(_MESH_ADMIN_LOGOUT_PATH)
        def mesh_admin_logout():
            session.pop(_MESH_ADMIN_SESSION_KEY, None)
            return redirect(_MESH_ADMIN_DEFAULT_NEXT)

        @self._app.route(_FILE_ACCESS_LOGIN_PATH)
        def drive_login():
            result: Response
            if not self._drive_enabled():
                result = self._drive_closed_redirect()
            elif self._has_file_access():
                result = redirect(self._safe_next(request.args.get("next"), _FILE_ACCESS_DEFAULT_NEXT))
            else:
                result = self._pocket_id_start(self._drive_app_for_host())
            return result

        @self._app.route(_POCKET_ID_LOGIN_PATH)
        def drive_pocket_id_login():
            return self._pocket_id_start(self._drive_app_for_host())

        @self._app.route(_POCKET_ID_CALLBACK_PATH)
        def drive_pocket_id_callback():
            return self._pocket_id_finish(self._drive_app_for_host())

        @self._app.route(_MESHBOT_LOGIN_PATH)
        def meshbot_login():
            return self._pocket_id_start(self._meshbot_app)

        @self._app.route(_MESHBOT_CALLBACK_PATH)
        def meshbot_callback():
            return self._pocket_id_finish(self._meshbot_app)

        @self._app.route(_MESHBOT_PROFILE_PATH)
        def meshbot_profile() -> Response:
            result: Response
            profile: object = None
            if self._has_pocket_id_session(self._meshbot_app):
                profile = session[_MESHBOT_SESSION_KEY].get("profile")
            if self._pocket_id(self._meshbot_app) is None:
                result = redirect(_MESHBOT_HOME)
            elif not isinstance(profile, dict):
                # Signed out, or signed in before the details were kept: ask Pocket ID.
                result = redirect(f"{_MESHBOT_LOGIN_PATH}?next={_MESHBOT_PROFILE_PATH}")
            else:
                html: str = render_template(
                    "profile.html", bot_name=self._bot_name, bot_description=self._bot_description,
                    profile=profile, account_url=_POCKET_ID_ACCOUNT_URL,
                )
                result = self._no_store(Response(html, mimetype="text/html"))
            return result

        @self._app.route(_MESHBOT_LOGOUT_PATH)
        def meshbot_logout():
            used_pocket_id: bool = session.pop(_MESHBOT_SESSION_KEY, None) is not None
            return self._pocket_id_sign_out(self._meshbot_app) if used_pocket_id else redirect(_MESHBOT_HOME)

        @self._app.route(_FILE_ACCESS_LOGOUT_PATH)
        def drive_logout():
            used_pocket_id: bool = session.pop(_POCKET_ID_SESSION_KEY, None) is not None
            app: PocketIdApp = self._drive_app_for_host()
            return self._pocket_id_sign_out(app) if used_pocket_id else redirect(app.signed_out_url)

        @self._app.route(_FILE_ACCESS_SIGNED_OUT_PATH)
        def drive_signed_out():
            result: Response
            if self._has_file_access():
                result = redirect(_FILE_ACCESS_DEFAULT_NEXT)
            else:
                html: str = render_template(
                    "signed_out.html", title=_FILE_ACCESS_LOGIN_TITLE, sign_in_url=_FILE_ACCESS_LOGIN_PATH,
                    text=_FILE_ACCESS_SIGNED_OUT_TEXT, home_url=_MESHBOT_SIGNED_OUT_REDIRECT,
                    home_label=_FILE_ACCESS_SIGNED_OUT_HOME_LABEL
                )
                result = self._no_store(Response(html, mimetype="text/html"))
            return result

        @self._app.route("/api/mesh-admin/nodes/<string:node_id>/purge", methods=["POST"])
        def api_mesh_admin_purge(node_id: str):
            return self._purge_node(node_id)

        @self._app.route("/mfa", methods=["GET", "POST"])
        def mfa_page():
            # Open to anyone, but only linked from the Administration menu. With no
            # EncryptionKey set it answers exactly like an unknown URL.
            server_secret: str | None = self._mfa_server_secret()
            if server_secret is None:
                abort(404)
            error: str = ""
            status: int = 200
            if request.method == "POST":
                if request.form.get(_MFA_FORM_ACTION) == _MFA_ACTION_CLEAR:
                    self._mfa_clear()
                    return redirect("/mfa")
                passkey: str = str(request.form.get(_MFA_FORM_WORD, ""))
                # Every passkey is "right", so count each usable one to stop someone
                # walking through short passkeys to collect their codes.
                usable: bool = bool(passkey.strip()) and len(passkey) <= _MFA_WORD_MAX_LEN
                wait: float = self._mfa_limiter.attempt(self._client_ip(), not usable)
                if wait > 0:
                    error, status = _MFA_SUBMIT_LIMITED.format(minutes=max(1, int(wait // 60) + 1)), 429
                elif not passkey.strip():
                    error, status = _MFA_WORD_EMPTY, 400
                elif len(passkey) > _MFA_WORD_MAX_LEN:
                    error, status = _MFA_WORD_TOO_LONG, 400
                else:
                    self._mfa_clear()
                    session[_MFA_SESSION_KEY] = self._mfa_sessions.join(MfaCode.secret_for(server_secret, passkey))
                    session[_MFA_SESSION_SECRET_KEY] = self._passcode_fingerprint(server_secret, _MFA_SECRET_FINGERPRINT_PURPOSE)
                    session[_MFA_SESSION_FRESH_KEY] = True
                    return redirect("/mfa")
            # Only the load right after entering a passkey shows its code. Any
            # other load (reopening the app, a refresh) releases it and asks again.
            fresh: bool = request.method == "GET" and bool(session.pop(_MFA_SESSION_FRESH_KEY, False))
            if not fresh:
                self._mfa_clear()
            secret: bytes | None = self._mfa_secret(server_secret) if fresh else None
            page: str = render_template(
                "mfa.html", signed_in=secret is not None, error=error,
                code=self._mfa_code_payload(secret) if secret is not None else None,
                heartbeat=_MFA_HEARTBEAT_SECONDS,
                token=str(session.get(_MFA_SESSION_KEY, "")),
                prefetch=_MFA_PREFETCH_SECONDS,
            )
            return self._no_store(Response(page, status=status, mimetype="text/html"))

        @self._app.route("/mfa/release", methods=["POST"])
        def mfa_release() -> Response:
            # Sent as a page closes, naming that page's own session, so an old
            # tab can't release a passkey entered since. The cookie is left alone.
            self._mfa_sessions.leave(str(request.form.get(_MFA_FORM_TOKEN, "")))
            return self._no_store(Response(status=204))

        @self._app.route("/mfa/code")
        def mfa_code():
            server_secret: str | None = self._mfa_server_secret()
            if server_secret is None:
                abort(404)
            secret: bytes | None = self._mfa_secret(server_secret)
            if secret is None:
                return self._no_store(jsonify({"error": _MFA_AUTH_REQUIRED, "auth_required": True})), 403
            return self._no_store(jsonify(self._mfa_code_payload(secret)))

        @self._app.route("/admin/logout")
        def admin_logout():
            session.pop(_ADMIN_SESSION_KEY, None)
            return redirect(_MESHBOT_LOGOUT_PATH if self._sso_enabled() else "/")

        @self._app.route(_ADMIN_DASHBOARD_PATH)
        def admin_dashboard():
            if not self._is_admin():
                return self._admin_login_redirect()
            return render_template("admin.html", bot_name=self._bot_name, bot_description=self._bot_description)

        @self._app.route("/api/pihole", methods=["GET"])
        def api_pihole():
            if not self._is_admin():
                return self._admin_auth_error()
            if not self._pihole_enabled():
                return self._no_store(jsonify({"error": _PIHOLE_ERR_DISABLED, "enabled": False})), 404
            return self._no_store(jsonify(self._pihole.overview(PIHOLE_API_URL, self._config_passcode(_PIHOLE_PASSWORD_CONFIG_KEY))))

        @self._app.route("/console")
        def console():
            if not self._is_admin():
                return self._admin_login_redirect()
            return render_template("console.html", bot_name=self._bot_name, bot_description=self._bot_description)

        @self._app.route("/api/console")
        def api_console():
            if not self._is_admin():
                return self._admin_auth_error()
            after_raw: str = request.args.get("after", "-1")
            after: int = int(after_raw) if after_raw.lstrip("-").isdigit() else -1
            if self._console_logger is not None:
                lines, seq = self._console_logger.get_lines(after=after)
            else:
                lines, seq = [], -1
            return jsonify({"lines": lines, "seq": seq})

        @self._app.route("/api/web-user", methods=["GET"])
        def api_web_user_get():
            web_user: WebUser = self._get_or_create_web_user()
            return jsonify(web_user.to_dict())

        @self._app.route("/api/web-user", methods=["POST"])
        def api_web_user_post():
            body = request.get_json(force=True, silent=True) or {}
            long_name: str = str(body.get("long_name", "")).strip()
            short_name: str = str(body.get("short_name", "")).strip().upper()
            web_user: WebUser = self._get_or_create_web_user()
            errors: dict = {}
            if not self._validate_web_long_name(long_name):
                errors["long_name"] = _WEB_USER_ERR_LONG_NAME.format(max=_WEB_USER_LONG_NAME_MAX_LEN)
            if not self._validate_web_short_name(short_name):
                errors["short_name"] = _WEB_USER_ERR_SHORT_NAME.format(
                    max=_WEB_USER_SHORT_NAME_MAX_LEN, prefix=_WEB_USER_SHORT_NAME_PREFIX
                )
            if errors:
                return jsonify({"error": "Validation failed", "fields": errors}), 400
            web_user.update(long_name, short_name)
            return jsonify(web_user.to_dict())

        @self._app.route("/api/send", methods=["POST"])
        def api_send() -> Response | tuple[Response, int]:
            result: Response | tuple[Response, int]
            body = request.get_json(force=True, silent=True) or {}
            text: str = str(body.get("text", "")).strip()
            if not text or len(text) > _WEB_SERVER_MAX_SEND_LENGTH:
                abort(400)
            elif self._channel.index == _PRIMARY_CHANNEL_INDEX:
                result = jsonify({"error": _WEB_ERR_PRIMARY_SEND}), 403
            elif self._is_chat_locked(self._channel_name):
                abort(403)
            else:
                web_user: WebUser = self._get_or_create_web_user()
                mesh_text: str = _WEB_USER_MESSAGE_PREFIX_FORMAT.format(
                    short_name=web_user.short_name, text=text
                )
                self._iface.sendText(text=mesh_text, channelIndex=self._channel.index)
                if self._chat_history is not None:
                    self._chat_history.append(web_user.display_name, text)
                result = jsonify({"ok": True})
            return result

        @self._app.route("/api/trace", methods=["POST"])
        def api_trace():
            trace_response: Response = jsonify({"status": "error", "message": "Unknown error"})
            body = request.get_json(force=True, silent=True) or {}
            node_id: str = str(body.get("node_id", "")).strip()
            if not node_id:
                abort(400)
            else:
                result: dict = {}
                start_time: float = time.time()
                self._pending_web_traces[node_id] = (result, start_time)
                try:
                    self._iface.sendTraceRoute(dest=node_id, hopLimit=_TRACE_HOP_LIMIT, channelIndex=self._channel.index)
                    trace_response = jsonify({"status": "pending", "node_id": node_id})
                except Exception as exc:
                    self._pending_web_traces.pop(node_id, None)
                    trace_response = jsonify({"status": "error", "node_id": node_id, "message": str(exc)})
            return trace_response

        @self._app.route("/api/trace/<string:node_id>")
        def api_trace_result(node_id: str):
            entry: tuple[dict, float] | None = self._pending_web_traces.get(node_id)
            if entry is None:
                trace_response = jsonify({"status": "not_found", "node_id": node_id})
            else:
                result, _ = entry
                if result:
                    self._pending_web_traces.pop(node_id, None)
                    trace_response = jsonify(result)
                else:
                    trace_response = jsonify({"status": "pending", "node_id": node_id})
            return trace_response

        @self._app.route("/settings")
        def settings_page():
            return render_template("settings.html", bot_name=self._bot_name, bot_description=self._bot_description)

        @self._app.route("/api/settings")
        def api_settings():
            try:
                local_node = self._iface.localNode
                lora: dict = MessageToDict(
                    local_node.localConfig.lora,
                    preserving_proto_field_name=True,
                    always_print_fields_with_no_presence=True,
                )
                device: dict = MessageToDict(
                    local_node.localConfig.device,
                    preserving_proto_field_name=True,
                    always_print_fields_with_no_presence=True,
                )
                # Firmware version comes from the DeviceMetadata received during the config handshake.
                # Older nodes or a missing handshake leave it unset; report "" then.
                metadata: object | None = getattr(self._iface, "metadata", None)
                firmware_version: str = getattr(metadata, "firmware_version", "") or ""
                device["firmware_version"] = firmware_version
                channels: list = []
                for ch in (local_node.channels or []):
                    if not ch.role:
                        continue
                    channels.append({
                        "index": ch.index,
                        "name": ch.settings.name if ch.settings.name else ("Primary" if ch.index == 0 else f"Channel {ch.index}"),
                        "role": channel_pb2.Channel.Role.Name(ch.role),
                        "uplink_enabled": ch.settings.uplink_enabled,
                        "downlink_enabled": ch.settings.downlink_enabled,
                    })
                my_node: dict = self._iface.getMyNodeInfo() or {}
                user_data: dict = my_node.get("user", {})
                return jsonify({
                    "lora": lora,
                    "device": device,
                    "user": {
                        "node_id": user_data.get("id", ""),
                        "long_name": user_data.get("longName", ""),
                        "short_name": user_data.get("shortName", ""),
                        "hw_model": user_data.get("hwModel", ""),
                        "is_licensed": user_data.get("isLicensed", False),
                        "role": user_data.get("role", ""),
                    },
                    "channels": channels,
                    "monitored_channel": self._channel_name,
                    "hide_secondary_channels": self._hide_secondary_channels,
                })
            except Exception as exc:
                return jsonify({"error": str(exc)}), 503

        @self._app.route("/history")
        def history():
            return render_template("history.html", bot_name=self._bot_name, bot_description=self._bot_description)

        @self._app.route("/api/history-calendar")
        def api_history_calendar():
            try:
                month: int = int(request.args.get("month", datetime.now(timezone.utc).month))
            except (ValueError, TypeError):
                month = datetime.now(timezone.utc).month
            month = max(1, min(12, month))
            calendar_dir: str = os.path.join(self._data_dir, _TODAY_IN_HISTORY_SUBDIR)
            days_with_data: list[int] = []
            for day in range(1, 32):
                path: str = os.path.join(calendar_dir, _TODAY_IN_HISTORY_FILE_FORMAT.format(month=month, day=day))
                if os.path.isfile(path):
                    days_with_data.append(day)
            return jsonify({"month": month, "days_with_data": days_with_data})

        @self._app.route("/api/history-day")
        def api_history_day():
            try:
                month: int = int(request.args.get("month", 1))
                day: int = int(request.args.get("day", 1))
            except (ValueError, TypeError):
                return jsonify({"events": [], "month": 1, "day": 1})
            month = max(1, min(12, month))
            day = max(1, min(31, day))
            path: str = os.path.join(
                self._data_dir,
                _TODAY_IN_HISTORY_SUBDIR,
                _TODAY_IN_HISTORY_FILE_FORMAT.format(month=month, day=day),
            )
            events: list[dict] = []
            if os.path.isfile(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        raw: object = json.load(f)
                    if isinstance(raw, list):
                        events = [
                            {
                                "year": str(e.get(_TODAY_IN_HISTORY_KEY_YEAR, "")),
                                "text": str(e.get(_TODAY_IN_HISTORY_KEY_TEXT, "")),
                                "wikipedia": str(e.get(_TODAY_IN_HISTORY_KEY_WIKIPEDIA, "")),
                            }
                            for e in raw
                            if isinstance(e, dict) and e.get(_TODAY_IN_HISTORY_KEY_TEXT)
                        ]
                except Exception:
                    pass
            events = WebServer._sort_events_newest_first(events)
            return jsonify({"events": events, "month": month, "day": day})

        @self._app.route("/survival")
        def survival_page() -> str:
            tips: SurvivalTips = SurvivalTips()
            sources: dict[str, dict] = {tip["source"]: tips.source(tip["source"]) for topic in tips.topics() for tip in topic["tips"]}
            return render_template("survival.html", bot_name=self._bot_name, bot_description=self._bot_description, topics=tips.topics(), sources=sources)

        @self._app.route("/survival/manual/<key>")
        def survival_manual(key: str) -> Response:
            source: dict | None = SurvivalTips().source(key)
            folder: str = os.path.abspath(os.path.join(self._data_dir, _SURVIVAL_MANUALS_SUBDIR))
            response: Response | None = None
            if source is None:
                abort(404)
            elif source["file"] and os.path.isfile(os.path.join(folder, source["file"])):
                response = send_from_directory(folder, source["file"])
            else:
                response = redirect(source["url"])
            return response

        @self._app.route("/events")
        def events_page():
            return render_template("events.html", bot_name=self._bot_name, bot_description=self._bot_description)

        @self._app.errorhandler(413)
        def too_large(_error):
            limit_mb: int = _EVENTS_MAX_UPLOAD_BYTES // (1024 * 1024)
            return jsonify({"error": f"Upload is too large (limit {limit_mb} MB per request)."}), 413

        @self._app.route("/claude")
        def claude_page():
            if not self._is_admin():
                return self._admin_login_redirect()
            return render_template("claude.html", bot_name=self._bot_name, bot_description=self._bot_description)

        @self._app.route("/api/claude/sessions", methods=["GET"])
        def api_claude_sessions():
            if not self._is_admin():
                return self._admin_auth_error()
            pinned: set[str] = self._claude_pins.pinned()
            sessions: list[dict] = [{**s, "pinned": s["id"] in pinned} for s in self._claude_reader.list_sessions()]
            return self._no_store(jsonify({"sessions": sessions}))

        @self._app.route("/api/claude/sessions/<session_id>", methods=["GET"])
        def api_claude_session(session_id: str):
            if not self._is_admin():
                return self._admin_auth_error()
            detail: dict | None = self._claude_reader.get_session(session_id)
            if detail is None:
                return self._no_store(jsonify({"error": "No such Claude session."})), 404
            detail["delete_blocked"] = self._claude_delete_blocked(session_id)
            return self._no_store(jsonify(detail))

        @self._app.route("/api/claude/sessions/<session_id>", methods=["DELETE"])
        def api_claude_session_delete(session_id: str) -> tuple[Response, int]:
            result: tuple[Response, int]
            if not self._is_admin():
                result = self._admin_auth_error()
            elif not request.is_json:  # as for runs: another site cannot send this without a preflight
                result = self._no_store(jsonify({"error": _CLAUDE_RUN_ERR_JSON})), 415
            else:
                with self._claude_session_lock:
                    result = self._claude_delete_session(session_id)
            return result

        @self._app.route("/api/claude/sessions/<session_id>/pin", methods=["PUT"])
        def api_claude_session_pin(session_id: str) -> tuple[Response, int]:
            result: tuple[Response, int]
            if not self._is_admin():
                result = self._admin_auth_error()
            elif not request.is_json:  # as for delete
                result = self._no_store(jsonify({"error": _CLAUDE_RUN_ERR_JSON})), 415
            else:
                with self._claude_session_lock:
                    result = self._claude_pin_session(session_id, request.get_json(silent=True))
            return result

        @self._app.route("/api/claude/usage", methods=["GET"])
        def api_claude_usage():
            if not self._is_admin():
                return self._admin_auth_error()
            return self._no_store(jsonify(self._claude_usage.get()))

        @self._app.route("/api/claude/run-options", methods=["GET"])
        def api_claude_run_options():
            if not self._is_admin():
                return self._admin_auth_error()
            return self._no_store(jsonify(self._claude_run_options()))

        @self._app.route("/api/claude/runs", methods=["GET"])
        def api_claude_runs():
            if not self._is_admin():
                return self._admin_auth_error()
            return self._no_store(jsonify({"runs": self._claude_runner.list_runs()}))

        @self._app.route("/api/claude/runs", methods=["POST"])
        def api_claude_run_start():
            if not self._is_admin():
                return self._admin_auth_error()
            # JSON only: a form on another site cannot send it without a CORS preflight.
            if not request.is_json:
                return self._no_store(jsonify({"error": _CLAUDE_RUN_ERR_JSON})), 415
            body: dict = request.get_json(silent=True) or {}
            try:
                with self._claude_session_lock:
                    run: ClaudeRun = self._claude_start_run(body if isinstance(body, dict) else {})
            except ClaudeRunError as exc:
                return self._no_store(jsonify({"error": str(exc)})), 400
            return self._no_store(jsonify(run.snapshot(0))), 201

        @self._app.route("/api/claude/runs/<run_id>", methods=["GET"])
        def api_claude_run(run_id: str):
            if not self._is_admin():
                return self._admin_auth_error()
            run: ClaudeRun | None = self._claude_runner.get(run_id) if ClaudeRunner.is_valid_id(run_id) else None
            if run is None:
                return self._no_store(jsonify({"error": _CLAUDE_RUN_ERR_NOT_FOUND})), 404
            after: int = request.args.get("after", 0, type=int) or 0
            return self._no_store(jsonify(run.snapshot(after)))

        @self._app.route("/api/claude/runs/<run_id>/stop", methods=["POST"])
        def api_claude_run_stop(run_id: str):
            if not self._is_admin():
                return self._admin_auth_error()
            if not request.is_json:
                return self._no_store(jsonify({"error": _CLAUDE_RUN_ERR_JSON})), 415
            run: ClaudeRun | None = self._claude_runner.get(run_id) if ClaudeRunner.is_valid_id(run_id) else None
            if run is None:
                return self._no_store(jsonify({"error": _CLAUDE_RUN_ERR_NOT_FOUND})), 404
            run.stop()
            return self._no_store(jsonify(run.summary()))

        @self._app.route("/storage")
        def storage_page():
            if not self._is_admin():
                return self._admin_login_redirect()
            return render_template("storage.html", bot_name=self._bot_name, bot_description=self._bot_description)

        @self._app.route("/musings")
        def musings_page() -> Response | str:
            if not self._is_admin():
                return self._admin_login_redirect()
            return render_template("musings.html", bot_name=self._bot_name, bot_description=self._bot_description)

        @self._app.route("/api/musings", methods=["GET"])
        def api_musings() -> Response | tuple[Response, int]:
            result: Response | tuple[Response, int]
            if not self._is_admin():
                result = self._admin_auth_error()
            else:
                folder: str | None = self._config_passcode(_MUSINGS_FOLDER_CONFIG_KEY)
                topics: list[dict] | None = None if folder is None else MusingsReader(folder).topics()
                if topics is None:
                    result = self._no_store(jsonify({"error": _MUSINGS_UNAVAILABLE})), 503
                else:
                    result = self._no_store(jsonify({"topics": topics}))
            return result

        @self._app.route("/api/storage", methods=["GET"])
        def api_storage() -> Response | tuple[Response, int]:
            result: Response | tuple[Response, int]
            drive: str | None = request.args.get("drive")
            if not self._is_admin():
                result = self._admin_auth_error()
            elif drive is None:
                result = self._no_store(jsonify(self._storage.summary()))
            else:
                summary: dict | None = self._drive_storage.summary(drive, rescan="rescan" in request.args)
                if summary is None:
                    result = self._no_store(jsonify({"error": "No such drive."})), 404
                else:
                    result = self._no_store(jsonify(summary))
            return result

        @self._app.route("/api/storage/folder", methods=["GET"])
        def api_storage_folder() -> Response | tuple[Response, int]:
            result: Response | tuple[Response, int]
            if not self._is_admin():
                result = self._admin_auth_error()
            else:
                drive: str | None = request.args.get("drive")
                path: str = request.args.get("path", "")
                detail: dict | None = (
                    self._storage.folder(path) if drive is None else self._drive_storage.folder(drive, path)
                )
                if detail is None:
                    result = self._no_store(jsonify({"error": "No such folder."})), 404
                else:
                    result = self._no_store(jsonify(detail))
            return result

        @self._app.route("/api/storage/type", methods=["GET"])
        def api_storage_type() -> Response | tuple[Response, int]:
            result: Response | tuple[Response, int]
            if not self._is_admin():
                result = self._admin_auth_error()
            else:
                drive: str | None = request.args.get("drive")
                category: str | None = request.args.get("category")
                ext: str | None = request.args.get("ext")
                detail: dict | None = (
                    self._storage.file_type(category, ext)
                    if drive is None
                    else self._drive_storage.file_type(drive, category, ext)
                )
                if detail is None:
                    result = self._no_store(jsonify({"error": "No files of that type."})), 404
                else:
                    result = self._no_store(jsonify(detail))
            return result

        @self._app.route("/files")
        def files_page() -> Response | str:
            page: Response | str
            if not self._drive_enabled():
                page = self._drive_closed_redirect()
            elif not self._has_file_access():
                page = redirect(_FILE_ACCESS_LOGIN_PATH + "?next=" + quote(request.path, safe="/"))
            else:
                page = render_template(
                    "files.html", bot_name=self._bot_name, bot_description=self._bot_description,
                    can_change=self._may_see_musings(),
                )
            return page

        @self._app.route("/api/files", methods=["GET"])
        def api_files() -> Response | tuple[Response, int]:
            space: DriveHomeSpace | None = None
            result: Response | tuple[Response, int] | None = None
            if not self._has_file_access():
                result = self._file_access_auth_error()
            else:
                space, result = self._open_drive()
            if space is not None:
                listing: dict | None = space.browser.listing(
                    request.args.get(_FILES_QUERY_PATH, ""), self._may_see_musings()
                )
                if listing is None:
                    result = self._no_store(jsonify({"error": _FILES_NOT_FOUND})), 404
                else:
                    result = self._no_store(jsonify(listing))
            return result

        @self._app.route("/api/files/search", methods=["GET"])
        def api_files_search() -> Response | tuple[Response, int]:
            space: DriveHomeSpace | None = None
            result: Response | tuple[Response, int] | None = None
            query: str = request.args.get(_FILES_QUERY_SEARCH, "").strip()
            if not self._has_file_access():
                result = self._file_access_auth_error()
            else:
                space, result = self._open_drive()
            if space is not None:
                if len(query) < _FILES_SEARCH_MIN_CHARS:
                    result = self._no_store(jsonify({"error": _FILES_SEARCH_TOO_SHORT})), 400
                else:
                    result = self._no_store(jsonify(space.browser.search(query, self._may_see_musings())))
            return result

        @self._app.route("/api/files/download", methods=["GET"])
        def api_files_download() -> Response | tuple[Response, int]:
            path: str | None
            result: Response | tuple[Response, int] | None
            path, result = self._open_drive_file()
            if path is not None:
                result = self._file_response(path, request.args.get(_FILES_QUERY_INLINE) == _FILES_QUERY_TRUE)
            return result

        @self._app.route("/api/files/video", methods=["GET"])
        def api_files_video() -> Response | tuple[Response, int]:
            key: str | None
            result: Response | tuple[Response, int] | None
            key, result = self._open_drive_video()
            if key is not None:
                result = self._no_store(jsonify({"state": self._videos.state(key)}))
            return result

        @self._app.route("/api/files/video/play", methods=["GET"])
        def api_files_video_play() -> Response | tuple[Response, int]:
            key: str | None
            result: Response | tuple[Response, int] | None
            key, result = self._open_drive_video()
            if key is not None:
                if self._videos.state(key) != _VIDEO_STATE_READY:
                    result = self._no_store(jsonify({"error": _FILES_NOT_FOUND})), 404
                else:
                    result = self._file_response(self._videos.copy_path(key), True)
            return result

        @self._app.route("/api/files/zip", methods=["GET"])
        def api_files_zip() -> Response | tuple[Response, int]:
            space: DriveHomeSpace | None = None
            result: Response | tuple[Response, int] | None = None
            if not self._has_file_access():
                result = self._file_access_auth_error()
            else:
                space, result = self._open_drive()
            if space is not None:
                show_protected: bool = self._may_see_musings()
                listing: dict | None = space.browser.listing(request.args.get(_FILES_QUERY_PATH, ""), show_protected)
                if listing is None:
                    result = self._no_store(jsonify({"error": _FILES_NOT_FOUND})), 404
                else:
                    result = self._folder_zip_response(space.zipper, str(listing["path"]), show_protected)
            return result

        @self._app.route("/api/files/folder", methods=["POST"])
        def api_files_folder() -> Response | tuple[Response, int]:
            return self._files_change(lambda manager, body: {
                "path": manager.create_folder(str(body.get("path", "")), str(body.get("name", "")))
            })

        @self._app.route("/api/files/markdown", methods=["POST"])
        def api_files_markdown() -> Response | tuple[Response, int]:
            return self._files_change(lambda manager, body: {
                "path": manager.create_markdown(str(body.get("path", "")), str(body.get("name", "")))
            })

        @self._app.route("/api/files/rename", methods=["POST"])
        def api_files_rename() -> Response | tuple[Response, int]:
            return self._files_change(lambda manager, body: {
                "path": manager.rename(str(body.get("path", "")), str(body.get("name", "")))
            })

        @self._app.route("/api/files/save", methods=["POST"])
        def api_files_save() -> Response | tuple[Response, int]:
            return self._files_change(self._save_file)

        @self._app.route("/api/files/delete", methods=["POST"])
        def api_files_delete() -> Response | tuple[Response, int]:
            return self._files_change(self._delete_file)

        @self._app.route("/api/files/upload", methods=["POST"])
        def api_files_upload() -> Response | tuple[Response, int]:
            return self._files_upload_chunk()

        @self._app.route(_DRIVE_ADMIN_PATH)
        def drive_admin_page() -> Response:
            result: Response
            if not self._may_see_musings():
                result = self._no_store(redirect(_MESHBOT_HOME))
            else:
                users: list[dict] = []
                error: str = ""
                problem: str = ""
                try:
                    users = [
                        {**user, "when": time.strftime(_DRIVE_ADMIN_DATE_FORMAT, time.localtime(user["last_sign_in"]))}
                        for user in self._drive_users.users()
                    ]
                    if users:
                        reasons: dict[str, str] | None
                        reasons, problem = self._drive_inactive_reasons([user["subject"] for user in users])
                        for user in users:
                            user["inactive"] = (reasons or {}).get(user["subject"], "")
                except FileActionError as exc:
                    error = str(exc)
                html: str = render_template(
                    "drive_admin.html", bot_name=self._bot_name, bot_description=self._bot_description,
                    users=users, error=error, root_error=_DRIVE_HOME_ERR_ROOT, problem=problem,
                )
                result = self._no_store(Response(html, mimetype="text/html"))
            return result

        @self._app.route(_DRIVE_ADMIN_HOME_PATH, methods=["POST"])
        def drive_admin_home() -> Response | tuple[Response, int]:
            result: Response | tuple[Response, int]
            body: object = request.get_json(force=True, silent=True)
            refusal: tuple[Response, int] | None = self._drive_admin_refusal(body)
            if refusal is not None:
                result = refusal
            elif not self._files.available:
                result = self._no_store(jsonify({"error": _FILES_OFFLINE, "offline": True})), 503
            else:
                try:
                    home: str = self._drive_homes.existing(str(body.get("home", "")))
                    self._drive_users.set_home(str(body.get("subject", "")), home)
                    result = self._no_store(jsonify({"home": home}))
                except FileActionError as exc:
                    result = self._no_store(jsonify({"error": str(exc)})), exc.status
            return result

        @self._app.route(_DRIVE_ADMIN_REMOVE_PATH, methods=["POST"])
        def drive_admin_remove() -> Response | tuple[Response, int]:
            result: Response | tuple[Response, int]
            body: object = request.get_json(force=True, silent=True)
            refusal: tuple[Response, int] | None = self._drive_admin_refusal(body)
            if refusal is not None:
                result = refusal
            else:
                subject: str = str(body.get("subject", ""))
                # Asked again here: the page may be old, and its word isn't proof.
                reasons: dict[str, str] | None
                problem: str
                reasons, problem = self._drive_inactive_reasons([subject])
                if reasons is None:
                    result = self._no_store(jsonify({"error": problem})), 503
                elif not reasons[subject]:
                    result = self._no_store(jsonify({"error": _DRIVE_REMOVE_ERR_ACTIVE})), 409
                else:
                    try:
                        self._drive_users.remove(subject)
                        result = self._no_store(jsonify({"removed": subject}))
                    except FileActionError as exc:
                        result = self._no_store(jsonify({"error": str(exc)})), exc.status
            return result

        @self._app.route("/api/events", methods=["GET"])
        def api_events_list():
            try:
                events: list[dict] = self._event_store.list_events()
                if not self._is_admin():
                    events = [e for e in events if EventStore.is_approved(e)]
                shown: list[dict] = [self._event_for_client(e) for e in events]
                return jsonify({"events": shown, "can_create": self._can_create_events(), "media_available": self._event_store.media_available(), "media_message": _EVENTS_MEDIA_OFFLINE})
            except EventStoreError as exc:
                return jsonify({"error": str(exc), "events": []}), 503

        @self._app.route("/api/events/upcoming", methods=["GET"])
        def api_events_upcoming():
            # Dashboard agenda: published events happening now or in the next N days.
            try:
                days: int = max(1, min(365, int(request.args.get("days", 30))))
                limit: int = max(1, min(50, int(request.args.get("limit", 8))))
            except (TypeError, ValueError):
                days, limit = 30, 8
            try:
                events: list[dict] = [e for e in self._event_store.list_events() if EventStore.is_approved(e)]
            except EventStoreError as exc:
                return jsonify({"error": str(exc), "events": []}), 503
            return jsonify({"events": upcoming_occurrences(events, datetime.now(timezone.utc), days, limit), "days": days})

        @self._app.route("/api/events", methods=["POST"])
        def api_events_create():
            # Admins and Selbtoria members publish directly.
            if not self._can_create_events():
                return jsonify({"error": _EVENTS_SIGN_IN_REQUIRED}), 403
            return self._save_event_from_request(None)

        @self._app.route("/api/events/<event_id>", methods=["GET"])
        def api_event_get(event_id: str):
            try:
                event: dict | None = self._visible_event(event_id)
            except EventStoreError as exc:
                return jsonify({"error": str(exc)}), 503
            if event is None:
                return jsonify({"error": _EVENTS_ERR_NOT_FOUND}), 404
            return jsonify(self._event_for_client(event))

        def skip_date_response(event_id: str, day_text: str, skipped: bool):
            """Remove (skipped=True) or restore one date of a repeating event: its creator or an admin."""
            refusal: tuple[Response, int] | None = self._event_change_refusal(event_id)
            if refusal is not None:
                return refusal
            day = EventStore.parse_day(day_text)
            if day is None:
                return jsonify({"error": "Use a date like 2026-12-17."}), 400
            try:
                event: dict | None = self._event_store.set_skip(event_id, day, skipped)
            except ValueError as exc:
                return jsonify({"error": str(exc)}), 400
            except EventStoreError as exc:
                return jsonify({"error": str(exc)}), 503
            if event is None:
                return jsonify({"error": _EVENTS_ERR_NOT_FOUND}), 404
            return jsonify(self._event_for_client(event))

        @self._app.route("/api/events/<event_id>/skip", methods=["POST"])
        def api_event_skip_date(event_id: str):
            body: dict = request.get_json(force=True, silent=True) or {}
            return skip_date_response(event_id, str(body.get("date", "")), True)

        @self._app.route("/api/events/<event_id>/skip/<day>", methods=["DELETE"])
        def api_event_restore_date(event_id: str, day: str):
            return skip_date_response(event_id, day, False)

        @self._app.route("/api/events/<event_id>/approve", methods=["POST"])
        def api_event_approve(event_id: str):
            if not self._is_admin():
                return jsonify({"error": _EVENTS_ADMIN_ONLY}), 403
            try:
                event: dict | None = self._event_store.set_approved(event_id, True) if EventStore.is_valid_id(event_id) else None
            except EventStoreError as exc:
                return jsonify({"error": str(exc)}), 503
            if event is None:
                return jsonify({"error": _EVENTS_ERR_NOT_FOUND}), 404
            return jsonify(self._event_for_client(event))

        @self._app.route("/api/events/<event_id>", methods=["PUT"])
        def api_event_update(event_id: str):
            refusal: tuple[Response, int] | None = self._event_change_refusal(event_id)
            if refusal is not None:
                return refusal
            return self._save_event_from_request(event_id)

        @self._app.route("/api/events/<event_id>", methods=["DELETE"])
        def api_event_delete(event_id: str):
            refusal: tuple[Response, int] | None = self._event_change_refusal(event_id)
            if refusal is not None:
                return refusal
            try:
                found: bool = self._event_store.delete(event_id)
            except EventStoreError as exc:
                return jsonify({"error": str(exc)}), 503
            if not found:
                return jsonify({"error": _EVENTS_ERR_NOT_FOUND}), 404
            return jsonify({"ok": True})

        @self._app.route("/api/events/<event_id>/photos", methods=["POST"])
        def api_event_photos(event_id: str):
            try:
                event: dict | None = self._visible_event(event_id)
            except EventStoreError as exc:
                return jsonify({"error": str(exc)}), 503
            if event is None:
                return jsonify({"error": _EVENTS_ERR_NOT_FOUND}), 404
            if not EventStore.is_approved(event):
                return jsonify({"error": _EVENTS_NOT_APPROVED}), 409
            # Anyone during the event; only its creator or an admin once a date of it has ended.
            late_upload: bool = bool(event.get("last_ended_end")) and self._can_manage_event(event)
            if event.get("status") != _EVENTS_STATUS_ACTIVE and not late_upload:
                return jsonify({"error": _EVENTS_PHOTOS_CLOSED}), 409
            photos = request.files.getlist("photo")
            thumbs = request.files.getlist("thumb")
            exifs: list[str] = request.form.getlist("exif")
            if not photos:
                return jsonify({"error": "No photos were sent."}), 400
            if len(photos) > _EVENTS_MAX_PHOTOS_PER_UPLOAD:
                return jsonify({"error": f"Send at most {_EVENTS_MAX_PHOTOS_PER_UPLOAD} photos at a time."}), 400
            uploader: str = str(request.form.get("uploader", "")).strip()[:_EVENTS_UPLOADER_MAX_LEN]
            added: list[dict] = []
            rejected: int = 0
            for index, photo in enumerate(photos):
                full: bytes = photo.read(_EVENTS_MAX_IMAGE_BYTES + 1)
                thumb: bytes = thumbs[index].read(_EVENTS_MAX_IMAGE_BYTES + 1) if index < len(thumbs) else b""
                if not thumb or EventStore.detect_image_type(thumb) is None:
                    thumb = full
                if len(full) > _EVENTS_MAX_IMAGE_BYTES or EventStore.detect_image_type(full) is None:
                    rejected += 1
                    continue
                exif: dict[str, str] = EventStore.clean_exif(exifs[index] if index < len(exifs) else None)
                try:
                    record: dict | None = self._event_store.add_photo(event_id, uploader, full, thumb, exif)
                except EventStoreError as exc:
                    return jsonify({"error": str(exc), "added": added}), 503
                if record is not None:
                    added.append(record)
            status_code: int = 201 if added else 400
            return jsonify({"added": added, "rejected": rejected}), status_code

        @self._app.route("/events/<event_id>/calendar.ics")
        def event_calendar_file(event_id: str):
            try:
                event: dict | None = self._visible_event(event_id)
            except EventStoreError:
                event = None
            if event is None:
                abort(404)
            page_url: str = f"{request.host_url}events?id={event['id']}"
            safe_name: str = re.sub(r"[^A-Za-z0-9]+", "-", str(event.get("name", ""))).strip("-")[:60] or "event"
            response: Response = Response(build_ics(event, page_url), mimetype="text/calendar")
            response.headers["Content-Disposition"] = f'attachment; filename="{safe_name}.ics"'
            response.headers["Cache-Control"] = "no-store"
            return response

        @self._app.route("/api/events/<event_id>/photos/<photo_id>/exif")
        def api_event_photo_exif(event_id: str, photo_id: str):
            if not (EventStore.is_valid_id(event_id) and EventStore.is_valid_id(photo_id)):
                abort(404)
            try:
                event: dict | None = self._visible_event(event_id)
            except EventStoreError as exc:
                return jsonify({"error": str(exc)}), 503
            if event is None or not any(p.get("id") == photo_id for p in event.get("photos", [])):
                return jsonify({"error": "Photo not found."}), 404
            if not self._event_store.media_available():
                return jsonify({"error": _EVENTS_MEDIA_OFFLINE}), 503
            response: Response = jsonify({"exif": self._event_store.read_photo_exif(event_id, photo_id)})
            response.headers["Cache-Control"] = "private, max-age=300"
            return response

        @self._app.route("/events/<event_id>/photos/<photo_id>/download")
        def event_photo_download(event_id: str, photo_id: str):
            """One participant photo, full size, as a file download. The event's creator or an admin."""
            refusal: tuple[Response, int] | None = self._event_change_refusal(event_id)
            if refusal is not None:
                return refusal
            if not EventStore.is_valid_id(photo_id):
                abort(404)
            try:
                event: dict | None = self._visible_event(event_id)
            except EventStoreError as exc:
                return jsonify({"error": str(exc)}), 503
            if not self._event_store.media_available():
                return jsonify({"error": _EVENTS_MEDIA_OFFLINE}), 503
            photos: list[dict] = (event or {}).get("photos", [])
            number: int = next((i + 1 for i, p in enumerate(photos) if p.get("id") == photo_id), 0)
            data: bytes | None = self._event_store.read_image(event_id, photo_id) if number else None
            mime: str | None = EventStore.detect_image_type(data) if data else None
            if event is None or data is None or mime is None:
                abort(404)
            event_part: str = self._filename_part(event.get("name", ""), "event")
            filename: str = f"{event_part}-{self._photo_download_name(photos[number - 1], number, mime)}"
            response: Response = Response(data, mimetype=mime)
            response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
            response.headers["Cache-Control"] = "no-store"
            response.headers["X-Content-Type-Options"] = "nosniff"
            return response

        @self._app.route("/events/<event_id>/photos.zip")
        def event_photos_zip(event_id: str):
            """Every participant photo of an event, full size, in one ZIP file. The event's creator or an admin."""
            refusal: tuple[Response, int] | None = self._event_change_refusal(event_id)
            if refusal is not None:
                return refusal
            try:
                event: dict | None = self._visible_event(event_id)
            except EventStoreError as exc:
                return jsonify({"error": str(exc)}), 503
            if event is None:
                abort(404)
            if not self._event_store.media_available():
                return jsonify({"error": _EVENTS_MEDIA_OFFLINE}), 503
            # Built on disk past 32 MB: an event can hold many photos of up to 15 MB each.
            # Photos are already compressed, so they are stored without recompressing.
            spool = tempfile.SpooledTemporaryFile(max_size=32 * 1024 * 1024)
            count: int = 0
            with zipfile.ZipFile(spool, "w", compression=zipfile.ZIP_STORED) as archive:
                for number, photo in enumerate(event.get("photos", []), start=1):
                    photo_id: str = str(photo.get("id", ""))
                    data: bytes | None = self._event_store.read_image(event_id, photo_id)
                    mime: str | None = EventStore.detect_image_type(data) if data else None
                    if data is None or mime is None:
                        continue
                    when: datetime | None = EventStore.parse_time(str(photo.get("uploaded_at", "")))
                    info = zipfile.ZipInfo(self._photo_download_name(photo, number, mime))
                    if when is not None:
                        info.date_time = when.astimezone().timetuple()[:6]
                    archive.writestr(info, data)
                    count += 1
            if count == 0:
                spool.close()
                return jsonify({"error": "This event has no photos to download."}), 404
            spool.seek(0)
            event_part: str = self._filename_part(event.get("name", ""), "event")
            response: Response = send_file(spool, mimetype="application/zip", as_attachment=True, download_name=f"{event_part}-photos.zip")
            response.headers["Cache-Control"] = "no-store"
            return response

        @self._app.route("/events/<event_id>/image/<name>")
        def event_image(event_id: str, name: str):
            try:
                visible: bool = self._visible_event(event_id) is not None
            except EventStoreError:
                visible = False
            if not visible:
                abort(404)
            if not self._event_store.media_available():
                abort(503)
            data: bytes | None = self._event_store.read_image(event_id, name)
            mime: str | None = EventStore.detect_image_type(data) if data else None
            if data is None or mime is None:
                abort(404)
            response: Response = Response(data, mimetype=mime)
            response.headers["Cache-Control"] = "private, max-age=300"
            response.headers["X-Content-Type-Options"] = "nosniff"
            return response

        @self._app.route("/dm")
        def dm() -> str:
            return render_template("dm.html", bot_name=self._bot_name, bot_description=self._bot_description, tip_topics=SurvivalTips().topics())

        @self._app.route("/api/dm", methods=["POST"])
        def api_dm():
            body: dict = request.get_json(force=True, silent=True) or {}
            text: str = str(body.get("text", "")).strip()
            if not text or len(text) > _WEB_SERVER_MAX_SEND_LENGTH:
                abort(400)
            web_user: WebUser = self._get_or_create_web_user()
            packet: dict = {
                _PACKET_KEY_FROM_ID: web_user.node_id,
                _PACKET_KEY_TO_ID: self._config.node_id,
                _PACKET_KEY_DECODED: {"text": text},
                _PACKET_KEY_CLIENT_IP: self._client_ip(),
            }
            trimmed: str = text.strip()
            remainder: str = trimmed[len(_EXCLAMATION_PREFIX):].strip() if trimmed.startswith(_EXCLAMATION_PREFIX) else trimmed
            parts: list[str] = remainder.split(None, 1)
            command: str = parts[0] if parts else ""
            params: str = parts[1] if len(parts) > 1 else ""
            lookup: str = command if self._case_sensitive else command.lower()
            commands_dict: dict = self._dm_command_register._commands
            matched_key: str | None = next((k for k in commands_dict if k.lower() == lookup), None)
            responses: list[str] = []
            _dm_response_tl.responses = []
            try:
                if self._verbose:
                    print(f"Received DM command from web user {web_user.display_name}: '{SecretRedactor.text(text)}' and matched key to: '{matched_key}")
                if matched_key is not None:
                    commands_dict[matched_key](web_user.node_id, params, packet)
                web_responses: list[str] = packet.get(_PACKET_KEY_DECODED, {}).get(_PACKET_KEY_WEB_RESPONSES, [])
                responses = web_responses if web_responses else list(_dm_response_tl.responses)
            finally:
                if hasattr(_dm_response_tl, "responses"):
                    del _dm_response_tl.responses
            response_text: str | None = "\n".join(responses) if responses else None
            if self._verbose:
                print(f"DM command response text: '{response_text}'")
            dm_response = jsonify({"ok": True, "response": response_text}) if response_text else jsonify({"ok": False, "response": f"Invalid Command Text: '{text}'"})
            return dm_response
