# Data and integrations

There is no database server. State is JSON and text files.

| Data | Where | Written by | Encrypted with `EncryptionKey` |
|---|---|---|---|
| Node database | `data/nodes.json` | node monitor, web purge | Yes |
| Favourites | `data/favorites.json` | web | Yes |
| Chat history | `data/<channel>.txt`, one per channel | monitors, web send | Yes |
| Events | `data/Events/events.json`, `events_history.json` | web (bot commands only read) | Yes |
| Reminders | `data/Reminders/reminders.json` | app API | Yes |
| Musings and their prompts | external drive 500GB_M2_1: `1TB_1-copy/musings-data` (`MusingsFolder`), with a read-only copy in the Drive's `musings` folder | musings-agent only; MeshBot reads | No |
| Event pictures, photos, EXIF | external drive 500GB_M2_1, under `1TB_1-copy/media/events/` | web | No |
| Drive files, trash, partial uploads | external drive 500GB_M2_1: `1TB_1-copy/Files`, `.files-trash`, `.files-uploads` | web | No |
| Quote, joke, affirmation, history caches | `data/` | feed classes | No |
| Map tiles | `data/tiles/` | tile cache | No |
| Survival manuals | `data/survival/` | added by hand | No |
| Today in History cache | `data/TodayInHistory/` | feed class | No |
| Settings | `meshbot.config` (not in Git) | edited by hand | No |
| Passwords, tokens and keys | `~/.config/meshbot/secrets/`, named in `meshbot.config` (not in Git) | edited by hand | No |
| Sign-in state | signed cookie in the browser | web | Signed, not encrypted |
| Accounts, passkeys and groups | Pocket ID, outside this application | Pocket ID | Not managed by MeshBot |
| Web chat names, attempt counters, verification-code sessions, Claude runs | Process memory | web | Gone on restart |
| Process ID for hot reload | `data/meshbot.pid` | `meshbot.py` | No |
| Console logs | `log/console_*.log` | console logger | No |
| Encryption salt | `data/salt.bin` | encryption helper | Needed to read anything encrypted |
| Pinned Claude sessions | `data/claude_pins.json` | Claude page | No |
| Claude Code sessions | `~/.claude` | Claude Code; web deletes on request and cleans up leftovers daily | No |

Writes are guarded by in-process locks. That is safe only while **one process** owns these files;
splitting the application means giving each file a single owner first (see the
[migration plan](../recommendation/migration-plan.md)).

Losing `data/salt.bin` or the `EncryptionKey` makes the encrypted files unreadable, so any backup
needs `data/` plus a safely stored copy of the key.

## Outside services

| Service | Used for | Offline behaviour |
|---|---|---|
| zenquotes.io, today.zenquotes.io | Quotes, Today in History | Cached copy |
| jokeapi.dev, affirmations.dev | Jokes, affirmations | Cached copy |
| opentopomap.org | Map tiles | Cached tiles |
| Pocket ID (self-hosted) | Sign-in for the main site and the Drive | Nobody new can sign in; signed-in sessions last until they expire. See [Operations](../operations.md#getting-back-in) |
| Pi-hole API (local network) | Admin summary | Panel shows an error |
| Claude Code CLI | Claude page requests | Unavailable |
| api.anthropic.com | Plan usage shown on the Claude page, read with Claude Code's own credentials | Usage not shown |
| musings-agent (same computer) | Every change the app API makes to a musing | Musings stay readable, changes are refused |
| faster-whisper (same computer, `speech/`) | Speech-to-text for the app API; the model is downloaded once | Works offline once downloaded |
| Cloudflare | Public access | Local network access still works |

## Python dependencies

`meshtastic` (which brings pypubsub and protobuf), `flask`, `cryptography`, `requests`.
Versions are not pinned in `requirements.txt`. Speech-to-text has its own list, `speech/requirements.txt`,
for a separate virtual environment.
