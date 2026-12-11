"""Tests for the Files page (/files): the folder browser and the admin-only API."""
from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock

from meshtastic import channel_pb2

from web.web_server import WebServer  # first: it reloads web.file_browser on import
from web.file_browser import FileBrowser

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


class FilesPageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        self.root, _ = _make_tree(self.dir)
        data: str = os.path.join(self.dir, "data")
        os.makedirs(data)
        config_path: str = os.path.join(self.dir, "meshbot.config")
        with open(config_path, "w", encoding="utf-8") as f:
            f.write(f"[meshbot]\nbot_name = TestBot\nAdminUsername = {USERNAME}\nAdminPassword = {PASSWORD}\n")
        channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        self.server = WebServer(
            node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=data,
            passphrase="test-passphrase", config_file=config_path,
        )
        self.server._files = FileBrowser(self.root, cache_seconds=0)
        self.client = self.server._app.test_client()

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _sign_in(self) -> None:
        self.client.post("/admin/login", data={"username": USERNAME, "password": PASSWORD, "next": "/files"})

    def test_signed_out(self) -> None:
        res = self.client.get("/files")
        self.assertEqual(res.status_code, 302)
        self.assertTrue(res.headers["Location"].endswith("/admin/login?next=/files"))
        for url in ("/api/files", "/api/files?path=Archive", "/api/files/search?q=roster", "/api/files/download?path=photo.png"):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 403, url)
            self.assertNotIn("Roster", res.get_data(as_text=True))
            self.assertNotIn("PNG", res.get_data(as_text=True))
        self.assertNotIn('href="/files"', self.client.get("/").get_data(as_text=True))

    def test_browse_and_search(self) -> None:
        self._sign_in()
        self.assertIn('href="/files"', self.client.get("/").get_data(as_text=True))
        self.assertIn('src="/static/files.js"', self.client.get("/files").get_data(as_text=True))
        res = self.client.get("/api/files?path=Archive")
        self.assertEqual(res.headers.get("Cache-Control"), "no-store")
        self.assertEqual([e["name"] for e in res.get_json()["entries"]], ["Soccer", "Budget.ods"])
        self.assertEqual(self.client.get("/api/files?path=../secret").status_code, 404)
        self.assertEqual(self.client.get("/api/files/search?q=roster").get_json()["total"], 1)
        self.assertEqual(self.client.get("/api/files/search?q=r").status_code, 400)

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

    def test_drive_unplugged(self) -> None:
        self._sign_in()
        self.server._files = FileBrowser(os.path.join(self.dir, "unplugged"))
        for url in ("/api/files", "/api/files/search?q=roster", "/api/files/download?path=photo.png"):
            res = self.client.get(url)
            self.assertEqual(res.status_code, 503, url)
            self.assertTrue(res.get_json()["offline"])


if __name__ == "__main__":
    unittest.main()
