"""Tests for the Files page (/files): the folder browser and the admin-only API."""
from __future__ import annotations

import io
import os
import re
import shutil
import tempfile
import time
import threading
import unittest
import zipfile
from unittest import mock
from unittest.mock import MagicMock, patch
from urllib.parse import quote

from flask.testing import FlaskClient
from meshtastic import channel_pb2

from web.web_server import WebServer  # first: it reloads web.file_browser on import
from common.constants import _VIDEO_EXTENSIONS
from web.file_action_error import FileActionError
from web.file_browser import FileBrowser
from web.file_manager import FileManager
from web.video_copies import VideoCopies

USERNAME: str = "donn"
PASSWORD: str = "admin only"


def _write(path: str, data: bytes) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def _make_tree(base: str) -> tuple[str, str]:
    """A Files root with a few folders, plus a secret file beside it that must stay out of reach."""
    root: str = os.path.join(base, "Files")
    _write(os.path.join(root, "Archive", "Soccer", "Roster 2024.pdf"), b"%PDF-1.4 roster")
    _write(os.path.join(root, "Archive", "Budget.ods"), b"budget")
    _write(os.path.join(root, "photo.png"), b"\x89PNG fake")
    _write(os.path.join(root, "notes.md"), b"# Notes\n<script>alert(1)</script>")
    _write(os.path.join(root, "page.html"), b"<script>alert(1)</script>")
    _write(os.path.join(root, "video.mp4"), b"0123456789" * 100)
    os.makedirs(os.path.join(root, "Empty"))
    outside: str = os.path.join(base, "secret")
    _write(os.path.join(outside, "secret.txt"), b"top secret")
    os.symlink(outside, os.path.join(root, "link_dir"))
    os.symlink(os.path.join(outside, "secret.txt"), os.path.join(root, "link_file.txt"))
    return root, outside


class FileBrowserTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        self.root, self.outside = _make_tree(self.dir)
        self.browser: FileBrowser = FileBrowser(self.root, cache_seconds=0)

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_root_listing_folders_first_and_no_symlinks(self) -> None:
        listing: dict | None = self.browser.listing("")
        assert listing is not None
        self.assertEqual(listing["path"], "")
        names: list[str] = [e["name"] for e in listing["entries"]]
        self.assertEqual(names, ["Archive", "Empty", "notes.md", "page.html", "photo.png", "video.mp4"])
        self.assertTrue(listing["entries"][0]["dir"])
        self.assertEqual(listing["entries"][0]["size"], 0)

    def test_subfolder_listing(self) -> None:
        listing: dict | None = self.browser.listing("Archive/Soccer")
        assert listing is not None
        self.assertEqual(listing["path"], "Archive/Soccer")
        self.assertEqual(listing["entries"][0]["path"], "Archive/Soccer/Roster 2024.pdf")
        self.assertEqual(listing["entries"][0]["size"], len(b"%PDF-1.4 roster"))

    def test_cannot_leave_the_root(self) -> None:
        for rel in ("..", "../secret", "Archive/../../secret", "/etc", "link_dir", "link_dir/secret.txt", "nope", "a\x00b"):
            self.assertIsNone(self.browser.listing(rel), rel)
        for rel in ("../secret/secret.txt", "link_file.txt", "link_dir/secret.txt", "/etc/passwd", "Archive"):
            self.assertIsNone(self.browser.file_path(rel), rel)
        self.assertEqual(self.browser.file_path("/photo.png"), os.path.join(os.path.realpath(self.root), "photo.png"))

    def test_search(self) -> None:
        found: dict = self.browser.search("SOCCER")
        self.assertEqual([e["path"] for e in found["results"]], ["Archive/Soccer"])
        found = self.browser.search("o")
        self.assertTrue(found["results"][0]["dir"], "folders come first")
        self.assertNotIn("secret.txt", [e["name"] for e in self.browser.search("secret")["results"]])
        self.assertFalse(found["truncated"])

    def test_search_cache(self) -> None:
        cached: FileBrowser = FileBrowser(self.root, cache_seconds=3600)
        self.assertEqual(cached.search("new")["total"], 0)
        _write(os.path.join(self.root, "new.txt"), b"x")
        self.assertEqual(cached.search("new")["total"], 0, "served from the cache")
        self.assertEqual(self.browser.search("new")["total"], 1)

    def test_missing_root(self) -> None:
        missing: FileBrowser = FileBrowser(os.path.join(self.dir, "unplugged"), cache_seconds=3600)
        self.assertFalse(missing.available)
        self.assertIsNone(missing.listing(""))
        self.assertEqual(missing.search("roster")["total"], 0)


def _member_sign_in(server: WebServer, client: FlaskClient, config_path: str, full_access: bool = False) -> None:
    """Adds the finished MeshBot sign-in of an O'MalleyLand member (the flow is tested in test_meshbot_sign_in)."""
    with open(config_path, "a", encoding="utf-8") as f:
        f.write("MeshBotOidcClientId = meshbot-client\nMeshBotOidcClientSecret = other\n")
    fingerprint: str = server._pocket_id_fingerprint(("meshbot-client", "other"))
    with client.session_transaction() as stored:
        stored["meshbot_sso"] = {
            "client": fingerprint, "expires": time.time() + 60, "full_access": full_access, "omalley_land": True,
        }


class FilesPageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        self.root, _ = _make_tree(self.dir)
        data: str = os.path.join(self.dir, "data")
        os.makedirs(data)
        self.config_path = os.path.join(self.dir, "meshbot.config")
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write(
                f"[meshbot]\nbot_name = TestBot\nAdminUsername = {USERNAME}\nAdminPassword = {PASSWORD}\n"
                f"DriveOidcClientId = drive-client\nDriveOidcClientSecret = s3cret\n"
            )
        channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        self.server = WebServer(
            node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=data,
            passphrase="test-passphrase", config_file=self.config_path,
        )
        self.server._files = FileBrowser(self.root, cache_seconds=0)
        self.client = self.server._app.test_client()
        link: mock._patch = patch("web.web_server._FILES_LINK_ENABLED", True)
        link.start()
        self.addCleanup(link.stop)

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _sign_in(self) -> None:
        self.client.post("/admin/login", data={"username": USERNAME, "password": PASSWORD, "next": "/files"})

    def test_signed_out(self) -> None:
        res = self.client.get("/files")
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers["Location"].endswith("/drive/login?next=/files"))
        for url in ("/api/files", "/api/files?path=Archive", "/api/files/search?q=roster", "/api/files/download?path=photo.png"):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 403, url)
            self.assertNotIn("Roster", res.get_data(as_text=True))
            self.assertNotIn("PNG", res.get_data(as_text=True))
        self.assertNotIn('href="/files"', self.client.get("/").get_data(as_text=True))

    def test_phone_sizes_are_served_for_the_files_page_only(self) -> None:
        css: str = self.client.get("/static/files.css").get_data(as_text=True)
        phone: str = css[css.index("Phones: larger text and icons"):]
        self.assertIn("@media (max-width: 640px)", phone)
        # Every selector is scoped, so headers and menus on other pages keep their sizes.
        selectors: list[str] = re.findall(r"^  ([^ /].*?)(?: \{|,)$", phone, flags=re.MULTILINE)
        self.assertTrue(selectors)
        for selector in selectors:
            self.assertTrue(selector.startswith("body.files-page"), selector)
        self.assertIn("_FL_MD_PHONE_STYLE", self.client.get("/static/files.js").get_data(as_text=True))

    def test_browse_and_search(self) -> None:
        self._sign_in()
        _member_sign_in(self.server, self.client, self.config_path, full_access=True)
        self.assertIn('href="/files"', self.client.get("/").get_data(as_text=True))
        self.assertIn('src="/static/files.js"', self.client.get("/files").get_data(as_text=True))
        self.assertIn('id="fl-download-folder"', self.client.get("/files").get_data(as_text=True))
        res = self.client.get("/api/files?path=Archive")
        self.assertEqual(res.headers.get("Cache-Control"), "no-store")
        self.assertEqual([e["name"] for e in res.get_json()["entries"]], ["Soccer", "Budget.ods"])
        self.assertEqual(self.client.get("/api/files?path=../secret").status_code, 404)
        self.assertEqual(self.client.get("/api/files/search?q=roster").get_json()["total"], 1)
        self.assertEqual(self.client.get("/api/files/search?q=r").status_code, 400)

    def test_video_plays_from_its_copy_once_there_is_one(self) -> None:
        copies: VideoCopies = VideoCopies(os.path.join(self.dir, ".files-playable"))
        self.server._videos = copies
        for url in ("/api/files/video?path=video.mp4", "/api/files/video/play?path=video.mp4"):
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self._sign_in()
        _member_sign_in(self.server, self.client, self.config_path, full_access=True)
        self.assertEqual(self.client.get("/api/files/video?path=video.mp4").get_json(), {"state": "waiting"})
        self.assertEqual(self.client.get("/api/files/video/play?path=video.mp4").status_code, 404)
        _write(copies.copy_path(copies.key(os.path.join(self.root, "video.mp4"))), b"converted copy")
        self.assertEqual(self.client.get("/api/files/video?path=video.mp4").get_json(), {"state": "ready"})
        res = self.client.get("/api/files/video/play?path=video.mp4", headers={"Range": "bytes=0-8"})
        self.assertEqual((res.status_code, res.data), (206, b"converted"))
        self.assertEqual(res.headers["Content-Type"], "video/mp4")
        self.assertEqual(res.headers["Cache-Control"], "private, no-store")
        res.close()
        # Each refused file exists and has a ready copy, so only the check under test can refuse it.
        outside: str = os.path.join(self.dir, "secret", "secret.mp4")
        _write(outside, b"outside video")
        os.symlink(outside, os.path.join(self.root, "link_video.mp4"))
        for source in (outside, os.path.join(self.root, "photo.png")):
            _write(copies.copy_path(copies.key(source)), b"converted copy")
        for route in ("/api/files/video", "/api/files/video/play"):
            for path in ("photo.png", "../secret/secret.mp4", "link_video.mp4", "nope.mp4"):
                self.assertEqual(self.client.get(f"{route}?path={path}").status_code, 404, f"{route} {path}")
            with patch.object(copies, "known_key", side_effect=OSError):
                self.assertEqual(self.client.get(f"{route}?path=video.mp4").status_code, 404, route)

    def test_video_types_match_between_page_and_server(self) -> None:
        script: str = self.client.get("/static/files.js").get_data(as_text=True)
        kinds: str = script[script.index("const _FL_PREVIEW_KINDS"):script.index("const _FL_EDIT_EXTS")]
        listed: set[str] = {"." + e for e in re.findall(r'"?(\w+)"?: "video"', kinds)}
        self.assertEqual(listed, set(_VIDEO_EXTENSIONS))

    def test_download_headers(self) -> None:
        self._sign_in()
        res = self.client.get("/api/files/download?path=photo.png")
        self.assertEqual(res.status_code, 200)
        self.assertIn("attachment", res.headers["Content-Disposition"])
        self.assertEqual(res.headers["Cache-Control"], "private, no-store")
        self.assertEqual(res.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(res.headers["Content-Security-Policy"], "sandbox")
        res.close()

        res = self.client.get("/api/files/download?path=photo.png&inline=1")
        self.assertIn("inline", res.headers["Content-Disposition"])
        self.assertEqual(res.mimetype, "image/png")
        res.close()

        res = self.client.get("/api/files/download?path=page.html&inline=1")
        self.assertIn("attachment", res.headers["Content-Disposition"], "HTML never opens in the browser")
        self.assertEqual(res.headers["Content-Security-Policy"], "sandbox")
        res.close()

        res = self.client.get("/api/files/download?path=notes.md&inline=1")
        self.assertEqual(res.mimetype, "text/plain")
        self.assertEqual(res.headers["Content-Security-Policy"], "sandbox")
        res.close()

        res = self.client.get("/api/files/download?path=Archive/Soccer/Roster%202024.pdf&inline=1")
        self.assertEqual(res.mimetype, "application/pdf")
        self.assertNotIn("Content-Security-Policy", res.headers, "the PDF viewer cannot load in a sandbox")
        self.assertEqual(res.headers["Cache-Control"], "private, no-store")
        res.close()

    def test_download_range_and_refusals(self) -> None:
        self._sign_in()
        res = self.client.get("/api/files/download?path=video.mp4&inline=1", headers={"Range": "bytes=0-9"})
        self.assertEqual(res.status_code, 206)
        self.assertEqual(res.get_data(), b"0123456789")
        res.close()
        for path in ("../secret/secret.txt", "link_file.txt", "Archive", "missing.txt"):
            self.assertEqual(self.client.get("/api/files/download?path=" + path).status_code, 404, path)

    def _zip(self, path: str) -> zipfile.ZipFile:
        res = self.client.get("/api/files/zip?path=" + quote(path))
        self.assertEqual(res.status_code, 200)
        archive: zipfile.ZipFile = zipfile.ZipFile(io.BytesIO(res.get_data()))
        self.assertIsNone(archive.testzip())
        return archive

    def test_folder_zip(self) -> None:
        self._sign_in()
        res = self.client.get("/api/files/zip?path=Archive")
        self.assertEqual(res.headers["Content-Disposition"], "attachment; filename*=UTF-8''Archive.zip")
        self.assertEqual(res.headers["Cache-Control"], "private, no-store")
        res.close()
        archive: zipfile.ZipFile = self._zip("Archive")
        self.assertEqual(sorted(archive.namelist()), ["Archive/Budget.ods", "Archive/Soccer/Roster 2024.pdf"])
        self.assertEqual(archive.read("Archive/Soccer/Roster 2024.pdf"), b"%PDF-1.4 roster")

    def test_whole_drive_zip_leaves_out_links(self) -> None:
        self._sign_in()
        names: list[str] = self._zip("").namelist()
        self.assertIn("Drive/Empty/", names)
        self.assertIn("Drive/video.mp4", names)
        self.assertFalse([n for n in names if "link_" in n or "secret" in n])

    def test_folder_zip_names_what_it_could_not_read(self) -> None:
        self._sign_in()
        real_open = open

        def refuse(path, *args, **kwargs):
            if str(path).endswith("Budget.ods"):
                raise PermissionError(path)
            return real_open(path, *args, **kwargs)

        with patch("web.file_zipper.open", refuse, create=True):
            archive: zipfile.ZipFile = self._zip("Archive")
        self.assertNotIn("Archive/Budget.ods", archive.namelist())
        self.assertIn(b"Archive/Budget.ods", archive.read("Archive/_not_included.txt"))

    def test_folder_zip_refusals(self) -> None:
        self.assertEqual(self.client.get("/api/files/zip?path=Archive").status_code, 403)
        self._sign_in()
        for path in ("..", "../secret", "link_dir", "photo.png", "missing"):
            self.assertEqual(self.client.get("/api/files/zip?path=" + path).status_code, 404, path)

    def test_drive_unplugged(self) -> None:
        self._sign_in()
        self.server._files = FileBrowser(os.path.join(self.dir, "unplugged"))
        for url in ("/api/files", "/api/files/search?q=roster", "/api/files/download?path=photo.png"):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 503, url)
            self.assertTrue(res.get_json()["offline"])


class DriveLoginTests(unittest.TestCase):
    """A Pocket ID sign-in opens the Files page without the admin login."""

    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        self.root, _ = _make_tree(self.dir)
        data: str = os.path.join(self.dir, "data")
        os.makedirs(data)
        self.config_path: str = os.path.join(self.dir, "meshbot.config")
        self._write_config("drive-client")
        channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        self.server = WebServer(
            node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=data,
            passphrase="test-passphrase", config_file=self.config_path,
        )
        self.server._files = FileBrowser(self.root, cache_seconds=0)
        self.server._file_manager = FileManager(
            self.server._files, os.path.join(self.dir, ".files-trash"), os.path.join(self.dir, ".files-uploads")
        )
        self.client = self.server._app.test_client()
        link: mock._patch = patch("web.web_server._FILES_LINK_ENABLED", True)
        link.start()
        self.addCleanup(link.stop)

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _write_config(self, client_id: str) -> None:
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write(
                f"[meshbot]\nbot_name = TestBot\nAdminUsername = {USERNAME}\nAdminPassword = {PASSWORD}\n"
                f"DriveOidcClientId = {client_id}\nDriveOidcClientSecret = s3cret\n"
            )

    def _drive_sign_in(self, base_url: str | None = None) -> None:
        """Puts the session a finished Pocket ID sign-in leaves (that flow is tested in test_drive_pocket_id)."""
        fingerprint: str = self.server._pocket_id_fingerprint(("drive-client", "s3cret"))
        with self.client.session_transaction(base_url=base_url) as stored:
            stored["pocket_id"] = {"client": fingerprint, "expires": time.time() + 60, "full_access": True}

    def test_menu_signed_out(self) -> None:
        signed_out: str = self.client.get("/").get_data(as_text=True)
        self.assertNotIn("/drive/login", signed_out)
        self.assertNotIn("photos.omalleyland.com", signed_out)
        _member_sign_in(self.server, self.client, self.config_path)
        html: str = self.client.get("/").get_data(as_text=True)
        self.assertIn('href="/drive/login?next=/files"', html)
        self.assertNotIn('href="/files"', html)
        self.assertIn("photos.omalleyland.com", html)
        self.assertEqual(self.client.get("/api/files").status_code, 403)

    def test_main_site_member_keeps_the_menu(self) -> None:
        base: str = "https://www.omalleyland.com"
        with open(self.config_path, "a", encoding="utf-8") as f:
            f.write("MeshBotOidcClientId = main-client\nMeshBotOidcClientSecret = m4in\n")
        self._drive_sign_in(base)
        # Signed in to the Drive only, so this visitor has the limited view of the main site.
        res = self.client.get("/files", base_url=base)
        self.assertEqual(res.status_code, 200)
        self.assertIn('id="site-nav"', res.get_data(as_text=True))
        self.assertEqual(self.client.get("/api/files?path=Archive", base_url=base).status_code, 200)
        self.assertEqual(self.client.get("/api/files/search?q=roster", base_url=base).status_code, 200)
        self.assertEqual(self.client.get("/nodes", base_url=base).status_code, 302)

    def test_profile_shows_the_account_details(self) -> None:
        _member_sign_in(self.server, self.client, self.config_path)
        self.assertIn('href="/profile"', self.client.get("/").get_data(as_text=True))
        # A sign-in from before the details were kept asks Pocket ID again.
        self.assertEqual(self.client.get("/profile").headers["Location"], "/oidc/login?next=/profile")
        with self.client.session_transaction() as stored:
            stored["meshbot_sso"] = {
                **stored["meshbot_sso"], "profile": {"email": "pat@example.com", "groups": ["omalleyland"]},
            }
        html: str = self.client.get("/profile").get_data(as_text=True)
        self.assertIn("pat@example.com", html)
        self.assertIn("omalleyland", html)

    def test_drive_host_shows_only_the_files(self) -> None:
        base: str = "https://drive.omalleyland.com"
        self._drive_sign_in(base)
        files: str = self.client.get("/files", base_url=base).get_data(as_text=True)
        self.assertIn("O'MalleyLand", files)
        self.assertIn("Part of ", files)
        self.assertNotIn('id="site-nav"', files)
        self.assertNotIn("photos.omalleyland.com", files)
        self.assertEqual(self.client.get("/api/files", base_url=base).status_code, 200)
        self.assertEqual(self.client.get("/static/files.js", base_url=base).status_code, 200)
        for url in ("/", "/nodes", "/events", "/admin/login", "/about"):
            res = self.client.get(url, base_url=base)
            self.assertEqual((res.status_code, res.headers["Location"]), (302, "/files"), url)
        for url in ("/api/nodes", "/api/readme"):
            self.assertEqual(self.client.get(url, base_url=base).status_code, 404, url)
        self.assertEqual(self.client.post("/api/send", base_url=base, json={"text": "hi"}).status_code, 404)

    def test_other_hosts_keep_the_whole_site(self) -> None:
        base: str = "https://www.omalleyland.com"
        self.assertIn('id="site-nav"', self.client.get("/", base_url=base).get_data(as_text=True))
        self.assertEqual(self.client.get("/nodes", base_url=base).status_code, 200)

    def test_sign_in_opens_files_only(self) -> None:
        self._drive_sign_in()
        html: str = self.client.get("/files").get_data(as_text=True)
        self.assertIn('src="/static/files.js"', html)
        self.assertIn('href="/drive/logout"', html.split("</header>")[0], "beside Refresh in the header")
        self.assertEqual(html.count('href="/drive/logout"'), 1)
        self.assertNotIn('href="/drive/logout"', self.client.get("/").get_data(as_text=True), "only on the Files page")
        self.assertNotIn('href="/admin/logout"', html)
        self.assertEqual(self.client.get("/api/files?path=Archive").status_code, 200)
        res = self.client.post("/api/files/folder", json={"path": "", "name": "Taxes"}, headers=WRITE_HEADERS)
        self.assertEqual(res.get_json(), {"path": "Taxes"})
        # The Drive login opens no Administration pages.
        self.assertEqual(self.client.get("/admin").status_code, 302)
        self.assertEqual(self.client.get("/api/storage").status_code, 403)

    def test_sign_out_and_config_change(self) -> None:
        self._drive_sign_in()
        self.client.get("/drive/logout")
        self.assertEqual(self.client.get("/api/files").status_code, 403)
        self._drive_sign_in()
        self._write_config("changed")
        self.assertEqual(self.client.get("/api/files").status_code, 403)

    def test_admin_can_use_drive(self) -> None:
        self.client.post("/admin/login", data={"username": USERNAME, "password": PASSWORD})
        html: str = self.client.get("/files").get_data(as_text=True)
        self.assertIn('src="/static/files.js"', html)
        self.assertNotIn('href="/drive/logout"', html, "an admin signs out from Administration")
        _member_sign_in(self.server, self.client, self.config_path, full_access=True)
        html = self.client.get("/files").get_data(as_text=True)
        # O'MalleyLand is a dropdown holding Drive and Photos; Photos opens in a new tab.
        self.assertRegex(html, r'nav-dropdown-trigger[^>]*>[^<]*O\'MalleyLand')
        self.assertRegex(html, r'<a href="/files" class="nav-dropdown-item[^"]*" role="menuitem">[^<]*Drive</a>')
        self.assertRegex(html, r'<a href="https://photos\.omalleyland\.com" [^>]*target="_blank" rel="noopener">[^<]*Photos</a>')

    def test_drive_off_closes_it_to_everyone(self) -> None:
        self._drive_sign_in()
        self.client.post("/admin/login", data={"username": USERNAME, "password": PASSWORD})
        self._write_config("")
        for url in ("/files", "/drive/login"):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 302, url)
            self.assertEqual(res.headers["Location"], "https://www.omalleyland.com/", url)
        res = self.client.get("/api/files")
        self.assertEqual(res.status_code, 403, "no fallback to the admin login")
        self.assertIn("turned off", res.get_json()["error"])
        res = self.client.post("/api/files/folder", json={"path": "", "name": "Nope"}, headers=WRITE_HEADERS)
        self.assertEqual(res.status_code, 403)
        html: str = self.client.get("/").get_data(as_text=True)
        self.assertNotIn("/drive/login", html)
        self.assertNotIn('href="/files"', html)
        self.assertNotIn("photos.omalleyland.com", html)

    def test_disabled_link(self) -> None:
        _member_sign_in(self.server, self.client, self.config_path)
        with patch("web.web_server._FILES_LINK_ENABLED", False):
            signed_out: str = self.client.get("/").get_data(as_text=True)
            self._drive_sign_in()
            signed_in: str = self.client.get("/").get_data(as_text=True)
        for html in (signed_out, signed_in):
            self.assertNotIn('href="/files"', html)
        # Photos stays reachable, signed in or not.
        for html in (signed_out, signed_in):
            self.assertIn('class="nav-dropdown-item disabled"', html)
            self.assertIn("photos.omalleyland.com", html)

    def test_files_not_in_admin_menu(self) -> None:
        self.client.post("/admin/login", data={"username": USERNAME, "password": PASSWORD})
        html: str = self.client.get("/").get_data(as_text=True)
        admin_menu: str = html.split("Administration <span", 1)[1]
        self.assertNotIn('href="/files"', admin_menu)


UPLOAD_ID: str = "0123456789abcdef0123456789abcdef"
WRITE_HEADERS: dict[str, str] = {"X-MeshBot-Files": "1"}


class FileManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        self.root, self.outside = _make_tree(self.dir)
        self.browser: FileBrowser = FileBrowser(self.root, cache_seconds=3600)
        self.trash: str = os.path.join(self.dir, ".files-trash")
        self.uploads: str = os.path.join(self.dir, ".files-uploads")
        self.manager: FileManager = FileManager(self.browser, self.trash, self.uploads)

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _status(self, call) -> int:
        with self.assertRaises(FileActionError) as caught:
            call()
        return caught.exception.status

    def test_clean_name(self) -> None:
        self.assertEqual(FileManager.clean_name("  Report.pdf "), "Report.pdf")
        for bad in ("", "   ", ".", "..", "a/b", "a\\b", "what?", "a:b", "tab\tname", "ends.", "x" * 256):
            self.assertEqual(self._status(lambda b=bad: FileManager.clean_name(b)), 400, repr(bad))

    def test_create_markdown(self) -> None:
        self.assertEqual(self.manager.create_markdown("Archive", " Notes "), "Archive/Notes.md")
        self.assertEqual(os.path.getsize(os.path.join(self.root, "Archive", "Notes.md")), 0)
        self.assertEqual(self.manager.create_markdown("Archive", "Trip v1.2"), "Archive/Trip v1.2.md")
        self.assertEqual(self.manager.create_markdown("Archive", "Shout.MD"), "Archive/Shout.MD")
        self.assertEqual(self._status(lambda: self.manager.create_markdown("Archive", "Notes.md")), 409)
        for bad in ("", "  ", "..", "a/b", "../x"):
            self.assertEqual(self._status(lambda: self.manager.create_markdown("", bad)), 400, repr(bad))
        self.assertEqual(self._status(lambda: self.manager.create_markdown("../secret", "x")), 404)

    def test_create_folder(self) -> None:
        self.assertEqual(self.browser.search("Taxes")["total"], 0)
        self.assertEqual(self.manager.create_folder("Archive", "Taxes"), "Archive/Taxes")
        self.assertTrue(os.path.isdir(os.path.join(self.root, "Archive", "Taxes")))
        self.assertEqual(self.browser.search("Taxes")["total"], 1, "the search cache is dropped after a change")
        self.assertEqual(self._status(lambda: self.manager.create_folder("Archive", "Taxes")), 409)
        self.assertEqual(self._status(lambda: self.manager.create_folder("../secret", "x")), 404)
        self.assertEqual(self._status(lambda: self.manager.create_folder("photo.png", "x")), 404)

    def test_rename(self) -> None:
        self.assertEqual(self.manager.rename("Archive/Budget.ods", "Budget 2024.ods"), "Archive/Budget 2024.ods")
        self.assertTrue(os.path.isfile(os.path.join(self.root, "Archive", "Budget 2024.ods")))
        self.assertEqual(self.manager.rename("Archive/Soccer", "soccer"), "Archive/soccer", "case-only rename")
        self.assertEqual(self._status(lambda: self.manager.rename("photo.png", "notes.md")), 409)
        self.assertEqual(self._status(lambda: self.manager.rename("", "x")), 400, "root")
        self.assertEqual(self._status(lambda: self.manager.rename("missing.txt", "x")), 404)
        self.assertEqual(self._status(lambda: self.manager.rename("../secret/secret.txt", "x")), 404)
        self.assertEqual(self._status(lambda: self.manager.rename("photo.png", "../escape.png")), 400)
        self.assertTrue(os.path.isfile(os.path.join(self.outside, "secret.txt")))

    def test_save_text(self) -> None:
        self.assertEqual(self.manager.save_text("notes.md", "new \u00e9"), 6)
        with open(os.path.join(self.root, "notes.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "new \u00e9")
        self.assertEqual([n for n in os.listdir(self.root) if n.endswith(".tmp")], [])
        self.assertEqual(self._status(lambda: self.manager.save_text("photo.png", "x")), 400)
        self.assertEqual(self._status(lambda: self.manager.save_text("Archive", "x")), 400)
        self.assertEqual(self._status(lambda: self.manager.save_text("missing.md", "x")), 404)
        self.assertEqual(self._status(lambda: self.manager.save_text("../x.md", "x")), 404)
        self.assertEqual(self._status(lambda: self.manager.save_text("notes.md", "x" * 1_000_001)), 413)
        big: str = os.path.join(self.root, "big.txt")
        _write(big, b"x" * 1_000_001)
        self.assertEqual(self._status(lambda: self.manager.save_text("big.txt", "small")), 413, "an existing big file is refused too")

    def test_save_text_leaves_lookalike_files_alone(self) -> None:
        for name in ("notes.md.edit.tmp", "notes.md.tmp"):
            _write(os.path.join(self.root, name), b"keep me")
        outside: str = os.path.join(self.outside, "target.txt")
        _write(outside, b"untouched")
        os.symlink(outside, os.path.join(self.root, "notes.md.edit.tmp.lnk"))
        self.manager.save_text("notes.md", "new")
        for name in ("notes.md.edit.tmp", "notes.md.tmp"):
            with open(os.path.join(self.root, name), "rb") as f:
                self.assertEqual(f.read(), b"keep me", name)
        with open(outside, "rb") as f:
            self.assertEqual(f.read(), b"untouched")

    def test_delete_moves_to_trash(self) -> None:
        where: str = self.manager.delete("Archive/Soccer")
        self.assertFalse(os.path.exists(os.path.join(self.root, "Archive", "Soccer")))
        self.assertTrue(where.endswith("/Archive/Soccer"))
        self.assertTrue(os.path.isfile(os.path.join(self.trash, where, "Roster 2024.pdf")))
        second: str = self.manager.delete("photo.png")
        self.assertNotEqual(second.split("/")[0], where.split("/")[0], "each delete gets its own trash folder")
        self.assertEqual(self._status(lambda: self.manager.delete("")), 400)
        self.assertEqual(self._status(lambda: self.manager.delete("/")), 400)
        self.assertEqual(self._status(lambda: self.manager.delete("../secret")), 404)
        self.assertTrue(os.path.isfile(os.path.join(self.outside, "secret.txt")))

    def _chunk(self, data: bytes, offset: int, size: int, name: str = "clip.bin", folder: str = "") -> dict:
        return self.manager.receive_chunk(folder, name, UPLOAD_ID, offset, size, io.BytesIO(data), len(data))

    def test_upload_in_chunks(self) -> None:
        self.assertEqual(self._chunk(b"hello ", 0, 11), {"received": 6})
        self.assertFalse(os.path.exists(os.path.join(self.root, "clip.bin")), "not visible until complete")
        done: dict = self._chunk(b"world", 6, 11)
        self.assertEqual(done, {"received": 11, "done": True, "path": "clip.bin"})
        with open(os.path.join(self.root, "clip.bin"), "rb") as f:
            self.assertEqual(f.read(), b"hello world")
        self.assertEqual(os.listdir(self.uploads), [])

    def test_upload_never_overwrites(self) -> None:
        done: dict = self.manager.receive_chunk("", "photo.png", UPLOAD_ID, 0, 3, io.BytesIO(b"new"), 3)
        self.assertEqual(done["path"], "photo (1).png")
        with open(os.path.join(self.root, "photo.png"), "rb") as f:
            self.assertEqual(f.read(), b"\x89PNG fake")

    def test_upload_resume_and_refusals(self) -> None:
        self._chunk(b"abc", 0, 6)
        self.assertEqual(self._status(lambda: self._chunk(b"ef", 4, 6)), 409, "gap")
        self.assertEqual(self.manager.received(UPLOAD_ID), 3)
        self.assertTrue(self._chunk(b"def", 3, 6)["done"])
        self.assertTrue(self._chunk(b"x", 5, 6)["done"], "a late chunk of a finished upload changes nothing")
        with open(os.path.join(self.root, "clip.bin"), "rb") as f:
            self.assertEqual(f.read(), b"abcdef")
        other: str = "f" * 32
        self.assertEqual(self._status(lambda: self.manager.receive_chunk("", "a.bin", other, 3, 6, io.BytesIO(b"def"), 3)), 409, "no part file")
        self.assertEqual(self._status(lambda: self._chunk(b"toolong", 0, 3)), 400)
        self.assertEqual(self._status(lambda: self.manager.receive_chunk("", "a.txt", "../../evil", 0, 1, io.BytesIO(b"x"), 1)), 400)
        self.assertEqual(self._status(lambda: self._chunk(b"x", 0, 1, folder="../secret")), 404)
        self.assertEqual(self._status(lambda: self._chunk(b"x", 0, 1, name="../x")), 400)
        self.assertEqual(self.manager.received("../../etc/passwd"), 0)

    def test_retried_last_chunk_is_not_saved_twice(self) -> None:
        self._chunk(b"abc", 0, 6)
        first: dict = self._chunk(b"def", 3, 6)
        again: dict = self._chunk(b"def", 3, 6)  # the reply to the first was lost
        self.assertEqual(again, first)
        self.assertEqual(self.manager.received(UPLOAD_ID), 6, "a finished upload reports all its bytes")
        self.assertEqual(self._chunk(b"", 6, 6), first, "what the page sends after a 409 saying all bytes arrived")
        self.assertFalse(os.path.exists(os.path.join(self.root, "clip (1).bin")))

    def test_same_chunk_twice_at_once(self) -> None:
        self._chunk(b"abc", 0, 6)
        started: threading.Event = threading.Event()
        release: threading.Event = threading.Event()

        class SlowStream(io.BytesIO):
            def read(self, n: int = -1) -> bytes:
                started.set()
                release.wait(5)
                return super().read(n)

        outcomes: list[object] = []

        def send(stream: io.BytesIO) -> None:
            try:
                outcomes.append(self.manager.receive_chunk("", "clip.bin", UPLOAD_ID, 3, 6, stream, 3))
            except FileActionError as exc:
                outcomes.append(exc.status)

        first: threading.Thread = threading.Thread(target=send, args=(SlowStream(b"def"),))
        first.start()
        started.wait(5)
        second: threading.Thread = threading.Thread(target=send, args=(io.BytesIO(b"def"),))
        second.start()
        release.set()
        first.join(5)
        second.join(5)
        self.assertEqual(len(outcomes), 2)
        self.assertTrue(all(isinstance(o, dict) and o["path"] == "clip.bin" for o in outcomes), outcomes)
        with open(os.path.join(self.root, "clip.bin"), "rb") as f:
            self.assertEqual(f.read(), b"abcdef", "the chunk was written once")

    def test_clean_upload_path(self) -> None:
        self.assertEqual(FileManager.clean_upload_path("Trip/Day 1/photo.jpg"), ["Trip", "Day 1", "photo.jpg"])
        self.assertEqual(FileManager.clean_upload_path("photo.jpg"), ["photo.jpg"])
        for bad in ("Trip//photo.jpg", "/photo.jpg", "Trip/", "../photo.jpg", "Trip/../../x", "a\\b/c", "/".join(["d"] * 33)):
            self.assertEqual(self._status(lambda b=bad: FileManager.clean_upload_path(b)), 400, repr(bad))

    def test_folder_upload_makes_folders_when_complete(self) -> None:
        self._chunk(b"abc", 0, 6, name="Trip/Day 1/photo.jpg")
        self.assertFalse(os.path.exists(os.path.join(self.root, "Trip")), "no empty folders while a file is unfinished")
        done: dict = self._chunk(b"def", 3, 6, name="Trip/Day 1/photo.jpg")
        self.assertEqual(done["path"], "Trip/Day 1/photo.jpg")
        with open(os.path.join(self.root, "Trip", "Day 1", "photo.jpg"), "rb") as f:
            self.assertEqual(f.read(), b"abcdef")
        second: dict = self.manager.receive_chunk("", "Trip/Day 1/photo.jpg", "e" * 32, 0, 1, io.BytesIO(b"x"), 1)
        self.assertEqual(second["path"], "Trip/Day 1/photo (1).jpg", "merging into an existing folder never replaces a file")
        self.assertEqual(self.browser.search("Day 1")["total"], 1, "the search cache is dropped")

    def test_folder_upload_into_existing_folder(self) -> None:
        done: dict = self.manager.receive_chunk("Archive", "Soccer/new.txt", UPLOAD_ID, 0, 1, io.BytesIO(b"x"), 1)
        self.assertEqual(done["path"], "Archive/Soccer/new.txt")
        self.assertTrue(os.path.isfile(os.path.join(self.root, "Archive", "Soccer", "Roster 2024.pdf")))

    def test_folder_upload_refuses_files_and_symlinks_in_the_way(self) -> None:
        self.assertEqual(self._status(lambda: self._chunk(b"x", 0, 1, name="photo.png/inside.txt")), 409, "a file has that name")
        self.assertEqual(self._status(lambda: self.manager.receive_chunk("", "link_dir/escape.txt", "d" * 32, 0, 1, io.BytesIO(b"x"), 1)), 409)
        self.assertFalse(os.path.exists(os.path.join(self.outside, "escape.txt")), "never written through a symlink")
        self.assertEqual(sorted(os.listdir(self.outside)), ["secret.txt"])

    def test_failed_folder_creation_leaves_nothing_behind(self) -> None:
        real_mkdir = os.mkdir
        calls: list[str] = []

        def flaky_mkdir(path: str, *args, **kwargs) -> None:
            calls.append(path)
            if len(calls) == 2:
                raise OSError(28, "No space left on device")
            real_mkdir(path, *args, **kwargs)

        with mock.patch("web.file_manager.os.mkdir", side_effect=flaky_mkdir):
            status: int = self._status(lambda: self._chunk(b"x", 0, 1, name="New/Inner/leaf.txt"))
        self.assertEqual(status, 500)
        self.assertFalse(os.path.exists(os.path.join(self.root, "New")), "the folder made before the failure is removed")

    def test_blocked_chain_is_checked_before_making_folders(self) -> None:
        os.makedirs(os.path.join(self.root, "Trip"))
        with open(os.path.join(self.root, "Trip", "Day 1"), "wb") as f:
            f.write(b"a file, not a folder")
        self.assertEqual(self._status(lambda: self._chunk(b"x", 0, 1, name="Trip/Day 1/Morning/a.txt")), 409)
        self.assertEqual(os.listdir(os.path.join(self.root, "Trip")), ["Day 1"])

    def test_empty_file(self) -> None:
        self.assertEqual(self._chunk(b"", 0, 0, name="empty.txt")["path"], "empty.txt")
        self.assertEqual(os.path.getsize(os.path.join(self.root, "empty.txt")), 0)


class FilesChangeRouteTests(FilesPageTests):
    """Runs the page tests' setup; adds the change routes."""

    def setUp(self) -> None:
        super().setUp()
        self.server._file_manager = FileManager(
            self.server._files, os.path.join(self.dir, ".files-trash"), os.path.join(self.dir, ".files-uploads")
        )

    def test_changes_need_admin_and_header(self) -> None:
        for url in ("/api/files/folder", "/api/files/rename", "/api/files/delete"):
            self.assertEqual(self.client.post(url, json={"path": "photo.png", "name": "x"}, headers=WRITE_HEADERS).status_code, 403, url)
        self._sign_in()
        res = self.client.post("/api/files/delete", json={"path": "photo.png"})
        self.assertEqual(res.status_code, 403, "a forged form post has no X-MeshBot-Files header")
        self.assertTrue(os.path.isfile(os.path.join(self.root, "photo.png")))
        res = self.client.post("/api/files/upload?path=&name=x.txt&id=" + UPLOAD_ID + "&offset=0&size=1", data=b"x")
        self.assertEqual(res.status_code, 403)

    def test_folder_rename_delete(self) -> None:
        self._sign_in()
        res = self.client.post("/api/files/folder", json={"path": "", "name": "Taxes"}, headers=WRITE_HEADERS)
        self.assertEqual(res.get_json(), {"path": "Taxes"})
        res = self.client.post("/api/files/rename", json={"path": "Taxes", "name": "Taxes 2026"}, headers=WRITE_HEADERS)
        self.assertEqual(res.get_json(), {"path": "Taxes 2026"})
        res = self.client.post("/api/files/rename", json={"path": "notes.md", "name": "photo.png"}, headers=WRITE_HEADERS)
        self.assertEqual(res.status_code, 409)
        self.assertIn("already", res.get_json()["error"])
        res = self.client.post("/api/files/delete", json={"path": "Taxes 2026"}, headers=WRITE_HEADERS)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.get_json()["trash"].endswith("/Taxes 2026"))
        self.assertNotIn("Taxes 2026", [e["name"] for e in self.client.get("/api/files").get_json()["entries"]])
        for body in ([], "text", 5, None):
            res = self.client.post("/api/files/folder", json=body, headers=WRITE_HEADERS)
            self.assertEqual(res.status_code, 400, repr(body))
        self.assertEqual(self.client.post("/api/files/rename", data=b"not json", headers=WRITE_HEADERS).status_code, 400)

    def test_new_markdown_route(self) -> None:
        body: dict = {"path": "", "name": "Ideas"}
        self.assertEqual(self.client.post("/api/files/markdown", json=body, headers=WRITE_HEADERS).status_code, 403)
        self._sign_in()
        self.assertEqual(self.client.post("/api/files/markdown", json=body).status_code, 403)
        res = self.client.post("/api/files/markdown", json=body, headers=WRITE_HEADERS)
        self.assertEqual(res.get_json(), {"path": "Ideas.md"})
        self.assertEqual(self.client.post("/api/files/markdown", json=body, headers=WRITE_HEADERS).status_code, 409)

    def test_save_text_route(self) -> None:
        self._sign_in()
        res = self.client.post("/api/files/save", json={"path": "notes.md", "text": "# Coffee\n- Cafe"}, headers=WRITE_HEADERS)
        self.assertEqual(res.status_code, 200)
        with open(os.path.join(self.root, "notes.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "# Coffee\n- Cafe")
        self.assertEqual(self.client.post("/api/files/save", json={"path": "photo.png", "text": "x"}, headers=WRITE_HEADERS).status_code, 400)
        self.assertEqual(self.client.post("/api/files/save", json={"path": "nope.md", "text": "x"}, headers=WRITE_HEADERS).status_code, 404)
        self.assertEqual(self.client.post("/api/files/save", json={"path": "notes.md", "text": "x"}).status_code, 403)

    def test_upload_route(self) -> None:
        self._sign_in()
        base: str = "/api/files/upload?path=Archive&name=up.txt&id=" + UPLOAD_ID + "&size=6&offset="
        res = self.client.post(base + "0", data=b"abc", headers=WRITE_HEADERS)
        self.assertEqual(res.get_json(), {"received": 3})
        res = self.client.post(base + "1", data=b"bcd", headers=WRITE_HEADERS)
        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.get_json()["received"], 3, "tells the page where to carry on")
        res = self.client.post(base + "3", data=b"def", headers=WRITE_HEADERS)
        self.assertEqual(res.get_json()["path"], "Archive/up.txt")
        self.assertEqual(self.client.post(base + "x", data=b"a", headers=WRITE_HEADERS).status_code, 400)
        res = self.client.post(
            "/api/files/upload?path=&name=" + quote("Trip/Day 1/a.txt") + "&id=" + "c" * 32 + "&size=1&offset=0",
            data=b"a", headers=WRITE_HEADERS,
        )
        self.assertEqual(res.get_json()["path"], "Trip/Day 1/a.txt")
        self.assertEqual([e["name"] for e in self.client.get("/api/files?path=Trip").get_json()["entries"]], ["Day 1"])

    def test_changes_while_unplugged(self) -> None:
        self._sign_in()
        self.server._files = FileBrowser(os.path.join(self.dir, "unplugged"))
        res = self.client.post("/api/files/folder", json={"path": "", "name": "x"}, headers=WRITE_HEADERS)
        self.assertEqual(res.status_code, 503)


if __name__ == "__main__":
    unittest.main()
