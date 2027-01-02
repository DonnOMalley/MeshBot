from __future__ import annotations
import configparser
import os
from common.constants import _CONFIG_SECTION, _SECRET_CONFIG_KEYS, _SECRET_FILE_SUFFIX, _SECRET_FILE_UNREADABLE


class ConfigReader:
    """Reads single values from the bot's config file, fresh on every call."""

    # region Protected Variables
    # Secret files already reported as unreadable, so each is logged once.
    _reported: set[tuple[str, str]] = set()
    # endregion Protected Variables

    # region Protected Functions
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
        parser: configparser.RawConfigParser = configparser.RawConfigParser()
        try:
            parser.read(path, encoding="utf-8")
            if parser.has_section(_CONFIG_SECTION):
                secret_path: str = ""
                if key in _SECRET_CONFIG_KEYS:
                    secret_path = parser.get(_CONFIG_SECTION, key + _SECRET_FILE_SUFFIX, fallback="").strip()
                if secret_path:
                    result = ConfigReader._secret(path, secret_path, key)
                else:
                    result = parser.get(_CONFIG_SECTION, key, fallback="").strip() or None
        except (configparser.Error, OSError, UnicodeDecodeError):
            pass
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
        result: bool = False
        parser: configparser.RawConfigParser = configparser.RawConfigParser()
        names: list[str] = [key] + ([key + _SECRET_FILE_SUFFIX] if key in _SECRET_CONFIG_KEYS else [])
        try:
            parser.read(path, encoding="utf-8")
            result = any(parser.get(_CONFIG_SECTION, name, fallback="").strip() for name in names)
        except (configparser.Error, OSError, UnicodeDecodeError):
            pass
        return result
    # endregion Public Functions
