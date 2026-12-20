from __future__ import annotations
import configparser
from common.constants import _CONFIG_SECTION


class ConfigReader:
    """Reads single values from the bot's config file, fresh on every call."""

    # region Public Functions
    @staticmethod
    def value(path: str, key: str) -> str | None:
        """Looks up one config value.

        Args:
            path: The config file to read.
            key: The key inside the bot's config section.

        Returns:
            The stripped value, or None when it is unset or the file is unreadable.
        """
        result: str | None = None
        parser: configparser.RawConfigParser = configparser.RawConfigParser()
        try:
            parser.read(path, encoding="utf-8")
            if parser.has_section(_CONFIG_SECTION):
                value: str = parser.get(_CONFIG_SECTION, key, fallback="").strip()
                result = value or None
        except (configparser.Error, OSError, UnicodeDecodeError):
            pass
        return result
    # endregion Public Functions
