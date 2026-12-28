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
        self.userinfo: dict = {}
        get: mock._patch = patch("web.pocket_id.requests.get", side_effect=self._get)
        post: mock._patch = patch("web.pocket_id.requests.post", side_effect=self._post)
        get.start()
        self.post: MagicMock = post.start()
        self.addCleanup(patch.stopall)

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _write_config(self, client_id: str = "drive-client", password: str = "") -> None:
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write(
                f"[meshbot]\nbot_name = TestBot\nFileAccessUsername = {'files' if password else ''}\n"
                f"FileAccessPassword = {password}\nDriveOidcClientId = {client_id}\nDriveOidcClientSecret = s3cret\n"
            )

    def _get(self, url: str, **kwargs) -> MagicMock:
        if url.endswith("/userinfo"):
            return _reply(self.userinfo)
        return _reply({
            "authorization_endpoint": f"{ISSUER}/authorize",
            "token_endpoint": f"{ISSUER}/token",
            "userinfo_endpoint": f"{ISSUER}/userinfo",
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
            "nonce": sent["nonce"], "groups": ["drive"], **overrides,
        }
        query: dict = {"code": "abc", "state": sent["state"] if state is None else state}
        return self.client.get("/drive/oidc/callback", base_url=DRIVE, query_string=query)

    def _listing_status(self) -> int:
        return self.client.get("/api/files", base_url=DRIVE).status_code

    def test_button_only_on_the_drive_host(self) -> None:
        self._write_config(password="pw")
        self.assertIn("Sign in with Pocket ID", self.client.get("/drive/login", base_url=DRIVE).get_data(as_text=True))
        self.assertNotIn("Sign in with Pocket ID", self.client.get("/drive/login").get_data(as_text=True))

    def test_pocket_id_alone_hides_the_password_form(self) -> None:
        html: str = self.client.get("/drive/login", base_url=DRIVE).get_data(as_text=True)
        self.assertIn("Sign in with Pocket ID", html)
        self.assertNotIn('name="password"', html)
        self.assertEqual(self.client.get("/drive/login").headers["Location"], f"{DRIVE}/files")

    def test_sends_state_nonce_and_pkce(self) -> None:
        sent: dict = self._start()
        self.assertEqual(sent["redirect_uri"], f"{DRIVE}/drive/oidc/callback")
        self.assertEqual(sent["code_challenge_method"], "S256")
        self.assertIn("groups", sent["scope"])
        self.assertTrue(sent["state"] and sent["nonce"] and sent["code_challenge"])

    def test_group_member_gets_in_until_sign_out(self) -> None:
        self.assertEqual(self._listing_status(), 403)
        self.assertEqual(self._finish().headers["Location"], "/files")
        self.assertEqual(self._listing_status(), 200)
        self.client.get("/drive/logout", base_url=DRIVE)
        self.assertEqual(self._listing_status(), 403)

    def test_groups_from_userinfo(self) -> None:
        self.userinfo = {"sub": "donn", "groups": ["drive"]}
        sent: dict = self._start()
        self.claims = {"iss": ISSUER, "aud": ["drive-client"], "sub": "donn", "exp": time.time() + 60, "nonce": sent["nonce"]}
        self.client.get("/drive/oidc/callback", base_url=DRIVE, query_string={"code": "abc", "state": sent["state"]})
        self.assertEqual(self._listing_status(), 200)

    def test_outside_the_group_is_refused(self) -> None:
        self.assertEqual(self._finish(groups=["family"]).status_code, 403)
        self.assertEqual(self._listing_status(), 403)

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
            self.assertEqual(self.client.get("/drive/oidc/login", base_url=DRIVE).status_code, 502)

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
