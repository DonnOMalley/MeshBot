from __future__ import annotations
from typing import Callable, Optional

from meshtastic.mesh_interface import MeshInterface

from common.chat_history import ChatHistory
from common.meshtastic_helper import MeshtasticHelper
from common.constants import (
    CHANNEL_NAME_PRIMARY,
    _MSG_LAST_CHANNEL_ONLY,
    _CHAT_HISTORY_LINE_FORMAT,
    _CMD_LAST_MAX_MESSAGES,
    _HELLO_RESPONSE_NO_PARAMS,
    _HELLO_RESPONSE_WITH_PARAMS,
    _MSG_LAST_NOT_FOUND,
    _MSG_LAST_USAGE,
    _NODE_DB_DIR,
    _PACKET_KEY_DECODED,
    _PACKET_KEY_TRACE_ROUTE,
    _PACKET_KEY_TRACE_ROUTE_BACK,
    _PACKET_KEY_TRACE_SNR_BACK,
    _PACKET_KEY_TRACE_SNR_TOWARDS,
    _PACKET_KEY_TRACEROUTE,
    _PING_RESPONSE,
    _TEST_RESPONSE,
    _TEST_RESPONSE_DIRECT,
    _TRACE_DIRECT,
    _TRACE_JOIN_SEP,
    _TRACE_LABEL_BOT,
    _TRACE_LABEL_YOU,
    _TRACE_RESULT_FORMAT,
    _TRACE_RESULT_NO_BACK_FORMAT,
    _TRACE_SNR_LINE_BACK,
    _TRACE_SNR_LINE_FWD,
    _TRACE_SNR_SCALE,
    _TRACE_SNR_VALUE_FORMAT,
    _TRACE_SNR_VALUE_SEP,
    _WEB_RESPONSE,
)
from messaging.last_command_result import LastCommandResult


class BotCommandHelper:
    """Provides the pure command logic for all built-in bot commands.

    Computes response messages and reads data for each command without
    performing any mesh transmissions. This separation allows the same
    logic to be reused by both the Meshtastic command handlers and the
    web dashboard without requiring a live interface for sending.
    """

    # region Protected Variables
    _iface: MeshInterface
    _data_dir: str
    _passphrase: Optional[str]
    _web_url: str
    # endregion Protected Variables

    # region Constructor
    def __init__(
        self,
        iface: MeshInterface,
        data_dir: str = _NODE_DB_DIR,
        passphrase: Optional[str] = None,
        web_url: str = "",
    ) -> None:
        """Initialises the helper with shared command context.

        Args:
            iface: The active MeshInterface used for node label resolution in
                   traceroute formatting. Not used for sending messages.
            data_dir: Directory containing chat history files.
            passphrase: Optional passphrase for decrypting encrypted history files.
            web_url: Full URL of the web dashboard, returned verbatim by the web command.
        """
        self._iface = iface
        self._data_dir = data_dir
        self._passphrase = passphrase
        self._web_url = web_url
    # endregion Constructor

    # region Private Functions
    def _node_label(self, node_num: int) -> str:
        """Resolves a short display label for a node given its numeric ID.

        Args:
            node_num: The integer node number to resolve.

        Returns:
            The node's short name if found in the interface table, otherwise
            the '!hex' node ID string.
        """
        node_id: str = MeshtasticHelper.get_node_id_from_node_num(node_num)
        label: str = node_id
        if self._iface.nodes:
            node_data: dict | None = self._iface.nodes.get(node_id)
            if node_data is not None:
                short_name: str = node_data.get("user", {}).get("shortName", "")
                if short_name:
                    label = short_name
        return label

    def _format_snr_lines(self, snr_towards: list[int], snr_back: list[int]) -> str:
        """Formats SNR readings from a traceroute into appended dB annotation lines.

        Args:
            snr_towards: Raw SNR values (int8 × 4) for each hop on the forward route.
            snr_back: Raw SNR values (int8 × 4) for each hop on the return route.

        Returns:
            A string with zero, one, or two SNR lines prefixed by a newline,
            or an empty string when no SNR data is present.
        """
        fwd_values: str = _TRACE_SNR_VALUE_SEP.join(
            _TRACE_SNR_VALUE_FORMAT.format(snr=v / _TRACE_SNR_SCALE) for v in snr_towards
        )
        back_values: str = _TRACE_SNR_VALUE_SEP.join(
            _TRACE_SNR_VALUE_FORMAT.format(snr=v / _TRACE_SNR_SCALE) for v in snr_back
        )
        suffix: str = ""
        if fwd_values:
            suffix = suffix + _TRACE_SNR_LINE_FWD.format(values=fwd_values)
        if back_values:
            suffix = suffix + _TRACE_SNR_LINE_BACK.format(values=back_values)
        return suffix
    # endregion Private Functions

    # region Public Functions
    def compute_hello(self, display_name: str, params: str) -> str:
        """Builds the hello command response message.

        Args:
            display_name: The resolved display name of the sender.
            params: Any extra text passed after the command name (may be empty).

        Returns:
            A greeting string that includes the params when non-empty, or a
            plain hello greeting otherwise.
        """
        result: str
        if params:
            result = _HELLO_RESPONSE_WITH_PARAMS.format(display_name=display_name, params=params)
        else:
            result = _HELLO_RESPONSE_NO_PARAMS.format(display_name=display_name)
        return result

    def compute_ping(self) -> str:
        """Returns the ping command response message.

        Returns:
            The fixed pong response string.
        """
        return _PING_RESPONSE

    def compute_test(self, hop_count: int) -> str:
        """Builds the test command response message.

        Args:
            hop_count: The number of hops the incoming packet travelled.

        Returns:
            A direct-connect message when hop_count is zero, otherwise a
            formatted hop count string.
        """
        result: str
        if hop_count == 0:
            result = _TEST_RESPONSE_DIRECT
        else:
            result = _TEST_RESPONSE.format(hop_count=hop_count)
        return result

    def compute_web(self) -> str:
        """Returns the web dashboard URL command response message.

        Returns:
            The formatted web dashboard URL string using the URL supplied at
            construction time.
        """
        return _WEB_RESPONSE.format(web_url=self._web_url)

    def _split_password(self, text: str, monitored_channel: str) -> tuple[str, str]:
        """Splits ``<channel> [password]`` into its two parts."""
        prefix: str = f"{monitored_channel.lower()} "
        words: list[str] = text.split(None, 1)
        name_length: int = len(monitored_channel) if monitored_channel and text.lower().startswith(prefix) else len(words[0])
        return text[:name_length], text[name_length:].strip()

    def compute_last(
        self,
        params: str,
        request_channel: str | None = None,
        monitored_channel: str = "",
        check_password: Callable[[str], str | None] | None = None,
    ) -> LastCommandResult:
        """Parses and resolves the !last command, reading the requested chat history.

        Validates the parameter string, caps the count to the per-command maximum,
        and reads the channel history from disk. The returned messages are ordered
        oldest-first, ready for sequential delivery.

        Args:
            params: The raw parameter string from the command (e.g. '5 OMalleyLand'). The channel name may
                    be left out when *request_channel* is given.
            request_channel: Name of the channel the command was broadcast on, or
                             None for a DM or web request. Only the primary
                             channel's history may be read from anywhere else.
            monitored_channel: The bot's channel name, used to tell the channel
                               from the password when the name has spaces.
            check_password: Given for a DM only. Takes the password typed after
                            the channel name and returns None when it is right,
                            otherwise the message to send back.

        Returns:
            A LastCommandResult containing either a single error_message (on invalid
            input, a disallowed request or missing history) or the resolved list of messages.
        """
        parts: list[str] = params.strip().split(None, 1)
        # A command sent on a channel means that channel unless it names another.
        if len(parts) == 1 and request_channel is not None:
            parts.append(request_channel)
        valid: bool = len(parts) == 2 and parts[0].isdigit() and int(parts[0]) > 0
        result: LastCommandResult
        if not valid:
            result = LastCommandResult(error_message=_MSG_LAST_USAGE)
        else:
            original_count: int = int(parts[0])
            channel_name: str = parts[1]
            password: str = ""
            if check_password is not None:
                channel_name, password = self._split_password(parts[1], monitored_channel)
            allowed: set[str] = {CHANNEL_NAME_PRIMARY, (request_channel or CHANNEL_NAME_PRIMARY).lower()}
            refusal: str | None = None
            if channel_name.lower() not in allowed:
                # The password belongs to the bot's own channel and opens no other history.
                if password and check_password is not None and channel_name.lower() == monitored_channel.lower():
                    refusal = check_password(password)
                else:
                    refusal = _MSG_LAST_CHANNEL_ONLY.format(channel=channel_name)
            if refusal is not None:
                result = LastCommandResult(error_message=refusal)
            else:
                was_capped: bool = original_count > _CMD_LAST_MAX_MESSAGES
                count: int = _CMD_LAST_MAX_MESSAGES if was_capped else original_count
                messages: list[dict] = ChatHistory.read_last(channel_name, count, self._data_dir, self._passphrase)
                if not messages:
                    result = LastCommandResult(error_message=_MSG_LAST_NOT_FOUND.format(channel=channel_name))
                else:
                    formatted: list[str] = [
                        _CHAT_HISTORY_LINE_FORMAT.format(
                            timestamp=m["timestamp"], sender=m["sender"], text=m["text"]
                        ).rstrip("\n")
                        for m in reversed(messages)
                    ]
                    result = LastCommandResult(
                        messages=formatted,
                        was_capped=was_capped,
                        original_count=original_count,
                        channel_name=channel_name,
                    )
        return result

    def format_traceroute(self, packet: dict) -> str:
        """Formats a raw traceroute response packet into a human-readable string.

        Args:
            packet: The raw Meshtastic traceroute response packet.

        Returns:
            A formatted string describing the full route, SNR readings, and relay count.
        """
        traceroute: dict = packet.get(_PACKET_KEY_DECODED, {}).get(_PACKET_KEY_TRACEROUTE, {})
        route: list[int] = traceroute.get(_PACKET_KEY_TRACE_ROUTE, [])
        route_back: list[int] = traceroute.get(_PACKET_KEY_TRACE_ROUTE_BACK, [])
        snr_towards: list[int] = traceroute.get(_PACKET_KEY_TRACE_SNR_TOWARDS, [])
        snr_back_values: list[int] = traceroute.get(_PACKET_KEY_TRACE_SNR_BACK, [])
        result: str
        if not route and not route_back:
            result = _TRACE_DIRECT
        else:
            route_labels: list[str] = [_TRACE_LABEL_BOT] + [self._node_label(n) for n in route] + [_TRACE_LABEL_YOU]
            route_str: str = _TRACE_JOIN_SEP.join(route_labels)
            relay_count: int = len(route)
            if route_back:
                back_labels: list[str] = [_TRACE_LABEL_YOU] + [self._node_label(n) for n in route_back] + [_TRACE_LABEL_BOT]
                back_str: str = _TRACE_JOIN_SEP.join(back_labels)
                result = _TRACE_RESULT_FORMAT.format(route=route_str, back=back_str, relays=relay_count)
            else:
                result = _TRACE_RESULT_NO_BACK_FORMAT.format(route=route_str, relays=relay_count)
        result = result + self._format_snr_lines(snr_towards, snr_back_values)
        return result
    # endregion Public Functions
