"""!last reads a non-primary channel only when broadcast on that channel."""
from __future__ import annotations
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from meshtastic import channel_pb2
from common.chat_history import ChatHistory
from common.constants import _MSG_LAST_CHANNEL_ONLY, _MSG_LAST_DM_INCOMING, _MSG_LAST_USAGE, _PACKET_KEY_WEB_RESPONSES
from messaging.bot_commands import BotCommands

BOT: str = "!b0b0b0b0"
SENDER: str = "!12345678"
REFUSED: str = _MSG_LAST_CHANNEL_ONLY.format(channel="Secret")


class LastCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        for name in ("primary", "Secret"):
            ChatHistory(name, self.dir).append("Ann", f"hello from {name}")
        channel = channel_pb2.Channel()
        channel.settings.name = "Secret"
        channel.index = 1
        self.commands = BotCommands(MagicMock(), MagicMock(node_id=BOT), channel, data_dir=self.dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.dir, ignore_errors=True)

    def _send(self, params: str, to_id: str, channel: int) -> list[str]:
        packet: dict = {"fromId": SENDER, "toId": to_id, "channel": channel, "decoded": {}}
        with patch("messaging.bot_commands.MeshtasticHelper.send_text_message") as send, \
                patch("messaging.bot_commands.threading.Timer") as timer:
            self.commands._cmd_last(SENDER, params, packet)
        sent: list[str] = [call.kwargs["message"] for call in send.call_args_list]
        return sent + [call.kwargs["kwargs"]["message"] for call in timer.call_args_list]

    def test_allowed_on_the_channel(self) -> None:
        sent: list[str] = self._send("5 secret", "^all", 1)
        self.assertEqual(sent[0], _MSG_LAST_DM_INCOMING.format(count=1, channel="secret"))
        self.assertIn("hello from Secret", sent[1])

    def test_defaults_to_the_channel_it_was_sent_on(self) -> None:
        sent: list[str] = self._send("5", "^all", 1)
        self.assertEqual(sent[0], _MSG_LAST_DM_INCOMING.format(count=1, channel="Secret"))
        self.assertIn("hello from Secret", sent[1])

    def test_named_channel_wins_over_the_default(self) -> None:
        self.assertIn("hello from primary", self._send("5 primary", "^all", 1)[1])

    def test_dm_without_a_channel_gets_usage(self) -> None:
        self.assertEqual(self._send("5", BOT, 1), [_MSG_LAST_USAGE])

    def test_refused_by_dm_or_another_channel(self) -> None:
        for to_id, channel in ((BOT, 1), (BOT, 0), ("^all", 0), ("^all", 2)):
            self.assertEqual(self._send("5 Secret", to_id, channel), [REFUSED])

    def test_refused_from_the_web(self) -> None:
        packet: dict = {"fromId": "!fe000001", "toId": BOT, "decoded": {}}
        self.commands._cmd_last("!fe000001", "5 Secret", packet)
        self.assertEqual(packet["decoded"][_PACKET_KEY_WEB_RESPONSES], [REFUSED])

    def test_primary_allowed_by_dm(self) -> None:
        self.assertIn("hello from primary", self._send("5 primary", BOT, 0)[0])


if __name__ == "__main__":
    unittest.main()
