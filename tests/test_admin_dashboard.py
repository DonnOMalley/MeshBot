"""Tests for the admin dashboard (/admin), its Pi-hole API, and landing there after sign-in."""
from __future__ import annotations

import os
import re
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import requests
from meshtastic import channel_pb2

import web.web_server as web_server_module  # first: it reloads web.pihole_client on import
from web.web_server import WebServer
from web.pihole_client import PiholeClient
from tests.test_files import _member_sign_in

USERNAME: str = "donn"
PASSWORD: str = "admin only"
API: str = "http://pihole.test/api"
SUMMARY: dict = {
    "queries": {"total": 1000, "blocked": 125, "percent_blocked": 12.5, "unique_domains": 300},
    "clients": {"active": 4, "total": 9},
    "gravity": {"domains_being_blocked": 150000, "last_update": 1764979200},
}


def _reply(status: int, body: object) -> MagicMock:
    reply: MagicMock = MagicMock()
    reply.status_code = status
    reply.json.return_value = body
    if status >= 400:
        reply.raise_for_status.side_effect = requests.HTTPError(str(status))
    return reply


def _fake_get(sid_needed: str | None = None):
    """A requests.get stand-in; when *sid_needed* is set it answers 401 without that session ID."""
    def get(url: str, headers: dict | None = None, timeout: float = 0) -> MagicMock:
        result: MagicMock
        if sid_needed is not None and (headers or {}).get("X-FTL-SID") != sid_needed:
            result = _reply(401, {"error": {"key": "unauthorized"}})
        elif url.endswith("/stats/summary"):
            result = _reply(200, SUMMARY)
        else:
            result = _reply(200, {"blocking": "enabled", "timer": None})
        return result
    return get


class PiholeClientTests(unittest.TestCase):
    def test_admin_url(self) -> None:
        self.assertEqual(PiholeClient.admin_url("http://pi.hole/api"), "http://pi.hole/admin")
        self.assertEqual(PiholeClient.admin_url(" https://ph.example.com:8443/api/ "), "https://ph.example.com:8443/admin")
        self.assertEqual(PiholeClient.admin_url("http://10.0.0.2"), "http://10.0.0.2/admin")
        self.assertIsNone(PiholeClient.admin_url(""))

    def test_not_set(self) -> None:
        result: dict = PiholeClient().overview("  ", None)
        self.assertFalse(result["configured"])
        self.assertFalse(result["ok"])
        self.assertIn("PIHOLE_API_URL", result["error"])

    def test_summary_without_password(self) -> None:
        with patch("web.pihole_client.requests.get", side_effect=_fake_get()) as get:
            result: dict = PiholeClient().overview(API + "/", None)
        self.assertTrue(result["ok"])
        self.assertEqual(result["blocking"], "enabled")
        self.assertEqual((result["queries"], result["blocked"], result["clients_active"]), (1000, 125, 4))
        self.assertEqual(result["domains_blocked"], 150000)
        self.assertTrue(result["gravity_updated"].startswith("2025-12-06"))
        self.assertEqual(get.call_args_list[0].args[0], API + "/stats/summary")

    def test_password_login_and_reuse(self) -> None:
        client: PiholeClient = PiholeClient(cache_seconds=0)
        login: MagicMock = MagicMock(return_value=_reply(200, {"session": {"valid": True, "sid": "abc"}}))
        with patch("web.pihole_client.requests.get", side_effect=_fake_get("abc")), \
                patch("web.pihole_client.requests.post", login):
            self.assertTrue(client.overview(API, "secret")["ok"])
            self.assertTrue(client.overview(API, "secret")["ok"])
        login.assert_called_once()
        self.assertEqual(login.call_args.kwargs["json"], {"password": "secret"})

    def test_password_needed_or_wrong(self) -> None:
        with patch("web.pihole_client.requests.get", side_effect=_fake_get("abc")):
            self.assertIn("PiholePassword", PiholeClient().overview(API, None)["error"])
            with patch("web.pihole_client.requests.post", return_value=_reply(401, {"session": {"valid": False, "sid": None}})):
                self.assertIn("did not accept", PiholeClient().overview(API, "wrong")["error"])

    def test_unreachable(self) -> None:
        with patch("web.pihole_client.requests.get", side_effect=requests.ConnectionError("down")):
            result: dict = PiholeClient().overview(API, None)
        self.assertTrue(result["configured"])
        self.assertFalse(result["ok"])
        self.assertIn("Could not reach", result["error"])

    def test_cached(self) -> None:
        client: PiholeClient = PiholeClient(cache_seconds=60)
        with patch("web.pihole_client.requests.get", side_effect=_fake_get()) as get:
            client.overview(API, None)
            client.overview(API, None)
        self.assertEqual(get.call_count, 2)  # one summary + one blocking, then served from cache


class AdminDashboardPageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        config_path: str = os.path.join(self.dir, "meshbot.config")
        with open(config_path, "w", encoding="utf-8") as f:
            f.write(f"[meshbot]\nbot_name = TestBot\nAdminUsername = {USERNAME}\nAdminPassword = {PASSWORD}\nPiholeEnabled = yes\n"
                    "DriveOidcClientId = drive-client\nDriveOidcClientSecret = s3cret\n")
        self.config_path: str = config_path
        channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        self.server = WebServer(
            node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=self.dir,
            passphrase="test-passphrase", config_file=config_path,
        )
        self.client = self.server._app.test_client()

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _sign_in(self, next_path: str | None = None):
        data: dict[str, str] = {"username": USERNAME, "password": PASSWORD}
        if next_path is not None:
            data["next"] = next_path
        return self.client.post("/admin/login", data=data)

    def _sign_in_as_member(self) -> None:
        """An admin who is also in the O'Malley Land group, so that menu shows."""
        _member_sign_in(self.server, self.client, self.config_path, full_access=True)

    def test_signed_out(self) -> None:
        res = self.client.get("/admin")
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers["Location"].endswith("/admin/login?next=/admin"))
        res = self.client.get("/api/pihole")
        self.assertEqual(res.status_code, 403)
        self.assertTrue(res.get_json()["auth_required"])

    def test_sign_in_lands_on_dashboard(self) -> None:
        # The Administration menu link carries no "next", so signing in opens the dashboard.
        self.assertIn('href="/admin/login"', self.client.get("/").get_data(as_text=True))
        res = self._sign_in()
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res.headers["Location"], "/admin")
        # Already signed in: the sign-in page goes straight to the dashboard too.
        self.assertEqual(self.client.get("/admin/login").headers["Location"], "/admin")

    def test_dashboard_page_and_menu(self) -> None:
        self._sign_in_as_member()
        html: str = self.client.get("/admin").get_data(as_text=True)
        for needle in ('src="/static/admin.js"', 'href="/claude"', 'href="/storage"', 'target="piholeAdmin"'):
            self.assertIn(needle, html)
        # Dashboard is the first item in the Administration menu.
        menu: str = html[html.index("Administration"):]
        menu = menu[menu.index('role="menu"'):]
        self.assertLess(menu.index('href="/admin"'), menu.index('href="/console"'))
        # The menu's Pi-hole link and the panel are both made from PIHOLE_API_URL.
        with patch.object(web_server_module, "PIHOLE_API_URL", "http://other.example/api/"):
            html = self.client.get("/admin").get_data(as_text=True)
        self.assertEqual(html.count('href="http://other.example/admin"'), 2)
        self.assertNotIn("pi.hole", html)

    def _set_pihole_enabled(self, value: str) -> None:
        with open(self.config_path, encoding="utf-8") as f:
            text: str = re.sub(r"(?m)^PiholeEnabled = .*$", f"PiholeEnabled = {value}", f.read())
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_pihole_flag_off_hides_it(self) -> None:
        self._sign_in_as_member()
        for value in ("no", "0", "false", ""):
            self._set_pihole_enabled(value)
            html: str = self.client.get("/admin").get_data(as_text=True)
            self.assertNotIn("Pi-Hole Admin", html, value)
            self.assertNotIn('id="ad-pihole"', html, value)
            res = self.client.get("/api/pihole")
            self.assertEqual(res.status_code, 404, value)
            self.assertIn("PiholeEnabled", res.get_json()["error"])
            self._set_pihole_enabled("yes")
        for value in ("1", "true", "on", "YES"):
            self._set_pihole_enabled(value)
            self.assertIn("Pi-Hole Admin", self.client.get("/").get_data(as_text=True), value)
            self._set_pihole_enabled("yes")

    def test_pihole_no_url_hides_it(self) -> None:
        self._sign_in_as_member()
        with patch.object(web_server_module, "PIHOLE_API_URL", ""):
            html: str = self.client.get("/admin").get_data(as_text=True)
        self.assertNotIn("Pi-Hole Admin", html)
        self.assertNotIn('id="ad-pihole"', html)

    def test_api_pihole(self) -> None:
        self._sign_in()
        with patch.object(web_server_module, "PIHOLE_API_URL", ""):
            res = self.client.get("/api/pihole")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get("Cache-Control"), "no-store")
        self.assertFalse(res.get_json()["configured"])
        with patch.object(web_server_module, "PIHOLE_API_URL", API), \
                patch("web.pihole_client.requests.get", side_effect=_fake_get()):
            body: dict = self.client.get("/api/pihole").get_json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["blocked"], 125)


if __name__ == "__main__":
    unittest.main()
