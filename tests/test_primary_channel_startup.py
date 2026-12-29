"""The bot never attaches to the primary channel, at startup or after a reconnect."""
from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from meshtastic import channel_pb2

import meshbot


def _channel(index: int, name: str) -> channel_pb2.Channel:
    channel: channel_pb2.Channel = channel_pb2.Channel()
    channel.index = index
    channel.settings.name = name
    return channel


class PrimaryChannelStartupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir: str = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.channels: list = [_channel(0, "LongFast"), _channel(1, "Club")]

    def _run(self, channel_name: str | None, hidden: bool = False) -> dict[str, MagicMock]:
        """Runs main() through startup, one lost connection and Ctrl+C, with no radio."""
        args = MagicMock(channel=channel_name, hide_secondary_channels=hidden, no_node_init=True,
                         verbose=False, web_url="localhost", web_port=7331)
        connection = MagicMock()
        connection.wait.side_effect = [True, KeyboardInterrupt]
        mocks: dict[str, MagicMock] = {}
        names: tuple[str, ...] = (
            "ConsoleLogger", "GuardedSerialInterface", "NodeConfiguration", "NodeInitializer", "NodeDatabase",
            "ZenQuotesApi", "TodayInHistoryApi", "ChatHistory", "BotBroadcaster", "ChannelMonitor", "DMMonitor",
            "NodeMonitor", "UserCommands", "TileCache", "WebServer",
        )
        for name in names:
            patcher = patch.object(meshbot, name)
            mocks[name] = patcher.start()
            self.addCleanup(patcher.stop)
        mocks["NodeConfiguration"].return_value.channels = self.channels
        with patch.object(meshbot, "AppArguments", return_value=args), \
                patch.object(meshbot, "ConnectionMonitor", return_value=connection), \
                patch.object(meshbot, "_WEB_RELOAD_PID_FILE", os.path.join(self.dir, "pid")), \
                patch.object(meshbot.signal, "signal"), patch.object(meshbot.time, "sleep"):
            meshbot.main()
        return mocks

    def _monitored(self, mocks: dict[str, MagicMock]) -> list[int]:
        return [c.kwargs["channel"].index for c in mocks["ChannelMonitor"].call_args_list]

    def test_no_bot_channel_stays_listen_only_after_reconnect(self) -> None:
        for name, hidden in ((None, False), ("Club", True), ("primary", False), ("(Primary)", False),
                             ("LongFast", False), ("Missing", False)):
            with self.subTest(channel=name, hidden=hidden):
                mocks = self._run(name, hidden)
                self.assertEqual(self._monitored(mocks), [0, 0])
                for call in mocks["ChannelMonitor"].call_args_list:
                    self.assertIsNone(call.kwargs["user_defined_commands"])
                mocks["BotBroadcaster"].assert_not_called()
                mocks["DMMonitor"].assert_not_called()

    def test_bot_channel_is_rebuilt_beside_primary(self) -> None:
        mocks = self._run("Club")
        self.assertEqual(self._monitored(mocks), [0, 1, 0, 1])
        self.assertEqual(mocks["WebServer"].return_value.update_iface.call_args.args[1].index, 1)
        posted = mocks["BotBroadcaster"].return_value
        self.assertEqual(posted.send_welcome_message.call_args.args[0].index, 1)


if __name__ == "__main__":
    unittest.main()
