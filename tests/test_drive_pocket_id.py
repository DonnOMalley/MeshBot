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

from common.constants import _DRIVE_HOME_ERR_ROOT, _FILES_ERR_DELETE_ADMIN, _FILES_ERR_EDIT_ADMIN
from web.drive_homes import DriveHomes
from web.file_browser import FileBrowser
from web.file_manager import FileManager
from web.video_copies import VideoCopies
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
        # The admin's manager too: left alone it would change the real Drive.
        self.server._file_manager = FileManager(
            self.server._files, os.path.join(data, "trash"), os.path.join(data, "uploads")
        )
        self.server._drive_homes = DriveHomes(
            self.server._files, os.path.join(data, "trash"), os.path.join(data, "uploads")
        )
        self.client = self.server._app.test_client()
        self.claims: dict = {}
        self.directory: list[dict] | None = None
        get: mock._patch = patch("web.pocket_id.requests.get", side_effect=self._get)
        post: mock._patch = patch("web.pocket_id.requests.post", side_effect=self._post)
        get.start()
        self.post: MagicMock = post.start()
        self.addCleanup(patch.stopall)

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _write_config(self, client_id: str = "drive-client", api_key: str = "") -> None:
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write(
                f"[meshbot]\nbot_name = TestBot\nDriveOidcClientId = {client_id}\nDriveOidcClientSecret = s3cret\n"
                f"PocketIdApiKey = {api_key}\n"
            )

    def _get(self, url: str, **kwargs) -> MagicMock:
        if url == f"{ISSUER}/api/admin/users":
            if self.directory is None:
                raise requests.ConnectionError("down")
            return _reply({
                "data": self.directory,
                "pagination": {"totalPages": 1, "totalItems": len(self.directory)},
            })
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
            "iss": ISSUER, "aud": "drive-client", "sub": "donn", "preferred_username": "donn", "drive_home": "donn", "exp": time.time() + 60,
            "nonce": sent["nonce"], **overrides,
        }
        query: dict = {"code": "abc", "state": sent["state"] if state is None else state}
        return self.client.get("/drive/oidc/callback", base_url=DRIVE, query_string=query)

    def _listing_status(self) -> int:
        return self.client.get("/api/files", base_url=DRIVE).status_code

    def _other_users_file(self) -> None:
        os.makedirs(os.path.join(self.dir, "bob"))
        with open(os.path.join(self.dir, "bob", "secret.txt"), "w", encoding="utf-8") as f:
            f.write("bob")

    def _write(self, url: str, body: dict):
        return self.client.post(url, base_url=DRIVE, json=body, headers={"X-MeshBot-Files": "1"})

    def test_user_is_kept_to_their_home_folder(self) -> None:
        self._other_users_file()
        self._finish()
        self.assertEqual(self.client.get("/api/files", base_url=DRIVE).get_json()["entries"], [])
        for url in (
            "/api/files?path=../bob", "/api/files/download?path=../bob/secret.txt",
            "/api/files/download?path=bob/secret.txt", "/api/files/zip?path=../bob",
        ):
            self.assertEqual(self.client.get(url, base_url=DRIVE).status_code, 404, url)
        found: dict = self.client.get("/api/files/search?q=secret", base_url=DRIVE).get_json()
        self.assertEqual(found["total"], 0)
        self.assertNotEqual(self._write("/api/files/delete", {"path": "../bob/secret.txt"}).status_code, 200)
        self.assertEqual(self._write("/api/files/folder", {"path": "", "name": "mine"}).status_code, 200)
        self.assertTrue(os.path.isdir(os.path.join(self.dir, "donn", "mine")))
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "bob", "secret.txt")))

    def test_user_can_rename_but_not_edit_or_delete(self) -> None:
        self._finish()
        self.assertEqual(self._write("/api/files/folder", {"path": "", "name": "mine"}).status_code, 200)
        self.assertEqual(self._write("/api/files/rename", {"path": "mine", "name": "kept"}).status_code, 200)
        refused = self._write("/api/files/delete", {"path": "kept"})
        self.assertEqual(refused.status_code, 403)
        self.assertEqual(refused.get_json()["error"], _FILES_ERR_DELETE_ADMIN)
        self.assertTrue(os.path.isdir(os.path.join(self.dir, "donn", "kept")))
        note: str = os.path.join(self.dir, "donn", "note.md")
        with open(note, "w", encoding="utf-8") as f:
            f.write("before")
        saved = self._write("/api/files/save", {"path": "note.md", "text": ""})
        self.assertEqual(saved.status_code, 403)
        self.assertEqual(saved.get_json()["error"], _FILES_ERR_EDIT_ADMIN)
        with open(note, encoding="utf-8") as f:
            self.assertEqual(f.read(), "before")
        self.assertIn('data-can-change=""', self.client.get("/files", base_url=DRIVE).get_data(as_text=True))

    def test_admin_can_delete(self) -> None:
        self._finish(groups=["meshbot_admin"])
        self.assertEqual(self._write("/api/files/folder", {"path": "", "name": "old"}).status_code, 200)
        self.assertIn('data-can-change="1"', self.client.get("/files", base_url=DRIVE).get_data(as_text=True))
        self.assertEqual(self._write("/api/files/markdown", {"path": "", "name": "note"}).status_code, 200)
        self.assertEqual(self._write("/api/files/save", {"path": "note.md", "text": "hi"}).status_code, 200)
        self.assertEqual(self._write("/api/files/delete", {"path": "old"}).status_code, 200)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "old")))

    def test_user_cannot_play_videos_outside_their_home_folder(self) -> None:
        copies: VideoCopies = VideoCopies(os.path.join(self.dir, ".files-playable"))
        self.server._videos = copies
        for folder in ("donn", "bob", "musings"):
            os.makedirs(os.path.join(self.dir, folder))
            source: str = os.path.join(self.dir, folder, "video.mp4")
            with open(source, "wb") as f:
                f.write(folder.encode())
            os.makedirs(copies.folder, exist_ok=True)
            with open(copies.copy_path(copies.key(source)), "wb") as f:
                f.write(b"converted copy")
        self._finish()
        for route in ("/api/files/video", "/api/files/video/play"):
            with self.client.get(f"{route}?path=video.mp4", base_url=DRIVE) as reply:
                self.assertEqual(reply.status_code, 200, route)
            for path in ("../bob/video.mp4", "bob/video.mp4", "../musings/video.mp4", "musings/video.mp4"):
                self.assertEqual(
                    self.client.get(f"{route}?path={path}", base_url=DRIVE).status_code, 404, f"{route} {path}"
                )

    def test_admin_group_sees_everything_and_changes_homes(self) -> None:
        self._other_users_file()
        self._finish()
        self.assertEqual(self.client.get("/drive/admin", base_url=DRIVE).headers["Location"], "/files")
        body: dict = {"subject": "donn", "home": "bob"}
        headers: dict = {"X-MeshBot-Files": "1"}
        self.assertEqual(self.client.post("/drive/admin/home", base_url=DRIVE, json=body).status_code, 404)
        with self.client.session_transaction(base_url=DRIVE) as stored:
            stored["pocket_id"] = {**stored["pocket_id"], "full_access": True}
        listing: dict = self.client.get("/api/files", base_url=DRIVE).get_json()
        self.assertIn("bob", [entry["name"] for entry in listing["entries"]])
        with self.client.session_transaction(base_url=DRIVE) as stored:
            admin: dict = dict(stored["pocket_id"])
        with self.client.session_transaction(base_url=MAIN) as stored:
            stored["pocket_id"] = admin
        page: str = self.client.get("/drive/admin", base_url=MAIN).get_data(as_text=True)
        self.assertIn('data-subject="donn"', page)
        self.assertIn(f'data-root-error="{_DRIVE_HOME_ERR_ROOT}"', page)
        for home, status in (("", 400), ("..", 400), ("musings", 400), ("nobody", 400), ("bob", 200)):
            reply = self.client.post(
                "/drive/admin/home", base_url=MAIN, json={**body, "home": home}, headers=headers
            )
            self.assertEqual(reply.status_code, status, home)
        self.assertEqual(self.client.post("/drive/admin/home", base_url=MAIN, json=body).status_code, 403)
        self.assertEqual(self.server._drive_users.user("donn")["home"], "bob")

    def test_removed_admin_cannot_use_a_whole_drive_home(self) -> None:
        self._other_users_file()
        self._finish(groups=["meshbot_admin"])
        self.server._drive_users.set_home("donn", "/")
        self._finish()
        self.assertEqual(self._listing_status(), 403)

    def test_only_inactive_users_can_be_removed(self) -> None:
        self._finish()
        self._finish(sub="gone", preferred_username="gone", drive_home="gone")
        self._write_config(api_key="key")
        self.directory = [{"id": "donn", "disabled": False, "userGroups": [{"name": "drive"}]}]
        headers: dict = {"X-MeshBot-Files": "1"}
        with self.client.session_transaction(base_url=MAIN) as stored:
            stored["files_admin"] = True
        with patch.object(self.server, "_may_see_musings", return_value=True):
            page: str = self.client.get("/drive/admin", base_url=MAIN).get_data(as_text=True)
            self.assertEqual(page.count("Inactive: not in Pocket ID"), 1)
            self.assertEqual(page.count('class="da-remove btn-danger"'), 1)

            def remove(subject: str):
                return self.client.post(
                    "/drive/admin/remove", base_url=MAIN, json={"subject": subject}, headers=headers
                )

            self.assertEqual(remove("donn").status_code, 409)
            self.assertEqual(self.client.post(
                "/drive/admin/remove", base_url=MAIN, json={"subject": "gone"}
            ).status_code, 403)
            self.directory = None  # Pocket ID can't be read
            self.assertEqual(remove("gone").status_code, 503)
            self.assertIsNotNone(self.server._drive_users.user("gone"))
            self.directory = [{"id": "donn", "disabled": False, "userGroups": [{"name": "drive"}]}]
            self.assertEqual(remove("gone").status_code, 200)
            self.assertIsNone(self.server._drive_users.user("gone"))
            self.assertTrue(os.path.isdir(os.path.join(self.dir, "gone")))
            self.assertEqual(remove("gone").status_code, 404)

    def test_without_an_api_key_nobody_can_be_removed(self) -> None:
        self._finish()
        with patch.object(self.server, "_may_see_musings", return_value=True):
            page: str = self.client.get("/drive/admin", base_url=MAIN).get_data(as_text=True)
            self.assertIn("Set PocketIdApiKey", page)
            self.assertNotIn('class="da-remove btn-danger"', page)
            self.assertEqual(self.client.post(
                "/drive/admin/remove", base_url=MAIN, json={"subject": "donn"}, headers={"X-MeshBot-Files": "1"}
            ).status_code, 503)

    def test_user_cannot_remove_anyone(self) -> None:
        self._finish()
        self.assertEqual(self.client.post(
            "/drive/admin/remove", base_url=MAIN, json={"subject": "donn"}, headers={"X-MeshBot-Files": "1"}
        ).status_code, 403)
        self.assertIsNotNone(self.server._drive_users.user("donn"))

    def test_user_cannot_use_the_drive_admin_page(self) -> None:
        self._finish()
        with self.client.session_transaction(base_url=DRIVE) as stored:
            user: dict = dict(stored["pocket_id"])
        with self.client.session_transaction(base_url=MAIN) as stored:
            stored["pocket_id"] = user
        self.assertEqual(self.client.get("/drive/admin", base_url=MAIN).headers["Location"], "/")
        reply = self.client.post(
            "/drive/admin/home", base_url=MAIN, json={"subject": "donn", "home": "donn"},
            headers={"X-MeshBot-Files": "1"},
        )
        self.assertEqual(reply.status_code, 403)

    def test_sign_in_from_before_home_folders_must_sign_in_again(self) -> None:
        self._finish()
        with self.client.session_transaction(base_url=DRIVE) as stored:
            stored["pocket_id"] = {k: v for k, v in stored["pocket_id"].items() if k != "subject"}
        self.assertEqual(self._listing_status(), 403)

    def test_upload_goes_into_the_home_folder(self) -> None:
        self._finish()
        reply = self.client.post(
            f"/api/files/upload?path=&name=a.txt&id={'0' * 32}&offset=0&size=2", base_url=DRIVE,
            data=b"hi", headers={"X-MeshBot-Files": "1"},
        )
        self.assertEqual(reply.status_code, 200)
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "donn", "a.txt")))

    def test_user_without_a_usable_home_claim_gets_the_unfinished_page(self) -> None:
        for claim in (None, "", "musings"):
            with self.subTest(claim=claim):
                reply = self._finish(drive_home=claim)
                self.assertEqual(reply.status_code, 403)
                self.assertIn("finished being configured", reply.get_data(as_text=True))
                self.assertEqual(self._listing_status(), 403)
        self.assertEqual(self.server._drive_users.user("donn")["home"], "")
        logout: str = self.client.get("/drive/logout", base_url=DRIVE).headers["Location"]
        self.assertTrue(logout.startswith(f"{ISSUER}/authorize?"))

    def test_claim_added_later_finishes_the_setup(self) -> None:
        self._finish(drive_home=None)
        self.assertEqual(self._finish(drive_home="family").headers["Location"], "/files")
        self.assertEqual(self._listing_status(), 200)
        self.assertTrue(os.path.isdir(os.path.join(self.dir, "family")))

    def test_claim_is_ignored_once_the_home_is_set(self) -> None:
        self._finish()
        self._finish(drive_home="other")
        self.assertEqual(self.server._drive_users.user("donn")["home"], "donn")
        self.assertFalse(os.path.exists(os.path.join(self.dir, "other")))
        self.assertEqual(self._finish(drive_home=None).headers["Location"], "/files")

    def test_at_claim_makes_a_new_folder_from_the_username(self) -> None:
        os.makedirs(os.path.join(self.dir, "ann_lee_x_com"))
        self._finish(preferred_username="ann.lee@x.com", drive_home="@")
        self.assertEqual(self.server._drive_users.user("donn")["home"], "ann_lee_x_com_2")
        self.assertTrue(os.path.isdir(os.path.join(self.dir, "ann_lee_x_com_2")))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "@")))
        self.assertEqual(self._listing_status(), 200)

    def test_admin_with_an_at_claim_gets_the_folder_at_sign_in(self) -> None:
        self._finish(groups=["meshbot_admin"], drive_home="@")
        self.assertEqual(self.server._drive_users.user("donn")["home"], "donn")
        self.assertTrue(os.path.isdir(os.path.join(self.dir, "donn")))

    def test_admin_group_needs_no_home_claim(self) -> None:
        self.assertEqual(self._finish(groups=["meshbot_admin"], drive_home=None).headers["Location"], "/files")
        self.assertEqual(self._listing_status(), 200)

    def test_damaged_user_list_fails_the_sign_in(self) -> None:
        with open(self.server._drive_users._path, "w", encoding="utf-8") as f:
            f.write("{broken")
        self.assertEqual(self._finish().status_code, 401)
        self.assertEqual(self._listing_status(), 403)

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

    def test_signed_out_page_links_to_the_homepage(self) -> None:
        reply = self.client.get("/drive/signed-out", base_url=DRIVE)
        self.assertIn('href="https://www.omalleyland.com/">Back to MeshBot homepage</a>', reply.get_data(as_text=True))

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
