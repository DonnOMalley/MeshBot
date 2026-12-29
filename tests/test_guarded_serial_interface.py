"""Nothing can be broadcast on the public primary channel."""
from __future__ import annotations

import unittest
from unittest.mock import patch

from meshtastic import BROADCAST_ADDR, BROADCAST_NUM
from meshtastic.serial_interface import SerialInterface

from common.guarded_serial_interface import GuardedSerialInterface
from common.primary_broadcast_blocked_error import PrimaryBroadcastBlockedError

NODE: str = "!0a1b2c3d"


class GuardedSerialInterfaceTests(unittest.TestCase):
    def setUp(self) -> None:
        # No radio: build the object without connecting and watch the library's send.
        self.iface: GuardedSerialInterface = GuardedSerialInterface.__new__(GuardedSerialInterface)
        patcher = patch.object(SerialInterface, "sendData", autospec=True)
        self.sent = patcher.start()
        self.addCleanup(patcher.stop)

    def test_primary_broadcasts_are_refused(self) -> None:
        attempts = (
            lambda: self.iface.sendText("hi"),
            lambda: self.iface.sendText("hi", channelIndex=0),
            lambda: self.iface.sendText("hi", destinationId=BROADCAST_ADDR),
            lambda: self.iface.sendText("hi", destinationId=BROADCAST_NUM),
            lambda: self.iface.sendText("hi", destinationId="!ffffffff"),
            lambda: self.iface.sendText("hi", destinationId=None),
            lambda: self.iface.sendAlert("hi"),
            lambda: self.iface.sendData(b"hi"),
        )
        for attempt in attempts:
            with self.assertRaises(PrimaryBroadcastBlockedError):
                attempt()
        self.sent.assert_not_called()

    def test_bot_channel_and_direct_messages_are_sent(self) -> None:
        self.iface.sendText("hi", channelIndex=1)
        self.iface.sendText("hi", destinationId=NODE)
        self.iface.sendText("hi", destinationId=0x0A1B2C3D, channelIndex=0)
        self.assertEqual(self.sent.call_count, 3)


if __name__ == "__main__":
    unittest.main()
