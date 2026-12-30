"""The Drive keeps the musings folder private and read-only."""
from __future__ import annotations

import io
import os
import tempfile
import unittest

from web.file_action_error import FileActionError
from web.file_browser import FileBrowser
from web.file_manager import FileManager
from web.file_zipper import FileZipper


class MusingsProtectionTest(unittest.TestCase):
    """Listing, search, download and every change."""

    def setUp(self) -> None:
        temp: tempfile.TemporaryDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root: str = os.path.join(temp.name, "Files")
        os.makedirs(os.path.join(self.root, "musings", "topics"))
        with open(os.path.join(self.root, "musings", "topics", "boats.md"), "w", encoding="utf-8") as file:
            file.write("secret")
        os.symlink(os.path.join(self.root, "musings"), os.path.join(self.root, "shortcut"))
        self.browser: FileBrowser = FileBrowser(self.root)
        self.manager: FileManager = FileManager(
            self.browser, os.path.join(temp.name, "trash"), os.path.join(temp.name, "uploads")
        )

    def test_hidden_from_others(self) -> None:
        self.assertEqual([], self.browser.listing("")["entries"])
        self.assertIsNone(self.browser.listing("musings"))
        self.assertIsNone(self.browser.listing("shortcut"))
        self.assertIsNone(self.browser.file_path("musings/topics/boats.md"))
        self.assertIsNone(self.browser.file_path("shortcut/topics/boats.md"))
        self.assertEqual(0, self.browser.search("boats")["total"])

    def test_left_out_of_folder_zips(self) -> None:
        zipper: FileZipper = FileZipper(self.browser)
        self.assertNotIn(b"boats.md", b"".join(zipper.stream("")))
        self.assertIn(b"boats.md", b"".join(zipper.stream("", True)))

    def test_shown_to_admins(self) -> None:
        self.assertEqual(["musings"], [e["name"] for e in self.browser.listing("", True)["entries"]])
        self.assertIsNotNone(self.browser.file_path("musings/topics/boats.md", True))
        self.assertEqual(1, self.browser.search("boats", True)["total"])

    def test_nobody_can_change_it(self) -> None:
        changes: list = [
            lambda: self.manager.delete("musings"),
            lambda: self.manager.delete("musings/topics/boats.md"),
            lambda: self.manager.rename("musings", "other"),
            lambda: self.manager.save_text("musings/topics/boats.md", "changed"),
            lambda: self.manager.create_folder("musings", "new"),
            lambda: self.manager.create_markdown("musings/topics", "new"),
            lambda: self.manager.receive_chunk("", "musings/x.txt", "0" * 32, 0, 1, io.BytesIO(b"x"), 1),
        ]
        for change in changes:
            with self.assertRaises(FileActionError) as refused:
                change()
            self.assertEqual(403, refused.exception.status)
        self.assertEqual(["topics"], os.listdir(os.path.join(self.root, "musings")))


if __name__ == "__main__":
    unittest.main()
