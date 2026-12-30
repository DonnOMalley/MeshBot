"""Tests for signing in to the Drive through Pocket ID."""
from __future__ import annotations

import base64
import json
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import requests
from meshtastic import channel_pb2

from web.file_browser import FileBrowser
from web.web_server import WebServer

DRIVE: str = "https://drive.omalleyland.com"
MAIN: str = "https://www.omalleyland.com"
ISSUER: str = "https://id.omalleyland.com"


def _token(claims: dict) -> str:
    body: str = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"header.{body}.signature"


def _reply(body: dict) -> MagicMock:
    reply: MagicMock = MagicMock()
    reply.json.return_value = body
    return reply


class DrivePocketIdTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        data: str = os.path.join(self.dir, "data")
        os.makedirs(data)
        self.config_path: str = os.path.join(self.dir, "meshbot.config")
        self._write_config()
        channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        self.server = WebServer(
            node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=data,
            passphrase="test-passphrase", config_file=self.config_path,
        )
        self.server._files = FileBrowser(self.dir, cache_seconds=0)
        self.client = self.server._app.test_client()
        self.claims: dict = {}
        get: mock._patch = patch("web.pocket_id.requests.get", side_effect=self._get)
        post: mock._patch = patch("web.pocket_id.requests.post", side_effect=self._post)
        get.start()
        self.post: MagicMock = post.start()
        self.addCleanup(patch.stopall)

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _write_config(self, client_id: str = "drive-client") -> None:
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write(
                f"[meshbot]\nbot_name = TestBot\nDriveOidcClientId = {client_id}\nDriveOidcClientSecret = s3cret\n"
            )

    def _get(self, url: str, **kwargs) -> MagicMock:
        return _reply({
            "authorization_endpoint": f"{ISSUER}/authorize",
            "token_endpoint": f"{ISSUER}/token",
            "end_session_endpoint": f"{ISSUER}/api/oidc/end-session",
        })

    def _post(self, url: str, **kwargs) -> MagicMock:
        return _reply({"id_token": _token(self.claims), "access_token": "access"})

    def _start(self) -> dict:
        location: str = self.client.get("/drive/oidc/login", base_url=DRIVE).headers["Location"]
        return {key: value[0] for key, value in parse_qs(urlsplit(location).query).items()}

    def _finish(self, state: str | None = None, **overrides):
        sent: dict = self._start()
        self.claims = {
            "iss": ISSUER, "aud": "drive-client", "sub": "donn", "exp": time.time() + 60,
            "nonce": sent["nonce"], **overrides,
        }
        query: dict = {"code": "abc", "state": sent["state"] if state is None else state}
        return self.client.get("/drive/oidc/callback", base_url=DRIVE, query_string=query)

    def _listing_status(self) -> int:
        return self.client.get("/api/files", base_url=DRIVE).status_code

    def test_login_goes_straight_to_pocket_id(self) -> None:
        reply = self.client.get("/drive/login", base_url=DRIVE)
        self.assertEqual(reply.status_code, 302)
        self.assertTrue(reply.headers["Location"].startswith(f"{ISSUER}/authorize?"))
        self.assertEqual(self.client.get("/drive/login").headers["Location"], f"{MAIN}/drive/login?next=/files")
        start: str = self.client.get("/drive/login", base_url=MAIN).headers["Location"]
        self.assertEqual(parse_qs(urlsplit(start).query)["redirect_uri"], [f"{MAIN}/drive/oidc/callback"])

    def test_signed_in_login_goes_to_the_files(self) -> None:
        self._finish()
        self.assertEqual(self.client.get("/drive/login", base_url=DRIVE).headers["Location"], "/files")

    def test_password_post_is_refused(self) -> None:
        reply = self.client.post("/drive/login", base_url=DRIVE, data={"username": "files", "password": "pw"})
        self.assertEqual(reply.status_code, 405)
        self.assertEqual(self._listing_status(), 403)

    def test_failed_sign_in_offers_another_try_without_redirecting(self) -> None:
        reply = self._finish(state="forged")
        html: str = reply.get_data(as_text=True)
        self.assertEqual(reply.status_code, 401)
        self.assertIn('href="/drive/oidc/login"', html)
        self.assertNotIn('name="password"', html)

    def test_sends_state_nonce_and_pkce(self) -> None:
        sent: dict = self._start()
        self.assertEqual(sent["redirect_uri"], f"{DRIVE}/drive/oidc/callback")
        self.assertEqual(sent["code_challenge_method"], "S256")
        self.assertTrue(sent["state"] and sent["nonce"] and sent["code_challenge"])

    def test_drive_host_header_has_sign_out(self) -> None:
        self._finish()
        html: str = self.client.get("/files", base_url=DRIVE).get_data(as_text=True)
        self.assertIn('href="/drive/logout"', html.split("</header>")[0])

    def test_any_pocket_id_user_gets_in_until_sign_out(self) -> None:
        self.assertEqual(self._listing_status(), 403)
        self.assertEqual(self._finish().headers["Location"], "/files")
        self.assertEqual(self._listing_status(), 200)
        reply = self.client.get("/drive/logout", base_url=DRIVE)
        self.assertTrue(reply.headers["Location"].startswith(f"{ISSUER}/authorize?"))
        self.assertEqual(self._listing_status(), 403)

    def _sign_out(self) -> dict:
        self._finish()
        location: str = self.client.get("/drive/logout", base_url=DRIVE).headers["Location"]
        sent: dict = {key: value[0] for key, value in parse_qs(urlsplit(location).query).items()}
        self.claims["nonce"] = sent["nonce"]
        return sent

    def _callback(self, **query: str):
        return self.client.get("/drive/oidc/callback", base_url=DRIVE, query_string=query)

    def test_sign_out_ends_the_pocket_id_session_and_lands_on_signed_out(self) -> None:
        sent: dict = self._sign_out()
        self.assertEqual(sent["prompt"], "none")
        location: str = self._callback(code="abc", state=sent["state"]).headers["Location"]
        self.assertTrue(location.startswith(f"{ISSUER}/api/oidc/end-session?"))
        query: dict = parse_qs(urlsplit(location).query)
        self.assertEqual(query["id_token_hint"], [_token(self.claims)])
        self.assertEqual(query["client_id"], ["drive-client"])
        self.assertEqual(query["post_logout_redirect_uri"], [f"{DRIVE}/drive/signed-out"])
        self.assertEqual(self._listing_status(), 403)

    def test_sign_out_when_pocket_id_is_already_signed_out_lands_on_signed_out(self) -> None:
        sent: dict = self._sign_out()
        reply = self._callback(error="login_required", state=sent["state"])
        self.assertEqual(reply.headers["Location"], f"{DRIVE}/drive/signed-out")

    def test_a_sign_out_answer_never_signs_in(self) -> None:
        sent: dict = self._sign_out()
        for state in ("forged", sent["state"]):
            reply = self._callback(code="abc", state=state)
            self.assertEqual(self._listing_status(), 403, state)
        self.assertEqual(reply.status_code, 401, "the pending sign-out is used once")

    def test_sign_out_while_pocket_id_is_down_lands_on_signed_out(self) -> None:
        self._finish()
        with patch("web.pocket_id.requests.get", side_effect=requests.ConnectionError("down")):
            reply = self.client.get("/drive/logout", base_url=DRIVE)
        self.assertEqual(reply.headers["Location"], f"{DRIVE}/drive/signed-out")
        self.assertEqual(self._listing_status(), 403)

    def test_sign_out_without_pocket_id_lands_on_signed_out(self) -> None:
        reply = self.client.get("/drive/logout", base_url=DRIVE)
        self.assertEqual(reply.headers["Location"], f"{DRIVE}/drive/signed-out")

    def test_signed_out_page_offers_sign_in(self) -> None:
        reply = self.client.get("/drive/signed-out", base_url=DRIVE)
        self.assertEqual(reply.status_code, 200)
        self.assertIn('href="/drive/login"', reply.get_data(as_text=True))

    def test_signed_out_page_while_signed_in_opens_the_files(self) -> None:
        self._finish()
        reply = self.client.get("/drive/signed-out", base_url=DRIVE)
        self.assertEqual(reply.headers["Location"], "/files")

    def test_untrusted_answers_are_refused(self) -> None:
        bad: list[dict] = [
            {"state": "forged"}, {"nonce": "other"}, {"aud": "other"},
            {"iss": "https://evil.example"}, {"exp": time.time() - 1},
        ]
        for case in bad:
            with self.subTest(case=case):
                self.assertEqual(self._finish(**case).status_code, 401)
                self.assertEqual(self._listing_status(), 403)

    def test_callback_without_a_sign_in_is_refused(self) -> None:
        reply = self.client.get("/drive/oidc/callback", base_url=DRIVE, query_string={"code": "abc", "state": "x"})
        self.assertEqual(reply.status_code, 401)
        self.post.assert_not_called()

    def test_pocket_id_down(self) -> None:
        with patch("web.pocket_id.requests.get", side_effect=requests.ConnectionError("down")):
            for path in ("/drive/oidc/login", "/drive/login"):
                self.assertEqual(self.client.get(path, base_url=DRIVE).status_code, 502, path)

    def test_session_expires(self) -> None:
        self._finish()
        with patch("web.web_server.time.time", return_value=time.time() + 13 * 60 * 60):
            self.assertEqual(self._listing_status(), 403)

    def test_changing_the_client_signs_out(self) -> None:
        self._finish()
        self._write_config(client_id="another-client")
        self.assertEqual(self._listing_status(), 403)


if __name__ == "__main__":
    unittest.main()
