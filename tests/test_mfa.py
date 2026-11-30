"""Tests for the hidden MFA page (/mfa): the code generator and the word-based routes."""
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

WORD: str = "let me see the code"
OTHER_WORD: str = "a different word"
# RFC 4226 appendix D secret; its HOTP values are the TOTP codes for each 60 s period.
RFC_SECRET: bytes = b"12345678901234567890"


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

    def test_secret_per_word(self) -> None:
        self.assertEqual(MfaCode.secret_for(WORD), MfaCode.secret_for(WORD))
        self.assertNotEqual(MfaCode.secret_for(WORD), MfaCode.secret_for(OTHER_WORD))
        self.assertNotEqual(MfaCode.secret_for("Apple"), MfaCode.secret_for("apple"))
        self.assertEqual(len(MfaCode.secret_for(WORD)), 32)

    def test_different_words_give_different_codes(self) -> None:
        # Over a day of periods two unrelated secrets should almost never agree.
        same: int = sum(
            MfaCode.code_at(MfaCode.secret_for(WORD), t) == MfaCode.code_at(MfaCode.secret_for(OTHER_WORD), t)
            for t in range(0, 86400, 60)
        )
        self.assertLess(same, 3)


class MfaPageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.dir, "data"))
        config_path: str = os.path.join(self.dir, "meshbot.config")
        with open(config_path, "w", encoding="utf-8") as f:
            f.write("[meshbot]\nbot_name = TestBot\n")
        channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        self.server = WebServer(
            node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=os.path.join(self.dir, "data"),
            passphrase="test-passphrase", config_file=config_path,
        )
        self.client = self.server._app.test_client()

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _code_from(self, client) -> str:
        data: dict = client.get("/mfa/code").get_json()
        self.assertEqual((len(data["first"]), len(data["second"])), (3, 3))
        return data["first"] + data["second"]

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

    def test_empty_and_too_long(self) -> None:
        self.assertEqual(self.client.post("/mfa", data={"passkey": "   "}).status_code, 400)
        self.assertEqual(self.client.post("/mfa", data={"passkey": "x" * 257}).status_code, 400)
        self.assertEqual(self.client.get("/mfa/code").status_code, 403)

    def test_code_for_word(self) -> None:
        self.assertEqual(self.client.post("/mfa", data={"passkey": WORD}).status_code, 302)
        before: float = time.time()
        page: str = self.client.get("/mfa").get_data(as_text=True)
        data: dict = self.client.get("/mfa/code").get_json()
        after: float = time.time()
        secret: bytes = MfaCode.secret_for(WORD)
        # The minute may roll over mid-test, so either period's code is fine.
        codes: set[str] = {MfaCode.code_at(secret, before), MfaCode.code_at(secret, after)}
        self.assertIn(data["first"] + data["second"], codes)
        self.assertTrue(0 < data["seconds_left"] <= 60)
        self.assertEqual(data["period"], 60)
        self.assertTrue(any(f'id="mfa-first">{c[:3]}<' in page and f'id="mfa-second">{c[3:]}<' in page for c in codes))
        self.assertNotIn("<a ", page)
        self.assertNotIn(WORD, page)

    def test_same_word_same_code_across_visitors(self) -> None:
        other = self.server._app.test_client()
        third = self.server._app.test_client()
        self.client.post("/mfa", data={"passkey": WORD})
        other.post("/mfa", data={"passkey": WORD})
        third.post("/mfa", data={"passkey": OTHER_WORD})
        start: float = time.time()
        mine, theirs, different = self._code_from(self.client), self._code_from(other), self._code_from(third)
        if int(start // 60) == int(time.time() // 60):
            self.assertEqual(mine, theirs)
            self.assertEqual(different, MfaCode.code_at(MfaCode.secret_for(OTHER_WORD), start))

    def test_word_not_stored_in_cookie(self) -> None:
        self.client.post("/mfa", data={"passkey": WORD})
        with self.client.session_transaction() as sess:
            self.assertEqual(sess["mfa"], MfaCode.secret_for(WORD).hex())
            self.assertNotIn(WORD, str(dict(sess)))

    def test_use_different_word(self) -> None:
        self.client.post("/mfa", data={"passkey": WORD})
        self.assertEqual(self.client.get("/mfa/code").status_code, 200)
        self.assertEqual(self.client.post("/mfa", data={"action": "clear"}).status_code, 302)
        self.assertEqual(self.client.get("/mfa/code").status_code, 403)
        self.assertIn('name="passkey"', self.client.get("/mfa").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
