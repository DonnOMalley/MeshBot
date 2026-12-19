"""Secondary channel chat stays locked on the web until the ChatPassword is entered."""
from __future__ import annotations
import os
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock
from meshtastic import channel_pb2
from common.chat_history import ChatHistory
from common.constants import _CHAT_LOCKED
from web.web_server import WebServer

KEY: str = "test-passphrase"
PASSWORD: str = "test-chat-password"


class ChatLockTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        channel = channel_pb2.Channel()
        channel.settings.name = "Secret"
        for name in ("primary", "Secret"):
            ChatHistory(name, self.dir, KEY).append("Ann", f"hello from {name}")
        self.iface = MagicMock()
        self.config_path: str = os.path.join(self.dir, "meshbot.config")
        self._set_password(PASSWORD)
        self.server = WebServer(
            node_db=MagicMock(), iface=self.iface, channel=channel, config=MagicMock(),
            bot_name="TestBot", tile_cache=MagicMock(), data_dir=self.dir, passphrase=KEY,
            config_file=self.config_path,
        )
        self.client = self.server._app.test_client()

    def tearDown(self) -> None:
        self.server.detach()
        shutil.rmtree(self.dir, ignore_errors=True)

    def _set_password(self, password: str) -> None:
        with open(self.config_path, "w", encoding="utf-8") as f:
            f.write(f"[meshbot]\nChatPassword = {password}\n")

    def _unlock(self, password: str = PASSWORD):
        return self.client.post("/api/chat-unlock", json={"password": password})

    def test_locked_until_password_entered(self) -> None:
        self.assertEqual(self.client.get("/api/history/primary").status_code, 200)
        for name in ("Secret", "secret", "SECRET"):
            self.assertEqual(self.client.get(f"/api/history/{name}").status_code, 403)
        self.assertEqual(self.client.post("/api/send", json={"text": "hi"}).status_code, 403)
        self.iface.sendText.assert_not_called()
        reply = self.client.post("/api/dm", json={"text": "!last 5 Secret"}).get_json()
        self.assertEqual(reply["response"], _CHAT_LOCKED)
        self.assertTrue(self.client.get("/api/chat-channels").get_json()[1]["locked"])

    def test_wrong_password_stays_locked(self) -> None:
        self.assertEqual(self._unlock("nope").status_code, 401)
        self.assertEqual(self.client.get("/api/history/Secret").status_code, 403)

    def test_stays_locked_with_no_password_set(self) -> None:
        self._set_password("")
        for attempt in ("", KEY):
            self.assertEqual(self._unlock(attempt).status_code, 503)
        self.assertEqual(self.client.get("/api/history/Secret").status_code, 403)
        self.assertEqual(self.client.post("/api/send", json={"text": "hi"}).status_code, 403)
        self.iface.sendText.assert_not_called()

    def test_encryption_key_does_not_unlock(self) -> None:
        self.assertEqual(self._unlock(KEY).status_code, 401)

    def test_changing_password_locks_again(self) -> None:
        self._unlock()
        self._set_password("changed")
        self.assertEqual(self.client.get("/api/history/Secret").status_code, 403)

    def test_right_password_unlocks(self) -> None:
        self.assertEqual(self._unlock().status_code, 200)
        self.assertEqual(self.client.get("/api/history/Secret").get_json()[0]["text"], "hello from Secret")
        self.assertFalse(self.client.get("/api/chat-channels").get_json()[1]["locked"])
        reply = self.client.post("/api/dm", json={"text": "!last 5 Secret"}).get_json()
        # The command reads the default data folder, so only check that it was let through.
        self.assertNotEqual(reply["response"], _CHAT_LOCKED)
        other = self.server._app.test_client()
        self.assertEqual(other.get("/api/history/Secret").status_code, 403)

    def test_lockout_after_repeated_failures(self) -> None:
        for _ in range(5):
            self._unlock("nope")
        self.assertEqual(self._unlock().status_code, 429)


if __name__ == "__main__":
    unittest.main()
