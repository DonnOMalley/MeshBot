"""!last reads a non-primary channel only when broadcast on that channel."""
from __future__ import annotations
import os
import shutil
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch
from meshtastic import channel_pb2
from common.attempt_limiter import AttemptLimiter
from common.chat_history import ChatHistory
from common.constants import _CHAT_UNLOCK_WRONG, _MSG_LAST_CHANNEL_ONLY, _MSG_LAST_DM_INCOMING, _MSG_LAST_USAGE, _PACKET_KEY_WEB_RESPONSES
from common.secret_redactor import SecretRedactor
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
        config_path: str = os.path.join(self.dir, "meshbot.config")
        with open(config_path, "w", encoding="utf-8") as f:
            f.write("[meshbot]\nChatPassword = open sesame\n")
        self.commands = BotCommands(MagicMock(), MagicMock(node_id=BOT), channel, data_dir=self.dir, config_file=config_path)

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

    def test_dm_with_the_password(self) -> None:
        self.assertIn("hello from Secret", self._send("5 Secret open sesame", BOT, 0)[0])

    def test_dm_with_a_wrong_password_locks_out(self) -> None:
        for _ in range(5):
            self.assertEqual(self._send("5 Secret nope", BOT, 0), [_CHAT_UNLOCK_WRONG])
        self.assertNotIn("hello", self._send("5 Secret open sesame", BOT, 0)[0])

    def test_password_is_ignored_on_another_channel(self) -> None:
        self.assertNotIn("hello", " ".join(self._send("5 Secret open sesame", "^all", 0)))

    def test_password_opens_no_other_channel(self) -> None:
        ChatHistory("Other", self.dir).append("Ann", "hello from Other")
        self.assertEqual(self._send("5 Other open sesame", BOT, 0), [_MSG_LAST_CHANNEL_ONLY.format(channel="Other")])

    def test_simultaneous_guesses_stay_within_the_limit(self) -> None:
        limiter: AttemptLimiter = AttemptLimiter(5, 900.0)
        with ThreadPoolExecutor(20) as pool:
            waits: list[float] = list(pool.map(lambda _: limiter.attempt("1.2.3.4", False), range(100)))
        self.assertEqual(waits.count(0.0), 5)

    def test_purge_forgets_expired_clients_only(self) -> None:
        limiter: AttemptLimiter = AttemptLimiter(5, 900.0)
        with patch("common.attempt_limiter.time.time", return_value=1000.0):
            limiter.attempt("old", False)
        with patch("common.attempt_limiter.time.time", return_value=1800.0):
            limiter.attempt("new", False)
        with patch("common.attempt_limiter.time.time", return_value=1901.0):
            limiter.purge()
        self.assertEqual(list(limiter._failures), ["new"])

    def test_password_is_redacted_from_logs(self) -> None:
        for text in ("!last 5 Secret open sesame", "LAST 5 Secret pw", "!last Secret pw"):
            self.assertNotIn("Secret", SecretRedactor.text(text))
            packet: dict = {"raw": text, "decoded": {"text": text, "payload": text.encode()}}
            self.assertNotIn("Secret", str(SecretRedactor.packet(packet)))
        self.assertEqual(SecretRedactor.text("!last 5 Secret"), "!last 5 Secret")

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
