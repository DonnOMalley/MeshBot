# Runtime

## One process, several kinds of thread

| Thread | Started by | Does |
|---|---|---|
| Main | `meshbot.py` | 0.1 s loop: disconnect check, node database upkeep, hot reload, weekly check-in |
| Meshtastic reader | meshtastic library | Reads serial data and publishes pypubsub events that run monitor callbacks |
| Web server and request threads | `WebServer.start()` | Threaded Werkzeug server |
| Feed pollers | `ZenQuotesApi`, `TodayInHistoryApi` | Refresh cached content. Jokes and affirmations are fetched when asked for |
| Tile refresh | `TileCache` | Keeps cached map tiles current |
| Reply timers | command handlers | Space out multi-part replies and range tests |
| Claude cleanup | `ClaudeOrphanCleaner` | Daily removal of leftovers from sessions with no transcript |
| Rate-limit cleanup | `AttemptLimiter` | Drops expired sign-in attempt records |
| Claude runs | `ClaudeRunner` | One subprocess per request, with reader threads |
| Drive scans | `DriveStorage` | Background size scan of an external drive |

The Claude cleanup starts and stops with the web server. A hot reload hands its session lock to the
new server, so a session cannot be continued while it is being removed.

## Startup

```mermaid
sequenceDiagram
    participant M as meshbot.py
    participant R as Radio
    participant B as Monitors
    participant W as WebServer
    M->>R: open GuardedSerialInterface
    M->>R: NodeInitializer applies bot settings
    opt settings changed
        M->>R: reboot, then reconnect
    end
    M->>M: load NodeDatabase from disk and radio, prune
    M->>B: start connection, node, primary channel monitors
    M->>B: start bot channel monitor and DM monitor
    M->>R: broadcast welcome on the bot channel
    M->>W: start TileCache and web server
    M->>M: write PID file, wait in main loop
```

On Ctrl+C or a service stop (SIGINT) the bot stops its monitors and saves the node database. Only
when a bot channel was found does it also send a sign-off and, unless `NoNodeInit` is set, restore
the radio's original settings.

Two channels are in play. The **primary** channel is listen-only: its messages are logged and shown
on the web to those allowed into the Mesh pages. The **bot channel** (the `Channel` config key) is
where commands are answered; reading or sending it from the web also needs the chat password.

**Nothing is ever published on the primary channel.** `GuardedSerialInterface` refuses any broadcast
on channel 0, whichever code asks, and the web refuses to send there. The bot channel is never the
primary one: with `Channel` unset, set to the primary channel, or secondary channels hidden, the bot
only listens. Direct messages to one node are still sent.

## A mesh command

```mermaid
sequenceDiagram
    participant N as Mesh node
    participant L as meshtastic library
    participant Mon as Channel or DM monitor
    participant C as CommandRegister
    participant H as ChatHistory
    N->>L: "!events" over LoRa
    L->>Mon: meshtastic.receive.text
    Mon->>H: append (channel monitors)
    Mon->>C: look up command
    C->>L: sendText reply (long replies on timers)
    L->>N: reply over LoRa
```

## A web message and a web bot test

```mermaid
sequenceDiagram
    participant U as Browser
    participant W as WebServer
    participant R as Radio
    U->>W: POST /api/send (Mesh access, chat unlocked)
    W->>R: sendText on the bot channel, prefixed with the web user's short name
    U->>W: POST /api/dm (Bot Test page)
    W->>W: run the command against a capturing interface
    W-->>U: reply as JSON (not sent over the air)
```

The Bot Test page fakes a packet and intercepts `sendText`, so the same command code serves both
transports. Handlers also check for web packets so they do not start timers or radio requests.

## Disconnect and dashboard reload

```mermaid
stateDiagram-v2
    [*] --> Running
    Running --> Reconnecting: connection lost
    Reconnecting --> Running: serial reopened, monitors rebuilt (bot channel and DM only if there is a bot channel)
    Running --> Reloading: SIGUSR1 (reload_web.sh)
    Reloading --> Running: new WebServer, session state carried over
    Running --> [*]: SIGINT
```

The hot reload re-imports `web/` and `common/constants.py` inside the live process. It exists so
dashboard work does not interrupt the radio. Templates and static files are picked up without even
that. Changes elsewhere, including `common/` and `commands/`, need a full restart, which posts
sign-off and welcome messages on the mesh.

A reload keeps the cookie signing key, so sign-ins survive it, along with web user names,
verification-code sessions and running Claude requests. A restart drops all of them.

## Deployment

`service/install_service.sh` installs a systemd **user** unit with `Restart=always` and
`KillSignal=SIGINT`. See [Operations](../operations.md)
for the release steps.
