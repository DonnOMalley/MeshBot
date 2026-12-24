"""Tests for the hidden MFA page (/mfa): the code generator and the passkey routes."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

from meshtastic import channel_pb2

from web.web_server import WebServer  # first: it reloads web.mfa_code on import
from web.mfa_code import MfaCode
from web.mfa_sessions import MfaSessions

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
        config_path: str = os.path.join(self.dir, "meshbot.config")
        with open(config_path, "w", encoding="utf-8") as f:
            f.write("[meshbot]\nbot_name = TestBot\n")
        channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        self.server = WebServer(
            node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=os.path.join(self.dir, "data"),
            passphrase=SERVER_SECRET, config_file=config_path,
        )
        self.client = self.server._app.test_client()

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _set_encryption_key(self, key: str | None) -> None:
        self.server._passphrase = key

    def _code_from(self, client) -> str:
        data: dict = client.get("/mfa/code").get_json()
        self.assertEqual((len(data["first"]), len(data["second"])), (3, 3))
        return data["first"] + data["second"]

    def test_hidden_without_encryption_key(self) -> None:
        self._set_encryption_key(None)
        self.assertEqual(self.client.get("/mfa").status_code, 404)
        self.assertEqual(self.client.post("/mfa", data={"passkey": WORD}).status_code, 404)
        self.assertEqual(self.client.get("/mfa/code").status_code, 404)

    def test_prompt_has_no_links_or_code(self) -> None:
        res = self.client.get("/mfa")
        self.assertEqual(res.status_code, 200)
        html: str = res.get_data(as_text=True)
        self.assertIn('name="passkey"', html)
        self.assertNotIn("<a ", html)
        self.assertNotIn('rel="stylesheet"', html)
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

    def test_next_code_only_near_the_end_of_a_period(self) -> None:
        self.client.post("/mfa", data={"passkey": WORD})
        with patch("web.web_server.time", MagicMock(time=lambda: 49.0)):
            early: dict = self.client.get("/mfa/code").get_json()
        with patch("web.web_server.time", MagicMock(time=lambda: 55.0)):
            late: dict = self.client.get("/mfa/code").get_json()
            page: str = self.client.get("/mfa").get_data(as_text=True)
        self.assertIn("first", early)
        self.assertNotIn("next_first", early)
        self.assertNotIn("next_second", early)
        self.assertEqual(late["next_first"] + late["next_second"], MfaCode.code_at(_id(WORD), 60))
        self.assertIn(late["next_first"], page)
        self.assertIn("prefetchSeconds = 5;", page)

    def test_page_is_installable(self) -> None:
        self.assertIn('rel="manifest" href="/static/mfa.webmanifest"', self.client.get("/mfa").get_data(as_text=True))
        res = self.client.get("/static/mfa.webmanifest")
        manifest: dict = json.loads(res.get_data(as_text=True))
        res.close()
        self.assertEqual((manifest["start_url"], manifest["display"]), ("/mfa", "standalone"))
        for icon in manifest["icons"]:
            served = self.client.get(icon["src"])
            self.assertEqual(served.status_code, 200)
            served.close()

    def test_menu_link_only_for_a_signed_in_admin(self) -> None:
        link: str = 'href="/mfa"'
        self.assertNotIn(link, self.client.get("/about").get_data(as_text=True))
        with patch.object(self.server, "_is_admin", return_value=True):
            self.assertIn(link, self.client.get("/about").get_data(as_text=True))
            self._set_encryption_key(None)
            self.assertNotIn(link, self.client.get("/about").get_data(as_text=True))

    def test_reopening_asks_for_the_passkey_again(self) -> None:
        self.client.post("/mfa", data={"passkey": WORD})
        self.assertIn('id="mfa-first"', self.client.get("/mfa").get_data(as_text=True))
        again: str = self.client.get("/mfa").get_data(as_text=True)
        self.assertIn('name="passkey"', again)
        self.assertNotIn('id="mfa-first"', again)
        self.assertEqual(self.client.get("/mfa/code").status_code, 403)
        self.assertEqual(self.server._mfa_sessions.session_count, 0)

    def test_closing_the_page_releases_the_passkey(self) -> None:
        self.client.post("/mfa", data={"passkey": WORD})
        page: str = self.client.get("/mfa").get_data(as_text=True)
        token: str = page.split('URLSearchParams({ token: "')[1].split('"')[0]
        res = self.client.post("/mfa/release", data={"token": token})
        self.assertEqual(res.status_code, 204)
        self.assertNotIn("Set-Cookie", res.headers)
        self.assertEqual(self.server._mfa_sessions.passkey_count, 0)
        self.assertEqual(self.client.get("/mfa/code").status_code, 403)

    def test_an_old_page_cannot_release_a_newer_passkey(self) -> None:
        self.client.post("/mfa", data={"passkey": WORD})
        page: str = self.client.get("/mfa").get_data(as_text=True)
        old: str = page.split('URLSearchParams({ token: "')[1].split('"')[0]
        self.client.post("/mfa", data={"passkey": OTHER_WORD})
        self.client.post("/mfa/release", data={"token": old})
        self.assertEqual(self.client.get("/mfa/code").status_code, 200)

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
        self._set_encryption_key(OTHER_SERVER_SECRET)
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

    def test_word_and_id_not_stored_in_cookie(self) -> None:
        self.client.post("/mfa", data={"passkey": "secret-word"})
        with self.client.session_transaction() as sess:
            cookie: str = str(dict(sess))
            self.assertNotIn("secret-word", cookie)
            self.assertNotIn(_id("secret-word").hex(), cookie)
            self.assertEqual(self.server._mfa_sessions.touch(sess["mfa"]), _id("secret-word"))

    def test_passkey_deleted_with_its_last_session(self) -> None:
        other = self.server._app.test_client()
        self.client.post("/mfa", data={"passkey": WORD})
        other.post("/mfa", data={"passkey": WORD})
        self.assertEqual((self.server._mfa_sessions.passkey_count, self.server._mfa_sessions.session_count), (1, 2))
        self.client.post("/mfa", data={"action": "clear"})
        self.assertEqual((self.server._mfa_sessions.passkey_count, self.server._mfa_sessions.session_count), (1, 1))
        other.post("/mfa", data={"action": "clear"})
        self.assertEqual((self.server._mfa_sessions.passkey_count, self.server._mfa_sessions.session_count), (0, 0))
        # Entering it again creates it again, with the same code.
        self.client.post("/mfa", data={"passkey": WORD})
        self.assertEqual(self.server._mfa_sessions.passkey_count, 1)
        self.assertEqual(self.client.get("/mfa/code").status_code, 200)

    def test_switching_passkey_drops_the_old_one(self) -> None:
        self.client.post("/mfa", data={"passkey": WORD})
        self.client.post("/mfa", data={"passkey": OTHER_WORD})
        self.assertEqual((self.server._mfa_sessions.passkey_count, self.server._mfa_sessions.session_count), (1, 1))

    def test_idle_session_is_dropped(self) -> None:
        now: list[float] = [1000.0]
        self.server._mfa_sessions = MfaSessions(idle_seconds=90, clock=lambda: now[0])
        self.client.post("/mfa", data={"passkey": WORD})
        now[0] += 60
        self.assertEqual(self.client.get("/mfa/code").status_code, 200)  # checks in
        now[0] += 60
        self.assertEqual(self.client.get("/mfa/code").status_code, 200)  # still active
        now[0] += 91
        self.assertEqual(self.server._mfa_sessions.passkey_count, 0)
        self.assertEqual(self.client.get("/mfa/code").status_code, 403)
        self.assertIn('name="passkey"', self.client.get("/mfa").get_data(as_text=True))

    def test_page_has_heartbeat(self) -> None:
        self.client.post("/mfa", data={"passkey": WORD})
        self.assertIn("heartbeatMs = 20 * 1000", self.client.get("/mfa").get_data(as_text=True))

    def test_sessions_survive_hot_reload(self) -> None:
        self.client.post("/mfa", data={"passkey": WORD})
        state: dict = self.server.export_reload_state()
        self.server._mfa_sessions = MfaSessions()  # what a reloaded server starts with
        self.server.import_reload_state(state)
        self.assertEqual(self.server._mfa_sessions.passkey_count, 1)
        self.assertEqual(self.client.get("/mfa/code").status_code, 200)

    def test_use_different_word(self) -> None:
        self.client.post("/mfa", data={"passkey": WORD})
        self.assertEqual(self.client.get("/mfa/code").status_code, 200)
        self.assertEqual(self.client.post("/mfa", data={"action": "clear"}).status_code, 302)
        self.assertEqual(self.client.get("/mfa/code").status_code, 403)
        self.assertIn('name="passkey"', self.client.get("/mfa").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
