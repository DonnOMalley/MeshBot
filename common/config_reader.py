from __future__ import annotations
import configparser
import os
from common.constants import _CONFIG_SECTION, _SECRET_CONFIG_KEYS, _SECRET_FILE_SUFFIX, _SECRET_FILE_UNREADABLE


class ConfigReader:
    """Reads single values from the bot's config file, fresh on every call."""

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
    # endregion Public Functions
