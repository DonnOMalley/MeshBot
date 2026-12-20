from __future__ import annotations
from common.constants import (
    CMD_LAST,
    _EXCLAMATION_PREFIX,
    _PACKET_KEY_DECODED,
    _PACKET_KEY_TEXT,
    _REDACTED_LAST_COMMAND,
)


class SecretRedactor:
    """Blanks the channel password out of ``!last`` messages before they are logged."""

    # region Public Functions
    @staticmethod
    def text(text: str) -> str:
        """Returns *text*, replaced when it may carry a password.

        ``!last <count> <channel>`` is left alone; anything longer, or with the
        count missing, is replaced.

        Args:
            text: A received message.
        """
        words: list[str] = text.strip().removeprefix(_EXCLAMATION_PREFIX).split()
        secret: bool = (
            len(words) > 2
            and words[0].lower() == CMD_LAST
            and (len(words) > 3 or not words[1].isdigit())
        )
        return _REDACTED_LAST_COMMAND if secret else text

    @staticmethod
    def packet(packet: dict) -> dict:
        """Returns a copy of *packet* that is safe to print.

        Packets without a password are returned unchanged. Otherwise the raw
        protobuf and payload, which repeat the text, are dropped.

        Args:
            packet: The raw Meshtastic packet dictionary.
        """
        decoded: dict = packet.get(_PACKET_KEY_DECODED, {})
        text: str = decoded.get(_PACKET_KEY_TEXT, "")
        result: dict = packet
        if SecretRedactor.text(text) != text:
            result = {key: value for key, value in packet.items() if key != "raw"}
            result[_PACKET_KEY_DECODED] = {
                **{key: value for key, value in decoded.items() if key != "payload"},
                _PACKET_KEY_TEXT: _REDACTED_LAST_COMMAND,
            }
        return result
    # endregion Public Functions
