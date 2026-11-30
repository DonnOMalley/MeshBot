"""Tests for the hidden MFA page (/mfa): the code generator and the passkey-gated routes."""
from __future__ import annotations

import os
import shutil
import tempfile
import time
import unittest
from unittest.mock import MagicMock

from meshtastic import channel_pb2

from web.web_server import WebServer  # first: it reloads web.mfa_code on import
from web.mfa_code import MfaCode

PASSKEY: str = "let me see the code"
# RFC 4226 appendix D secret; its HOTP values are the TOTP codes for each 60 s period.
RFC_SECRET: str = "12345678901234567890"


class MfaCodeTests(unittest.TestCase):
    def test_rfc_vectors(self) -> None:
        self.assertEqual(MfaCode.code_at(RFC_SECRET, 0), "755224")
        self.assertEqual(MfaCode.code_at(RFC_SECRET, 59.9), "755224")
        self.assertEqual(MfaCode.code_at(RFC_SECRET, 60), "287082")
        self.assertEqual(MfaCode.code_at(RFC_SECRET, 9 * 60 + 30), "520489")
        # RFC 6238 SHA-1 vector at T=1111111109 (counter 0x23523EC), last six digits.
        self.assertEqual(MfaCode.code_at(RFC_SECRET, 0x23523EC * 60), "081804")

    def test_seconds_left(self) -> None:
        self.assertEqual(MfaCode.seconds_left(120), 60)
        self.assertAlmostEqual(MfaCode.seconds_left(150.5), 29.5)


class MfaPageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.dir, "data"))
        self.config_path: str = os.path.join(self.dir, "meshbot.config")
        self._write_config(PASSKEY)
        channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        self.server = WebServer(
            node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=os.path.join(self.dir, "data"),
            passphrase="test-passphrase", config_file=self.config_path,
        )
        self.client = self.server._app.test_client()

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _write_config(self, passkey: str) -> None:
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write(f"[meshbot]\nbot_name = TestBot\nMfaPasskey = {passkey}\n")

    def test_hidden_when_unset(self) -> None:
        self._write_config("")
        self.assertEqual(self.client.get("/mfa").status_code, 404)
        self.assertEqual(self.client.post("/mfa", data={"passkey": PASSKEY}).status_code, 404)
        self.assertEqual(self.client.get("/mfa/code").status_code, 404)

    def test_prompt_has_no_links_or_code(self) -> None:
        res = self.client.get("/mfa")
        self.assertEqual(res.status_code, 200)
        html: str = res.get_data(as_text=True)
        self.assertIn('name="passkey"', html)
        self.assertNotIn("<a ", html)
        self.assertNotIn("<link", html)
        self.assertNotIn("mfa-first", html)
        self.assertEqual(res.headers["Cache-Control"], "no-store")
        self.assertEqual(self.client.get("/mfa/code").status_code, 403)

    def test_wrong_passkey(self) -> None:
        res = self.client.post("/mfa", data={"passkey": "nope"})
        self.assertEqual(res.status_code, 401)
        self.assertIn("not right", res.get_data(as_text=True))
        self.assertEqual(self.client.get("/mfa/code").status_code, 403)

    def test_lockout(self) -> None:
        for _ in range(5):
            self.client.post("/mfa", data={"passkey": "nope"})
        res = self.client.post("/mfa", data={"passkey": PASSKEY})
        self.assertEqual(res.status_code, 429)

    def test_code_after_passkey(self) -> None:
        res = self.client.post("/mfa", data={"passkey": PASSKEY})
        self.assertEqual(res.status_code, 302)
        before: float = time.time()
        page: str = self.client.get("/mfa").get_data(as_text=True)
        data: dict = self.client.get("/mfa/code").get_json()
        after: float = time.time()
        # The minute may roll over mid-test, so either period's code is fine.
        codes: set[str] = {MfaCode.code_at(PASSKEY, before), MfaCode.code_at(PASSKEY, after)}
        self.assertIn(data["first"] + data["second"], codes)
        self.assertEqual((len(data["first"]), len(data["second"])), (3, 3))
        self.assertTrue(0 < data["seconds_left"] <= 60)
        self.assertEqual(data["period"], 60)
        self.assertTrue(any(f'id="mfa-first">{c[:3]}<' in page and f'id="mfa-second">{c[3:]}<' in page for c in codes))
        self.assertNotIn("<a ", page)

    def test_changing_passkey_signs_out(self) -> None:
        self.client.post("/mfa", data={"passkey": PASSKEY})
        self.assertEqual(self.client.get("/mfa/code").status_code, 200)
        self._write_config("a different passkey")
        self.assertEqual(self.client.get("/mfa/code").status_code, 403)


if __name__ == "__main__":
    unittest.main()
