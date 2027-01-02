"""Secrets kept in their own files instead of the config file."""
from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from common.app_arguments import _load_config_file
from common.config_reader import ConfigReader


class SecretFileTests(unittest.TestCase):
    """Reads secrets through "<key>File" settings."""

    # region Public Functions
    def setUp(self) -> None:
        """Makes a folder for a config file and its secrets."""
        temp: tempfile.TemporaryDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root: Path = Path(temp.name)
        self.config: str = str(self.root / "meshbot.config")
        (self.root / "token").write_text("from-file\n")

    def test_the_file_wins_over_the_inline_value(self) -> None:
        """A relative path starts at the config file's folder."""
        self._write("AppApiToken = inline\nAppApiTokenFile = token\n")
        self.assertEqual(ConfigReader.value(self.config, "AppApiToken"), "from-file")

    def test_a_missing_file_does_not_fall_back(self) -> None:
        """An old inline value is never used in place of a missing file."""
        self._write("AppApiToken = inline\nAppApiTokenFile = gone\n")
        self.assertIsNone(ConfigReader.value(self.config, "AppApiToken"))

    def test_inline_values_still_work(self) -> None:
        """A config without file settings reads as before."""
        self._write("AppApiToken = inline\n")
        self.assertEqual(ConfigReader.value(self.config, "AppApiToken"), "inline")

    def test_an_unreadable_file_is_reported_once(self) -> None:
        """Repeated reads don't fill the log, and a fixed file can be reported again."""
        self._write("AppApiTokenFile = late\n")
        output: io.StringIO = io.StringIO()
        with contextlib.redirect_stdout(output):
            for _ in range(3):
                ConfigReader.value(self.config, "AppApiToken")
            (self.root / "late").write_text("here")
            ConfigReader.value(self.config, "AppApiToken")
            (self.root / "late").unlink()
            ConfigReader.value(self.config, "AppApiToken")
        self.assertEqual(output.getvalue().count("AppApiTokenFile"), 2)

    def test_a_file_setting_counts_as_configured(self) -> None:
        """A secret is filled in even when its file is missing."""
        self._write("AppApiTokenFile = gone\n")
        self.assertTrue(ConfigReader.is_configured(self.config, "AppApiToken"))

    def test_an_inline_value_counts_as_configured(self) -> None:
        """No file setting is needed."""
        self._write("AppApiToken = inline\n")
        self.assertTrue(ConfigReader.is_configured(self.config, "AppApiToken"))

    def test_an_unset_key_is_not_configured(self) -> None:
        """Neither the key nor its file setting has a value."""
        self._write("")
        self.assertFalse(ConfigReader.is_configured(self.config, "AppApiToken"))

    def test_only_secrets_have_file_settings(self) -> None:
        """A file setting for any other key is ignored."""
        self._write("BotNameFile = token\n")
        self.assertFalse(ConfigReader.is_configured(self.config, "BotName"))

    def test_nothing_is_configured_without_a_config_file(self) -> None:
        """A missing config file reads as empty."""
        self.assertFalse(ConfigReader.is_configured(self.config, "AppApiToken"))

    def test_startup_reads_the_encryption_key_file(self) -> None:
        """The key comes from its file."""
        self._write(f"EncryptionKeyFile = {self.root / 'token'}\n")
        self.assertEqual(_load_config_file(self.config)["EncryptionKey"], "from-file")

    def test_startup_ignores_a_blank_encryption_key_file(self) -> None:
        """An empty file setting leaves the inline key in use."""
        self._write("EncryptionKey = inline\nEncryptionKeyFile =   \n")
        self.assertEqual(_load_config_file(self.config)["EncryptionKey"], "inline")

    def test_startup_stops_without_the_encryption_key_file(self) -> None:
        """The bot never starts unencrypted by accident."""
        self._write("EncryptionKeyFile = gone\n")
        with self.assertRaises(SystemExit):
            _load_config_file(self.config)
    # endregion Public Functions

    # region Protected Functions
    def _write(self, body: str) -> None:
        """Writes the config file."""
        Path(self.config).write_text("[meshbot]\n" + body)
    # endregion Protected Functions


if __name__ == "__main__":
    unittest.main()
