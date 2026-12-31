"""The Musings page's reader, fed the musings-agent's document format."""
from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import MagicMock

from meshtastic import channel_pb2

from web.web_server import WebServer
from web.musings_reader import MusingsReader

DOCUMENT: str = (
    "---\ntitle: Boats: ideas\ncategory: Hobbies\ntags: sail, wood\ncreated: 2026-12-30T09:00:00-06:00\n"
    "updated: 2026-12-30T10:00:00-06:00\n---\n\n## Abstract\n\nA boat.\n\n## Entries\n"
    "\n### 2026-12-30 09:00:00-06:00\n\n> ## Entries are quoted\n> second line\n"
    "\n### 2026-12-30 10:00:00-06:00\n\n> more\n"
)


class MusingsReaderTest(unittest.TestCase):
    """Parsing and the limits on what is read."""

    def setUp(self) -> None:
        temp: tempfile.TemporaryDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root: str = temp.name
        self.folder: str = os.path.join(self.root, "musings")
        os.makedirs(os.path.join(self.folder, "personal", "topics"))

    def test_reads_a_topic_and_skips_links_and_other_files(self) -> None:
        topics: str = os.path.join(self.folder, "personal", "topics")
        for path in (os.path.join(topics, "boats.md"), os.path.join(self.root, "outside.md")):
            with open(path, "w", encoding="utf-8") as file:
                file.write(DOCUMENT)
        with open(os.path.join(topics, "notes.md"), "w", encoding="utf-8") as file:
            file.write("not a topic")
        os.symlink(os.path.join(self.root, "outside.md"), os.path.join(topics, "link.md"))
        # A linked work folder is not followed.
        os.symlink(os.path.join(self.folder, "personal"), os.path.join(self.folder, "work"))
        found: list[dict] = MusingsReader(self.folder).topics()
        self.assertEqual(["boats"], [t["slug"] for t in found])
        self.assertEqual("Boats: ideas", found[0]["title"])
        self.assertEqual("personal", found[0]["space"])
        self.assertEqual(["sail", "wood"], found[0]["tags"])
        self.assertEqual("## Entries are quoted\nsecond line", found[0]["entries"][0]["words"])
        self.assertEqual("more", found[0]["entries"][1]["words"])

    def test_reads_the_id_and_completion(self) -> None:
        topics: str = os.path.join(self.folder, "personal", "topics")
        done: str = DOCUMENT.replace("---\n\n", "id: 7\ncompleted: 2026-12-30T11:00:00-06:00\n---\n\n", 1)
        for name, text in (("done.md", done), ("plain.md", DOCUMENT)):
            with open(os.path.join(topics, name), "w", encoding="utf-8") as file:
                file.write(text)
        found: dict = {t["slug"]: (t["id"], t["completed"]) for t in MusingsReader(self.folder).topics()}
        self.assertEqual({"done": (7, "2026-12-30T11:00:00-06:00"), "plain": (None, "")}, found)

    def test_reads_the_priority(self) -> None:
        topics: str = os.path.join(self.folder, "personal", "topics")
        for name, line in (("high", "priority: high\n"), ("bogus", "priority: soon\n"), ("plain", "")):
            with open(os.path.join(topics, f"{name}.md"), "w", encoding="utf-8") as file:
                file.write(DOCUMENT.replace("---\n\n", f"{line}---\n\n", 1))
        found: dict = {t["slug"]: t["priority"] for t in MusingsReader(self.folder).topics()}
        self.assertEqual({"high": "high", "bogus": "none", "plain": "none"}, found)

    def test_reads_every_space(self) -> None:
        for space in ("work", "personal", "robotics"):
            topics: str = os.path.join(self.folder, space, "topics")
            os.makedirs(topics, exist_ok=True)
            with open(os.path.join(topics, "boats.md"), "w", encoding="utf-8") as file:
                file.write(DOCUMENT)
        found: list[dict] = MusingsReader(self.folder).topics()
        self.assertEqual(["personal", "robotics", "work"], sorted(t["space"] for t in found))

    def test_a_linked_prompt_is_not_read(self) -> None:
        topics: str = os.path.join(self.folder, "personal", "topics")
        prompts: str = os.path.join(self.folder, "personal", "prompts")
        os.makedirs(prompts)
        with open(os.path.join(topics, "boats.md"), "w", encoding="utf-8") as file:
            file.write(DOCUMENT)
        outside: str = os.path.join(self.root, "secret.md")
        with open(outside, "w", encoding="utf-8") as file:
            file.write("secret")
        os.symlink(outside, os.path.join(prompts, "boats.md"))
        self.assertEqual("", MusingsReader(self.folder).topics()[0]["prompt"])

    def test_missing_and_empty_folders(self) -> None:
        self.assertIsNone(MusingsReader(os.path.join(self.root, "gone")).topics())
        self.assertEqual([], MusingsReader(self.folder).topics())


class MusingsRouteTest(unittest.TestCase):
    """The page and API are for admins only, and read the configured folder."""

    def setUp(self) -> None:
        temp: tempfile.TemporaryDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        os.makedirs(os.path.join(temp.name, "musings"))
        self.folder: str = os.path.join(temp.name, "musings")
        config_path: str = os.path.join(temp.name, "meshbot.config")
        with open(config_path, "w", encoding="utf-8") as file:
            file.write(
                "[meshbot]\nAdminUsername = donn\nAdminPassword = secret\n"
                f"MusingsFolder = {os.path.join(temp.name, 'musings')}\n"
            )
        channel: channel_pb2.Channel = channel_pb2.Channel()
        channel.settings.name = "Test"
        server: WebServer = WebServer(
            node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=temp.name,
            passphrase="test-passphrase", config_file=config_path,
        )
        self.client = server._app.test_client()

    def test_signed_out_and_signed_in(self) -> None:
        self.assertEqual(302, self.client.get("/musings").status_code)
        self.assertEqual(403, self.client.get("/api/musings").status_code)
        self.client.post("/admin/login", data={"username": "donn", "password": "secret"})
        self.assertIn('src="/static/musings.js"', self.client.get("/musings").get_data(as_text=True))
        self.assertEqual({"topics": []}, self.client.get("/api/musings").get_json())
        topics: str = os.path.join(self.folder, "personal", "topics")
        os.makedirs(topics)
        with open(os.path.join(topics, "boats.md"), "w", encoding="utf-8") as file:
            file.write(DOCUMENT)
        self.assertEqual("", self.client.get("/api/musings").get_json()["topics"][0]["prompt"])
        prompts: str = os.path.join(self.folder, "personal", "prompts")
        os.makedirs(prompts)
        with open(os.path.join(prompts, "boats.md"), "w", encoding="utf-8") as file:
            file.write("Build a boat.")
        self.assertEqual("Build a boat.", self.client.get("/api/musings").get_json()["topics"][0]["prompt"])


if __name__ == "__main__":
    unittest.main()
