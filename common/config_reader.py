from __future__ import annotations
import configparser
import os
from common.constants import _CONFIG_BROKEN, _CONFIG_SECTION, _SECRET_CONFIG_KEYS, _SECRET_FILE_SUFFIX, _SECRET_FILE_UNREADABLE


class ConfigReader:
    """Reads single values from the bot's config file, fresh on every call."""

    # region Protected Variables
    # Secret files already reported as unreadable, so each is logged once.
    _reported: set[tuple[str, str]] = set()
    # Config files already reported as broken.
    _broken: set[str] = set()
    # endregion Protected Variables

    # region Protected Functions
    @staticmethod
    def _parse(path: str) -> configparser.RawConfigParser | None:
        """Reads and parses the config file; None when it can't be opened or parsed."""
        result: configparser.RawConfigParser | None = None
        parser: configparser.RawConfigParser = configparser.RawConfigParser()
        try:
            with open(path, encoding="utf-8") as handle:
                parser.read_file(handle)
            result = parser
        except (configparser.Error, OSError, UnicodeDecodeError):
            pass
        return result

    @staticmethod
    def _secret(config_path: str, secret_path: str, key: str) -> str | None:
        """Reads a secret file; a relative path starts at the config file's folder."""
        result: str | None = None
        full_path: str = os.path.join(os.path.dirname(os.path.abspath(config_path)), os.path.expanduser(secret_path))
        try:
            with open(full_path, encoding="utf-8") as handle:
                result = handle.read().strip() or None
        except (OSError, UnicodeDecodeError):
            pass
        if result is not None:
            ConfigReader._reported.discard((full_path, key))
        elif (full_path, key) not in ConfigReader._reported:
            ConfigReader._reported.add((full_path, key))
            print(_SECRET_FILE_UNREADABLE.format(key=key + _SECRET_FILE_SUFFIX))
        return result

    @staticmethod
    def _settings(path: str, key: str) -> tuple[str, str]:
        """Reads a key's inline value and, for a secret, its "<key>File" path; "" when unset."""
        inline: str = ""
        secret_path: str = ""
        parser: configparser.RawConfigParser | None = ConfigReader._parse(path)
        if parser is not None:
            inline = parser.get(_CONFIG_SECTION, key, fallback="").strip()
            if key in _SECRET_CONFIG_KEYS:
                secret_path = parser.get(_CONFIG_SECTION, key + _SECRET_FILE_SUFFIX, fallback="").strip()
        return inline, secret_path
    # endregion Protected Functions

    # region Public Functions
    @staticmethod
    def value(path: str, key: str) -> str | None:
        """Looks up one config value.

        Args:
            path: The config file to read.
            key: The key inside the bot's config section.

        Returns:
            The stripped value, or None when it is unset or the file is unreadable.
            For a secret key with "<key>File" set, the contents of that file; the
            value in the config file is then ignored, even if the file is unreadable.
        """
        result: str | None = None
        inline: str
        secret_path: str
        inline, secret_path = ConfigReader._settings(path, key)
        if secret_path:
            try:
                result = ConfigReader._secret(path, secret_path, key)
            except (OSError, UnicodeDecodeError):
                pass
        else:
            result = inline or None
        return result

    @staticmethod
    def is_broken(path: str) -> bool:
        """Whether the config file is there but its settings can't be read.

        Args:
            path: The config file to check.

        Returns:
            True when the file can't be opened or parsed, or has no bot section.
            False when there is no file at all.
        """
        result: bool = False
        if os.path.exists(path):
            parser: configparser.RawConfigParser | None = ConfigReader._parse(path)
            result = parser is None or not parser.has_section(_CONFIG_SECTION)
        if not result:
            ConfigReader._broken.discard(path)
        elif path not in ConfigReader._broken:
            ConfigReader._broken.add(path)
            print(_CONFIG_BROKEN)
        return result

    @staticmethod
    def is_blank(path: str, key: str) -> bool:
        """Whether a setting is written in the file with nothing after it.

        Args:
            path: The config file to read.
            key: The key inside the bot's config section.

        Returns:
            True only when the file can be read and has the key with no value.
        """
        result: bool = False
        parser: configparser.RawConfigParser | None = ConfigReader._parse(path)
        if parser is not None:
            result = parser.has_option(_CONFIG_SECTION, key) and not parser.get(_CONFIG_SECTION, key).strip()
        return result

    @staticmethod
    def is_configured(path: str, key: str) -> bool:
        """Whether a setting is filled in, even when its secret file can't be read.

        Args:
            path: The config file to read.
            key: The key inside the bot's config section.

        Returns:
            True when the key, or a secret's "<key>File", has a value.
        """
        inline: str
        secret_path: str
        inline, secret_path = ConfigReader._settings(path, key)
        return bool(inline or secret_path)
    # endregion Public Functions
