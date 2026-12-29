"""Tests for signing in to the main site through its own Pocket ID client."""
from __future__ import annotations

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

    def _sign_in(self, next_path: str = "/", audience: str = "meshbot-client"):
        location: str = self.client.get(
            "/oidc/login", base_url=MAIN, query_string={"next": next_path}
        ).headers["Location"]
        sent: dict = {key: value[0] for key, value in parse_qs(urlsplit(location).query).items()}
        self.assertEqual(sent["redirect_uri"], f"{MAIN}/oidc/callback")
        self.assertEqual(sent["client_id"], "meshbot-client")
        self.claims = {"iss": ISSUER, "aud": audience, "name": "Donn", "exp": time.time() + 60, "nonce": sent["nonce"]}
        return self.client.get("/oidc/callback", base_url=MAIN, query_string={"code": "abc", "state": sent["state"]})

    def _header(self) -> str:
        return self.client.get("/", base_url=MAIN).get_data(as_text=True).split("</header>")[0]

    def test_main_page_offers_sign_in(self) -> None:
        self.assertIn('href="/oidc/login?next=/"', self._header())
        self.assertNotIn("logout", self._header())

    def test_signing_in_returns_to_the_page(self) -> None:
        self.assertEqual(self._sign_in("/events").headers["Location"], "/events")
        header: str = self._header()
        self.assertIn(">Donn</span>", header)
        self.assertIn('href="/oidc/logout"', header)
        self.assertNotIn("/oidc/login", header)

    def test_sign_out(self) -> None:
        self._sign_in()
        reply = self.client.get("/oidc/logout", base_url=MAIN)
        self.assertEqual(reply.headers["Location"], f"{ISSUER}/logout")
        self.assertIn("/oidc/login", self._header())

    def test_never_returns_to_another_site(self) -> None:
        self.assertEqual(self._sign_in("//evil.example").headers["Location"], "/")

    def test_opens_neither_administration_nor_the_drive(self) -> None:
        self._sign_in()
        self.assertEqual(self.client.get("/admin", base_url=MAIN).status_code, 302)
        self.assertEqual(self.client.get("/api/files", base_url=MAIN).status_code, 403)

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
