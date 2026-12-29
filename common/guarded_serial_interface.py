"""The radio connection the bot uses: it cannot broadcast on the primary channel."""
from __future__ import annotations

import inspect

from meshtastic import BROADCAST_ADDR, BROADCAST_NUM, mesh_pb2
from meshtastic.serial_interface import SerialInterface

from common.constants import _MSG_PRIMARY_BROADCAST_BLOCKED, _PRIMARY_CHANNEL_INDEX
from common.primary_broadcast_blocked_error import PrimaryBroadcastBlockedError

_NODE_ID_HEX_DIGITS: int = 8


class GuardedSerialInterface(SerialInterface):
    """A ``SerialInterface`` that never publishes on the public primary channel.

    Every send in the meshtastic library (text, alert, position, telemetry,
    waypoint, traceroute) goes through ``sendData``, so refusing there covers
    them all. Messages addressed to one node are still sent.
    """

    # region Protected Functions
    @staticmethod
    def _is_broadcast(destination: int | str | None) -> bool:
        """True when the library would send *destination* to everyone.

        Mirrors how ``MeshInterface._sendPacket`` reads a destination.
        """
        result: bool = destination is None or destination in (BROADCAST_ADDR, BROADCAST_NUM)
        if not result and isinstance(destination, str) and len(destination) >= _NODE_ID_HEX_DIGITS:
            try:
                result = int(destination[-_NODE_ID_HEX_DIGITS:], 16) == BROADCAST_NUM
            except ValueError:
                result = False
        return result
    # endregion Protected Functions

    # region Public Functions
    def sendData(self, data: object, *args: object, **kwargs: object) -> mesh_pb2.MeshPacket:
        """Sends a packet unless it is a broadcast on the primary channel.

        Args:
            data: The payload, as for ``SerialInterface.sendData``.
            *args: The library's other positional arguments.
            **kwargs: The library's keyword arguments.

        Returns:
            The sent packet.

        Raises:
            PrimaryBroadcastBlockedError: The packet would go to everyone on the primary channel.
        """
        call: inspect.BoundArguments = inspect.signature(SerialInterface.sendData).bind(self, data, *args, **kwargs)
        call.apply_defaults()
        if call.arguments["channelIndex"] == _PRIMARY_CHANNEL_INDEX and self._is_broadcast(call.arguments["destinationId"]):
            print(_MSG_PRIMARY_BROADCAST_BLOCKED)
            raise PrimaryBroadcastBlockedError(_MSG_PRIMARY_BROADCAST_BLOCKED)
        return super().sendData(data, *args, **kwargs)
    # endregion Public Functions
