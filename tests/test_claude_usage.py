"""Tests for the Claude plan-usage reader and its /api/claude/usage route."""
from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

from meshtastic import channel_pb2

from web.web_server import WebServer  # first: it reloads the web.claude_* modules on import
from web.claude_usage import ClaudeUsage
from tests.test_claude import PASSCODE, USERNAME

SESSION_RESET: str = "2026-12-07T03:49:59.760871+00:00"
WEEK_RESET: str = "2026-12-07T12:59:59.760893+00:00"
REPLY: dict = {
    "five_hour": {"utilization": 19.0, "utilization_precise": 18.7, "resets_at": SESSION_RESET},
    "seven_day": {"utilization": 65.0, "utilization_precise": 64.6, "resets_at": WEEK_RESET},
    "seven_day_opus": None,
}


def _response(body: object) -> MagicMock:
    handle: MagicMock = MagicMock()
    handle.__enter__.return_value = io.BytesIO(json.dumps(body).encode("utf-8"))
    return handle


class _HomeMixin:
    def _make_home(self, expires_in_seconds: float = 3600.0, login: bool = True) -> None:
        self.tmp: str = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)  # type: ignore[attr-defined]
        if login:
            creds: dict = {"claudeAiOauth": {"accessToken": "secret-token", "expiresAt": (time.time() + expires_in_seconds) * 1000}}
            with open(os.path.join(self.tmp, ".credentials.json"), "w", encoding="utf-8") as f:
                json.dump(creds, f)


class ClaudeUsageTests(_HomeMixin, unittest.TestCase):
    def test_reads_session_and_week(self) -> None:
        self._make_home()
        with patch("web.claude_usage.urllib.request.urlopen", return_value=_response(REPLY)) as opened:
            usage: dict = ClaudeUsage(self.tmp).get()
        self.assertTrue(usage["available"])
        self.assertEqual(usage["session"], {"percent": 18.7, "resets_at": SESSION_RESET})
        self.assertEqual(usage["week"], {"percent": 64.6, "resets_at": WEEK_RESET})
        sent = opened.call_args[0][0]
        self.assertEqual(sent.get_header("Authorization"), "Bearer secret-token")

    def test_token_never_in_result(self) -> None:
        self._make_home()
        with patch("web.claude_usage.urllib.request.urlopen", return_value=_response(REPLY)):
            usage: dict = ClaudeUsage(self.tmp).get()
        self.assertNotIn("secret-token", json.dumps(usage))

    def test_reading_is_cached(self) -> None:
        self._make_home()
        reader: ClaudeUsage = ClaudeUsage(self.tmp)
        with patch("web.claude_usage.urllib.request.urlopen", return_value=_response(REPLY)) as opened:
            reader.get()
            reader.get()
        self.assertEqual(opened.call_count, 1)

    def test_not_signed_in(self) -> None:
        self._make_home(login=False)
        with patch("web.claude_usage.urllib.request.urlopen") as opened:
            usage: dict = ClaudeUsage(self.tmp).get()
        self.assertFalse(usage["available"])
        self.assertIn("not signed in", usage["error"])
        opened.assert_not_called()

    def test_expired_token_is_not_sent(self) -> None:
        self._make_home(expires_in_seconds=-60)
        with patch("web.claude_usage.urllib.request.urlopen") as opened:
            usage: dict = ClaudeUsage(self.tmp).get()
        self.assertFalse(usage["available"])
        self.assertIn("expired", usage["error"])
        opened.assert_not_called()

    def test_network_failure_is_unavailable(self) -> None:
        self._make_home()
        with patch("web.claude_usage.urllib.request.urlopen", side_effect=OSError("down")):
            usage: dict = ClaudeUsage(self.tmp).get()
        self.assertFalse(usage["available"])
        self.assertIsNone(usage["session"])

    def test_unexpected_shape_is_unavailable(self) -> None:
        self._make_home()
        for body in ([], {"five_hour": "x"}, {"five_hour": {"utilization": "lots"}}):
            with patch("web.claude_usage.urllib.request.urlopen", return_value=_response(body)):
                usage: dict = ClaudeUsage(self.tmp).get()
            self.assertFalse(usage["available"], body)

    def test_one_limit_missing_still_available(self) -> None:
        self._make_home()
        with patch("web.claude_usage.urllib.request.urlopen", return_value=_response({"five_hour": REPLY["five_hour"]})):
            usage: dict = ClaudeUsage(self.tmp).get()
        self.assertTrue(usage["available"])
        self.assertIsNone(usage["week"])


class ClaudeUsageApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp: str = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        config_path: str = os.path.join(self.tmp, "meshbot.config")
        with open(config_path, "w", encoding="utf-8") as f:
            f.write(f"[meshbot]\nbot_name = TestBot\nAdminUsername = {USERNAME}\nAdminPassword = {PASSCODE}\n")
        channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        self.server = WebServer(
            node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=self.tmp,
            passphrase="test-passphrase", config_file=config_path,
        )
        self.server._claude_usage = MagicMock()
        self.server._claude_usage.get.return_value = {"available": True, "error": "", "session": {"percent": 1.0, "resets_at": None}, "week": None}
        self.client = self.server._app.test_client()

    def test_signed_out_gets_nothing(self) -> None:
        self.assertEqual(self.client.get("/api/claude/usage").status_code, 403)
        self.server._claude_usage.get.assert_not_called()

    def test_admin_gets_usage(self) -> None:
        self.client.post("/admin/login", data={"username": USERNAME, "password": PASSCODE, "next": "/claude"})
        res = self.client.get("/api/claude/usage")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["session"]["percent"], 1.0)


if __name__ == "__main__":
    unittest.main()
