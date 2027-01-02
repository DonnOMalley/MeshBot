"""Tests for signing in to the main site through its own Pocket ID client."""
from __future__ import annotations

import os
import time
import unittest
from urllib.parse import parse_qs, urlsplit

from tests import test_drive_pocket_id as drive
from tests.test_drive_pocket_id import ISSUER

MAIN: str = "https://www.omalleyland.com"


class MeshBotSignInTests(unittest.TestCase):
    """The main site's sign-in, kept apart from the Drive's."""

    setUp = drive.DrivePocketIdTests.setUp
    tearDown = drive.DrivePocketIdTests.tearDown
    _get = drive.DrivePocketIdTests._get
    _post = drive.DrivePocketIdTests._post

    def _write_config(self, client_id: str = "meshbot-client") -> None:
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write(
                "[meshbot]\nbot_name = TestBot\n"
                "DriveOidcClientId = drive-client\nDriveOidcClientSecret = s3cret\n"
                f"MeshBotOidcClientId = {client_id}\nMeshBotOidcClientSecret = other\n"
            )

    def _sign_in(self, next_path: str = "/", audience: str = "meshbot-client", groups: tuple = ("meshbot_admin",)):
        location: str = self.client.get(
            "/oidc/login", base_url=MAIN, query_string={"next": next_path}
        ).headers["Location"]
        sent: dict = {key: value[0] for key, value in parse_qs(urlsplit(location).query).items()}
        self.assertEqual(sent["redirect_uri"], f"{MAIN}/oidc/callback")
        self.assertEqual(sent["client_id"], "meshbot-client")
        self.claims = {"iss": ISSUER, "aud": audience, "name": "Donn", "sub": "donn-id", "exp": time.time() + 60, "nonce": sent["nonce"], "groups": list(groups)}
        self.assertIn("groups", sent["scope"].split())
        return self.client.get("/oidc/callback", base_url=MAIN, query_string={"code": "abc", "state": sent["state"]})

    def _header(self) -> str:
        return self.client.get("/", base_url=MAIN).get_data(as_text=True).split("</header>")[0]

    def test_main_page_offers_sign_in(self) -> None:
        self.assertIn('href="/oidc/login?next=/"', self._header())
        self.assertNotIn("logout", self._header())

    def test_signing_in_returns_to_the_page(self) -> None:
        self.assertEqual(self._sign_in("/events", groups=("selbtoria",)).headers["Location"], "/events")
        header: str = self._header()
        self.assertIn(">Donn</span>", header)
        self.assertIn('href="/oidc/logout"', header)
        self.assertNotIn("/oidc/login", header)

    def test_profile_after_signing_in(self) -> None:
        self._sign_in("/profile", groups=("selbtoria",))
        html: str = self.client.get("/profile", base_url=MAIN).get_data(as_text=True)
        self.assertIn('<h2 class="profile-name">Donn</h2>', html)
        self.assertIn("<td>Donn</td>", html)
        self.assertIn("<li>selbtoria</li>", html)
        self.assertIn('class="profile-manage"', html)

    def test_profile_needs_a_sign_in(self) -> None:
        reply = self.client.get("/profile", base_url=MAIN)
        self.assertEqual(reply.headers["Location"], "/oidc/login?next=/profile")

    def test_sign_in_keeps_the_user_id(self) -> None:
        self._sign_in(groups=("selbtoria",))
        with self.client.session_transaction(base_url=MAIN) as stored:
            self.assertEqual(stored[self.server._meshbot_app.session_key]["subject"], "donn-id")

    def test_sign_out(self) -> None:
        self._sign_in()
        reply = self.client.get("/oidc/logout", base_url=MAIN)
        sent: dict = parse_qs(urlsplit(reply.headers["Location"]).query)
        self.assertEqual(sent["prompt"], ["none"])
        self.assertEqual(sent["redirect_uri"], [f"{MAIN}/oidc/callback"])
        self.assertIn("/oidc/login", self._header())

    def test_never_returns_to_another_site(self) -> None:
        self.assertEqual(self._sign_in("//evil.example").headers["Location"], "/")

    def _assert_limited(self) -> None:
        for path in ("/api/chat-channels", "/api/history/primary"):
            self.assertEqual(self.client.get(path, base_url=MAIN).status_code, 403, path)
        for path in ("/", "/joy", "/history", "/survival", "/api/joy"):
            self.assertEqual(self.client.get(path, base_url=MAIN).status_code, 200, path)
        for path in ("/events", "/mesh", "/nodes", "/map", "/chat", "/about", "/settings", "/dm", "/admin", "/files"):
            reply = self.client.get(path, base_url=MAIN)
            self.assertEqual((reply.status_code, reply.headers.get("Location")), (302, "/"), path)
        for path in ("/api/nodes", "/api/events", "/api/events/upcoming", "/api/channels", "/api/readme"):
            self.assertEqual(self.client.get(path, base_url=MAIN).status_code, 403, path)
        self.assertEqual(self.client.post("/api/dm", base_url=MAIN, json={}).status_code, 403)
        page: str = self.client.get("/", base_url=MAIN).get_data(as_text=True)
        for hidden in ('href="/events"', 'href="/mesh"', 'href="/chat"', 'href="/about"', "Administration", "O'MalleyLand <span", 'id="dash-events"', 'id="dash-now-banner"'):
            self.assertNotIn(hidden, page)
        for shown in ('href="/joy"', 'href="/history"', 'href="/survival"', 'id="dash-joy"', 'id="dash-history"'):
            self.assertIn(shown, page)
        self.assertNotIn('id="dash-chat"', page)
        self.assertNotIn("fetchChannels();", page)
        self.assertIn('id="dash-survival"', page)
        self.assertNotIn('id="joy-past-events"', self.client.get("/joy", base_url=MAIN).get_data(as_text=True))

    def test_signed_out_gets_the_limited_view(self) -> None:
        self._assert_limited()

    def test_a_lost_secret_file_keeps_the_limited_view(self) -> None:
        with open(self.config_path, "a", encoding="utf-8") as f:
            f.write("MeshBotOidcClientSecretFile = gone\n")
        self._assert_limited()

    def test_a_damaged_config_keeps_the_limited_view(self) -> None:
        """Typos, lost lines and a missing file must not open the site to everyone."""
        self._assert_limited()
        for body in ("[meshbot]\nbot_name = a\nbot_name = b\n", "bot_name = a\n", "",
                     "[meshbot]\nbot_name = a\n", None):
            with self.subTest(body=body):
                if body is None:
                    os.remove(self.config_path)
                else:
                    with open(self.config_path, "w", encoding="utf-8") as f:
                        f.write(body)
                self._assert_limited()

    def test_a_reload_keeps_sign_in_on(self) -> None:
        state: dict = self.server.export_reload_state()
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write("[meshbot]\nbot_name = a\n")
        self.server._sign_in_was_on = False  # what a reloaded server starts with here
        self.server.import_reload_state(state)
        self._assert_limited()

    def test_sign_in_is_noted_at_startup(self) -> None:
        """Lines lost before the first request must not open the site."""
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write("[meshbot]\nbot_name = a\n")
        self._assert_limited()

    def test_a_blank_client_id_turns_sign_in_off(self) -> None:
        """The documented way back in when Pocket ID is down."""
        self._assert_limited()
        self._write_config(client_id="")
        self.assertFalse(self.server._sso_enabled())

    def test_meshbot_group_gets_the_limited_view(self) -> None:
        self._sign_in(groups=("meshbot",))
        self._assert_limited()

    def test_full_access_group_sees_everything(self) -> None:
        self._sign_in(groups=("meshbot", "meshbot_admin"))
        for path in ("/events", "/mesh", "/nodes", "/dm", "/about", "/admin",
                     "/api/events/upcoming", "/api/chat-channels", "/api/history/primary"):
            self.assertEqual(self.client.get(path, base_url=MAIN).status_code, 200, path)
        page: str = self.client.get("/", base_url=MAIN).get_data(as_text=True)
        for shown in ('href="/events"', 'href="/mesh"', 'id="dash-events"', 'id="dash-chat"'):
            self.assertIn(shown, page)
        self.assertNotIn("O'MalleyLand <span", page)

    def test_selbtoria_group_opens_mesh_and_events(self) -> None:
        self._sign_in(groups=("Selbtoria",))
        for path in ("/events", "/mesh", "/nodes", "/map", "/chat", "/settings", "/dm",
                     "/api/events/upcoming", "/api/chat-channels", "/api/history/primary"):
            self.assertEqual(self.client.get(path, base_url=MAIN).status_code, 200, path)
        page: str = self.client.get("/", base_url=MAIN).get_data(as_text=True)
        for shown in ('href="/events"', 'href="/mesh"', 'id="dash-events"', 'id="dash-chat"'):
            self.assertIn(shown, page)
        self.assertIn('id="joy-past-events"', self.client.get("/joy", base_url=MAIN).get_data(as_text=True))
        for path in ("/about", "/admin"):
            self.assertEqual(self.client.get(path, base_url=MAIN).status_code, 302, path)

    def test_signing_out_ends_selbtoria_access(self) -> None:
        self._sign_in(groups=("selbtoria",))
        self.client.get("/oidc/logout", base_url=MAIN)
        self._assert_limited()

    def test_signing_out_ends_full_access(self) -> None:
        self._sign_in()
        self.client.get("/oidc/logout", base_url=MAIN)
        self._assert_limited()

    def test_everything_is_open_until_the_client_is_set_up(self) -> None:
        self._write_config(client_id="")
        self.assertEqual(self.client.get("/events", base_url=MAIN).status_code, 200)

    def test_primary_and_locked_bot_channel_only(self) -> None:
        self.server._channel_name = "Test"  # a secondary channel, as the bot's is
        self._sign_in(groups=("selbtoria",))
        channels: list = self.client.get("/api/chat-channels", base_url=MAIN).get_json()
        self.assertEqual([(c["key"], c.get("locked", False)) for c in channels], [("primary", False), ("Test", True)])
        self.assertEqual(self.client.get("/api/history/Test", base_url=MAIN).status_code, 403)

    def test_omalley_land_menu_is_only_for_its_group(self) -> None:
        menu: str = "O'MalleyLand <span"
        for groups, shown in (
            (("omalleyland",), True), (("meshbot", "omalleyland"), True), (("meshbot_admin", "omalleyland"), True),
            (("meshbot",), False), (("meshbot_admin",), False), ((), False),
        ):
            self._sign_in(groups=groups)
            page: str = self.client.get("/", base_url=MAIN).get_data(as_text=True)
            self.assertEqual(menu in page, shown, groups)
            self.assertEqual("photos.omalleyland.com" in page, shown, groups)

    def test_admin_links_in_the_omalley_land_menu(self) -> None:
        links: tuple[str, ...] = ('href="/musings"', 'target="pocketIdAdmin"')
        for groups, shown in ((("meshbot_admin", "omalleyland"), True), (("omalleyland",), False)):
            self._sign_in(groups=groups)
            page: str = self.client.get("/", base_url=MAIN).get_data(as_text=True)
            menu: str = page.split("O'MalleyLand <span", 1)[1]
            drive_menu, _, rest = menu.partition("Administration <span")
            for link in links:
                self.assertEqual(link in drive_menu, shown, (groups, link))
                self.assertNotIn(link, rest, (groups, link))

    def test_signing_out_hides_the_omalley_land_menu(self) -> None:
        self._sign_in(groups=("omalleyland",))
        self.client.get("/oidc/logout", base_url=MAIN)
        self.assertNotIn("O'MalleyLand <span", self.client.get("/", base_url=MAIN).get_data(as_text=True))

    def test_admin_group_opens_administration(self) -> None:
        self._sign_in(groups=("meshbot_admin", "omalleyland"))
        for path in ("/admin", "/console", "/claude", "/storage"):
            self.assertEqual(self.client.get(path, base_url=MAIN).status_code, 200, path)
        page: str = self.client.get("/", base_url=MAIN).get_data(as_text=True)
        self.assertIn('href="/console"', page)
        self.assertIn(f'href="{ISSUER}" target="pocketIdAdmin"', page)
        self.assertIn('src="/images/pocket-id%20icon.png"', page)
        with self.client.get("/images/pocket-id%20icon.png", base_url=MAIN) as icon:
            self.assertEqual(icon.mimetype, "image/png")

    def test_other_groups_do_not_open_administration(self) -> None:
        self._sign_in(groups=("meshbot",))
        self.assertEqual(self.client.get("/console", base_url=MAIN).status_code, 302)
        self.assertEqual(self.client.get("/api/console", base_url=MAIN).status_code, 403)
        self.assertNotIn("Administration", self.client.get("/", base_url=MAIN).get_data(as_text=True))

    def test_the_admin_password_is_ignored(self) -> None:
        with open(self.config_path, "a", encoding="utf-8") as f:
            f.write("AdminUsername = boss\nAdminPassword = hunter2\n")
        reply = self.client.post("/admin/login", base_url=MAIN, data={"username": "boss", "password": "hunter2"})
        self.assertEqual(reply.headers["Location"], "/oidc/login?next=/admin")
        self._assert_limited()

    def test_an_earlier_password_session_stops_working(self) -> None:
        self._write_config(client_id="")
        with open(self.config_path, "a", encoding="utf-8") as f:
            f.write("AdminUsername = boss\nAdminPassword = hunter2\n")
        self.client.post("/admin/login", base_url=MAIN, data={"username": "boss", "password": "hunter2"})
        self.assertEqual(self.client.get("/console", base_url=MAIN).status_code, 200)
        self._write_config()
        self.assertEqual(self.client.get("/console", base_url=MAIN).status_code, 302)

    def test_administration_sign_out_ends_the_pocket_id_sign_in(self) -> None:
        self._sign_in()
        reply = self.client.get("/admin/logout", base_url=MAIN)
        self.assertEqual(reply.headers["Location"], "/oidc/logout")

    def test_a_token_for_the_drive_client_is_refused(self) -> None:
        self.assertEqual(self._sign_in(audience="drive-client").status_code, 401)
        self.assertIn("/oidc/login", self._header())

    def test_no_button_until_the_client_is_set_up(self) -> None:
        self._write_config(client_id="")
        self.assertNotIn("/oidc/login", self._header())
        self.assertEqual(self.client.get("/oidc/login", base_url=MAIN).headers["Location"], "/")

    def test_other_host_names_sign_in_on_the_main_site(self) -> None:
        for base in ("https://mesh.omalleyland.com", "http://localhost"):
            reply = self.client.get("/oidc/login?next=/events", base_url=base)
            self.assertEqual(reply.headers["Location"], f"{MAIN}/oidc/login?next=/events")
