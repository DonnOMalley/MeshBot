"""The token-protected reminders API."""
from __future__ import annotations

import os
import tempfile
import sys
import unittest
from unittest.mock import MagicMock, patch

from cryptography.fernet import Fernet
from meshtastic import channel_pb2

from web.reminder_store import ReminderStore
from web.reminder_store_error import ReminderStoreError
from web.transcribe_error import TranscribeError
from web.transcriber import Transcriber
from web.web_server import WebServer

TOKEN: str = "test-token"
AUTH: dict[str, str] = {"Authorization": f"Bearer {TOKEN}"}


class ReminderStoreTest(unittest.TestCase):
    """The file on disk."""

    def setUp(self) -> None:
        temp: tempfile.TemporaryDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder: str = os.path.join(temp.name, "Reminders")
        self.key: bytes = Fernet.generate_key()

    def test_keeps_reminders_encrypted(self) -> None:
        ReminderStore(self.folder, self.key).add("buy milk")
        with open(os.path.join(self.folder, "reminders.json"), "rb") as file:
            self.assertNotIn(b"milk", file.read())
        self.assertEqual("buy milk", ReminderStore(self.folder, self.key).all()[0]["text"])

    def test_never_overwrites_a_file_it_cannot_read(self) -> None:
        ReminderStore(self.folder, self.key).add("buy milk")
        with self.assertRaises(ReminderStoreError):
            ReminderStore(self.folder, Fernet.generate_key()).add("other")
        self.assertEqual(1, len(ReminderStore(self.folder, self.key).all()))


class AppApiTest(unittest.TestCase):
    """The routes, through the real web server and its access limits."""

    def setUp(self) -> None:
        temp: tempfile.TemporaryDirectory = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config: str = os.path.join(temp.name, "meshbot.config")
        self._set_token(TOKEN)
        channel = MagicMock()
        channel.role = channel_pb2.Channel.Role.PRIMARY
        channel.settings.name = "Test"
        server: WebServer = WebServer(
            node_db=MagicMock(), iface=MagicMock(), channel=channel, config=MagicMock(),
            data_dir=temp.name, config_file=self.config, bot_name="Bot", tile_cache=MagicMock(),
        )
        self.client = server._app.test_client()

    def _set_token(self, token: str) -> None:
        with open(self.config, "w", encoding="utf-8") as file:
            file.write(f"[meshbot]\nAppApiToken = {token}\n")

    def _add(self, text: str) -> str:
        return self.client.post("/api/v1/reminders", json={"text": text}, headers=AUTH).get_json()["id"]

    def _texts(self) -> list[str]:
        found = self.client.get("/api/v1/reminders", headers=AUTH).get_json()
        return [item["text"] for item in found["reminders"]]

    def test_needs_the_token(self) -> None:
        for headers in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": TOKEN}):
            self.assertEqual(401, self.client.get("/api/v1/reminders", headers=headers).status_code)
        self.assertEqual(200, self.client.get("/api/v1/reminders", headers=AUTH).status_code)

    def test_a_blank_token_closes_the_api(self) -> None:
        self._set_token("")
        for headers in ({}, {"Authorization": "Bearer "}, AUTH):
            self.assertEqual(401, self.client.get("/api/v1/reminders", headers=headers).status_code)

    def test_preflight_is_allowed_and_replies_allow_the_apps(self) -> None:
        preflight = self.client.options("/api/v1/reminders")
        self.assertEqual(200, preflight.status_code)
        self.assertEqual("*", preflight.headers["Access-Control-Allow-Origin"])
        self.assertIn("PATCH", preflight.headers["Access-Control-Allow-Methods"])

    def test_create_read_and_change(self) -> None:
        reminder_id: str = self._add("  buy milk  ")
        url: str = f"/api/v1/reminders/{reminder_id}"
        self.assertEqual("buy milk", self.client.get(url, headers=AUTH).get_json()["text"])
        changed = self.client.patch(url, json={"text": "buy eggs", "done": True}, headers=AUTH).get_json()
        self.assertEqual(("buy eggs", True), (changed["text"], changed["done"]))

    def test_refuses_bad_input(self) -> None:
        url: str = f"/api/v1/reminders/{self._add('one')}"
        for body in ({}, {"text": " "}, {"text": "x" * 501}, {"text": 5}):
            self.assertEqual(400, self.client.post("/api/v1/reminders", json=body, headers=AUTH).status_code)
        for body in ({}, {"done": "yes"}, {"text": ""}, {"done": True, "text": ""}):
            self.assertEqual(400, self.client.patch(url, json=body, headers=AUTH).status_code)
        self.assertEqual(["one"], self._texts())

    def test_only_a_done_reminder_is_deleted(self) -> None:
        url: str = f"/api/v1/reminders/{self._add('one')}"
        self.assertEqual(409, self.client.delete(url, headers=AUTH).status_code)
        self.client.patch(url, json={"done": True}, headers=AUTH)
        self.assertEqual(200, self.client.delete(url, headers=AUTH).status_code)
        self.assertEqual(404, self.client.delete(url, headers=AUTH).status_code)

    def test_purge_deletes_only_the_done_ones(self) -> None:
        done: str = self._add("done")
        self._add("open")
        self.client.patch(f"/api/v1/reminders/{done}", json={"done": True}, headers=AUTH)
        self.assertEqual({"deleted": 1}, self.client.post("/api/v1/reminders/purge", headers=AUTH).get_json())
        self.assertEqual(["open"], self._texts())

    def test_widget_takes_the_token_in_its_body(self) -> None:
        url: str = "/api/v1/widget/reminders"
        done: str = self._add("done")
        self.client.patch(f"/api/v1/reminders/{done}", json={"done": True}, headers=AUTH)
        self._add("buy\nmilk")
        shown = self.client.post(url, json={"token": TOKEN})
        self.assertEqual({"card": "- buy milk", "expanded": "- buy milk"}, shown.get_json())
        for body in ({}, {"token": "wrong"}):
            self.assertEqual(401, self.client.post(url, json=body).status_code)
        self.assertEqual(401, self.client.post("/api/v1/reminders", json={"token": TOKEN, "text": "x"}).status_code)

    def test_widget_fits_the_glasses(self) -> None:
        for number in range(10):
            self._add(f"{number} " + "é" * 100)
        shown = self.client.post("/api/v1/widget/reminders", json={"token": TOKEN}).get_json()
        for size in ("card", "expanded"):
            self.assertLessEqual(len(shown[size].encode("utf-8")), 512)
            self.assertLessEqual(len(shown[size].split("\n")), 8)
        self.assertEqual("+3 more", shown["card"].split("\n")[-1])

    def test_transcribe_needs_setting_up_and_real_audio(self) -> None:
        url: str = "/api/v1/transcribe"
        for audio in (b"", b"odd", bytes(3_840_002)):
            self.assertEqual(400, self.client.post(url, data=audio, headers=AUTH).status_code)
        self.assertEqual(503, self.client.post(url, data=bytes(2), headers=AUTH).status_code)
        self.assertEqual(401, self.client.post(url, data=bytes(2)).status_code)


class TranscriberTest(unittest.TestCase):
    """Running the speech program."""

    def test_returns_its_words(self) -> None:
        done = MagicMock(stdout=b'{"text": "buy milk"}')
        with patch("web.transcriber.subprocess.run", return_value=done) as run:
            self.assertEqual("buy milk", Transcriber(lambda: sys.executable).text(bytes(2)))
        self.assertEqual(bytes(2), run.call_args.kwargs["input"])

    def test_reports_a_program_that_fails(self) -> None:
        with self.assertRaises(TranscribeError):
            Transcriber(lambda: "/no/such/python").text(bytes(2))


if __name__ == "__main__":
    unittest.main()
