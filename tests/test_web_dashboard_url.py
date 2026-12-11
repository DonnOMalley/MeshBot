"""Tests for the public web dashboard URL and blank WebPort handling."""
from __future__ import annotations

import configparser
import unittest

from common.app_arguments import _get_config_int
from common.web_dashboard_url import build_web_dashboard_url

DEFAULT_PORT: int = 7331


class WebDashboardUrlTests(unittest.TestCase):
    """build_web_dashboard_url adds a port only to bare host names."""

    def test_bare_host_gets_http_and_port(self) -> None:
        self.assertEqual(build_web_dashboard_url("localhost", DEFAULT_PORT), "http://localhost:7331")

    def test_full_https_url_is_used_as_given(self) -> None:
        self.assertEqual(
            build_web_dashboard_url("https://www.example.com/mesh", DEFAULT_PORT),
            "https://www.example.com/mesh",
        )

    def test_spaces_are_removed_but_trailing_slash_is_kept(self) -> None:
        self.assertEqual(
            build_web_dashboard_url(" https://www.example.com/mesh/ ", DEFAULT_PORT),
            "https://www.example.com/mesh/",
        )


class BlankConfigIntTests(unittest.TestCase):
    """A blank integer key in meshbot.config counts as not set."""

    def _section(self, text: str) -> configparser.SectionProxy:
        parser: configparser.ConfigParser = configparser.ConfigParser()
        parser.read_string("[meshbot]\n" + text)
        return parser["meshbot"]

    def test_blank_value_is_none(self) -> None:
        self.assertIsNone(_get_config_int(self._section("WebPort =\n"), "WebPort"))

    def test_number_is_read(self) -> None:
        self.assertEqual(_get_config_int(self._section("WebPort = 8080\n"), "WebPort"), 8080)


if __name__ == "__main__":
    unittest.main()
