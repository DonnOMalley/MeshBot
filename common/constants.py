"""Shared constants used across the DAMNBot application."""

from meshtastic import channel_pb2

# region CLI Arguments
_ARG_BOT_NAME: str = "bot_name"
_ARG_BOT_DESCRIPTION: str = "--BotDescription"
_ARG_CASE_SENSITIVE: str = "--CaseSensitive"
_ARG_CHANNEL: str = "--Channel"
_ARG_CONFIG: str = "--Config"
_ARG_ENCRYPTION_KEY: str = "--EncryptionKey"
_ARG_EXCLUDE_OOTB: str = "--ExcludeOOTB"
_ARG_NO_NODE_INIT: str = "--NoNodeInit"
_ARG_NODE_RETENTION_DAYS: str = "--NodeRetentionDays"
_ARG_RANGE_TEST_DELAY: str = "--RangeTestDelay"
_ARG_RANGE_TEST_REQUESTS: str = "--RangeTestRequests"
_ARG_HIDE_SECONDARY_CHANNELS: str = "--HideSecondaryChannels"
_ARG_VERBOSE: str = "--Verbose"
_ARG_WEB_PORT: str = "--WebPort"
_ARG_WEB_URL: str = "--WebUrl"
_ARG_ZEN_QUOTES_POLL_INTERVAL: str = "--ZenQuotesPollInterval"

_DEFAULT_BOT_DESCRIPTION: str = "Damn Are Mesh Nerds"
_DEFAULT_CONFIG_FILE: str = "meshbot.config"
_CONFIG_SECTION: str = "meshbot"
# A secret can be kept out of the config file: "<key>File" names a file that holds it.
# The keys that allow this are listed in _SECRET_CONFIG_KEYS.
_SECRET_FILE_SUFFIX: str = "File"
_CONFIG_BROKEN: str = "[CONFIG] Couldn't read the config file; the site stays limited until it is fixed."
_SECRET_FILE_UNREADABLE: str = "[CONFIG] Couldn't read the secret file named by {key}."

_APP_DESCRIPTION: str = "A configurable Meshtastic channel bot."
_APP_EPILOG: str = (
    "Examples:\n"
    "  python meshbot.py DAMNbot\n"
    "  python meshbot.py DAMNbot --Channel primary\n"
    "  python meshbot.py DAMNbot --Channel MyMesh --CaseSensitive\n"
    "  python meshbot.py DAMNbot --Channel MyMesh --ExcludeOOTB\n"
    "  python meshbot.py DAMNbot --Channel MyMesh --Verbose\n"
    "  python meshbot.py DAMNbot --NodeRetentionDays 60\n"
    "  python meshbot.py DAMNbot --EncryptionKey mysecret\n"
    "  python meshbot.py DAMNbot --WebUrl 192.168.1.100 --WebPort 8080\n"
    "  python meshbot.py --Config path/to/my.config\n"
    "  python meshbot.py  (uses meshbot.config in current directory if present)\n"
    "\n"
    "Config file format (INI, section [meshbot]):\n"
    "  bot_name          = DAMNbot\n"
    "  bot_description   = Damn Are Mesh Nerds\n"
    "  Channel           = MyMesh\n"
    "  HideSecondaryChannels = false\n"
    "  CaseSensitive     = false\n"
    "  ExcludeOOTB       = false\n"
    "  NoNodeInit        = false\n"
    "  NodeRetentionDays = 30\n"
    "  EncryptionKey     = mysecret\n"
    "  Verbose           = false\n"
    "  WebUrl            = localhost\n"
    "  WebPort           = 7331\n"
    "  RangeTestRequests = 5\n"
    "  RangeTestDelay    = 1\n"
    "  ZenQuotesPollInterval = 60\n"
)
_HELP_BOT_NAME: str = (
    "The display name for the bot. Used as the command prefix (@BotName) and in "
    "lifecycle messages sent to the channel. May be omitted when bot_name is set "
    "in a config file."
)
_HELP_BOT_DESCRIPTION: str = (
    "Short description shown alongside the bot name in the web dashboard header. "
    "Defaults to \"Damn Are Mesh Nerds\" when omitted."
)
_HELP_CONFIG: str = (
    "Path to an INI config file supplying default argument values. "
    "If omitted, 'meshbot.config' in the current directory is used automatically "
    "when it exists. Command-line arguments always override config file values."
)
_HELP_CASE_SENSITIVE: str = (
    "When set, the bot prefix and command names must match exactly as typed, "
    "including letter case. By default the checks are case-insensitive."
)
_HELP_CHANNEL: str = (
    "Name of the channel to monitor. When provided the bot connects directly "
    "without prompting for a channel index. Use 'primary' for the primary channel."
)
_HELP_EXCLUDE_OOTB: str = (
    "When set, the out-of-the-box default commands (ping, test) are not registered. "
    "Only the hello command remains active by default."
)
_HELP_NO_NODE_INIT: str = (
    "When set, skips all node configuration changes on startup and shutdown. "
    "The device is left exactly as it is — no required settings are applied and "
    "no original configuration is restored on exit."
)
_HELP_VERBOSE: str = (
    "When set, enables verbose console output. Prints received messages, "
    "dispatched commands, and sent message notifications to the console."
)
_HELP_NODE_RETENTION_DAYS: str = (
    "Number of days without activity before a node is removed from the local "
    "database. Defaults to 30 days."
)
_HELP_ENCRYPTION_KEY: str = (
    "Passphrase used to encrypt and decrypt local data files. "
    "When omitted, data is stored as plain text. "
    "For security, prefer setting this in the config file rather than on the command line."
)
_HELP_WEB_PORT: str = (
    "Port number the web portal listens on. Defaults to 7331, also when left blank "
    "in the config file (WebPort =)."
)
_HELP_HIDE_SECONDARY_CHANNELS: str = (
    "When set, secondary channels are hidden from the chat, dashboard, and settings pages "
    "of the web portal. Only the primary channel is shown."
)
_HELP_WEB_URL: str = (
    "Hostname or address shown in the console and shared on the mesh. A full URL "
    "(https://example.com/mesh) is shared as given, with no port. Defaults to 'localhost'."
)
_HELP_RANGE_TEST_REQUESTS: str = (
    "Number of messages sent by the !range command. Min 1, max 10. Defaults to 5."
)
_HELP_RANGE_TEST_DELAY: str = (
    "Delay in minutes between each !range test message. Min 1, max 10. Defaults to 1."
)
_HELP_ZEN_QUOTES_POLL_INTERVAL: str = (
    "Interval in minutes between automatic ZenQuotes API polls. Defaults to 60."
)
# endregion CLI Arguments

# region Bot Command Names
CMD_LIST: str = "cmdList"
CMD_HELLO: str = "hello"
CMD_PING: str = "ping"
CMD_TEST: str = "test"
CMD_LAST: str = "last"
CMD_TRACE: str = "trace"
CMD_WEB: str = "web"
CMD_JOKE: str = "joke"
CMD_AFFIRM: str = "affirm"
CMD_RANGE: str = "range"
CMD_TIPS: str = "tips"
CMD_TIH: str = "tih"
CMD_TIH_LINK: str = "tih_link"
CMD_EVENT: str = "event"
CMD_EVENTS: str = "events"
CMD_EVENT_INFO: str = "eventinfo"
_EXCLAMATION_PREFIX: str = "!"
# endregion Bot Command Names

# region Channel Names
CHANNEL_NAME_PRIMARY: str = "primary"
# The primary channel is public: the bot listens there and never publishes to it.
_PRIMARY_CHANNEL_INDEX: int = 0
_MSG_PRIMARY_BROADCAST_BLOCKED: str = "[BOT] Refused to publish on the public primary channel."
_MSG_PRIMARY_NOT_BOT_CHANNEL: str = "[BOT] '{name}' is the primary channel, which is listen-only. The bot will not answer or post there."
_WEB_ERR_PRIMARY_SEND: str = "Messages can't be sent on the public primary channel."
# endregion Channel Names

# region Application Messages (Startup)
_VERBOSE_ARGS_MESSAGE: str = (
    "[ARGS] bot_name={bot_name} | bot_description={bot_description} | channel={channel} | "
    "CaseSensitive={case_sensitive} | ExcludeOOTB={exclude_ootb} | NoNodeInit={no_node_init} | "
    "NodeRetentionDays={node_retention_days} | Encrypted={encrypted} | Verbose={verbose} | "
    "WebUrl={web_url} | WebPort={web_port} | HideSecondaryChannels={hide_secondary_channels} | "
    "RangeTestRequests={range_test_requests} | RangeTestDelay={range_test_delay} | "
    "ZenQuotesPollInterval={zen_quotes_poll_interval}"
)
# endregion Application Messages (Startup)

# region Application Settings
_MONITOR_POLL_INTERVAL: float = 0.1
_CHECKIN_INTERVAL: float = 604800.0
_RECONNECT_DELAY_SECONDS: float = 5.0
_MESH_MAX_MESSAGE_CHARS: int = 228
# endregion Application Settings

# region Application Messages
_STARTUP_MESSAGE: str = "Connecting to Meshtastic device via serial..."
_NODE_IDENTITY_MESSAGE: str = "Bot node: {long_name} ({short_name}) [{node_id}]"
_CHANNEL_PROMPT: str = "\nEnter the index of the channel to use: "
_MSG_NO_SERIAL_DEVICE: str = (
    "No Meshtastic device found on any serial port. "
    "Ensure the device is connected via USB and try again."
)
_MSG_SERIAL_CONNECTION_ERROR: str = "Failed to open serial connection to Meshtastic device: {error}"
_MSG_NO_VALID_INDEX: str = "No valid index entered. No message sent."
_MSG_CHANNEL_NOT_FOUND_INDEX: str = "Channel index {index} not found in the active channel list. No message sent."
_MSG_CHANNEL_NOT_FOUND_NAME: str = "Channel '{name}' not found in the active channel list. No message sent."
_MSG_DISCONNECTED: str = "\nDisconnected."
_MSG_BOT_STARTED: str = "\n{bot_name} is running on channel '{channel_name}'."
_MSG_STOP_APPLICATION: str = "\nPress Ctrl+C to stop...\n"
_MSG_BOT_COMMAND_LIST_DM_SENT: str = "Command List sent in DM."
_MSG_RECONNECT_ATTEMPT: str = "[BOT] Serial connection lost. Reconnecting in {delay:.0f}s..."
_MSG_RECONNECT_SUCCESS: str = "[BOT] Reconnected to device."
_MSG_RECONNECT_FAILED: str = "[BOT] Reconnect attempt failed: {error}. Retrying in {delay:.0f}s..."
# endregion Application Messages

# region Pubsub Event Names
_EVENT_CONNECTION_LOST: str = "meshtastic.connection.lost"
_EVENT_TEXT: str = "meshtastic.receive.text"
_EVENT_DATA: str = "meshtastic.receive.data"
_EVENT_TRACEROUTE: str = "meshtastic.receive.traceroute"
# endregion Pubsub Event Names

# region Packet Keys
_PACKET_KEY_ID: str = "id"
_PACKET_KEY_FROM_ID: str = "fromId"
_PACKET_KEY_FROM_NUM: str = "from"
_PACKET_KEY_DECODED: str = "decoded"
_PACKET_KEY_PORTNUM: str = "portnum"
_PACKET_KEY_PAYLOAD: str = "payload"
_PACKET_KEY_TEXT: str = "text"
_PACKET_KEY_HOP_START: str = "hopStart"
_PACKET_KEY_HOP_LIMIT: str = "hopLimit"
_PACKET_KEY_CHANNEL: str = "channel"
_PACKET_KEY_TO_ID: str = "toId"
_BROADCAST_ID: str = "^all"
_PACKET_KEY_TRACEROUTE: str = "traceroute"
_PACKET_KEY_TRACE_ROUTE: str = "route"
_PACKET_KEY_TRACE_ROUTE_BACK: str = "routeBack"
_PACKET_KEY_TRACE_SNR_TOWARDS: str = "snrTowards"
_PACKET_KEY_TRACE_SNR_BACK: str = "snrBack"
_PACKET_KEY_WEB_RESPONSES: str = "webResponses"
_PACKET_KEY_REPLY_ID: str = "replyId"
_PACKET_KEY_RX_TIME: str = "rxTime"
_PACKET_KEY_USER: str = "user"
_PACKET_KEY_POSITION: str = "position"
_PACKET_KEY_LATITUDE_I: str = "latitudeI"
_PACKET_KEY_LONGITUDE_I: str = "longitudeI"
_NODE_KEY_LAST_HEARD: str = "lastHeard"
_NODE_KEY_HOPS_AWAY: str = "hopsAway"
_USER_KEY_ID: str = "id"
_USER_KEY_LONG_NAME: str = "longName"
_USER_KEY_SHORT_NAME: str = "shortName"
_USER_KEY_ROLE: str = "role"
_USER_KEY_HW_MODEL: str = "hwModel"
# endregion Packet Keys

# region Packet Types
_PACKET_TYPE_CHANNEL: str = "channel"
_PACKET_TYPE_DM: str = "dm"
# endregion Packet Types

# region Node Display Formats
_FORMAT_SHORT_NAME: str = "({short_name})"
# endregion Node Display Formats

# region Geographic Scales
_LATITUDE_SCALE: float = 1e-7
_LONGITUDE_SCALE: float = 1e-7
# endregion Geographic Scales

# region Channel List Display
_MSG_NO_CHANNELS: str = "No active channels found on this node."
_CHANNEL_LIST_HEADER: str = f"\n{'Index':<8} {'Name':<20} {'Role':<12} {'UpLink / DownLink'}"
_CHANNEL_LIST_SEPARATOR: str = "-" * 56
_CHANNEL_LIST_ROW: str = "{index:<8} {name:<20} {role:<12} {uplink} / {downlink}"
_CHANNEL_NAME_PRIMARY_LABEL: str = "(primary)"
_CHANNEL_NAME_FORMAT: str = "channel_{index}"
_ROLE_NAMES: dict[int, str] = {
    v.number: v.name
    for v in channel_pb2.Channel.DESCRIPTOR.fields_by_name["role"].enum_type.values
}
# endregion Channel List Display

# region Channel Monitor Messages
_MSG_IGNORED: str = "[BOT] Message ignored (no '{cmdPrefix}' prefix to indicate a command.): {text}"
_MSG_UNKNOWN_COMMAND: str = "[BOT] Unknown command '{command}' from {sender}."
_MSG_CHANNEL_COMMAND_RECEIVED: str = "[BOT] Command '{command}' received from {sender} | params: '{params}'"
_MSG_CHANNEL_MONITORING_STARTED: str = "\nMonitoring channel '{channel_name}' (index {index})."
_MSG_CHANNEL_MONITOR_STOPPING: str = "\nStopping channel monitor..."
_MSG_CHANNEL_MONITOR_STOPPED: str = "\nChannel monitor stopped."
_MSG_CHANNEL_TEXT_RECEIVED: str = "[TEXT] From {sender}: {text}"
_MSG_CHANNEL_DATA_RECEIVED: str = "[DATA] From {sender} on portnum {portnum}: {payload}"
# endregion Channel Monitor Messages

# region DM Monitor Messages
_MSG_DM_MONITORING_STARTED: str = "\nMonitoring direct messages(dm)."
_MSG_DM_MONITOR_STOPPING: str = "\nStopping DM monitor..."
_MSG_DM_MONITOR_STOPPED: str = "\nDM monitor stopped."
_MSG_DM_TEXT_RECEIVED: str = "[DM] From {sender}: {text}"
_MSG_DM_DATA_RECEIVED: str = "[DM DATA] From {sender} on portnum {portnum}: {payload}"
_MSG_DM_UNKNOWN_COMMAND: str = (
    f"I only respond to specific commands. "
    f"Send !{CMD_LIST} to see the available options."
)
# endregion DM Monitor Messages

# region Bot Command Responses
_HELLO_RESPONSE_WITH_PARAMS: str = "Hello there {display_name}, thanks for saying hi and passing along the following: {params}"
_HELLO_RESPONSE_NO_PARAMS: str = "Hello there {display_name}, thanks for saying hi! I'm here to help."
_HELLO_CONSOLE_RESPONSE: str = "[BOT] Hello command received from {display_name}"

_PING_RESPONSE: str = "Pong! 🏓"
_PING_CONSOLE_RESPONSE: str = "[BOT] Ping received from {sender}. Pong! 🏓"

_TEST_RESPONSE: str = "Hops: {hop_count} 🐇"
_TEST_RESPONSE_DIRECT: str = "Hey neighbor - Direct Connect here!"
_TEST_CONSOLE_RESPONSE: str = "[BOT] Test command received from {sender}."

_MSG_LAST_USAGE: str = "Usage: !last <count> [channel]\nExample: !last 5 OMalleyLand\nOn a channel, the name is optional."
_MSG_LAST_NOT_FOUND: str = "No history found for channel: {channel}"
_MSG_LAST_CHANNEL_ONLY: str = "!last for {channel} is only allowed on the {channel} channel, or by DM: !last <count> {channel} <password>"
_REDACTED_LAST_COMMAND: str = "!last <redacted>"
_MSG_LAST_HEADER: str = "Last {count} messages from {channel}:"
_MSG_LAST_DM_INCOMING: str = "Sending you the last {count} message(s) from {channel} in DM."
_MSG_LAST_CAPPED: str = "Requested {requested} messages but the mesh limit is {max}. Sending the last {max} instead."
_MSG_LAST_CONSOLE: str = "[BOT] last — {count} messages from '{channel}' sent to {sender}"

_WEB_RESPONSE: str = "Web dashboard: {web_url}"
_WEB_CONSOLE_RESPONSE: str = "[BOT] Web command received from {sender}."

_USER_HELLO_RESPONSE: str = _HELLO_RESPONSE_NO_PARAMS + " :: {hop_count} 🐇hops"
# endregion Bot Command Responses
# region Bot Command: Trace
_TRACE_RESPONSE_WAITING: str = "Tracerouting... \U0001f4e1 Stand by."
_TRACE_CONSOLE_SENT: str = "[BOT] Traceroute sent to {sender}."
_TRACE_CONSOLE_RECEIVED: str = "[BOT] Traceroute result received from {sender}."
_TRACE_DIRECT: str = "Direct connect! No relays \U0001f3af"
_TRACE_RESULT_FORMAT: str = "Trace:\n\u2192 {route}\n\u2190 {back}\n{relays} relay(s)"
_TRACE_RESULT_NO_BACK_FORMAT: str = "Trace:\n\u2192 {route}\n{relays} relay(s)"
_TRACE_HOP_LIMIT: int = 3
_TRACE_LABEL_BOT: str = "Bot"
_TRACE_LABEL_YOU: str = "You"
_TRACE_JOIN_SEP: str = " \u2192 "
_TRACE_DURATION_SUFFIX: str = "\nTime: {seconds:.1f}s"
_TRACE_SNR_SCALE: float = 4.0
_TRACE_SNR_VALUE_FORMAT: str = "{snr:.1f}"
_TRACE_SNR_VALUE_SEP: str = ", "
_TRACE_SNR_LINE_FWD: str = "\nSNR\u2192: {values} dB"
_TRACE_SNR_LINE_BACK: str = "\nSNR\u2190: {values} dB"
# endregion Bot Command: Trace
# region Bot Command: Joke
_JOKE_API_URL: str = "https://v2.jokeapi.dev/joke/Any?type=single&safe-mode"
_JOKE_CACHE_FILE: str = "jokes.json"
_JOKE_API_TIMEOUT: float = 5.0
_JOKE_API_KEY: str = "joke"
_JOKE_ERROR_RESPONSE: str = "No jokes available right now. Try again later! \U0001f605"
_JOKE_CONSOLE_SENT: str = "[BOT] Joke sent to {sender}."
_JOKE_API_FAILED_CONSOLE: str = "[BOT] JokeAPI unavailable. Using cached joke."
_JOKE_NO_JOKES_CONSOLE: str = "[BOT] No jokes available (API failed, cache empty)."
# endregion Bot Command: Joke
# region Bot Command: Affirm
_AFFIRM_API_URL: str = "https://www.affirmations.dev/"
_AFFIRM_CACHE_FILE: str = "affirmations.json"
_AFFIRM_API_TIMEOUT: float = 5.0
_AFFIRM_API_KEY: str = "affirmation"
_AFFIRM_ERROR_RESPONSE: str = "No affirmations available right now. Try again later! \U0001f31f"
_AFFIRM_CONSOLE_SENT: str = "[BOT] Affirmation sent to {sender}."
_AFFIRM_API_FAILED_CONSOLE: str = "[BOT] Affirmations API unavailable. Using cached affirmation."
_AFFIRM_NO_AFFIRMS_CONSOLE: str = "[BOT] No affirmations available (API failed, cache empty)."
# endregion Bot Command: Affirm
# region Bot Command: TIH
_TIH_ERROR_RESPONSE: str = "No Today in History data available right now."
_TIH_CONSOLE_SENT: str = "[BOT] Today in History sent to {sender}."
_TIH_MESSAGE_TEMPLATE: str = "{year}: {text}"
_TIH_MESSAGE_ELLIPSIS: str = "\u2026"
_TIH_LINK_NOT_A_REPLY: str = "Reply to one of my TIH messages to get its Wikipedia link."
_TIH_LINK_NOT_FOUND: str = "No TIH event found for that message."
_TIH_LINK_NO_LINK: str = "No Wikipedia link available for that event."
_TIH_LINK_CONSOLE_SENT: str = "[BOT] Today in History link sent to {sender}."
# endregion Bot Command: TIH
# region Bot Command: Events
_EVENT_CMD_HORIZON_DAYS: int = 365
_EVENT_CMD_LIST_LIMIT: int = 5
_EVENT_CMD_SEARCH_LIMIT: int = 50
_EVENT_CMD_OCCURRENCE_SCAN: int = 2000
_EVENT_CMD_MAX_PARTS: int = 5
_EVENT_CMD_NONE: str = "No upcoming events are scheduled."
_EVENT_CMD_UNAVAILABLE: str = "Events are not available right now."
_EVENT_CMD_NEXT_LABEL: str = "Next event: {name}"
_EVENT_CMD_NOW_LABEL: str = "Happening now: {name}"
_EVENT_CMD_DETAILS_HINT: str = "!eventinfo {index} for details"
_EVENT_CMD_LIST_HEADER: str = "Upcoming events:"
_EVENT_CMD_LIST_HINT: str = "!eventinfo N for details"
_EVENT_CMD_NOT_FOUND_INDEX: str = "There is no event #{index}. Send !events for the list."
_EVENT_CMD_NOT_FOUND_NAME: str = "No upcoming event matches \"{query}\". Send !events for the list."
_EVENT_CMD_ONLINE: str = "Online"
_EVENT_CMD_ALL_DAY: str = "all day"
_EVENT_CMD_ELLIPSIS: str = "\u2026"
_EVENT_CMD_CONSOLE_SENT: str = "[BOT] Event {kind} sent to {sender} ({parts} message(s))."
# endregion Bot Command: Events
# region API Service
_API_SERVICE_POLL_ERROR: str = "[API] {name}: poll error — {error}."
# endregion API Service
# region Zen Quotes API
_ZEN_QUOTES_API_URL: str = "https://zenquotes.io/api/quotes"
_ZEN_QUOTES_CACHE_FILE: str = "zen_quotes.json"
_ZEN_QUOTES_API_TIMEOUT: float = 10.0
_ZEN_QUOTES_KEY_QUOTE: str = "q"
_ZEN_QUOTES_KEY_AUTHOR: str = "a"
_ZEN_QUOTES_KEY_HTML: str = "h"
_ZEN_QUOTES_DEFAULT_POLL_INTERVAL_MINUTES: int = 60
_ZEN_QUOTES_DEFAULT_POLL_INTERVAL_SECONDS: float = 3600.0
_ZEN_QUOTES_API_FAILED_CONSOLE: str = "[BOT] ZenQuotes API unavailable. Using cached quotes."
_ZEN_QUOTES_NO_QUOTES_CONSOLE: str = "[BOT] No Zen Quotes available (API failed, cache empty)."
_ZEN_QUOTES_MERGED_CONSOLE: str = "[BOT] ZenQuotes: {new} new quote(s) added ({total} total)."
# endregion Zen Quotes API
# region Bot Command: Range
_RANGE_TEST_DEFAULT_REQUESTS: int = 5
_RANGE_TEST_DEFAULT_DELAY_MINUTES: int = 1
_RANGE_TEST_MIN_REQUESTS: int = 1
_RANGE_TEST_MAX_REQUESTS: int = 10
_RANGE_TEST_MIN_DELAY_MINUTES: int = 1
_RANGE_TEST_MAX_DELAY_MINUTES: int = 10
_RANGE_TEST_SECONDS_PER_MINUTE: int = 60
_RANGE_TEST_MSG_TEMPLATE: str = "Range test message {i} of {total}"
_RANGE_TEST_CONSOLE_SENT: str = "[BOT] Range test {i}/{total} sent to {sender}."
_RANGE_TEST_WEB_RESPONSE: str = "Range test queued: {num_requests} message(s) would be sent over the mesh, {delay_minutes} minute(s) apart. **Nothing will actually be sent as this is not a real Node**"
# endregion Bot Command: Range
# region Command Send Delays
_CMD_SEND_DELAY: float = 2.0
_CMD_LIST_HEADER: str = "Commands:"
_CMD_LIST_ITEM_FORMAT: str = "!{cmd}"
_CMD_PARAM_HINTS: dict[str, str] = {
    CMD_HELLO: "[msg]",
    CMD_LAST: "<N> [C] [password]",
    CMD_RANGE: "<N> <M>",
    CMD_EVENT_INFO: "[N]",
    CMD_TIPS: "[topic]",
}
_CMD_LAST_MAX_MESSAGES: int = 5
_DM_RESPONSE_WAIT_SECS: float = 0.15
# endregion Command Send Delays

# region Node Database
_NODE_DB_DIR: str = "data"
_NODE_DB_FILE: str = "nodes.json"
_NODE_DB_SALT_FILE: str = "salt.bin"
_FAVORITES_FILE: str = "favorites.json"
_NODE_DB_DEFAULT_RETENTION_DAYS: int = 30
_NODE_DB_SAVE_INTERVAL_SECONDS: float = 60.0
_NODE_DB_PRUNE_INTERVAL_SECONDS: float = 3600.0
_NODE_DB_MAX_CLOCK_SKEW_SECONDS: float = 86400.0
_NODE_DB_LOADED: str = "Node database loaded: {count} node(s)."
_NODE_DB_PRUNED: str = "Node database pruned: {count} stale node(s) removed (retention: {days} days)."
_NODE_DB_ADDED: str = "[NODE DB] Added    {node_id} | {long_name} ({short_name})"
_NODE_DB_UPDATED: str = "[NODE DB] Updated  {node_id} | {long_name} ({short_name})"
_NODE_DB_NO_CHANGE: str = "[NODE DB] No change {node_id}"
_NODE_DB_DECRYPTION_ERROR: str = (
    "Failed to decrypt node database. "
    "Verify that --EncryptionKey matches the value used when the file was created."
)
# endregion Node Database

# region Chat History
_CHAT_HISTORY_FILE_FORMAT: str = "{channel_name}.txt"
_CHAT_HISTORY_LINE_FORMAT: str = "[{timestamp}] {sender}: {text}\n"
_CHAT_HISTORY_TIMESTAMP_FORMAT: str = "%Y-%m-%d %H:%M:%S UTC"
_CHAT_HISTORY_BOT_SENDER: str = "[BOT]"
_CHAT_HISTORY_MSG_ID_TOKEN: str = "[msg:{msg_id}] "
_CHAT_HISTORY_REPLY_TOKEN: str = "[reply:{reply_to}] "
# endregion Chat History

# region Web Dashboard
_README_FILENAME: str = "README.md"
_WEB_SERVER_HOST: str = "0.0.0.0"
_WEB_SERVER_DISPLAY_HOST: str = "localhost"
_WEB_SERVER_PORT: int = 7331
_WEB_SERVER_HISTORY_LIMIT: int = 200
_WEB_SERVER_MAX_SEND_LENGTH: int = 228
_WEB_SERVER_STARTED: str = "Web dashboard running at {web_url}"
_WEB_SERVER_STOP_TIMEOUT_SECONDS: float = 5.0
_RELOAD_STATE_SECRET_KEY: str = "secret_key"
_RELOAD_STATE_WEB_USERS: str = "web_users"
_RELOAD_STATE_MFA_SESSIONS: str = "mfa_sessions"
_RELOAD_STATE_CLAUDE_RUNNER: str = "claude_runner"
_RELOAD_STATE_CLAUDE_LOCK: str = "claude_session_lock"
_RELOAD_STATE_SIGN_IN_WAS_ON: str = "sign_in_was_on"
# Written only by a bot that handles SIGUSR1; reload_web.sh refuses to signal without it.
_WEB_RELOAD_PID_FILE: str = "data/meshbot.pid"
_MSG_WEB_RELOAD_REQUESTED: str = "[WEB] Reload requested - reloading dashboard code..."
_MSG_WEB_RELOAD_OK: str = "[WEB] Dashboard reloaded. Radio, monitors and node list were not interrupted."
_MSG_WEB_RELOAD_FAILED: str = "[WEB] Dashboard reload FAILED - still running the previous dashboard. Error: {error}"
_WEB_DASHBOARD_URL: str = "http://{host}:{port}"
_URL_SCHEME_SEPARATOR: str = "://"
_GITHUB_REPO_URL: str = "https://github.com/DonnOMalley/MeshBot"
# endregion Web Dashboard

# region Web Users
_WEB_USER_NODE_ID_BYTE: str = "fe"
_WEB_USER_LONG_NAME_DEFAULT: str = "Web User"
_WEB_USER_SHORT_NAME_DEFAULT: str = "WUSR"
_WEB_USER_SHORT_NAME_PREFIX: str = "W"
_WEB_USER_SHORT_NAME_MAX_LEN: int = 4
_WEB_USER_LONG_NAME_MAX_LEN: int = 20
_WEB_USER_MESSAGE_PREFIX_FORMAT: str = "[{short_name}] {text}"
_WEB_USER_ERR_LONG_NAME: str = (
    "long_name must be 1\u2013{max} characters."
)
_WEB_USER_ERR_SHORT_NAME: str = (
    "short_name must be 2\u2013{max} alphanumeric characters and start with '{prefix}'."
)
# endregion Web Users

# region Console Log
_LOG_DIR: str = "log"
_LOG_FILENAME_FORMAT: str = "console_{timestamp}.log"
_LOG_TIMESTAMP_FORMAT: str = "%Y%m%d_%H%M%S"
_CONSOLE_BUFFER_LINES: int = 500
# endregion Console Log

# region Node Monitor Messages
# Parent topic: PyPubSub also delivers every meshtastic.receive.* subtopic here,
# so the node monitor sees text, position, telemetry, node info, etc.
_EVENT_RECEIVE_ANY: str = "meshtastic.receive"
_MSG_NODE_MONITOR_STARTED: str = "\nMonitoring node activity."
_MSG_NODE_MONITOR_STOPPING: str = "\nStopping node monitor..."
_MSG_NODE_MONITOR_STOPPED: str = "\nNode monitor stopped."
_MSG_NODE_INFO_RECEIVED: str = "[NODE] Node info received from {sender}"
# endregion Node Monitor Messages

# region Connection Monitor Messages
_MSG_CONNECTION_MONITOR_STARTED: str = "\nMonitoring serial connection."
_MSG_CONNECTION_MONITOR_STOPPING: str = "\nStopping connection monitor..."
_MSG_CONNECTION_MONITOR_STOPPED: str = "\nConnection monitor stopped."
# endregion Connection Monitor Messages

# region Bot Lifecycle Messages
_BOT_WELCOME_MESSAGE: str = f"{{bot_name}} is online via {{long_name}} ({{short_name}})\n\nMessage me here or send me a DM\n\nSend !{CMD_LIST} to see the list of available commands\n\nView the Web dashboard at:\n{{web_url}}"
_BOT_WELCOME_MESSAGE_NO_WEB: str = f"{{bot_name}} is online via {{long_name}} ({{short_name}})\n\nMessage me here or send me a DM\n\nSend !{CMD_LIST} to see the list of available commands"
_BOT_CHECKIN_MESSAGE: str = f"{{bot_name}} just checking in... Still online\nSend !{CMD_LIST} to see the list of available commands"
_BOT_SIGNOFF_MESSAGE: str = "{bot_name} signing off!\n\nCatch you on the flip side!"

_BOT_WELCOME_MESSAGE_SENT: str = "Welcome message sent on channel '{index}: {name}' ."
_BOT_CHECKIN_MESSAGE_SENT: str = "Check-in message sent on channel '{index}: {name}'."
_BOT_SIGNOFF_MESSAGE_SENT: str = "Signoff message sent on channel '{index}: {name}'."
# endregion Bot Lifecycle Messages

# region Node Initialization
# Required settings applied on startup and restored on clean shutdown.
_NODE_INIT_HOP_LIMIT: int = 7
_NODE_INIT_NODE_INFO_BROADCAST_SECS: int = 86400  # 24 hours in seconds
_NODE_INIT_ROLE: int = 1  # Config.DeviceConfig.Role.CLIENT_MUTE (base client_mute role)
_NODE_INIT_REBROADCAST_MODE: int = 4  # Config.DeviceConfig.RebroadcastMode.NONE

# Expected settings — verified on startup; a warning is logged for any mismatch.
_NODE_INIT_EXPECTED_REGION: int = 1           # Config.LoRaConfig.RegionCode.US
_NODE_INIT_EXPECTED_USE_PRESET: bool = True
_NODE_INIT_EXPECTED_MODEM_PRESET: int = 4     # Config.LoRaConfig.ModemPreset.MEDIUM_FAST
_NODE_INIT_EXPECTED_TX_ENABLED: bool = True
_NODE_INIT_EXPECTED_TX_POWER: int = 30
_NODE_INIT_EXPECTED_IGNORE_MQTT: bool = True
_NODE_INIT_EXPECTED_CONFIG_OK_TO_MQTT: bool = False

# Reboot wait — time to pause before reconnecting after a config write triggers a device restart.
_NODE_INIT_REBOOT_INITIAL_WAIT: float = 15.0  # seconds

# Console messages
_MSG_NODE_INIT_APPLYING: str = "[NODE INIT] Applying required node configuration..."
_MSG_NODE_INIT_APPLIED: str = "[NODE INIT] Node configuration applied."
_MSG_NODE_INIT_REBOOT_WAIT: str = "[NODE INIT] Configuration changed — waiting for device to restart..."
_MSG_NODE_INIT_RECONNECT_SUCCESS: str = "[NODE INIT] Device restarted. Connection restored."
_MSG_NODE_INIT_RESTORING: str = "[NODE INIT] Restoring original node configuration..."
_MSG_NODE_INIT_RESTORED: str = "[NODE INIT] Original node configuration restored."
_MSG_NODE_INIT_SET: str = "[NODE INIT]   Set {field} = {value}"
_MSG_NODE_INIT_NO_CHANGE: str = "[NODE INIT]   {field} already {value} — no change."
_MSG_NODE_INIT_VERIFY_OK: str = "[NODE INIT]   {field}: OK ({value})"
_MSG_NODE_INIT_VERIFY_WARN: str = "[NODE INIT]   WARNING — {field}: expected {expected}, got {actual}"
# endregion Node Initialization

# region Tile Cache
_TILE_CACHE_DIR: str = "data/tiles"
_TILE_BASE_URL: str = "https://{sub}.tile.opentopomap.org/{z}/{x}/{y}.png"
_TILE_CONNECTIVITY_URL: str = "https://tile.opentopomap.org/0/0/0.png"
_TILE_SUBDOMAINS: tuple[str, ...] = ("a", "b", "c")
_TILE_TTL_SECONDS: float = 86400.0
_TILE_FETCH_TIMEOUT: float = 10.0
_TILE_CONNECT_TIMEOUT: float = 5.0
_TILE_USER_AGENT: str = "MeshBot/1.0 tile cache (+https://github.com/DonnOMalley/MeshBot)"
_TILE_REFRESH_INTERVAL_SECONDS: float = 86400.0
_TILE_MAX_ZOOM: int = 17
_TILE_REFRESH_DONE: str = "[TILES] Tile refresh complete: {count} tile(s) updated."
_TILE_REFRESH_FAILED: str = "[TILES] Failed to refresh tile {z}/{x}/{y}: {error}"
_TILE_INTERNET_AVAILABLE: str = "[TILES] Internet available — map tiles will be cached locally."
_TILE_INTERNET_UNAVAILABLE: str = "[TILES] No internet access — serving cached map tiles (if available)."
# endregion Tile Cache

# region Today in History API
_TODAY_IN_HISTORY_API_URL: str = "https://today.zenquotes.io/api/{month}/{day}"
_TODAY_IN_HISTORY_SUBDIR: str = "TodayInHistory"
_TODAY_IN_HISTORY_FILE_FORMAT: str = "{month:02d}-{day:02d}.json"
_TODAY_IN_HISTORY_API_TIMEOUT: float = 10.0
_TODAY_IN_HISTORY_POLL_INTERVAL_SECONDS: float = 3600.0
_TODAY_IN_HISTORY_KEY_DATA: str = "data"
_TODAY_IN_HISTORY_KEY_EVENTS: str = "Events"
_TODAY_IN_HISTORY_KEY_LINKS: str = "links"
_TODAY_IN_HISTORY_KEY_YEAR: str = "year"
_TODAY_IN_HISTORY_KEY_TEXT: str = "text"
_TODAY_IN_HISTORY_KEY_WIKIPEDIA: str = "wikipedia"
_TODAY_IN_HISTORY_API_FAILED_CONSOLE: str = "[BOT] Today in History API unavailable for {month}/{day}."
_TODAY_IN_HISTORY_SAVED_CONSOLE: str = "[BOT] Today in History: {count} event(s) saved for {month}/{day}."
# endregion Today in History API

# region Events
_EVENTS_SUBDIR: str = "Events"
_EVENTS_FILE: str = "events.json"
_EVENTS_HISTORY_FILE: str = "events_history.json"
_EVENTS_IMAGES_SUBDIR: str = "images"
# Event pictures live on an external drive so the history always loads from it.
# Layout: <drive mount>/1TB_1-copy/media/events/<event id>/..., plus media/photos and media/videos for general use.
_EVENTS_MEDIA_DRIVE_LABEL: str = "500GB_M2_1"
# Folder on that drive holding media/, Files/ and the Files page's trash and uploads.
_DRIVE_CONTENT_SUBDIR: str = "1TB_1-copy"
_EVENTS_MEDIA_ROOT_SUBDIR: str = f"{_DRIVE_CONTENT_SUBDIR}/media"
_EVENTS_MEDIA_EVENTS_SUBDIR: str = "events"
_EVENTS_MEDIA_SUBDIRS: tuple[str, ...] = ("events", "photos", "videos")
_EVENTS_MEDIA_OFFLINE: str = "The external drive that stores event pictures is not connected. Plug it in and try again."
_EVENTS_COVER_NAME: str = "cover"
_EVENTS_THUMB_SUFFIX: str = "_thumb"
# File extension for each accepted image type, picked from the image's own bytes.
_EVENTS_IMAGE_EXTENSIONS: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
}
# EXIF read from the original photo in the browser, stored beside the photo as
# plain JSON in <photo id>_exif.json. Images and EXIF are never encrypted.
# GPS tags are never stored.
_EVENTS_EXIF_SUFFIX: str = "_exif.json"
_EVENTS_EXIF_MAX_BYTES: int = 64 * 1024
_EVENTS_EXIF_MAX_TAGS: int = 250
_EVENTS_EXIF_KEY_MAX_LEN: int = 64
_EVENTS_EXIF_VALUE_MAX_LEN: int = 500
_EVENTS_MAX_UPLOAD_BYTES: int = 40 * 1024 * 1024
_EVENTS_MAX_IMAGE_BYTES: int = 15 * 1024 * 1024
_EVENTS_MAX_PHOTOS_PER_UPLOAD: int = 20
_EVENTS_NAME_MAX_LEN: int = 120
_EVENTS_TEXT_MAX_LEN: int = 2000
_EVENTS_FIELD_MAX_LEN: int = 300
_EVENTS_UPLOADER_MAX_LEN: int = 40
_EVENTS_LOCATION_PHYSICAL: str = "physical"
_EVENTS_LOCATION_ONLINE: str = "online"
_EVENTS_STATUS_UPCOMING: str = "upcoming"
_EVENTS_STATUS_ACTIVE: str = "active"
_EVENTS_STATUS_PAST: str = "past"
# Display wording for each repeat choice (sent to the browser as recurrence_label).
_EVENTS_RECURRENCE_LABELS: dict[str, str] = {
    "weekly": "Weekly",
    "biweekly": "Every other week",
    "monthly": "Monthly",
    "yearly": "Yearly",
}
_PASSWORD_MAX_FAILURES: int = 5
_PASSWORD_WINDOW_SECONDS: float = 900.0
_PASSWORD_LOCKED: str = "Too many wrong passwords. Try again in {minutes} minute(s)."
_EVENTS_SIGN_IN_REQUIRED: str = "Sign in as a Selbtoria member to add or change events."
_EVENTS_NOT_YOURS: str = "Only the member who added this event, or an admin, can do that."
_EVENTS_ADMIN_ONLY: str = "Only an admin can approve events."
# Sent by the Events page with every change. Another site, subdomains included, cannot send it.
_EVENTS_API_PREFIX: str = "/api/events"
_EVENTS_WRITE_HEADER: str = "X-MeshBot-Events"
_EVENTS_WRITE_HEADER_VALUE: str = "1"
_EVENTS_ERR_WRITE_HEADER: str = "This change must come from the Events page."
_READ_ONLY_METHODS: tuple[str, ...] = ("GET", "HEAD", "OPTIONS")
_EVENTS_ERR_NOT_FOUND: str = "Event not found."
# Reminder left for the admin when a member adds an event, so it can be moderated.
_EVENTS_REMINDER_TEXT: str = 'Check the new Selbtoria event "{name}", added by {who}.'
_EVENTS_REMINDER_FAILED_LOG: str = "Could not add a reminder for a new event: %s"
_EVENTS_REMINDER_UNKNOWN_MEMBER: str = "a member"
# How often expired wrong-try records are cleared from memory.
_LIMITER_PURGE_SECONDS: float = 60.0
# Visitor addresses behind the Caddy and Cloudflare proxies (cloudflare.com/ips).
_CLIENT_IP_UNKNOWN: str = "unknown"
_HEADER_FORWARDED_FOR: str = "X-Forwarded-For"
_HEADER_CLOUDFLARE_IP: str = "CF-Connecting-IP"
_PACKET_KEY_CLIENT_IP: str = "client_ip"
_CLOUDFLARE_NETWORKS: tuple[str, ...] = (
    "173.245.48.0/20",
    "103.21.244.0/22",
    "103.22.200.0/22",
    "103.31.4.0/22",
    "141.101.64.0/18",
    "108.162.192.0/18",
    "190.93.240.0/20",
    "188.114.96.0/20",
    "197.234.240.0/22",
    "198.41.128.0/17",
    "162.158.0.0/15",
    "104.16.0.0/13",
    "104.24.0.0/14",
    "172.64.0.0/13",
    "131.0.72.0/22",
    "2400:cb00::/32",
    "2606:4700::/32",
    "2803:f800::/32",
    "2405:b500::/32",
    "2405:8100::/32",
    "2a06:98c0::/29",
    "2c0f:f248::/32",
)
# Secondary channel chat: locked on the web until the ChatPassword is entered.
_CHAT_PASSWORD_CONFIG_KEY: str = "ChatPassword"
_CHAT_UNLOCK_SESSION_KEY: str = "chat_unlocked"
_CHAT_LOCKED: str = "This channel is locked. Enter its password on the Chat page first."
_CHAT_UNLOCK_DISABLED: str = "This channel can't be opened here because no ChatPassword is set."
_CHAT_UNLOCK_WRONG: str = "That password is not right."
# Claude sessions page (/claude): read-only view of Claude Code sessions on this computer.
_CLAUDE_HOME_DIR: str = "~/.claude"
_CLAUDE_PINS_FILE: str = "claude_pins.json"
_CLAUDE_PIN_ERR_VALUE: str = "Send \"pinned\" as true or false."
_CLAUDE_PIN_ERR_SAVE: str = "The pin could not be saved: {error}"
_ADMIN_USERNAME_CONFIG_KEY: str = "AdminUsername"
_ADMIN_PASSWORD_CONFIG_KEY: str = "AdminPassword"
_ADMIN_SESSION_KEY: str = "admin"
_ADMIN_AUTH_REQUIRED: str = "Sign in as admin to see this."
_ADMIN_AUTH_DISABLED: str = "Administration is turned off. Set AdminUsername and AdminPassword in meshbot.config to turn it on."
_ADMIN_AUTH_WRONG: str = "That username or password is not right."
_ADMIN_LOGIN_PATH: str = "/admin/login"
_ADMIN_LOGIN_PAGE_ID: str = "admin_login"
_ADMIN_LOGIN_TITLE: str = "Administration"
_ADMIN_LOGIN_TEXT: str = "Sign in as admin to use the Console, Claude and Storage pages and the Drive."
# region Mesh admin
# A second, narrower login for managing the mesh (e.g. purging a node). It opens
# no Administration pages; a signed-in site admin counts as a mesh admin too.
_MESH_ADMIN_USERNAME_CONFIG_KEY: str = "MeshAdminUsername"
_MESH_ADMIN_PASSWORD_CONFIG_KEY: str = "MeshAdminPassword"
_MESH_ADMIN_SESSION_KEY: str = "mesh_admin"
_MESH_ADMIN_FINGERPRINT_PURPOSE: str = "meshbot-mesh-admin:"
_MESH_ADMIN_LOGIN_PATH: str = "/mesh-admin/login"
_MESH_ADMIN_LOGOUT_PATH: str = "/mesh-admin/logout"
_MESH_ADMIN_DEFAULT_NEXT: str = "/nodes"
_MESH_ADMIN_LOGIN_PAGE_ID: str = "mesh_admin_login"
_MESH_ADMIN_LOGIN_TITLE: str = "Mesh admin"
_MESH_ADMIN_LOGIN_TEXT: str = "Sign in as mesh admin to manage the mesh, such as purging a node from the node list."
_MESH_ADMIN_AUTH_REQUIRED: str = "Sign in as mesh admin to do this."
_MESH_ADMIN_AUTH_DISABLED: str = "Mesh admin is turned off. Set MeshAdminUsername and MeshAdminPassword in meshbot.config to turn it on."
# Sent by the Nodes page with every mesh admin change (same cross-site guard as the Files page).
_MESH_ADMIN_WRITE_HEADER: str = "X-MeshBot-Mesh"
_MESH_ADMIN_WRITE_HEADER_VALUE: str = "1"
_MESH_ADMIN_ERR_WRITE_HEADER: str = "This change must come from the Nodes page."
_MESH_ADMIN_ERR_NO_NODE: str = "That node is not in the node list."
_MESH_ADMIN_ERR_BOT_UNKNOWN: str = "The bot's radio isn't ready, so nodes can't be purged right now. Try again shortly."
_BOT_NODE_ID_FORMAT: str = "!{num:08x}"
_MESH_ADMIN_ERR_OWN_NODE: str = "The bot's own node can't be purged."
_MESH_ADMIN_PURGE_LOG: str = "[MESH ADMIN] Purged node {node_id} ({name}); radio NodeDB remove request: {radio}"
# The bot's own radio sends no ack for a remove request, so "sent" is all the bot can know.
_MESH_ADMIN_RADIO_REMOVED: str = "sent"
_MESH_ADMIN_RADIO_FAILED: str = "failed ({error})"
# endregion Mesh admin
# region Drive login
# Sign-in for the Drive (the Files page and its API), through Pocket ID only, so
# the cloud files don't need the site admin. It opens no Administration pages;
# while Pocket ID is set up, a signed-in site admin can use the Drive too.
# Without it the Drive is closed to everyone (no admin fallback) and its pages
# send visitors home.
_FILE_ACCESS_LOGIN_PATH: str = "/drive/login"
_FILE_ACCESS_LOGOUT_PATH: str = "/drive/logout"
_FILE_ACCESS_DEFAULT_NEXT: str = "/files"
_FILE_ACCESS_LOGIN_PAGE_ID: str = "drive_login"
_FILE_ACCESS_LOGIN_TITLE: str = "O'MalleyLand"
_FILE_ACCESS_LOGIN_TEXT: str = "Sign in to use O'MalleyLand: your files on the Drive, and Photos."
_FILE_ACCESS_AUTH_REQUIRED: str = "Sign in to the Drive to see this."
_FILE_ACCESS_AUTH_DISABLED: str = "The Drive is turned off. Set DriveOidcClientId and DriveOidcClientSecret in meshbot.config to turn it on."
_FILE_ACCESS_DISABLED_REDIRECT: str = "https://www.omalleyland.com/"
# Signing out on the Drive's host name ends up on this page there (from the main
# site it goes to the main site). It must be a logout callback URL on the Drive's client.
_FILE_ACCESS_SIGNED_OUT_PATH: str = "/drive/signed-out"
_FILE_ACCESS_SIGNED_OUT_REDIRECT: str = "https://drive.omalleyland.com" + _FILE_ACCESS_SIGNED_OUT_PATH
_FILE_ACCESS_SIGNED_OUT_TEXT: str = "You're signed out. Sign in again, go to the homepage, or just close this page."
_FILE_ACCESS_SIGNED_OUT_HOME_LABEL: str = "Back to MeshBot homepage"
# Pocket ID sign-in for the Drive, done on the Drive's own host name or on the
# main site, whichever the visitor is using. It is on while both keys are set in
# the config file, and lets in every Pocket ID user.
_POCKET_ID_CLIENT_ID_CONFIG_KEY: str = "DriveOidcClientId"
_POCKET_ID_CLIENT_SECRET_CONFIG_KEY: str = "DriveOidcClientSecret"
_POCKET_ID_ISSUER: str = "https://id.omalleyland.com"
# Signing out of Pocket ID without its confirmation screen needs a fresh ID token
# for the browser's current Pocket ID session, asked for with this prompt. Pocket
# ID answers with no screen, and with an error when it is already signed out.
_POCKET_ID_SILENT_PROMPT: str = "none"
# Marks a sign-in in progress as that silent request, made to sign out.
_POCKET_ID_SIGN_OUT_KEY: str = "sign_out"
_POCKET_ID_DISCOVERY_SUFFIX: str = "/.well-known/openid-configuration"
_POCKET_ID_SCOPES: str = "openid profile email"
_POCKET_ID_TIMEOUT_SECONDS: float = 10.0
_POCKET_ID_SESSION_SECONDS: int = 12 * 60 * 60
_POCKET_ID_LOGIN_PATH: str = "/drive/oidc/login"
_POCKET_ID_CALLBACK_PATH: str = "/drive/oidc/callback"
_POCKET_ID_SESSION_KEY: str = "pocket_id"
_POCKET_ID_PENDING_KEY: str = "pocket_id_pending"
# Claims shown as the signed-in user's name, the first one present winning.
_POCKET_ID_NAME_CLAIMS: tuple[str, ...] = ("name", "preferred_username", "email")
_POCKET_ID_FINGERPRINT_PURPOSE: str = "meshbot-pocket-id:"
_POCKET_ID_ERR_UNREACHABLE: str = "Pocket ID can't be reached right now. Try again shortly."
_POCKET_ID_ERR_FAILED: str = "That sign-in didn't work. Please try again."
_POCKET_ID_LOG_FAILED: str = "[POCKET ID] Sign-in failed: {error}"
# The photo library linked from the O'MalleyLand menu. It has its own sign-in.
_PHOTOS_URL: str = "https://photos.omalleyland.com"
# The main site's host name. Signing in from any other name moves here first,
# because Pocket ID only answers on registered callback addresses.
_MAIN_HOST: str = "www.omalleyland.com"
# region MeshBot sign-in
# The main site's own Pocket ID client, separate from the Drive's. It is on while
# both keys are set, and then visitors get the limited view below unless they
# have full access.
_MESHBOT_OIDC_CLIENT_ID_CONFIG_KEY: str = "MeshBotOidcClientId"
_MESHBOT_OIDC_CLIENT_SECRET_CONFIG_KEY: str = "MeshBotOidcClientSecret"
_MESHBOT_LOGIN_PATH: str = "/oidc/login"
_MESHBOT_CALLBACK_PATH: str = "/oidc/callback"
_MESHBOT_LOGOUT_PATH: str = "/oidc/logout"
_MESHBOT_SESSION_KEY: str = "meshbot_sso"
_MESHBOT_PENDING_KEY: str = "meshbot_sso_pending"
_MESHBOT_HOME: str = "/"
# Where signing out of the main site ends up.
_MESHBOT_SIGNED_OUT_REDIRECT: str = "https://www.omalleyland.com/"
_MESHBOT_LOGIN_PAGE_ID: str = "meshbot_login"
_MESHBOT_LOGIN_TITLE: str = "MeshBot"
_MESHBOT_LOGIN_TEXT: str = "Sign in to MeshBot with Pocket ID."
# Asking for "groups" puts the user's Pocket ID group names in the ID token.
_MESHBOT_SCOPES: str = _POCKET_ID_SCOPES + " groups"
# Members are the site admins: they see every page, including Administration.
_MESHBOT_FULL_ACCESS_GROUP: str = "meshbot_admin"
# Members are the only ones shown the O'MalleyLand menu.
_OMALLEY_LAND_GROUP: str = "omalleyland"
# The signed-in user's own account details, as Pocket ID gave them at sign-in.
_MESHBOT_PROFILE_PATH: str = "/profile"
_MESHBOT_PROFILE_CLAIMS: tuple[str, ...] = (
    "name", "preferred_username", "email", "given_name", "family_name", "picture",
)
# Where the user changes those details.
_POCKET_ID_ACCOUNT_URL: str = _POCKET_ID_ISSUER + "/settings/account"
# The limited view: the only addresses open to everyone else. Anything not
# listed is refused, so a new page starts out hidden.
_LIMITED_VIEW_PATHS: tuple[str, ...] = (
    # Dashboard, Joy, History and Survival, with the data they load.
    "/", "/joy", "/history", "/survival", "/api/joy", "/api/joy/lists",
    "/api/today-in-history", "/api/history-calendar", "/api/history-day",
    # Sign-ins. The verification-code page has its own passkey.
    _MESHBOT_LOGIN_PATH, _MESHBOT_CALLBACK_PATH, _MESHBOT_LOGOUT_PATH,
    "/admin/login", "/admin/logout", "/mfa", "/mfa/code", "/mfa/release",
    # A signed-in user's own account details.
    _MESHBOT_PROFILE_PATH,
)
_LIMITED_VIEW_PATH_PREFIXES: tuple[str, ...] = (
    "/survival/manual/", "/static/", "/images/",
    # The Drive has its own sign-in, which its pages and API check themselves.
    "/drive/",
    # The app API checks its own bearer token. Written out: _APP_API_PREFIX is defined further down.
    "/api/v1/",
)
# The Mesh and Events menus and everything under them are only for members of
# this group and for site admins.
_SELBTORIA_GROUP: str = "selbtoria"
_SELBTORIA_PATHS: tuple[str, ...] = (
    "/mesh", "/nodes", "/map", "/chat", "/settings", "/dm", "/events",
    "/mesh-admin/login", "/mesh-admin/logout",
    "/api/nodes", "/api/map-nodes", "/api/favorites", "/api/channel",
    "/api/channels", "/api/chat-channels", "/api/chat-unlock", "/api/web-user",
    "/api/send", "/api/trace", "/api/settings", "/api/dm", "/api/events",
)
_SELBTORIA_PATH_PREFIXES: tuple[str, ...] = (
    "/events/", "/tiles/", "/api/history/", "/api/trace/", "/api/events/",
    "/api/mesh-admin/",
)
# The Files page and its API, also open to a browser signed in to the Drive.
_DRIVE_VIEW_PATHS: tuple[str, ...] = ("/files", "/api/files")
_DRIVE_VIEW_PATH_PREFIXES: tuple[str, ...] = ("/api/files/",)
_LIMITED_VIEW_REFUSED: str = "Sign in with an account that has access to see this."
# endregion MeshBot sign-in
# Visitors who arrive by this host name get the Drive and nothing else.
_DRIVE_HOST: str = "drive.omalleyland.com"
_DRIVE_HOST_HOME: str = "/files"
_DRIVE_HOST_PATHS: tuple[str, ...] = (
    _DRIVE_HOST_HOME, _FILE_ACCESS_LOGIN_PATH, _FILE_ACCESS_LOGOUT_PATH, "/api/files",
    _POCKET_ID_LOGIN_PATH, _POCKET_ID_CALLBACK_PATH, _FILE_ACCESS_SIGNED_OUT_PATH,
)
_DRIVE_HOST_PATH_PREFIXES: tuple[str, ...] = ("/api/files/", "/static/", "/images/")
# endregion Drive login

# region Musings
# The musings-agent keeps a copy in this top folder of the Drive. In the Drive only
# site admins (and Drive sessions in the admin group) see it, and nobody can change it.
_MUSINGS_SUBDIR: str = "musings"
_MUSINGS_PROTECTED_MESSAGE: str = "The musings folder is read-only."
# The Musings page reads the topic documents in these folders and nothing else.
_MUSINGS_FOLDER_CONFIG_KEY: str = "MusingsFolder"
_MUSINGS_TOPICS_SUBDIR: str = "topics"
# The Claude Code prompt the musings-agent writes for each topic, under the same file name.
_MUSINGS_PROMPTS_SUBDIR: str = "prompts"
_MUSINGS_SPACES: tuple[str, ...] = ("work", "personal", "robotics")
# Highest first. The last is shown for a musing that has no priority.
_MUSINGS_PRIORITIES: tuple[str, ...] = ("urgent", "high", "medium", "low", "none")
_MUSINGS_UNAVAILABLE: str = "The musings folder can't be read. Check MusingsFolder in meshbot.config and that the drive is plugged in."
# The app API reads musings itself and sends every change to the musings-agent on this computer.
_MUSINGS_AGENT_URL: str = "http://127.0.0.1:8791"
# The file holding the agent's token. Blank makes musings read-only in the API.
_MUSINGS_AGENT_TOKEN_FILE_CONFIG_KEY: str = "MusingsAgentTokenFile"
_MUSINGS_AGENT_TIMEOUT_SECONDS: int = 30
_MUSINGS_AGENT_FIELDS: tuple[str, ...] = ("space", "text", "title", "priority", "completed", "started")
# The agent's answers that are passed back to the caller; anything else is a failure.
_MUSINGS_AGENT_REPLIES: tuple[int, ...] = (200, 202, 400, 404, 503)
_MUSINGS_AGENT_OFF: str = "Changing musings isn't set up on the server."
_MUSINGS_AGENT_FAILED: str = "The musings agent can't be reached."
_MUSINGS_API_NOT_FOUND: str = "No musing has that id."
# endregion Musings

# region App API
# The API the O'MalleyLand glasses apps and agents call. It has no web page: a
# bearer token is the only way in, and a blank token closes it.
_APP_API_PREFIX: str = "/api/v1/"
_APP_API_TOKEN_CONFIG_KEY: str = "AppApiToken"
_APP_API_AUTH_SCHEME: str = "Bearer "
_APP_API_CORS_HEADERS: dict[str, str] = {
    # Any origin may call: the token is sent by the caller, never by a browser on its own.
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Authorization, Content-Type",
    "Access-Control-Allow-Methods": "GET, POST, PATCH, DELETE, OPTIONS",
    "Cache-Control": "no-store",
}
_APP_API_UNAUTHORIZED: str = "A valid API token is needed."
_APP_API_BAD_BODY: str = "Send a JSON object with a non-empty \"text\" or a true or false \"done\"."
_APP_API_NOT_FOUND: str = "No reminder has that id."
_APP_API_NOT_DONE: str = "Only a reminder marked done can be deleted."
_APP_API_BAD_AUDIO: str = "Send up to two minutes of 16 kHz mono 16-bit audio."
# A dashboard widget can't send a header, so its routes take the token in the body.
_APP_API_WIDGET_ENDPOINTS: tuple[str, ...] = ("app_api.widget_reminders", "app_api.widget_musings")
_WIDGET_LINES: int = 8
_WIDGET_CARD_CHARS: int = 30
_WIDGET_EXPANDED_CHARS: int = 52
# The most the glasses accept in one block of text.
_WIDGET_MAX_BYTES: int = 512
_WIDGET_EMPTY: str = "Nothing to do."
# The musings widget shows every side together, marked with symbols the glasses can draw.
_MUSING_WIDGET_SYMBOLS: dict[str, str] = {"personal": "\u25cf", "work": "\u25a0", "robotics": "\u25b2"}
# The last line of its text, saying which symbol is which side.
_MUSING_WIDGET_LEGEND: str = "\u25cfPersonal \u25a0Work \u25b2Robotics"
# Put before a musing that is being worked on.
_MUSING_WIDGET_STARTED: str = "[WIP] "
# Musings shown; the key to the symbols takes one more line.
_MUSING_WIDGET_LINES: int = 7
_MUSING_WIDGET_EMPTY: str = "No open musings."
_MUSING_WIDGET_TITLE: str = "OL Musings"
# endregion App API

# region Speech to text
# The Python that has faster-whisper installed. Blank turns speech-to-text off.
_SPEECH_PYTHON_CONFIG_KEY: str = "SpeechPython"
_SPEECH_SCRIPT: str = "speech/transcribe.py"
_SPEECH_TIMEOUT_SECONDS: int = 120
_SPEECH_BYTES_PER_SECOND: int = 32_000
_SPEECH_MAX_BYTES: int = 120 * _SPEECH_BYTES_PER_SECOND
_SPEECH_OFF: str = "Speech-to-text isn't set up on the server."
_SPEECH_FAILED: str = "The server couldn't turn that into text."
# endregion Speech to text

# region Reminders
_REMINDERS_SUBDIR: str = "Reminders"
_REMINDERS_FILE: str = "reminders.json"
_REMINDER_MAX_LEN: int = 500
_REMINDERS_UNREADABLE: str = "The reminders file can't be read. Check EncryptionKey."
# endregion Reminders

# region Drive home folders
# Each Drive user outside the admin group is kept to one folder under Files.
# It is first taken from their drive_home claim; the Drive admin can change it.
_DRIVE_HOME_ERR_UNKNOWN_USER: str = "That user hasn't signed in to the Drive."
_DRIVE_HOME_ERR_FOLDER: str = "Choose a folder that already exists inside the Drive."
_DRIVE_HOME_ERR_RESERVED: str = "That folder can't be used as a home folder."
_DRIVE_USERS_ERR_UNREADABLE: str = "The Drive user list can't be read: {path}"
_DRIVE_USERS_TEMP_SUFFIX: str = ".tmp"
# The user list, in the bot's data folder.
_DRIVE_USERS_FILE: str = "drive_users.json"
_DRIVE_USERNAME_CLAIM: str = "preferred_username"
# The Pocket ID custom claim naming a new user's home folder.
_DRIVE_HOME_CLAIM: str = "drive_home"
# A claim of just this asks for a new folder named after the username.
_DRIVE_HOME_FROM_USERNAME: str = "@"
# Characters in a username that become underscores in that folder's name.
_DRIVE_HOME_NAME_REPLACED: str = ".@"
_DRIVE_HOME_NAME_SUBSTITUTE: str = "_"
_DRIVE_HOME_CLAIM_REFUSED: str = "[DRIVE] The drive_home claim {claim!r} can't be used: {error}"
_DRIVE_HOME_CLAIM_NOT_TEXT: str = "it isn't text"
_DRIVE_HOME_CLAIM_OFFLINE: str = "the drive is unplugged, so it can't be checked"
# The page for a user whose account has no usable home folder yet.
_DRIVE_UNCONFIGURED_TEXT: str = (
    "Your user isn't finished being configured. Please contact the admin to finish configuration."
)
# The home that means the whole Drive; only an admin-group member can be given it.
_DRIVE_HOME_ROOT: str = "/"
_DRIVE_HOME_ERR_ROOT: str = (
    "Only a meshbot_admin member can have the whole Drive as home. If they are one, ask them to sign in again."
)
_DRIVE_HOME_ERR_NONE: str = "You don't have a home folder yet. Ask the Drive admin to set one."
_DRIVE_USERS_LOG_FAILED: str = "[DRIVE] User or home folder problem: {error}"
# The Drive admin page, under the O'MalleyLand menu.
_DRIVE_ADMIN_PATH: str = "/drive/admin"
_DRIVE_ADMIN_HOME_PATH: str = "/drive/admin/home"
_DRIVE_ADMIN_REFUSED: str = "Only the Drive admin can do that."
_DRIVE_ADMIN_DATE_FORMAT: str = "%Y-%m-%d %H:%M"
# Removing users who can no longer use the Drive. Pocket ID's user list says who
# they are; reading it takes an admin API key. Anyone in Pocket ID, not disabled
# and in this group is active and can't be removed.
_DRIVE_ADMIN_REMOVE_PATH: str = "/drive/admin/remove"
_DRIVE_GROUP: str = "drive"
_POCKET_ID_API_KEY_CONFIG_KEY: str = "PocketIdApiKey"
_POCKET_ID_API_KEY_HEADER: str = "X-API-Key"
_POCKET_ID_USERS_PATH: str = "/api/admin/users"
# Pocket ID's largest page, and a stop for a listing that never ends.
_POCKET_ID_USERS_PAGE_SIZE: int = 100
_POCKET_ID_USERS_MAX_PAGES: int = 100
_POCKET_ID_LOG_USERS_FAILED: str = "[POCKET ID] Couldn't read the user list: {error}"
_DRIVE_INACTIVE_MISSING: str = "not in Pocket ID"
_DRIVE_INACTIVE_DISABLED: str = "disabled in Pocket ID"
_DRIVE_INACTIVE_GROUP: str = "not in the drive group"
_DRIVE_REMOVE_ERR_ACTIVE: str = "That user is still active, so they can't be removed."
_DRIVE_REMOVE_ERR_NO_KEY: str = "Set PocketIdApiKey in the config file to check who is inactive and remove them."
_DRIVE_REMOVE_ERR_UNCHECKED: str = (
    "Pocket ID couldn't be checked, or nobody is in the drive group, so nobody can be removed right now."
)
# endregion Drive home folders

# Hidden MFA page (/mfa): the visitor enters any passkey and sees a six-digit
# code for it that changes every minute. The same passkey always gives the same
# code at the same time on bots that share EncryptionKey, which is mixed into
# each passkey's ID. Linked only from the Administration menu; off (404) without EncryptionKey.
_MFA_SECRET_FINGERPRINT_PURPOSE: str = "meshbot-mfa-secret:"
_MFA_SESSION_KEY: str = "mfa"
_MFA_SESSION_SECRET_KEY: str = "mfa_v"
# Set when a passkey is entered and used up by the one page load that follows, so
# reopening the page always asks for the passkey again.
_MFA_SESSION_FRESH_KEY: str = "mfa_new"
_MFA_SUBMIT_MAX_PER_WINDOW: int = 10
_MFA_SUBMIT_WINDOW_SECONDS: float = 900.0
_MFA_SUBMIT_LIMITED: str = "Too many passkeys from this connection. Try again in {minutes} minute(s)."
_MFA_SECRET_PURPOSE: str = "meshbot-mfa:"
_MFA_CODE_DIGITS: int = 6
_MFA_CODE_PERIOD_SECONDS: int = 60
# The page asks for the next code _MFA_PREFETCH_SECONDS before the current one
# runs out. The server only hands it out in the last _MFA_NEXT_CODE_LEAD_SECONDS,
# which is wider to allow for network delay.
_MFA_PREFETCH_SECONDS: int = 5
_MFA_NEXT_CODE_LEAD_SECONDS: int = 10
_MFA_WORD_MAX_LEN: int = 256
_MFA_FORM_WORD: str = "passkey"
_MFA_FORM_ACTION: str = "action"
_MFA_FORM_TOKEN: str = "token"
_MFA_ACTION_CLEAR: str = "clear"
_MFA_AUTH_REQUIRED: str = "Enter a passkey to see its code."
_MFA_WORD_EMPTY: str = "Enter a passkey."
_MFA_WORD_TOO_LONG: str = "That passkey is too long (256 characters at most)."
# A passkey is kept on the server only while a session is using it. The page
# checks in every _MFA_HEARTBEAT_SECONDS; a session not seen for
# _MFA_SESSION_IDLE_SECONDS is dropped, and the passkey with its last session.
_MFA_HEARTBEAT_SECONDS: int = 20
_MFA_SESSION_IDLE_SECONDS: float = 90.0
_MFA_SESSION_TOKEN_BYTES: int = 32
# Storage page (/storage): read-only sizes of the bot's data/ and log/ folders.
_STORAGE_CACHE_SECONDS: float = 15.0
_STORAGE_TOP_FILES: int = 10
_STORAGE_FOLDER_FILES_MAX: int = 500
# An external drive takes minutes to scan, so it is scanned in the background and the
# result is kept this long. The page's Refresh button scans it again sooner.
_STORAGE_DRIVE_CACHE_SECONDS: float = 3600.0
# Plain-English labels for known folders at the top of an external drive, keyed by folder name.
_STORAGE_DRIVE_FOLDER_LABELS: dict[str, str] = {
    "Files": "Drive page files",
    "media": "Bot media (event photos)",
    "immich-library": "Immich photo library",
    ".files-trash": "Drive page trash",
    ".files-uploads": "Drive page uploads in progress",
    ".Trash-1000": "Desktop trash",
}
# File-type groups by extension (lower case, no dot). Anything else is "Other".
_STORAGE_CATEGORIES: dict[str, tuple[str, ...]] = {
    "Images": ("png", "jpg", "jpeg", "gif", "webp", "heic", "heif", "bmp", "svg", "cr2", "psd", "xcf"),
    "Videos": ("mp4", "mpg", "mpeg", "avi", "mov", "m4v", "mkv", "webm", "wmv"),
    "Audio": ("mp3", "wav", "flac", "m4a", "aac", "ogg", "wma"),
    "Documents": ("pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "odt", "ods", "odp", "rtf", "epub"),
    "Archives": ("zip", "7z", "rar", "tar", "gz", "bz2", "xz", "iso"),
    "Data": ("json", "csv", "bin", "db", "sqlite"),
    "Text & chat": ("txt", "md"),
    "Logs": ("log",),
    "Runtime": ("pid", "lock", "tmp"),
}
_STORAGE_OTHER_CATEGORY: str = "Other"
# External drives shown on the Storage page and the admin overview, by volume label.
# Each is looked for at <_STORAGE_DRIVE_MOUNT_ROOT>/<user running the bot>/<label>, where
# the desktop auto-mounts it. A drive that is not mounted is listed as "not connected".
# Uploaded files and pictures will move onto these drives later.
_STORAGE_DRIVE_MOUNT_ROOT: str = "/run/media"
_STORAGE_EXTERNAL_DRIVES: tuple[str, ...] = ("1TB_1", "500GB_M2_1")
# Plain-English labels for known folders and files, keyed by path under the bot folder.
_STORAGE_LABELS: dict[str, str] = {
    "data": "Bot data",
    "data/tiles": "Map tile cache",
    "data/Events": "Events",
    "data/Events/images": "Event photos",
    "data/TodayInHistory": "Today in History cache",
    "data/nodes.json": "Node database",
    "data/salt.bin": "Encryption salt",
    "data/favorites.json": "Favorite nodes",
    "data/jokes.json": "Joke cache",
    "data/affirmations.json": "Affirmation cache",
    "data/zen_quotes.json": "Zen quote cache",
    "data/meshbot.pid": "Running bot's process ID",
    "data/Events/events.json": "Events (encrypted)",
    "data/Events/events_history.json": "Past events (encrypted)",
    "log": "Console logs",
}
# Admin dashboard (/admin): the first page after signing in as admin.
_ADMIN_DASHBOARD_PATH: str = "/admin"
# ┌─────────────────────────────────────────────────────────────────────────┐
# │ PI-HOLE API URL — EDIT THIS. The Pi-hole v6 API base URL (it ends in    │
# │ /api), e.g. "https://pihole.example.com/api". The dashboard calls       │
# │ <url>/stats/summary and <url>/dns/blocking from the web server. Leave   │
# │ it empty and the Pi-hole panel says it is not set up. If the Pi-hole    │
# │ has a password, put it in meshbot.config as PiholePassword. The Pi-hole │
# │ admin page link is made from this URL (".../api" -> ".../admin").      │
# │ Turn the Pi-hole menu item and panel on with PiholeEnabled = yes.       │
# └─────────────────────────────────────────────────────────────────────────┘
PIHOLE_API_URL: str = "http://pi.hole/api"
_PIHOLE_API_SUFFIX: str = "/api"
_PIHOLE_ADMIN_SUFFIX: str = "/admin"
_PIHOLE_ENABLED_CONFIG_KEY: str = "PiholeEnabled"
_PIHOLE_PASSWORD_CONFIG_KEY: str = "PiholePassword"
_PIHOLE_CACHE_SECONDS: float = 10.0
_PIHOLE_TIMEOUT_SECONDS: float = 5.0
_PIHOLE_SID_HEADER: str = "X-FTL-SID"
_PIHOLE_PATH_AUTH: str = "/auth"
_PIHOLE_PATH_SUMMARY: str = "/stats/summary"
_PIHOLE_PATH_BLOCKING: str = "/dns/blocking"
_PIHOLE_ERR_DISABLED: str = "The Pi-hole is turned off. Set PiholeEnabled = yes in meshbot.config to turn it on."
_PIHOLE_ERR_NOT_SET: str = "The Pi-hole API URL is not set. Edit PIHOLE_API_URL in common/constants.py."
_PIHOLE_ERR_PASSWORD: str = "Pi-hole asked for a password. Set PiholePassword in meshbot.config."
_PIHOLE_ERR_LOGIN: str = "Pi-hole did not accept PiholePassword."
_PIHOLE_ERR_UNREACHABLE: str = "Could not reach the Pi-hole API: {error}"
_PIHOLE_ERR_BAD_REPLY: str = "The Pi-hole API sent a reply the dashboard could not read."
_ENCRYPTION_KEY_CONFIG_KEY: str = "EncryptionKey"
# The settings that may be read from a file. Defined here, after the key names it uses.
_SECRET_CONFIG_KEYS: frozenset[str] = frozenset({
    _ENCRYPTION_KEY_CONFIG_KEY, _CHAT_PASSWORD_CONFIG_KEY, _ADMIN_PASSWORD_CONFIG_KEY,
    _MESH_ADMIN_PASSWORD_CONFIG_KEY, _POCKET_ID_CLIENT_SECRET_CONFIG_KEY, _MESHBOT_OIDC_CLIENT_SECRET_CONFIG_KEY,
    _POCKET_ID_API_KEY_CONFIG_KEY, _PIHOLE_PASSWORD_CONFIG_KEY, _APP_API_TOKEN_CONFIG_KEY,
})
_CLAUDE_MAX_MESSAGES: int = 1500
_CLAUDE_TEXT_MAX_LEN: int = 20000
_CLAUDE_TOOL_INPUT_MAX_LEN: int = 400
# Claude requests (/claude): an admin types a prompt and the web server runs
# `claude -p` with it, streaming every event of the response back to the page.
_CLAUDE_EXECUTABLE_NAME: str = "claude"
# The service's PATH often lacks ~/.local/bin, where the native installer puts claude.
_CLAUDE_EXECUTABLE_FALLBACKS: tuple[str, ...] = ("~/.local/bin/claude", "~/.claude/local/claude")
_CLAUDE_PATH_CONFIG_KEY: str = "ClaudePath"
_CLAUDE_ALLOW_BYPASS_CONFIG_KEY: str = "ClaudeAllowBypassPermissions"
_CONFIG_TRUE_VALUES: tuple[str, ...] = ("1", "yes", "true", "on")
_CLAUDE_RUN_BASE_ARGS: tuple[str, ...] = ("-p", "--output-format", "stream-json", "--verbose")
_CLAUDE_RUN_MODE_ARG: str = "--permission-mode"
_CLAUDE_RUN_RESUME_ARG: str = "--resume"
# Variables a parent Claude Code session sets; a child run must not inherit them.
_CLAUDE_RUN_ENV_DROP: tuple[str, ...] = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SSE_PORT")
# Permission modes offered on the page: (value, label, description). Headless runs
# cannot ask, so anything a mode would ask about is denied instead.
_CLAUDE_MODE_DONT_ASK: str = "dontAsk"
_CLAUDE_MODE_BYPASS: str = "bypassPermissions"
_CLAUDE_RUN_MODES: tuple[tuple[str, str, str], ...] = (
    (_CLAUDE_MODE_DONT_ASK, "Read only", "Claude can read and search files. Edits and shell commands are denied."),
    ("plan", "Plan", "Claude investigates and proposes a plan without changing anything."),
    ("acceptEdits", "Allow file edits", "Claude can edit files in the folder. Shell commands are still denied."),
    (_CLAUDE_MODE_BYPASS, "Allow everything", "Claude can edit files and run any shell command without asking."),
)
_CLAUDE_RUN_MAX_ACTIVE: int = 2
_CLAUDE_RUN_KEEP_FINISHED: int = 20
_CLAUDE_RUN_TIMEOUT_SECONDS: float = 3600.0
_CLAUDE_RUN_STOP_GRACE_SECONDS: float = 5.0
_CLAUDE_RUN_PROMPT_MAX_LEN: int = 50000
_CLAUDE_RUN_MAX_EVENTS: int = 5000
_CLAUDE_RUN_TOOL_RESULT_MAX_LEN: int = 4000
_CLAUDE_RUN_STDERR_MAX_LINES: int = 40
_CLAUDE_RUN_ID_BYTES: int = 8
# Every request runs here (``~`` is expanded); the page has no folder picker.
_CLAUDE_RUN_DEFAULT_FOLDER: str = "~/claude"
_CLAUDE_RUN_STATUS_RUNNING: str = "running"
_CLAUDE_RUN_STATUS_DONE: str = "done"
_CLAUDE_RUN_STATUS_FAILED: str = "failed"
_CLAUDE_RUN_STATUS_STOPPED: str = "stopped"
_CLAUDE_RUN_STATUS_TIMED_OUT: str = "timed_out"
_CLAUDE_RUN_STARTED_LOG: str = "[CLAUDE] Admin request {run_id} started in {cwd} ({mode}{resume})"
_CLAUDE_RUN_FINISHED_LOG: str = "[CLAUDE] Admin request {run_id} finished: {status}"
_CLAUDE_RUN_ERR_NO_EXECUTABLE: str = "Claude Code was not found on this computer. Install it, or set ClaudePath in meshbot.config."
_CLAUDE_RUN_ERR_EMPTY: str = "Type a request for Claude."
_CLAUDE_RUN_ERR_TOO_LONG: str = "That request is too long (50,000 characters at most)."
_CLAUDE_RUN_ERR_FOLDER: str = "That folder does not exist on this computer."
_CLAUDE_RUN_ERR_MODE: str = "That permission mode is not available."
_CLAUDE_RUN_ERR_SESSION: str = "That Claude session was not found, so it cannot be continued."
_CLAUDE_RUN_ERR_BUSY: str = "{count} Claude requests are already running. Wait for one to finish or stop it."
_CLAUDE_RUN_ERR_START: str = "Claude Code could not be started: {error}"
_CLAUDE_RUN_ERR_NOT_FOUND: str = "That Claude request is no longer kept on the server."
_CLAUDE_RUN_ERR_JSON: str = "Send the request as JSON."
_CLAUDE_RUN_ERR_EXIT: str = "Claude Code exited with code {code}."
# Deleting a session: every place under ~/.claude (and beside it) that holds its content.
# {id} is the session ID; each pattern is a glob relative to the Claude home folder.
_CLAUDE_PURGE_PATTERNS: tuple[str, ...] = (
    "projects/*/{id}.jsonl", "projects/*/{id}", "file-history/{id}", "session-env/{id}",
    "plans/{id}-drafts", "tasks/{id}", "todos/{id}*.json", "debug/{id}.txt",
)
_CLAUDE_TEMP_DIR: str = "/tmp/claude-{uid}"
_CLAUDE_CLI_CACHE_DIR: str = "~/.cache/claude-cli-nodejs"
_CLAUDE_HISTORY_FILE: str = "history.jsonl"
_CLAUDE_PASTE_CACHE_DIR: str = "paste-cache"
_CLAUDE_DELETE_LOG: str = "[CLAUDE] Admin deleted session {session_id} ({removed} items)"
_CLAUDE_DELETE_ERR_LIVE: str = "That session is still running. Stop or close it, then delete it."
# A session must be quiet this long before it can be deleted: the backstop for a
# running session that neither a status file nor a process command line reveals.
_CLAUDE_DELETE_QUIET_SECONDS: float = 900.0
_CLAUDE_PROC_DIR: str = "/proc"
_CLAUDE_DELETE_ERR_RECENT: str = (
    "That session was active recently, so it may still be running. It can be deleted in {minutes} min."
)
_CLAUDE_DELETE_ERR_NOT_FOUND: str = "No such Claude session."
# Daily cleanup of what is left of sessions whose transcript Claude Code has removed.
# The first run waits a little, so a server that is started and stopped at once never cleans.
_CLAUDE_CLEANUP_FIRST_DELAY_SECONDS: float = 60.0
_CLAUDE_CLEANUP_INTERVAL_SECONDS: float = 86400.0
# A session without a transcript is left alone until it has been quiet this long.
_CLAUDE_CLEANUP_MIN_AGE_SECONDS: float = 86400.0
_CLAUDE_CLEANUP_LOG: str = "[CLAUDE] Daily cleanup removed what was left of {sessions} session(s) ({removed} items)"
_CLAUDE_CLEANUP_ERR_LOG: str = "[CLAUDE] Daily cleanup failed: {error}"
_CLAUDE_DELETE_ERR_FAILED: str = "Some of the session could not be deleted: {error}"
# Plan usage (session and weekly limits), read from the account usage endpoint Claude Code's /usage uses.
_CLAUDE_CREDENTIALS_FILE: str = ".credentials.json"
_CLAUDE_USAGE_URL: str = "https://api.anthropic.com/api/oauth/usage"
_CLAUDE_USAGE_BETA_HEADER: str = "oauth-2025-04-20"
_CLAUDE_USAGE_USER_AGENT: str = "MeshBot"
_CLAUDE_USAGE_CACHE_SECONDS: float = 60.0
_CLAUDE_USAGE_TIMEOUT_SECONDS: float = 10.0
_CLAUDE_USAGE_ERR_NO_LOGIN: str = "Claude Code is not signed in on this computer."
_CLAUDE_USAGE_ERR_EXPIRED: str = "The Claude sign-in has expired. Run claude once to refresh it."
_CLAUDE_USAGE_ERR_FETCH: str = "Claude usage could not be read right now."
_EVENTS_NOT_APPROVED: str = "This event has not been approved yet."
_EVENTS_PHOTOS_CLOSED: str = "Photos can only be added while the event is happening (the member who added the event, or an admin, can also add them afterwards)."
_EVENTS_DECRYPTION_ERROR: str = (
    "[EVENTS] Failed to decrypt {file}. "
    "Verify that --EncryptionKey matches the value used when the file was created."
)
# endregion Events

# region Files
# The Files page (/files, admin only) browses <drive mount>/1TB_1-copy/Files on this drive and serves its files.
_FILES_DRIVE_LABEL: str = "500GB_M2_1"
_FILES_ROOT_SUBDIR: str = f"{_DRIVE_CONTENT_SUBDIR}/Files"
# False greys out the Drive menu link, e.g. while the files are being moved between drives.
_FILES_LINK_ENABLED: bool = True
_FILES_LINK_DISABLED_TITLE: str = "The Drive is unavailable while its files are being moved"
_FILES_OFFLINE: str = "The external drive that holds your files is not connected. Plug it in and try again."
_FILES_NOT_FOUND: str = "No such file or folder."
_FILES_SEARCH_MIN_CHARS: int = 2
_FILES_SEARCH_TOO_SHORT: str = "Type at least 2 characters to search."
_FILES_SEARCH_MAX_RESULTS: int = 200
# How long the name index used by search is kept before the drive is walked again.
_FILES_INDEX_CACHE_SECONDS: float = 120.0
_FILES_QUERY_PATH: str = "path"
_FILES_QUERY_SEARCH: str = "q"
_FILES_QUERY_INLINE: str = "inline"
_FILES_QUERY_TRUE: str = "1"
# Files of these types may open in the browser; everything else always downloads.
# Text-like files are sent as plain text so the browser never runs them as a page.
_FILES_INLINE_TYPES: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".pdf": "application/pdf",
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
    ".csv": "text/plain; charset=utf-8",
    ".log": "text/plain; charset=utf-8",
    ".json": "text/plain; charset=utf-8",
}
# PDFs need the browser's PDF viewer, which a sandboxed page cannot load.
_FILES_UNSANDBOXED_TYPES: frozenset[str] = frozenset({"application/pdf"})
# Private: Cloudflare and other proxies must never keep a copy of a signed-in download.
_FILES_CACHE_CONTROL: str = "private, no-store"
_FILES_SANDBOX_CSP: str = "sandbox"
_FILES_NOSNIFF: str = "nosniff"
# Changing files: uploads, new folders, renames and deletes (admin only).
# Deleted items go to <drive mount>/1TB_1-copy/.files-trash/<time>/<their old path>, outside Files/, so they can be put back by hand.
# Uploads arrive in chunks into <drive mount>/1TB_1-copy/.files-uploads/<upload id>.part and are moved into place when complete.
_FILES_TRASH_SUBDIR: str = f"{_DRIVE_CONTENT_SUBDIR}/.files-trash"
_FILES_UPLOADS_SUBDIR: str = f"{_DRIVE_CONTENT_SUBDIR}/.files-uploads"
_FILES_TRASH_STAMP_FORMAT: str = "%Y-%m-%d_%H%M%S"
_FILES_PART_SUFFIX: str = ".part"
# Unfinished uploads older than this are removed when a new upload starts.
_FILES_PART_MAX_AGE_SECONDS: float = 24 * 3600.0
# Each upload request carries one chunk; it must stay under MAX_CONTENT_LENGTH and Cloudflare's 100 MB request limit.
_FILES_UPLOAD_CHUNK_BYTES: int = 16 * 1024 * 1024
_FILES_UPLOAD_COPY_BYTES: int = 1024 * 1024
# Space always left free on the drive after an upload.
_FILES_UPLOAD_RESERVE_BYTES: int = 1024 * 1024 * 1024
_FILES_UPLOAD_ID_PATTERN: str = r"[0-9a-f]{32}"
# Folder downloads: the ZIP is built as it is sent, this much of a file at a time.
_FILES_ZIP_COPY_BYTES: int = 1024 * 1024
# The ZIP's name when the whole Drive is downloaded.
_FILES_ZIP_ROOT_NAME: str = "Drive"
_FILES_ZIP_MIME: str = "application/zip"
_FILES_ZIP_DISPOSITION: str = "attachment; filename*=UTF-8''{name}.zip"
# Files whose inline type starts with one of these are already compressed.
_FILES_ZIP_STORED_PREFIXES: tuple[str, ...] = ("image/", "audio/", "video/", "application/pdf")
_FILES_ZIP_SKIPPED_NAME: str = "_not_included.txt"
_FILES_ZIP_SKIPPED_HEADER: str = "These could not be read and are not in this ZIP:"
_FILES_UNIQUE_NAME_FORMAT: str = "{stem} ({n}){ext}"
_FILES_UNIQUE_NAME_TRIES: int = 1000
_FILES_NAME_MAX_BYTES: int = 255
# First code point that is not a control character; names may not contain anything below it.
_FILES_NAME_FIRST_PRINTABLE: int = 32
# Folder uploads send each file's path inside the folder ("Trip/Day 1/photo.jpg"), separated by this.
_FILES_UPLOAD_PATH_SEPARATOR: str = "/"
# Most folders (plus the file itself) one uploaded path may have.
_FILES_UPLOAD_MAX_DEPTH: int = 32
# How many finished uploads are remembered, so a retried last chunk (reply lost) is answered
# with the saved file instead of being uploaded again as "name (1).ext".
_FILES_COMPLETED_UPLOADS_KEPT: int = 200
# Characters Windows can't use in a name, so the drive stays readable on any computer.
_FILES_NAME_FORBIDDEN_CHARS: str = '<>:"/\\|?*'
# Sent by the page with every change. Other sites can't add it to a request without the browser
# asking this server first (and it never agrees), so it stops cross-site forged changes.
_FILES_WRITE_HEADER: str = "X-MeshBot-Files"
_FILES_WRITE_HEADER_VALUE: str = "1"
_FILES_QUERY_NAME: str = "name"
_FILES_QUERY_ID: str = "id"
_FILES_QUERY_OFFSET: str = "offset"
_FILES_QUERY_SIZE: str = "size"
_FILES_ERR_WRITE_HEADER: str = "This change must come from the Files page."
_FILES_ERR_NAME_EMPTY: str = "Type a name."
_FILES_ERR_NAME_DOTS: str = "A name can't be just dots."
_FILES_ERR_NAME_CHARS: str = 'A name can\'t contain any of these: < > : " / \\ | ? * or control characters.'
_FILES_ERR_NAME_END: str = "A name can't end with a space or a dot."
_FILES_ERR_NAME_LONG: str = "That name is too long."
_FILES_ERR_EXISTS: str = "Something called \"{name}\" is already in this folder."
_FILES_ERR_NOT_FOLDER: str = "That folder doesn't exist."
_FILES_ERR_ROOT: str = "The Files folder itself can't be renamed or deleted."
_FILES_ERR_BAD_UPLOAD: str = "That upload request is not valid."
_FILES_ERR_BAD_REQUEST: str = "That request is not valid."
_FILES_ERR_UPLOAD_OFFSET: str = "The upload got out of step; it will continue from where the server is."
_FILES_ERR_UPLOAD_SIZE: str = "The upload sent more data than the file's size."
_FILES_ERR_NO_SPACE: str = "There isn't enough free space on the drive for that file."
_FILES_ERR_NOT_DIR: str = "\"{name}\" is already here and isn't a folder, so files can't go inside it."
_FILES_ERR_TOO_DEEP: str = "That folder has too many folders inside folders to upload."
_FILES_ERR_UNIQUE: str = "Couldn't find a free name for \"{name}\" in this folder."
_FILES_ERR_OS: str = "The drive refused that change: {error}"
# Text files that can be edited on the Files page (kept in step with _FL_EDIT_EXTS in files.js).
_FILES_EDITABLE_EXTENSIONS: frozenset[str] = frozenset({".md", ".txt", ".csv", ".log", ".json"})
_FILES_EDIT_MAX_BYTES: int = 1_000_000
_FILES_EDIT_ENCODING: str = "utf-8"
_FILES_EDIT_TEMP_SUFFIX: str = ".edit.tmp"
_FILES_MARKDOWN_EXTENSION: str = ".md"
_FILES_ERR_NOT_EDITABLE: str = "That kind of file can't be edited here."
_FILES_ERR_EDIT_TOO_BIG: str = "That file is too big to edit here."
_FILES_ERR_NOT_FILE: str = "That is not a file."
_FILES_ERR_DELETE_ADMIN: str = "Only a Drive admin can delete files."
_FILES_ERR_EDIT_ADMIN: str = "Only a Drive admin can edit files."
# endregion Files

# region Video playback
# Browser-friendly copies of videos, kept outside Files/ and safe to delete (they are made again).
_VIDEO_COPIES_SUBDIR: str = f"{_DRIVE_CONTENT_SUBDIR}/.files-playable"
# Keep in step with the "video" entries of _FL_PREVIEW_KINDS in files.js.
_VIDEO_EXTENSIONS: frozenset[str] = frozenset(
    {".mp4", ".m4v", ".webm", ".mov", ".avi", ".mpg", ".mpeg", ".wmv", ".3gp", ".mkv"}
)
# A copy is named for the size plus this much from each end of its source, so renaming or moving a video keeps its copy.
# The index from a video to its name, and a file still being written.
_VIDEO_INDEX_SUFFIX: str = ".key"
_VIDEO_NEW_SUFFIX: str = ".new"
_VIDEO_COPY_SUFFIX: str = ".mp4"
_VIDEO_PART_SUFFIX: str = ".part.mp4"
_VIDEO_NATIVE_SUFFIX: str = ".native"
_VIDEO_FAILED_SUFFIX: str = ".failed"
# A part file untouched for this long was left by a conversion that stopped.
_VIDEO_PART_STALE_SECONDS: float = 300.0
_VIDEO_STATE_READY: str = "ready"
_VIDEO_STATE_NATIVE: str = "native"
_VIDEO_STATE_CONVERTING: str = "converting"
_VIDEO_STATE_FAILED: str = "failed"
_VIDEO_STATE_WAITING: str = "waiting"

# What browsers play as it is, by file extension.
_VIDEO_NATIVE_CONTAINERS: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    ".mp4": (frozenset({"h264", "vp9", "av1"}), frozenset({"aac", "mp3", "opus"})),
    ".m4v": (frozenset({"h264"}), frozenset({"aac", "mp3"})),
    ".mov": (frozenset({"h264"}), frozenset({"aac", "mp3"})),
    ".webm": (frozenset({"vp8", "vp9", "av1"}), frozenset({"opus", "vorbis"})),
}
_VIDEO_PIXEL_FORMATS: frozenset[str] = frozenset({"yuv420p", "yuvj420p"})
_VIDEO_COPYABLE_VIDEO: str = "h264"
_VIDEO_COPYABLE_AUDIO: frozenset[str] = frozenset({"aac", "mp3"})
# Uploads are untrusted: ffmpeg may only read local files, in real video containers (no playlists).
_VIDEO_INPUT_LIMITS: tuple[str, ...] = (
    "-protocol_whitelist", "file", "-format_whitelist", "mov,avi,mpeg,mpegvideo,asf,matroska",
)
_VIDEO_FFPROBE: str = "ffprobe"
_VIDEO_FFMPEG: str = "ffmpeg"
_VIDEO_PROBE_ARGS: tuple[str, ...] = ("-v", "error", "-show_streams", "-of", "json")
_VIDEO_FFMPEG_ARGS: tuple[str, ...] = ("-hide_banner", "-v", "error", "-nostdin", "-y", "-fflags", "+genpts")
# Deinterlaces only frames marked interlaced (camcorder tapes) and makes both sides even.
_VIDEO_FILTER: str = "bwdif=mode=send_frame:deint=interlaced,scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p"
_VIDEO_ENCODE_ARGS: tuple[str, ...] = ("-c:v", "libx264", "-preset", "veryfast", "-crf", "23")
# Bitrate caps: tape noise compresses badly, so standard definition is held near 1 GB an hour.
_VIDEO_SD_MAX_HEIGHT: int = 576
_VIDEO_SD_RATE_ARGS: tuple[str, ...] = ("-maxrate", "2500k", "-bufsize", "5000k")
_VIDEO_HD_RATE_ARGS: tuple[str, ...] = ("-maxrate", "8000k", "-bufsize", "16000k")
_VIDEO_AUDIO_ARGS: tuple[str, ...] = ("-c:a", "aac", "-b:a", "160k")
_VIDEO_OUTPUT_ARGS: tuple[str, ...] = ("-movflags", "+faststart")
_VIDEO_PROBE_TIMEOUT_SECONDS: float = 120.0
_VIDEO_CONVERT_TIMEOUT_SECONDS: float = 12 * 3600.0
# Conversion stops while the drive has less free space than this.
_VIDEO_MIN_FREE_BYTES: int = 10 * 1000 ** 3
# A file changed more recently than this may still be arriving.
_VIDEO_SETTLE_SECONDS: float = 60.0
_VIDEO_SCAN_SECONDS: float = 60.0
_VIDEO_ERROR_KEEP_CHARS: int = 2000
# How often the free space is looked at while ffmpeg runs.
_VIDEO_WATCH_SECONDS: float = 5.0
_VIDEO_NO_PICTURE: str = "No picture to convert."
# Failures that say nothing about the video, which is tried again after this long.
_VIDEO_RETRY_SECONDS: float = 3600.0
# The wait doubles with each failure, up to this.
_VIDEO_RETRY_MAX_SECONDS: float = 24 * 3600.0
_VIDEO_NO_SPACE_ERROR: str = "No space left on device"
_VIDEO_PASSING_ERRORS: tuple[str, ...] = (_VIDEO_NO_SPACE_ERROR, "Input/output error", "Cannot allocate memory")
# A video whose copy filled the drive waits until there is this much more room than it had.
_VIDEO_MORE_SPACE_BYTES: int = 1000 ** 3
_VIDEO_STOPPED_EXIT_CODE: int = 255
_VIDEO_LOG_FORMAT: str = "%(message)s"
_VIDEO_LOG_NO_FFMPEG: str = "ffmpeg and ffprobe are needed: sudo apt install ffmpeg"
_VIDEO_LOG_CONVERTING: str = "Converting {path}"
_VIDEO_LOG_DONE: str = "Converted {path} in {seconds:.0f}s"
_VIDEO_LOG_FAILED: str = "Could not convert {path}: {error}"
_VIDEO_LOG_NO_ROOM: str = "Not enough free space to convert {path} yet"
_VIDEO_LOG_SPACE: str = "Not converting: the drive has less than {gigabytes} GB free."
_VIDEO_LOG_ERROR: str = "Video scan failed: {error}"
# endregion Video playback

# region Survival Tips
_SURVIVAL_TIPS_FILE: str = "survival/tips.json"
_SURVIVAL_MANUALS_SUBDIR: str = "survival"
_SURVIVAL_REPLY: str = "{title}: {text} ({cite})"
_SURVIVAL_CITE_PAGE: str = " p.{page}"
_SURVIVAL_TOPICS_REPLY: str = "Survival tips: send !tips and a topic: {topics}"
_SURVIVAL_UNAVAILABLE: str = "Survival tips are not available right now."
_SURVIVAL_CONSOLE_SENT: str = "[BOT] Survival tip sent to {sender}."
# endregion Survival Tips
