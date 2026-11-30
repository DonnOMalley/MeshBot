"""Tests for the hidden MFA page (/mfa): the code generator and the passkey routes."""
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

WORD: str = "fox"
OTHER_WORD: str = "owl"
SERVER_SECRET: str = "server side secret"
OTHER_SERVER_SECRET: str = "another bot's secret"
# RFC 4226 appendix D secret; its HOTP values are the TOTP codes for each 60 s period.
RFC_SECRET: bytes = b"12345678901234567890"


def _id(word: str, server_secret: str = SERVER_SECRET) -> bytes:
    return MfaCode.secret_for(server_secret, word)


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

    def test_id_per_word(self) -> None:
        self.assertEqual(_id(WORD), _id(WORD))
        self.assertNotEqual(_id(WORD), _id(OTHER_WORD))
        self.assertNotEqual(_id("Apple"), _id("apple"))
        self.assertEqual(len(_id(WORD)), 32)

    def test_server_secret_changes_the_id(self) -> None:
        self.assertNotEqual(_id(WORD), _id(WORD, OTHER_SERVER_SECRET))

    def test_different_words_give_different_codes(self) -> None:
        # Over a day of periods two unrelated IDs should almost never agree.
        same: int = sum(
            MfaCode.code_at(_id(WORD), t) == MfaCode.code_at(_id(OTHER_WORD), t) for t in range(0, 86400, 60)
        )
        self.assertLess(same, 3)


class MfaPageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.dir, "data"))
        self.config_path: str = os.path.join(self.dir, "meshbot.config")
        self._write_config(SERVER_SECRET)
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

    def _write_config(self, server_secret: str) -> None:
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write(f"[meshbot]\nbot_name = TestBot\nMfaSecret = {server_secret}\n")

    def _code_from(self, client) -> str:
        data: dict = client.get("/mfa/code").get_json()
        self.assertEqual((len(data["first"]), len(data["second"])), (3, 3))
        return data["first"] + data["second"]

    def test_hidden_when_secret_unset(self) -> None:
        self._write_config("")
        self.assertEqual(self.client.get("/mfa").status_code, 404)
        self.assertEqual(self.client.post("/mfa", data={"passkey": WORD}).status_code, 404)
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

    def test_empty_and_too_long(self) -> None:
        self.assertEqual(self.client.post("/mfa", data={"passkey": "   "}).status_code, 400)
        self.assertEqual(self.client.post("/mfa", data={"passkey": "x" * 257}).status_code, 400)
        self.assertEqual(self.client.get("/mfa/code").status_code, 403)

    def test_short_passkey_works(self) -> None:
        self.assertEqual(self.client.post("/mfa", data={"passkey": "7"}).status_code, 302)
        self.assertEqual(self.client.get("/mfa/code").status_code, 200)

    def test_code_for_word(self) -> None:
        self.assertEqual(self.client.post("/mfa", data={"passkey": WORD}).status_code, 302)
        before: float = time.time()
        page: str = self.client.get("/mfa").get_data(as_text=True)
        data: dict = self.client.get("/mfa/code").get_json()
        after: float = time.time()
        # The minute may roll over mid-test, so either period's code is fine.
        codes: set[str] = {MfaCode.code_at(_id(WORD), before), MfaCode.code_at(_id(WORD), after)}
        self.assertIn(data["first"] + data["second"], codes)
        self.assertTrue(0 < data["seconds_left"] <= 60)
        self.assertEqual(data["period"], 60)
        self.assertTrue(any(f'id="mfa-first">{c[:3]}<' in page and f'id="mfa-second">{c[3:]}<' in page for c in codes))
        self.assertNotIn("<a ", page)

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
            self.assertEqual(different, MfaCode.code_at(_id(OTHER_WORD), start))

    def test_changing_secret_changes_code_and_signs_out(self) -> None:
        self.client.post("/mfa", data={"passkey": WORD})
        self.assertEqual(self.client.get("/mfa/code").status_code, 200)
        self._write_config(OTHER_SERVER_SECRET)
        self.assertEqual(self.client.get("/mfa/code").status_code, 403)
        self.client.post("/mfa", data={"passkey": WORD})
        start: float = time.time()
        code: str = self._code_from(self.client)
        if int(start // 60) == int(time.time() // 60):
            self.assertEqual(code, MfaCode.code_at(_id(WORD, OTHER_SERVER_SECRET), start))

    def test_submission_limit(self) -> None:
        for n in range(10):
            self.assertEqual(self.client.post("/mfa", data={"passkey": f"p{n}"}).status_code, 302)
        self.assertEqual(self.client.post("/mfa", data={"passkey": WORD}).status_code, 429)

    def test_word_not_stored_in_cookie(self) -> None:
        self.client.post("/mfa", data={"passkey": "secret-word"})
        with self.client.session_transaction() as sess:
            self.assertEqual(sess["mfa"], _id("secret-word").hex())
            self.assertNotIn("secret-word", str(dict(sess)))

    def test_use_different_word(self) -> None:
        self.client.post("/mfa", data={"passkey": WORD})
        self.assertEqual(self.client.get("/mfa/code").status_code, 200)
        self.assertEqual(self.client.post("/mfa", data={"action": "clear"}).status_code, 302)
        self.assertEqual(self.client.get("/mfa/code").status_code, 403)
        self.assertIn('name="passkey"', self.client.get("/mfa").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
