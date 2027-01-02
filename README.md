# MeshBot

A configurable Meshtastic channel bot with a multi-page web dashboard. Monitors a Meshtastic mesh network channel via serial connection, responds to commands, tracks nodes, logs chat history, and exposes a local web UI for monitoring and sending messages.

---

## Features

- Monitors a configured channel and responds to bot commands
- Responds to direct messages (DMs)
- Tracks and persists node information with configurable retention
- Logs channel chat history to disk (with optional encryption)
- Optional command prefix case-sensitivity control
- Periodic check-in messages to the channel
- Welcome message includes the web dashboard URL
- Optional bot description displayed in the web header
- Traceroute command with SNR readings and elapsed time in the response
- Multi-page web dashboard (Flask): mesh, chat and map pages, community pages (Joy, History, Events, Survival), the O'MalleyLand file drive, and administration pages
- Node table: live hop count shown alongside last-seen time
- Node table: GPS position column with Google Maps link
- Node table: web-initiated traceroute with live spinner and always-visible left-anchored result popup
- Node table: live filter input (long name, short name, device type)
- Node table: CSV export button for downloading the current node list
- Node favourite/star system persisted to disk
- Web user identity: browser users receive a persistent fake Meshtastic node ID and can customise their display name
- Pocket ID sign-in, with groups deciding who sees the mesh, events, administration and drive menus
- Live bot console terminal in the web dashboard; all console output is also logged to `log/`
- Extensible user-defined commands via `commands/user_commands.py`
- A token-protected [app API](#app-api) for the O'MalleyLand glasses apps: reminders, musings and speech-to-text

---

## Requirements

- Python 3.14+
- A Meshtastic device connected via USB serial

### Python packages

Install dependencies with:

```bash
pip install -r requirements.txt
```

Dependencies: `cryptography`, `flask`, `meshtastic`, `requests`

---

## Configuration

Copy `meshbot.config.example` to `meshbot.config` and edit it:

```ini
[meshbot]
bot_name          = MyBot
bot_description   = A Meshtastic bot
Channel           = MyChannel
CaseSensitive     = false
ExcludeOOTB       = false
NoNodeInit        = false
NodeRetentionDays = 30
EncryptionKey     =
ChatPassword      =
MeshBotOidcClientId     =
MeshBotOidcClientSecret =
DriveOidcClientId       =
DriveOidcClientSecret   =
PocketIdApiKey          =
AdminUsername     =
AdminPassword     =
MeshAdminUsername =
MeshAdminPassword =
Verbose           = false
HideSecondaryChannels = false
WebUrl            = localhost
WebPort           = 7331
RangeTestRequests = 5
RangeTestDelay    = 1
ZenQuotesPollInterval = 60
ClaudePath        =
ClaudeAllowBypassPermissions = no
PiholeEnabled     = no
PiholePassword    =
```

| Key                     | Description                                                                                            |
| ----------------------- | ------------------------------------------------------------------------------------------------------ |
| `bot_name`              | Display name of the bot. Used in messages and as the command prefix (`@BotName`).                      |
| `bot_description`       | Optional description shown in the web header beneath the bot name.                                     |
| `Channel`               | The channel the bot answers and posts on. It can't be the primary channel, which is listen-only: left unset, or set to the primary channel, the bot only listens. |
| `CaseSensitive`         | When `true`, command prefix and names must match exact case.                                           |
| `ExcludeOOTB`           | When `true`, built-in commands (`hello`, `ping`, `test`, `last`, `trace`, `web`) are not registered.                   |
| `NoNodeInit`            | When `true`, skips node configuration on startup and shutdown. Default: `false`.                       |
| `NodeRetentionDays`     | Days of inactivity before a node is removed from the local database. Default: `30`.                    |
| `EncryptionKey`         | Passphrase to encrypt the node database and chat history. Leave blank for plain text. Also the server secret for the verification code page, which is off without it. |
| `AppApiToken`           | Token for the `/api/v1/` API used by the O'MalleyLand apps and agents, sent as `Authorization: Bearer <token>`. Blank closes the API. Applies without a restart. |
| `SpeechPython`          | Path to a Python with `speech/requirements.txt` installed, used by `/api/v1/transcribe`. Keep it in its own virtual environment. Blank turns speech-to-text off. |
| `MusingsAgentTokenFile` | Path to the musings-agent's token file, usually `~/.config/musings-agent/token`. It lets `/api/v1/musings` add to and change musings. Blank leaves them read-only there. Reading uses `MusingsFolder`. |
| `ChatPassword`          | Password that opens the monitored channel's chat on the web. Separate from `EncryptionKey`, so it is safe to share. Blank keeps that chat locked. Applies without a restart. |
| `AdminUsername`         | Username for the admin login that opens the **Administration** menu. Ignored while the `MeshBotOidc` keys are set: then only the Pocket ID group `meshbot_admin` is admin. |
| `AdminPassword`         | Password for the admin login. Leaving either admin key blank turns Administration off. |
| `MeshAdminUsername`     | Username for the mesh admin login (managing the mesh, e.g. purging a node on the Nodes page). Opens no Administration pages. |
| `MeshAdminPassword`     | Password for the mesh admin login. Leaving either mesh admin key blank turns mesh admin off (a site admin can still purge). |
| `MeshBotOidcClientId` / `MeshBotOidcClientSecret` | Pocket ID client for the main site's **Sign in** button. With either blank there is no button. |
| `PocketIdApiKey` | A Pocket ID admin API key, used only to read the user list so **Drive admin** can tell who is inactive and remove them. Blank means nobody can be removed. |
| `DriveOidcClientId` / `DriveOidcClientSecret` | Pocket ID client for signing in to the Drive (the **O'MalleyLand** menu), the only Drive sign-in. With either blank the Drive is closed to everyone, admin included: `/files` and `/drive/login` send visitors to https://www.omalleyland.com/. |
| `Verbose`               | When `true`, prints received messages, dispatched commands, and sent notifications.                    |
| `HideSecondaryChannels` | When `true`, secondary channels are hidden from the web dashboard (chat, dashboard, settings pages).   |
| `WebUrl`                | Hostname shown in the console and shared on the mesh. A full URL (`https://www.example.com/mesh`) is shared as given with no port. Does not change the bind address. Default: `localhost`. |
| `WebPort`               | Port the web dashboard listens on. Blank means the default. Default: `7331`.                           |
| `RangeTestRequests`     | Number of messages sent by `!range`. Clamped 1–10. Default: `5`.                                       |
| `RangeTestDelay`        | Delay in minutes between `!range` messages. Clamped 1–10. Default: `1`.                                |
| `ZenQuotesPollInterval` | Minutes between quote polls. Default: `60`.                                                            |
| `ClaudePath`            | Where the `claude` command is, if it is not on the bot's PATH.                                         |
| `ClaudeAllowBypassPermissions` | `yes` offers **Allow everything** on the Claude page. Default: `no`.                            |
| `PiholeEnabled`         | `yes` shows the Pi-hole menu item and admin dashboard panel. Default: `no`.                            |
| `PiholePassword`        | Only needed when the Pi-hole API has a password.                                                       |

> **Security note:** Prefer setting `EncryptionKey` in the config file rather than on the command line to avoid it appearing in shell history.

---

## Running

```bash
python meshbot.py
```

Or pass arguments directly (command-line arguments override config file values):

```bash
python meshbot.py MyBot --Channel MyMesh --CaseSensitive
python meshbot.py MyBot --Channel MyMesh --ExcludeOOTB
python meshbot.py MyBot --Channel MyMesh --Verbose
python meshbot.py MyBot --BotDescription "A Meshtastic bot"
python meshbot.py MyBot --NodeRetentionDays 60
python meshbot.py MyBot --EncryptionKey mysecret
python meshbot.py MyBot --WebUrl 192.168.1.100 --WebPort 8080
python meshbot.py MyBot --NoNodeInit
python meshbot.py MyBot --RangeTestRequests 3 --RangeTestDelay 2
python meshbot.py --Config path/to/my.config
```

### Hiding Secondary Channels

Set `HideSecondaryChannels = true` in your config file (or pass `--HideSecondaryChannels` on the command line) to hide all secondary channels from the web dashboard. When enabled, only the primary channel is shown in the Chat, Dashboard, and Settings pages. This is useful for deployments where you want to restrict web access to the main channel only.

Press **Ctrl+C** to stop.

### Running as a Service (start at boot)

On Linux, MeshBot can run as a systemd **user** service, so it starts when the computer boots (no login needed) and restarts by itself if it crashes or the radio isn't plugged in yet. From the checkout, as the user that owns it (they must be in the `dialout` group):

```bash
./service/install_service.sh          # install + enable at boot
systemctl --user start meshbot        # start now (stop any copy running in a terminal first)
```

The script fills in the checkout and `.venv` paths in `service/meshbot.service`, copies it to `~/.config/systemd/user/`, turns on lingering (`loginctl enable-linger`) so the service starts at boot, and enables it. Re-run it if you move the checkout.

| Task | Command |
|---|---|
| Status | `systemctl --user status meshbot` |
| Follow the log | `journalctl --user -u meshbot -f` (also `log/console_*.log` and the **Console** page) |
| Restart (picks up code and config changes) | `systemctl --user restart meshbot` |
| Stop / start | `systemctl --user stop meshbot` / `systemctl --user start meshbot` |
| Don't start at boot | `systemctl --user disable meshbot` |

The service stops the bot with **SIGINT** (the same as Ctrl+C), so a stop, restart or reboot still sends the signoff message, restores the node's settings and saves the node database. `./reload_web.sh` works the same as before.

---

## Built-in Commands

Commands are sent in the monitored channel or via DM, prefixed with `!`. The bot never publishes anything on the public primary channel, from the mesh side or the web:

| Command           | Description                                                                                                         |
| ----------------- | ------------------------------------------------------------------------------------------------------------------- |
| `!hello`          | Bot greets the sender.                                                                                              |
| `!ping`           | Bot replies with `Pong! 🏓`.                                                                                        |
| `!test`           | Bot replies with the hop count (`Hops: N 🐇`), or confirms a direct connection.                                     |
| `!last N [CHANNEL] [PASSWORD]` | Returns the last N messages from a channel as DMs (max 5). Sent on a channel, it defaults to that channel. Any channel but Primary must be asked on that channel, or by DM with the `ChatPassword` after the name. |
| `!trace`          | Sends a traceroute to the requester and reports the route, SNR readings, and duration.                              |
| `!range`          | Sends a series of range-test messages. Count and delay are configured via `RangeTestRequests` and `RangeTestDelay`. |
| `!tips [topic]`   | One survival tip on the topic, with its source; with no topic, the list of topics.                                  |
| `!web`            | Replies with the web dashboard URL so any mesh node can find the portal.                                            |
| `!cmdList`        | Lists all registered commands.                                                                                      |

### Traceroute response format

```
Trace:
→ Bot → relay1 → You
← You → relay1 → Bot
2 relay(s)
SNR→: -10.0, -8.5 dB
SNR←: -9.0, -11.0 dB
Time: 3.2s
```

Direct connections are reported as `Direct connect! No relays 🎯`.

---

## Custom Commands

Add your own commands in `commands/user_commands.py`. Register them via `get_commands()` and they will be passed to the channel monitor at startup.

### Fun and reference commands

| Command     | Reply                                                                          |
| ----------- | ------------------------------------------------------------------------------ |
| `!joke`     | A joke, from the cache when offline.                                           |
| `!affirm`   | An affirmation, from the cache when offline.                                   |
| `!tih`      | A random Today in History event, shortened to fit one message.                 |
| `!tih_link` | Sent as a reply to a `!tih` message: that event's Wikipedia link.              |

### Event commands

Mesh nodes can ask about the published events on the Events page. Replies are sent as DMs and always fit the mesh message size (counted in bytes, so emoji are safe). Times are shown in each event's own time zone.

| Command                | Reply                                                                                                                   |
| ---------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| `!event`               | One short message: the next event (or the one happening now) with its name, start time and place.                      |
| `!events`              | A numbered list of the next 5 events. A repeating event is listed once, at its next date.                              |
| `!eventinfo [N\|name]` | Full details of one event: time, repeat, place or link, description, website and contact. `N` is the number from `!events` (none = the next event); other text matches the event name. Long details are split into up to 5 numbered messages (`1/3 …`), 2 seconds apart. |

Only approved events are shown. The commands only read the event files; moving ended events to the history file is left to the dashboard.

---

## Web Dashboard

A Flask web dashboard starts automatically and is accessible from any machine on the network. The URL is printed to the console on startup and included in the bot's welcome message.

```
http://localhost:7331
```

Use `--WebUrl` and `--WebPort` (or the config file equivalents) to change the address.

### Pages

With [MeshBot sign-in](#meshbot-sign-in) set up, not every visitor sees every page. Signed out, only
the Dashboard, Joy, History and Survival are open.

| Page      | Path        | Description                                                                                                                                |
| --------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| Dashboard | `/`         | A full-width banner shows any event happening now (picture, click to open it). Joy leads the page: the affirmation in large type with the quote and joke beneath, and a Coming up rail of the next 3 events with pictures beside it (repeats included, each opening its details). On wide screens Joy is as tall as that rail, leaving the rest of the page to Mesh Chat (survival tips when signed out) and Today in History below. Section titles open their full pages. |
| Mesh      | `/mesh`     | Mesh dashboard: channel chat history, node counts (known, heard in the last hour / 24h, direct, on the map), the bot's own node, and a mini-map. The **Mesh** menu also holds Nodes, Map and Chat. |
| Nodes     | `/nodes`    | Full-page node table.                                                                                                                      |
| Map       | `/map`      | Interactive map of all positioned nodes. Includes sidebar filter, marker selection, and a bot-locate button when the bot is reporting GPS. |
| Chat      | `/chat`     | Full-page chat with per-channel tabs and message send form.                                                                                |
| Joy       | `/joy`      | A "Happening now" banner for each event in progress (its picture shown large, with Share photos / Details buttons); all the affirmations, a fresh set of quotes and jokes (↻ for more), and every finished event, repeating ones included, with its shared photo album (the album link and photo thumbnails open the event straight into its photo viewer), plus a link to upcoming events. |
| History   | `/history`  | Today in History calendar: opens on today's date; pick another day to see its historical events.                                           |
| Events    | `/events`   | Community events calendar (calendar or agenda view); opens on today's events. Selbtoria members add events and manage their own, admins manage all of them, anyone who can see an event can upload photos while it is happening, and its creator or an admin can add them afterwards. |
| Survival  | `/survival` | Survival tips by topic (`survival/tips.json`), each linked to its source (a manual page or a web page). Manuals in `data/survival/` are served from there, so they work offline; a missing one links to its online copy. |
| Admin     | `/admin`    | Admin dashboard: Claude, Storage and Pi-hole overview panels, each opening its own page (Pi-hole only with `PiholeEnabled = yes`). First in the Administration menu. Site admin only. |
| Claude    | `/claude`   | Ask Claude Code to do something on this computer, see plan usage, and read, pin or delete the Claude Code sessions stored here. Site admin only. |
| Storage   | `/storage`  | Sizes of the bot's `data/` and `log/` folders, or of an external drive: overview, folder tree or file-type groups, and details for each. Admin only. |
| Files     | `/files`    | Your personal files in `1TB_1-copy/Files/` on the 500 GB external drive: browse, search, preview, download files or whole folders (as a ZIP), upload files or whole folders, new folder, new Markdown file, rename; Drive admins can also edit text files and delete. Drive sign-in or site admin. |
| Console   | `/console`  | Live bot console terminal; mirrors all stdout/stderr output. Admin only.                                                                   |
| Bot Test  | `/dm`       | Interactive direct-message session with the bot; includes quick-command buttons and a live chat window.                                    |
| Settings  | `/settings` | Read-only view of the connected device's LoRa, device, owner, and channel configuration.                                                   |
| About     | `/about`    | General (bot info, release notes), Interaction (commands, dashboard guide, usage notes) and Configuration tabs.                            |
| Profile   | `/profile`  | Your Pocket ID account details, when signed in.                                                                                            |
| Verification code | `/mfa` | A six-digit code for a passkey you enter. Off without `EncryptionKey`.                                                           |

### Node table

The node table is on the Nodes page. A toolbar above the table provides filtering and export.

**Filter:** Type any text into the filter input to instantly narrow the list by long name, short name, or device type. The panel header updates to show how many nodes are visible.

**Export:** Click the **↡ Export CSV** button to download the current (filtered or full) node list as `nodes.csv`.

### Node table columns

| Column     | Description                                                                                                                                                             |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| ★          | Favourite toggle. Favourites float to the top of the list and are persisted to disk.                                                                                    |
| Node Name  | Long name with short name in parentheses. Hover the row to see the node ID.                                                                                             |
| Role       | Node role as reported by the device.                                                                                                                                    |
| Device     | Hardware model.                                                                                                                                                         |
| Last Seen  | Last-seen time in browser local time. Hop count shown in parentheses when known.                                                                                        |
| Position   | Pin icon linking to Google Maps when GPS coordinates are available.                                                                                                     |
| Traceroute | **Trace** button to request a live traceroute from the bot to that node. Shows a spinner while in-flight, then an inline result card with route, SNR, and elapsed time. |

Favourites are persisted to `data/favorites.json`.

### Bot Test (Direct Message)

The **Bot Test** page (`/dm`) lets you send direct messages to the bot from the browser without needing a physical Meshtastic device. A one-time identity setup associates your browser session with a fake Meshtastic node (the same identity used on the Chat page). Quick-command buttons for `!hello`, `!ping`, `!test`, `!last`, `!trace`, `!web`, `!tips`, `!joke`, `!event`, `!events` and `!eventinfo` let you test common commands with one click. Responses appear in a live conversation window that is not saved to the channel chat logs.

### Settings

The **Settings** page (`/settings`) displays a read-only view of the connected Meshtastic device's configuration:

- **LoRa Settings** — region, modem preset, and key radio parameters.
- **Device Settings** — firmware version, device role, serial, GPS, debug, and power settings.
- **Owner** — the node's long name, short name, and hardware model.
- **Channels** — all configured channel slots with their name, role, and PSK status.

Each browser session is automatically assigned a persistent fake Meshtastic identity: a node ID derived from the session token, a long name (up to 20 characters), and a short name (2–4 alphanumeric characters, must start with `W`). Click **Edit** in the footer bar to customise your display name.

Outgoing messages are prefixed with `[SHORT]` on the mesh (e.g. `[WUSR] Hello mesh!`) so other nodes can identify the web sender. The web portal displays the message under the user's full display name.

### Chat history display

- Timestamps are shown in browser local time (HH:MM:SS).
- Days are separated by a date line.
- Channels are selectable via tabs.
- Web addresses (`http://`, `https://` or `www.`) in messages are clickable and open in a new tab.

### Events

The **Events** page (`/events`, next to History in the menu) lists community events on a month calendar or as an agenda. With MeshBot sign-in set up, it and everything on it are for the `selbtoria` and `meshbot_admin` groups. The chosen view is remembered per browser. Click a day to see its events and an event to see its details. Addresses open in maps, and websites, meeting links and links in the description are clickable; a phone number gets a call link and, if it accepts texts, a text link.

- The event form has: name, description, start and end (tick **All-day event** to pick dates only; the event then runs from midnight at the start of the first day to midnight after the last day, shows as "All day", lands on the same dates in every time zone, and is exported to calendars as an all-day entry), in-person address or online link, website, a picture, and organizer contact (name, Signal handle, phone, and whether the phone accepts texts). Events without a picture use a default image.
- While an event is happening (between its start and end), and afterwards for the member who added it and admins, its details show **Take a photo** (opens the device camera) and **Upload photos** (pick files). Photos are resized in the browser to 1600 px with a 400 px thumbnail. Before resizing, the browser reads the original file's details (name, type, size, dimensions, modified time) and its EXIF tags (camera, lens, exposure, ISO, dates and so on) and saves them with the photo. **GPS location is never read or sent**, and the server drops any GPS tag it receives anyway.
- **Photo viewer:** clicking a photo in an event's details opens it large in a pop-up on top of the event, with a strip of all the event's photos underneath. Use the ‹ › buttons, the arrow keys, a swipe, or click any thumbnail in the strip to switch photos. **Full size ↗** opens the photo in its own tab. A **Photo details** panel shows who uploaded it and when, the stored copy's size, the original file's details, and every EXIF tag saved with it. Photos uploaded before v0.10.0 have no saved details.
- **Downloading photos (the event's creator and admins):** for them the photo viewer shows **⬇ Download** to save the current photo at full size, and the event's Photos section shows **⬇ Download all (.zip)** to get every participant photo in one ZIP file. The server refuses the downloads for anyone else.
- **Repeats:** an event can repeat **Weekly**, **Every other week**, **Monthly** (same day of the month; the 31st skips shorter months) or **Yearly** (Feb 29 only in leap years), with an optional **Until** date. Each date appears on the calendar and agenda, keeps its local time across daylight saving (the event's time zone is stored), and counts as "Happening now" for photo uploads and the dashboard. Editing changes the whole series; to drop one date (say a holiday week), the event's creator or an admin opens that date and uses **Delete this date only** — it disappears everywhere (calendar, dashboard, Joy page, photo uploads, `.ics` file) and can be brought back with **Restore** in the event's details. (Google's add-to-calendar link can't carry skipped dates; the `.ics` file does.) A repeating event moves to the history file only after its last date. Google Calendar and the `.ics` file get the full series; the Outlook links add the next date only.
- Share a single event with `/events?id=<event id>` (the **Copy link** button).
- Add `&photo=<photo id>` to open that event with the photo viewer already showing that photo (an unknown photo id starts at the newest). The Joy page's photo links use this.
- **Add to calendar** (on published events that haven't ended) offers Google Calendar, Outlook.com and Outlook for work or school (each opens that calendar's new-event page already filled in), plus an `.ics` file for Apple Calendar / iPhone and any other calendar app (`/events/<event id>/calendar.ics`). The calendar entry includes the description, meeting link or address, website and a link back to the event page.
- **Who can change events:** sign in with Pocket ID. Members of the `selbtoria` group add events, which are published right away, and can edit, delete, skip dates of, and collect the photos of the events they added. `meshbot_admin` can do that for every event. Events added before v0.13.119 have no recorded creator, so only admins can change them. Anyone who was signed in when v0.13.119 was installed needs to sign in again.
- **Moderation:** when a member who is not an admin adds an event, an O'MalleyLand reminder names the event and who added it.
- **Events still pending review** (visitor submissions made before v0.13.119) are shown to admins only, who **Approve & publish** or **Reject** them. One nobody approves is deleted, with its picture, once its end time passes.
- Without Pocket ID sign-in (`MeshBotOidc*`) there are no members to recognise, so only the admin login can add or change events.

### Menus and admin sign-in

The menu bar has **Dashboard**, **Mesh** (Dashboard, Nodes, Map, Chat, Settings, Bot Test), **Joy**, **History**, **Events**, **Survival**, **O'MalleyLand** (Drive, Photos, and for site admins Musings, Drive admin and Pocket ID) and **Administration**, with an ⓘ link to **About** at its right end. On a phone they all sit in the ☰ menu.

- While [MeshBot sign-in](#meshbot-sign-in) is set up, **Mesh**, **Events**, **Administration** and **About** show only to the groups listed there, **Administration** is for `meshbot_admin`, and the password rules below do not apply.
- Without it, **Administration** (Dashboard, Claude, Storage and Console pages, plus Pi-Hole Admin and Verification code when those are set up) needs the admin login set as `AdminUsername` and `AdminPassword` in `meshbot.config`. When you're not signed in, clicking Administration opens a sign-in page (`/admin/login`), and opening `/console`, `/claude` or `/storage` directly goes there too. Signing in from the Administration menu opens the admin dashboard (`/admin`); signing in after opening an admin page directly takes you back to that page.
- Once you're signed in, Administration becomes a menu with Dashboard, Claude, Storage, Pi-Hole Admin, Verification code, Console and **Sign out**, in that order. You stay signed in until the browser closes or you sign out.
- Five wrong tries from one address lock sign-in for 15 minutes. The login is read from the config file on every request, so changing it takes effect right away and signs every admin out. With either key blank, Administration is off.

### Mesh admin

A second, narrower login for managing the mesh, set as `MeshAdminUsername` and `MeshAdminPassword` in `meshbot.config`. It opens no Administration pages. A signed-in site admin is a mesh admin too.

- Sign in from **Mesh → Mesh admin sign-in** (`/mesh-admin/login`); the same menu then shows **Mesh admin sign out**. Wrong tries count toward the same 15-minute lockout as the admin login, and changing either key signs every mesh admin out.
- **Purge a node:** on the **Nodes** page a mesh admin sees a **Purge** button on each row. It asks first, then removes the node from the bot's node list (saved right away) and from the bot radio's own NodeDB. The bot's own node can't be purged. A purged node comes back if it is heard on the mesh again.

### MeshBot sign-in

The **Sign in** button at the top of every page on the main site signs you in through **Pocket ID** and brings you back to the page you were on. Your name and a red **Sign out** button then show in the header (the name is hidden on phones). Sign-out also signs you out of Pocket ID, without showing its sign-out screen, and returns you to https://www.omalleyland.com/.

**Who sees what.** While the client is set up:

| Who | What they get |
| --- | ------------- |
| Signed out, or signed in without the groups below | The **Dashboard** (Joy, Today in history, survival tips), **Joy**, **History** and **Survival**. |
| Members of the Pocket ID group `Selbtoria` | Also the **Mesh** menu, the **Events** menu and everything under them: mesh chat, nodes, the map, settings, Bot Test, events and their photos, on the Dashboard and Joy too. |
| Members of the Pocket ID group `meshbot_admin` | Every page, including **Mesh**, **Events** and **Administration**. The **O'MalleyLand** menu still needs the `omalleyland` group. |

Everything else is refused by the server, not just hidden from the menu: pages go to the Dashboard and API calls get a 403. That includes shared event links and calendar files, and scripts that use the web API. The Administration menu is hidden too. A mesh admin sign-in alone doesn't reach the Nodes page. Radio commands such as `!events` are not affected. With either client key blank, every page is open to everyone, as before.

`AdminUsername` / `AdminPassword` do not work while the client is set up; `/admin/login` goes to Pocket ID instead. If Pocket ID is down, blank `MeshBotOidcClientId` to get the password login back. The Drive's host name keeps its own sign-in. Group changes apply at the next sign-in.

**Setup.** Create a client in Pocket ID (not a public client) with callback URL `https://www.omalleyland.com/oidc/callback` and logout callback URL `https://www.omalleyland.com/`, and set `MeshBotOidcClientId` and `MeshBotOidcClientSecret` in `meshbot.config`. The button shows once both are set. To limit who can sign in, choose the client's allowed user groups in Pocket ID. A sign-in lasts 12 hours, and changing either key signs everyone out.

### Your profile

Once signed in to MeshBot, your name at the top of every page (an icon on a phone) opens **/profile**: the name, username, email, picture and groups Pocket ID gave at your last sign-in, with a link to manage your account in Pocket ID.

### Drive sign-in

The **Drive** (the Files page) is signed in to through **Pocket ID**, so you can open your files without the site admin login. It opens no Administration pages. While Pocket ID is set up, a signed-in site admin can use the Drive too.

- There is no sign-in page: the menu's **Drive** link (`/drive/login`) goes straight to Pocket ID and comes back to the Files page. So does opening `/files` on drive.omalleyland.com; on www.omalleyland.com a signed-out visit straight to `/files` goes to the Dashboard. On www.omalleyland.com you stay there, with the usual header and menu; other host names go to www.omalleyland.com first. A page with a **Sign in with Pocket ID** button appears only when a sign-in fails or Pocket ID can't be reached.
- The **O'MalleyLand** menu holds **Drive** (the Files page) and **Photos** (photos.omalleyland.com, in a new tab). Site admins also get **Musings**, **Drive admin** and **Pocket ID** there. It shows only to members of the Pocket ID group `omalleyland` who have signed in to MeshBot, admins included; without `MeshBotOidcClientId` and `MeshBotOidcClientSecret` it shows to no one. Drive and Photos each keep their own sign-in, and hiding the menu doesn't change who can use them. **Sign out** is the red button beside **Refresh** on the Files page: it ends the Drive session and, after a Pocket ID sign-in, signs out of Pocket ID too, then, on drive.omalleyland.com, shows a signed-out page (https://drive.omalleyland.com/drive/signed-out) where you can sign in again, go to the MeshBot homepage or close the tab; from www.omalleyland.com it returns to the main site. Add that address as a logout callback URL on the Drive's Pocket ID client.
- **drive.omalleyland.com is files only.** Arriving by that host name (the reverse proxy passes it on) shows a small **O'MalleyLand** header with no menu, and serves only the Files page, its API and the Drive sign-in: other pages redirect to `/files` and other requests are refused. The host name is `_DRIVE_HOST` in `common/constants.py`, and it has its own sign-in cookie.
- **Home folders.** Members of `meshbot_admin` see the whole Drive. Everyone else starts in, and can only see, their home folder and what's inside it. At a user's first sign-in it comes from their Pocket ID custom claim `drive_home`, a folder inside the Drive such as `ann` or `Family/ann`, which is made if it isn't there. A claim of just `@` makes a new folder named after their username, with periods and @ signs turned into underscores (`ann.lee@x.com` gets `ann_lee_x_com`); a number is added (`_2`) if a folder or another user already has the name, and while the drive is unplugged they get the unfinished page instead. The same goes for a folder claim, which can't be checked until the drive is back. Spaces and slashes around a claim are ignored. Without a usable claim (missing, blank, the musings folder, or a path outside the Drive) they get a page saying their user isn't finished being configured and to contact the admin. Add the claim in Pocket ID, or set the folder in Drive admin, and have them sign in again. Once a user has a home the claim is ignored. Homes set before v0.13.120 don't change. The list of users is kept in `data/drive_users.json`. Anyone signed in before v0.13.98 has to sign in again.
- **Drive admin.** Members of `meshbot_admin` get **Drive admin** (`/drive/admin`) in the **O'MalleyLand** menu. It lists everyone who has signed in to the Drive and lets the admin change each home folder, with a folder picker that starts at the top of the Drive and shows folders and files, to any existing folder inside the Drive, other than the musings folder. A `meshbot_admin` member can also be given the whole Drive (`/`), once they have signed in since v0.13.116; if they later leave the group, that home opens nothing until the admin changes it.
- **Removing users.** Drive admin marks a user **Inactive** when they are no longer in Pocket ID, are disabled there or aren't in the group `drive`, and shows a **Remove** button. Pocket ID is asked again when it is pressed, and an active user can't be removed. Removing forgets the user and their home setting; the folder and its files stay. The `drive` group isn't needed to sign in, so someone removed only for leaving it is added back if they sign in again; take them out of the Drive client's allowed groups to stop that. Their old home setting isn't restored: it comes from `drive_home` again (`@` makes a new, numbered folder), so set the old folder in Drive admin. To turn this on, create an admin API key in Pocket ID (with only the `users:read` scope if it asks) and set `PocketIdApiKey`. Without it, when the list can't be read, or when nobody is in the `drive` group, nobody can be removed and the page says why. Keys expire, so replace it when it does.
- **Setup.** Create a client in Pocket ID (not a public client) with callback URLs `https://drive.omalleyland.com/drive/oidc/callback` and `https://www.omalleyland.com/drive/oidc/callback`, and logout callback URL `https://www.omalleyland.com/`, and set `DriveOidcClientId` and `DriveOidcClientSecret`. Every account the client accepts can sign in, and once it has a home folder it can use the Drive there, including upload, rename and delete, so limit the client's allowed user groups in Pocket ID to the people who should have that. A sign-in lasts 12 hours, so disabling someone's account takes effect when theirs ends; changing either key signs everyone out at once.
- With either key blank the Drive is closed to everyone, admin included: the O'MalleyLand menu is hidden, `/files` and `/drive/login` redirect to https://www.omalleyland.com/, and the Files API refuses every request.
- The old `FileAccessUsername` and `FileAccessPassword` keys are no longer read.

### Claude Sessions

The **Claude** page (`/claude`, in the **Administration** menu) shows the Claude Code sessions stored on the computer running the bot, read from `~/.claude` of the user the bot runs as.

- **Sign-in:** site admin only (see [MeshBot sign-in](#meshbot-sign-in) and [Menus and admin sign-in](#menus-and-admin-sign-in)).
- **All sessions summary** (top of the page): recorded cost, tokens in (new input plus cache writes), cache reads, tokens out, and the date range from the first session's start to the last activity. Totals cover every stored session, not just the filtered list, and include the tokens used by each session's subagents. Hover a token total for the exact count.
- **List:** every session, most recent first, with its title (the name given to the session, if it has one), folder, last activity, number of turns, tokens used and subagents. Sessions that are open right now are marked **● open** or **● working**. Filter by title, folder or first prompt, and by date with **From**/**To** (filled in automatically with the first and last day in the history; a session shows when any of its activity falls in the range; **All dates** goes back to the full range). The list refreshes every 30 seconds.
- **Pinned sessions:** click the star beside a session to pin it. Pinned sessions sort to the top, and **All**, **Pinned only** and **Hide pinned** choose which ones are listed (your browser remembers the choice). Pins are kept on the server in `data/claude_pins.json`. Pinning does not stop Claude Code from deleting old transcripts.
- **Delete session:** permanently erases the picked session from the computer: its conversation and subagent logs, file checkpoints, session folders, cached log lines and your prompts from it. Files Claude created or changed and memory notes it saved are kept, and Anthropic's own records are not affected. A running session cannot be deleted, and as a safety buffer neither can one that was active in the last 15 minutes.
- **Conversation:** click a session to read your prompts, Claude's replies and a one-line summary of each tool call (hide them with **Show tool calls**). Tool *results* (command output, file contents) and Claude's thinking are never sent to the browser, since that is where secrets are most likely to appear. Very long sessions show their newest 1,500 entries.
- **Plan usage:** how much of the Claude plan's session and weekly limits is used and when each resets, also on the admin dashboard. On the Claude page, a mark on each bar shows where usage would be if it were spread evenly until the reset (10% into the session, the mark is at 10%), with how many points you are over or under.
- **Ask Claude** (top of the page): type a request (it runs in `~/claude`) and pick the **Permissions**, then **Send** (or Ctrl+Enter). The server runs `claude -p` as the bot's user and streams everything back: replies, tool calls with their input, tool results (collapsed), and a final summary with cost, time, turns, tokens and denied tools. **Stop** ends the request and the commands it started. Recent requests are listed as chips, and reloading the page reattaches to one still running.
  - **Read only** (default) lets Claude read and search, and denies edits and shell commands. **Plan** only investigates and proposes. **Allow file edits** lets it edit files but not run commands. **Allow everything** (any command, no questions) appears only with `ClaudeAllowBypassPermissions = yes` in `meshbot.config`.
  - **Continue this session** (on a conversation) sends the next request into that session, in its folder. After a request finishes, the next one continues it until you click **New session**.
  - Two requests can run at once, each for up to an hour. Requests are logged to the console. If `claude` is not found, set `ClaudePath` in `meshbot.config`.
  - Unlike stored conversations, the live output includes tool results, so treat the page like a terminal on this computer.
- **Daily cleanup:** what is left of a session whose transcript is gone (prompts and pasted text in the input history, checkpoints, session folders, cached log lines) is permanently removed, first about a minute after the web server starts and then daily. Sessions with a transcript, running ones and any changed in the last 24 hours are left alone, and nothing is removed if no transcript can be found at all.
- Claude Code deletes old sessions after `cleanupPeriodDays` in `~/.claude/settings.json` (30 days by default), so they also disappear from this page.
- The session file format is internal to Claude Code and may change between versions; records the page does not recognise are skipped.
- The admin password and the session text travel unencrypted over plain HTTP. Use HTTPS (e.g. a reverse proxy) before signing in over the internet.

### Storage

The **Storage** page (`/storage`, in the **Administration** menu) shows how much space the bot's own folders use: `data/` (node database, chat history, map tile cache, events and their photos, caches) and `log/` (console logs). It can also show what is on each external drive.

- **Sign-in:** site admin only (see [MeshBot sign-in](#meshbot-sign-in) and [Menus and admin sign-in](#menus-and-admin-sign-in)).
- **Drives** (top of the page): pick the system disk (the default) or a connected external drive. The overview, folders, file types and details below show the one you picked. An external drive is scanned in the background, so its first view says *Scanning* until that finishes (a few minutes for a large drive). The result is kept for an hour, or until the web server restarts; **Refresh** scans the drive again.
- **Overview** (below the drives): total size, file and folder counts, the largest folder, each top folder's size, free disk space, the most recent change, and a **By file type** bar. Click a file type under the bar to open it.
- **Folders / File types** (left): switch between a folder tree (click ▸ to expand; each row has a bar showing its share of its parent) and file-type groups (Images, Videos, Audio, Documents, Archives, Data, Text & chat, Logs, Runtime, Other) with their extensions. The filter box narrows either list.
- **Details** (right): for a folder, its size, file-type mix, subfolders, its own files, and the largest and most recently changed files inside it; for a file type, its total and average size, its extensions, the folders it lives in (click one to open it) and its largest files. Known folders and files get a plain-English label (for example *Map tile cache*, *Node database*).
- **Read-only:** the page only reads names, sizes and dates. It never opens, downloads or deletes a file, and only folders inside `data/`, `log/` and the external drives can be looked up. Symlinks are skipped. Results for `data/` and `log/` are cached for 15 seconds and the page refreshes every minute.

### Files

The **Files** page (`/files`, **Drive** in the **O'MalleyLand** menu) is a personal cloud drive for the `Files/` folder on the 500 GB external drive (`<drive mount>/1TB_1-copy/Files`, drive label `_FILES_DRIVE_LABEL` in `common/constants.py`).

- **Phones:** on screens 640px wide or less the page, its header, menu and dialogs use larger text and icons, and long file names wrap so the size and row buttons stay on screen.
- **Sign-in:** needs the Pocket ID sign-in or the admin login (see [Drive sign-in](#drive-sign-in)). Every listing, search and download checks it.
- **Browse:** click a folder to open it; the path above the list takes you back up, and the browser's Back button works too (the folder is in the address, so a folder can be bookmarked). Sort by name, size or date by clicking a column heading. Folders always come first.
- **Search:** the search box finds files and folders by name across the whole drive folder (case doesn't matter, up to 200 results). The name list is cached for 2 minutes, so a file added outside MeshBot may take that long to show up.
- **Preview and download:** pictures, videos, music, PDFs and text files (`.txt`, `.md`, `.csv`, `.log`, `.json`) open in a preview with **Download** and **Open in new tab**; videos can be skipped through. Every other file downloads when clicked, and every file has a ⬇️ download link.
- **Videos:** `.mp4`, `.m4v`, `.webm`, `.mov`, `.avi`, `.mpg`, `.mpeg`, `.wmv`, `.3gp` and `.mkv` open in the player. Those a browser can't play need the [video converter](#video-converter); until a copy is ready the preview says so, and **Download** still gets the original.
- **Folder download:** every folder has a ⬇️ link, and **Download folder** beside **New** takes the one you are in (at the top level, the whole Drive). You get one `.zip` with everything inside, built as it downloads, so it starts at once and the browser can't show how long is left. Symlinks are left out, as is `musings` for anyone who can't see it. A file that can't be read is named in `_not_included.txt` inside the ZIP.
- **Safety:** nothing outside `Files/` can be listed or downloaded (`..`, absolute paths and symlinks are refused, and symlinks are never shown). Files that can't be previewed always download instead of opening, text opens as plain text, and every file except a PDF is sent with a sandbox policy so nothing in it can run as part of the site. Downloads are marked `private, no-store`, so Cloudflare, Caddy and browsers never keep a copy.
- **New menu:** the **➕ New** button holds everything that adds to the folder you're viewing: **New folder**, **New Markdown file**, **Upload files or photos**, **Upload folder**, **Take photo** and **Scan to PDF**.
- **Upload:** choose **Upload files or photos** or drop files onto the list to put them in the folder you're looking at. Files of any size go up in 16 MB pieces (under Cloudflare's 100 MB request limit), one file at a time, with a progress bar each. Before anything is sent, every file (chosen, dropped, photographed or inside an uploaded folder) is listed with its name to change, or a button to leave it out; the extension stays as it is. If the connection drops, the upload picks up where the server left off. A file is only shown once it has fully arrived, and an upload never overwrites anything: if the name is taken it is saved as `name (1).ext`. The drive always keeps 1 GB free. Unfinished uploads wait in `.files-uploads/` on the drive and are cleared after a day.
- **Upload a folder:** choose **Upload folder** (or drop one or more folders onto the list) to upload a folder with everything inside it, keeping its subfolders. Each folder gets one progress row (files done and bytes sent), with any files that failed listed under it. Folders on the drive are only made once a file inside them has fully arrived, so a cancelled upload doesn't leave empty folders behind (and empty folders inside an uploaded folder are not recreated). If a folder with the same name is already here, the page asks before uploading into it; files that already exist get a `(1)` copy, nothing is replaced. `Thumbs.db`, `desktop.ini` and `.DS_Store` are skipped. Subfolders are made one level at a time and never through a symlink, so an upload can't land outside `Files/`.
- **New folder, rename, delete:** **New folder** makes a folder where you are. **New Markdown file** makes an empty `.md` file there (the extension is added for you) and opens it in the text editor. Each row has ✏️ to rename it (in the same folder). Drive admins (members of `meshbot_admin`, or the site admin) also get 🗑️ to delete it. Only they can delete, or edit a file's contents; nobody else sees **Edit** or **New Markdown file**. Names can't use `< > : " / \ | ? *`, end with a dot, or be only dots, so the drive stays readable on Windows.
- **Deleting is undoable by hand:** a deleted file or folder is moved, not erased, to `.files-trash/<date_time>/<its old path>` on the drive, outside `Files/` (so the page doesn't show it). To get something back, move it back into `Files/`. Empty `.files-trash` by hand when you want the space.
- **Change protection:** every change needs the Drive (or admin) sign-in *and* an `X-MeshBot-Files` header that only the page sends. Another website can't add that header without this server agreeing (it never does), so a page elsewhere can't make your browser upload, rename or delete anything.
- **Drive unplugged:** the page says the drive isn't connected instead of showing an empty folder.

### Network Access

The server binds to `0.0.0.0` (all interfaces). Your OS firewall may block inbound connections on the configured port.

#### Windows

Add a firewall inbound rule (run in an **elevated/Admin PowerShell**):

```powershell
New-NetFirewallRule -DisplayName "MeshBot Web Dashboard" -Direction Inbound -Protocol TCP -LocalPort 7331 -Action Allow
```

To verify the rule exists:

```powershell
Get-NetFirewallRule | Where-Object DisplayName -like "*MeshBot*"
```

To remove the rule later:

```powershell
Remove-NetFirewallRule -DisplayName "MeshBot Web Dashboard"
```

#### Linux

Allow the port through `ufw` (if enabled):

```bash
sudo ufw allow 7331/tcp
sudo ufw reload
```

Or with `firewalld`:

```bash
sudo firewall-cmd --permanent --add-port=7331/tcp
sudo firewall-cmd --reload
```

---

### App API

`/api/v1/` serves the [O'MalleyLand glasses apps](https://github.com/DonnOMalley/omalleyland-glasses).
It has no web page. Every call needs `Authorization: Bearer <AppApiToken>`, and a blank
`AppApiToken` closes it. A dashboard widget cannot send a header, so the two widget calls take
`{"token": ...}` in the body instead.

| Call | Does |
|---|---|
| `GET`, `POST /api/v1/reminders` | List; add from `text` |
| `GET`, `PATCH`, `DELETE /api/v1/reminders/<id>` | Read; change `text` or `done`; delete one that is done |
| `POST /api/v1/reminders/purge` | Delete all that are done |
| `GET`, `POST /api/v1/musings` | List (completed ones only with `?completed=true`); new one from `space` and `text` |
| `GET`, `PATCH /api/v1/musings/<id>` | Read; change `title`, `priority`, `completed` or `started` |
| `POST /api/v1/musings/<id>/context` | Add `text` to it |
| `POST /api/v1/widget/reminders`, `/api/v1/widget/musings` | Text for the dashboard widgets |
| `POST /api/v1/transcribe` | Audio in (16 kHz mono 16-bit, up to two minutes), text out |

Musings are read from `MusingsFolder`; changes go to the musings-agent on the same computer
(`MusingsAgentTokenFile`). Speech-to-text needs `SpeechPython`. Reminders are kept in
`data/Reminders/`, encrypted with `EncryptionKey`.

## Project Structure

```
meshbot.py              Entry point: connect, start everything, reconnect, reload
meshbot.config.example  Example configuration (copy to meshbot.config, which is git-ignored)
reload_web.sh           Reload the dashboard without restarting the radio
commands/               Added mesh commands (jokes, affirmations, tips, history, events, range test)
configuration/          Identity and channels read from the radio
messaging/              Command dispatch, built-in commands, broadcasts and monitors/
common/                 Storage, encryption, logging, outside feeds, the primary-channel guard, constants
web/                    Flask server (web_server.py), feature back ends, templates/, static/, images/
survival/               Survival tip data
speech/                 Speech-to-text for the app API, run in its own Python environment
media/                  Video converter, run as its own service
service/                systemd user units and installers
tests/                  Test suite
docs/                   Developer documentation, operations and the target design
data/                   Runtime data (git-ignored): node database, chat history, events, caches, pins
log/                    Console logs (git-ignored)
```

See [docs/](docs/README.md) for how the parts fit together.

### Video converter

A separate service makes browser-friendly (H.264 and AAC, `.mp4`) copies of the videos under `Files/` that a browser can't play. It runs on its own so that conversions, which can take hours, carry on through web reloads and bot restarts, and it runs at the lowest priority. The service also has no network, at most 2 GB of memory and no way to gain privileges, since it reads uploaded files.

```bash
sudo apt install ffmpeg
./service/install_video_service.sh
journalctl --user -u meshbot-video -f    # progress
```

- It looks for new videos every minute and converts the smallest first, including ones added before it was installed.
- Streams a browser already plays are copied, not re-encoded, so those take seconds. Tape video is deinterlaced and held to about 1 GB an hour.
- Originals are only read. Copies are kept in `<drive mount>/1TB_1-copy/.files-playable/`, outside `Files/`. Each is named for its video's whole content and extension, so renaming or moving a video keeps its copy once the converter has seen it again (changing the extension makes a new one).
- The copies folder is safe to delete; they are made again. A video that can't be converted leaves a `.failed` note there with ffmpeg's error; delete the note to try it again. Deleting a video leaves its copy behind.
- It keeps 10 GB free, passing over a video whose copy might not fit and stopping a conversion whose copy grows into that space.
- A full drive, a read error or a stopped `ffmpeg` leaves no note; the video is tried again in an hour, then after twice as long each time (a day at most), behind videos not yet tried. One whose copy filled the drive also waits until more space is free.
- After updating the code, restart it: `systemctl --user restart meshbot-video`.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests -t .
```

The JavaScript tests need Node.

---

## Data & Encryption

Node records are stored in `data/nodes.json`. Chat history is stored per-channel as `data/<channel_name>.txt`. Favourites are stored in `data/favorites.json`.

Events are stored in `data/Events/`: `events.json` holds events that have not ended, and `events_history.json` holds past events. An event moves to the history file automatically once its end time passes (and back again if it is edited to end in the future). A visitor submission that was never approved is deleted at that point instead. Each event's picture and participant photos are stored on the external drive under `1TB_1-copy/media/events/<event id>/`, named for their real type (`cover.jpg`, `<photo id>_thumb.png`, ...). Images are saved exactly as uploaded and are never encrypted, so they open directly in any image viewer and download as-is. Each participant photo's details (EXIF, never GPS) sit beside it in `<photo id>_exif.json` as plain JSON, also never encrypted.

When an `EncryptionKey` is provided, the node database, favourites, chat history and the two event files are encrypted using AES via the `cryptography` package. Event pictures, photos and photo EXIF are never encrypted. All instances sharing the same data files must use the same key.

---

## Release Notes

### v0.13.125 — 2027-01-02

- A damaged or missing meshbot.config no longer opens the site to everyone; only a blank MeshBotOidcClientId line turns sign-in off. Restart MeshBot fully to deploy this; a web reload is not enough.

### v0.13.124 — 2027-01-02

- Passwords, tokens and keys can be kept in their own files, named in meshbot.config with `<key>File`. Restart MeshBot fully to deploy this; a web reload is not enough.
- The nightly backup includes those files, and keeps older backups if one is missing or empty.

### v0.13.123 — 2027-01-01

**One look across the web portal**

- **Controls:** buttons, fields, links and messages share one style on every page, with a solid teal button for the main action and an outlined one for the rest. Text fields show focus by a teal border.
- **Drive admin:** styled buttons, one row per person, boxed error messages, and green or red results, including in the folder picker.
- **Fixes:** the Files folder path no longer sits in a grey strip or disappears into the phone menu.

### v0.13.122 — 2027-01-01

- **Drive:** only a Drive admin (`meshbot_admin` or the site admin) can delete files and folders or edit a file's contents. Everyone else can still view, rename and upload; their **Edit**, **Delete** and **New Markdown file** buttons are gone and the server refuses edits and deletes.

### v0.13.121 — 2027-01-01

**Remove inactive Drive users**

- **Drive admin** marks users who aren't in Pocket ID, are disabled there or aren't in the `drive` group as inactive, and can remove them. Their files stay.
- Needs a Pocket ID admin API key in the new `PocketIdApiKey` setting.

### v0.13.120 — 2027-01-01

**Home folders from Pocket ID**

- A new Drive user's home folder comes from their Pocket ID custom claim `drive_home`, no longer automatically from their username.
- A claim of just `@` makes a new folder named after the username, never reusing an existing one.
- Without a usable claim they see a page saying their user isn't finished being configured and to contact the admin. `meshbot_admin` members get in without one.
- Homes already set don't change.

### v0.13.119 — 2027-01-01

**Events belong to Selbtoria members**

- Signed-in members of the Pocket ID group `selbtoria` publish events without review, and edit and delete their own. `meshbot_admin` can manage every event.
- The organizer passcode (`EventsPasscode`) and visitor submissions are gone. Remove the key from `meshbot.config`.
- When a member adds an event, an O'MalleyLand reminder names it and who added it.
- Downloading an event's photos, and adding them after it ends, are for its creator and admins.
- Events added earlier can be changed by admins only. Anyone already signed in needs to sign in again.
- Changes to events must come from the Events page, so another website can't make them with your sign-in. An Events tab left open during the update needs a reload before it can save.
- The password lockout message now says "wrong passwords".

### v0.13.118 — 2027-01-01

- **Musings page**: a **Hide in progress** box leaves those musings out of the **Open** and **Open and done** lists. It is greyed out for **In progress** and **Done**.

### v0.13.117 — 2027-01-01

- The Drive's signed-out page has a **Back to MeshBot homepage** link, for when you don't want to sign in again.

### v0.13.116 — 2027-01-01

- Drive admins (`meshbot_admin`) can be given the whole Drive (`/`) as their home folder, once they have signed in again.
- **Drive admin** picks home folders with a folder picker that starts at the top of the Drive.
- New default home folders have periods and @ signs replaced with underscores (`ann_lee_x_com`). Existing home folders don't change.

### v0.13.115 — 2026-12-31

- The nightly backup includes the musings, which now live outside the Drive's files. Needs musings-agent 0.1.10; set `MusingsFolder` to the full path of `musings-data`, such as `/run/media/me/500GB_M2_1/1TB_1-copy/musings-data`.

### v0.13.114 — 2026-12-31

- **Drive videos**: `.avi`, `.mpg`, `.wmv` and other videos a browser can't play now play in the page, from a copy made in the background. Originals are left alone. Needs `ffmpeg` and the new [video converter](#video-converter) service.

### v0.13.113 — 2026-12-31

- **Musings widget**: the glasses widget is now titled **OL Musings**.

### v0.13.112 — 2026-12-31

- **Claude page**: each **Plan usage** bar now marks where usage would be if it were spread evenly until the reset, and says how many points over or under that you are.

### v0.13.111 — 2026-12-31

- **Musings page**: a musing being worked on shows an **In progress** badge, and the status filter can list just those. **Open** still includes them. Needs musings-agent 0.1.9.
- The O'MalleyLand API reads and changes `started`, and the Musings widget marks those musings `[WIP]`.

### v0.13.110 — 2026-12-31

- Documentation only: the README and developer docs now describe the app API (`/api/v1/`) that the O'MalleyLand glasses apps use.

### v0.13.109 — 2026-12-31

- Text for the O'MalleyLand Musings dashboard widget: open musings from every side, most urgent first, with a symbol for each side (`POST /api/v1/widget/musings`).

### v0.13.108 — 2026-12-31

- Text for the O'MalleyLand To-Do dashboard widget: the open reminders (`POST /api/v1/widget/reminders`, token in the body).

### v0.13.107 — 2026-12-31

- The O'MalleyLand API can list and read musings, add new ones and more context, and change a title, priority or completed state (`/api/v1/musings`). Completed musings are listed only on request. Set `MusingsAgentTokenFile` in `meshbot.config` to allow changes.

### v0.13.106 — 2026-12-31

- The O'MalleyLand API can turn speech into text (`POST /api/v1/transcribe`), on this computer with no outside service. Set `SpeechPython` in `meshbot.config`.

### v0.13.105 — 2026-12-31

- **Musings page**: shows robotics musings, with **Robotics** in the filter beside Work and Personal. Needs musings-agent 0.1.7.

### v0.13.104 — 2026-12-31

- New token-protected reminders API under `/api/v1/reminders` for the O'MalleyLand Reminders app and agents: list, add, read, change, delete a done one, and purge all done ones. It has no web page. Set `AppApiToken` in `meshbot.config` to turn it on.

### v0.13.103 — 2026-12-30

- The Musings page's copy button, dropdowns, search box and prompt box have rounded corners, padding and the site's colours.

### v0.13.102 — 2026-12-30

- **O'MalleyLand** is written as one word everywhere: the menu, the Drive header and sign-in page, and the docs.

### v0.13.101 — 2026-12-30

- **Drive on phones**: text and icons are another 20% larger.

### v0.13.100 — 2026-12-30

- **Drive on phones**: larger text and icons, and long file names wrap instead of pushing the size and row buttons off the screen. Desktop is unchanged.

### v0.13.99 — 2026-12-30

- **Administration menu** reordered: Dashboard, Claude, Storage, Pi-Hole Admin, Verification code, Console, Sign out.

### v0.13.98 — 2026-12-30

- **Drive home folders**: only members of `meshbot_admin` see the whole Drive now. Everyone else sees only their own folder, named after their Pocket ID username, and has to sign in again.
- **Drive admin** (O'MalleyLand menu): lists who has signed in to the Drive and changes their home folders.

### v0.13.97 — 2026-12-30

- **Musings page**: the priority sort now lists the oldest musing first within each priority, by the date it was created, instead of the newest update.

### v0.13.96 — 2026-12-30

- **Musings page**: opens on open personal musings, sorted by priority (urgent, high, medium, low, none), with the newest update first within a priority. A new **Sort by** control also sorts by newest or oldest update, number or title. A `#5` search now finds that musing whatever the filters are set to.

### v0.13.95 — 2026-12-30

- **Musings page**: **Copy Claude Code prompt** now copies a prompt written for that musing: a goal, requirements and the questions to answer, then the usual process and your own words. Needs musings-agent 0.1.6.

### v0.13.94 — 2026-12-30

- **Musings page**: each musing has a **Copy Claude Code prompt** button. The prompt holds the summary and your own words, tells Claude to ask its questions before writing code, and to follow the usual branch, test and release steps. `/api/musings` returns the same text as `prompt` on each topic.

### v0.13.93 — 2026-12-30

- **Profile page**: your picture and name at the top, details in a table beside a bulleted list of groups (stacked on a phone), and the Pocket ID account link in its own section.
- **O'MalleyLand menu**: the Pocket ID entry uses Pocket ID's own icon.

### v0.13.92 — 2026-12-30

- **Musings page**: each musing has a priority badge (Urgent, High, Medium, Low or None), with a priority filter. Set priorities by voice with musings-agent 0.1.5.

### v0.13.91 — 2026-12-30

- **Musings page**: each musing shows its number, and finished ones are marked **Done**, with an Open / Done filter. Search `#5` to find musing 5. Mark them by voice with musings-agent 0.1.4; the page stays read-only.

### v0.13.90 — 2026-12-30

- **Pi-Hole Admin** is back in the Administration menu. Musings and Pocket ID stay in the O'MalleyLand menu.

### v0.13.89 — 2026-12-30

- **Musings, Pi-Hole Admin and Pocket ID** moved from the Administration menu to the **O'MalleyLand** menu. Only site admins see them there, and like the rest of that menu they need the `omalleyland` group.

### v0.13.88 — 2026-12-30

- **Claude page**: a session that was given a name shows it as its title, so the musings agent's sessions appear as "Musings".

### v0.13.87 — 2026-12-30

- **Backups**: an encrypted nightly backup to the Drive's Backups folder, and a restore script for a new computer. See [Operations](docs/operations.md#backups).

### v0.13.86 — 2026-12-30

- **Drive**: download a whole folder, or the whole Drive, as a ZIP. Each folder has a ⬇️ link, and **Download folder** takes the one you are in.

### v0.13.85 — 2026-12-30

- **Musings page**: shows work and personal musings, labelled, with a filter for either. Needs musings-agent 0.1.1.

### v0.13.84 — 2026-12-30

- **Musings page** (Administration): search and browse the topics the musings-agent writes, by work or personal, words, category and tag. Set `MusingsFolder` in `meshbot.config`.
- In the Drive the `musings` folder is read-only, and only site admins and members of `meshbot_admin` see it. The Drive sign-in now asks Pocket ID for group membership.

### v0.13.83 — 2026-12-29

- Documentation brought up to date with Pocket ID sign-in, the access groups and the current menus: this README, the About page, the example config and the developer docs, which gain access control, operations and decision documents. The target design now shows what is done and what is left. No change to how MeshBot works.

### v0.13.82 — 2026-12-29

- **Your profile.** Your name at the top of the page now links to your account details from Pocket ID.

### v0.13.81 — 2026-12-29

- **Drive keeps the menu on the main site.** Opening the Drive from www.omalleyland.com now stays there, with the full header and menu. The limited header is only on drive.omalleyland.com. Add `https://www.omalleyland.com/drive/oidc/callback` as a callback URL on the Drive's Pocket ID client.

### v0.13.80 — 2026-12-29

- **Drive sign-out has its own page.** Signing out of the Drive now ends on a signed-out page at https://drive.omalleyland.com/drive/signed-out, with a button to sign in again, instead of going to the main site. Add that address as a logout callback URL on the Drive's Pocket ID client.

### v0.13.79 — 2026-12-29

- **Sign out goes straight home.** Signing out of MeshBot or the Drive also signs out of Pocket ID without its sign-out screen, then returns to https://www.omalleyland.com/. Add that address as a logout callback URL on both Pocket ID clients.

### v0.13.78 — 2026-12-29

- **Mesh and Events are only for the `Selbtoria` group and `meshbot_admin`.** Both menus, their pages and web APIs, and the Dashboard and Joy panels that show their data are hidden and refused for everyone else. Other signed-in users no longer get mesh chat. Sign out and back in to pick up a new group.

### v0.13.77 — 2026-12-29

- **OL Cloud is now O'MalleyLand.** The menu, the Drive's header and its sign-in page use the new name.
- **Only for the O'MalleyLand group.** The menu shows only to members of the Pocket ID group `omalleyland` who are signed in to MeshBot, whether or not they are admins. Sign out and back in once to see it. Who can use the Drive and Photos is unchanged.

### v0.13.76 — 2026-12-29

- **Pocket ID in the Administration menu.** Opens `https://id.omalleyland.com` in its own tab.

### v0.13.75 — 2026-12-29

- **No mesh chat when signed out.** The Dashboard shows a survival tips panel in its place, and the server refuses the chat APIs, including `/api/history/<channel>` for scripts. Any Pocket ID sign-in brings chat back.

### v0.13.74 — 2026-12-29

- **Administration is only for the `meshbot_admin` group.** With Pocket ID sign-in set up, members get the Administration menu as soon as they sign in. The admin password no longer works, and `/admin/login` goes to Pocket ID.

### v0.13.73 — 2026-12-29

- **Limited view.** Signed out, or signed in outside the Pocket ID group `meshbot_admin`, the site shows the Dashboard (Joy, Today in history, mesh chat), Joy, History and Survival. Everything else is hidden and refused by the server. `meshbot_admin` members and the site admin login see every page. Sign out and in again to pick up your groups.

### v0.13.72 — 2026-12-29

- **The main site has its own Pocket ID client.** **Sign in** now uses `MeshBotOidcClientId` / `MeshBotOidcClientSecret` with callback `https://www.omalleyland.com/oidc/callback`, separate from the Drive. Signing in there no longer opens the Drive.

### v0.13.71 — 2026-12-29

- **Sign in from the main page.** A **Sign in** button at the top of every page signs you in through Pocket ID and brings you back where you were; your name and **Sign out** then show there. No page is newly restricted. Needs the callback URL `https://www.omalleyland.com/drive/oidc/callback` added to the Pocket ID client.

### v0.13.70 — 2026-12-29

- **Claude page: pinned sessions.** A star beside each session pins it to the top of the list, with **All**, **Pinned only** and **Hide pinned** filters.

### v0.13.69 — 2026-12-29

- **Drive: Sign out moved to the top.** It is now a red button beside **Refresh**, on both the main site and the Drive's own address.

### v0.13.68 — 2026-12-29

- **Drive: one New menu.** New folder, Upload files or photos, Upload folder, Take photo and Scan to PDF are now under a single **➕ New** button.
- **Drive: new Markdown file.** **New → New Markdown file** makes an empty `.md` file in the folder you're viewing and opens it in the text editor.

### v0.13.67 — 2026-12-28

- The bot can no longer publish anything on the public **primary** channel: broadcasts there are refused at the radio connection, and the web can't send to it.
- Fixed: after a USB reconnect with no separate bot channel, the bot answered commands and sent check-ins on the primary channel. Setting `Channel` to the primary channel now leaves the bot listen-only too.
- Fixed: primary chat is logged again after a USB reconnect, and a reconnect with no bot channel no longer stops the app.

### v0.13.66 — 2026-12-28

- Documentation brought up to date with the current menus, the OL Cloud Drive and its Pocket ID sign-in: the architecture docs and proposal, this README and the About page. No change to how MeshBot works.

### v0.13.65 — 2026-12-28

- Signing out of the Drive after a **Pocket ID** sign-in goes to https://id.omalleyland.com/logout, to sign out there too.

### v0.13.64 — 2026-12-28

- The Drive has no sign-in page any more: opening it goes straight to **Pocket ID**.
- The Drive username and password are gone; `FileAccessUsername` and `FileAccessPassword` are no longer read.
- Signing out of the Drive returns to https://www.omalleyland.com/.
- The **OL Cloud** menu, with its **Photos** link, now shows to everyone while the Drive is on.

### v0.13.63 — 2026-12-28

- **Pocket ID** sign-in to the Drive no longer needs the group `drive`: everyone with a Pocket ID account gets in.

### v0.13.62 — 2026-12-28

- The Drive on drive.omalleyland.com can be signed in to with **Pocket ID**, using a passkey. Members of the Pocket ID group `drive` get in. Set `DriveOidcClientId` and `DriveOidcClientSecret` to turn it on.

### v0.13.61 — 2026-12-27

- Visiting **drive.omalleyland.com** now gives a files-only view: a light **OL Cloud** header and no menu. Other pages and requests are not available on that host name; the rest of MeshBot is unchanged on its other addresses.

### v0.13.60 — 2026-12-27

- Once a day the web server removes what is left of Claude Code sessions whose transcript is gone, for example after Claude Code deletes an old one: typed prompts and pasted text in its input history, checkpoints, session folders and cached log lines. It first runs a minute after the web server starts.
- Sessions that still have a transcript, are running, or changed in the last 24 hours are left alone. Memory notes and the files a session created are kept. Nothing is removed if no transcript at all can be found.
- Tests: what counts as a leftover, and what is left alone.

### v0.13.59 — 2026-12-27

- The **Drive** menu is now **OL Cloud** (OMalleyLand Cloud), holding **Drive** (the Files page) and **Photos**, which opens photos.omalleyland.com in a new tab. The menu appears after the Drive sign-in; the photo library keeps its own sign-in.

### v0.13.58 — 2026-12-27

- Developer documentation added to the repository: the current architecture, and a proposal for splitting and hosting the application. No change to how MeshBot runs.

### v0.13.56 — 2026-12-26

- **Claude** page: a session that may still be running can no longer be deleted. Besides the running sessions Claude Code reports, a session named on a running process's command line is refused, and so is one whose files changed in the last 15 minutes. The message says how long to wait.
- Tests: each of those checks.

### v0.13.55 — 2026-12-26

- **Claude** page: a signed-in admin can permanently delete a whole session with **Delete session** in the conversation header, after confirming.
- It erases the conversation and subagent logs, file checkpoints, session folders, background job record, cached MCP log lines, and your prompts (and pasted text) from Claude Code's input history. Files the session created or changed, and memory notes it saved, are kept.
- A session that is still running cannot be deleted.
- Tests: the purge leaves other sessions alone, and the delete API is admin-only, JSON-only and refuses running sessions.

### v0.13.54 — 2026-12-25

- **Storage** page: the drive tiles can now be picked. The system disk is selected by default and shows MeshBot's own folders, as before. Picking a connected external drive shows the same overview, folder tree, file types and details for everything on it.
- A drive is scanned in the background and the result is kept for an hour; **Refresh** scans it again.
- New file-type groups: Videos, Audio, Documents and Archives. `cr2`, `psd` and `xcf` files now count as Images.
- Tests: background drive scans, rescans, unplugged and unknown drives.

### v0.13.53 — 2026-12-24

- The verification code page releases the passkey when it closes. A code is shown only right after the passkey is entered, so reopening the app or refreshing the page always asks for it again (before, reopening within about 90 seconds went straight back to the code). Switching to another app without closing it keeps the code on screen.
- Tests: reopening asks for the passkey, and closing the page releases it.

### v0.13.52 — 2026-12-24

- The Administration menu has a **Verification code** link, shown only to a signed-in admin when `EncryptionKey` is set. The page itself is still open to anyone who knows the address.
- The verification code page can be installed as its own app (**Verify**) on a phone or computer, over HTTPS. In Chrome or Edge use **Install app** (or **Add to Home screen**) in the browser menu; on iPhone use Share → **Add to Home Screen**. It still asks for the passkey at each launch.
- Tests: the manifest and icons are served, and the menu link shows only for an admin.

### v0.13.51 — 2026-12-24

- The verification code page no longer leaves an expired code on screen. It asks for the next code 5 seconds before the current one runs out and switches to it on time. If the new code hasn't arrived, the code is blanked and the page shows "Reconnecting…", retrying every second until it does. The server includes the next code only in the last 10 seconds of a period.
- Tests: the next code appears only near the end of a period.

### v0.13.50 — 2026-12-22

- The Bot Node panel on the mesh dashboard lists only the primary channel and the channel the bot monitors, matching the Settings page.

### v0.13.49 — 2026-12-22

- The **Tips** button on Bot Test opens a list of topics, so there is nothing to type.

### v0.13.48 — 2026-12-22

- New **Survival** page and `!tips [topic]` command. Every tip links to where it came from: a page of a FEMA or Army manual, or the National Weather Service site.

### v0.13.47 — 2026-12-21

- **Drive: name files before they upload.** Upload, Upload folder, drag-and-drop and Take photo now list every file with a name you can change; nothing is sent until you press **Upload**. Photos start with a dated name (`Photo 2026-12-21 143205`), and Scan to PDF's name box is filled in the same way (`Scan 2026-12-21 1432`). Extensions are kept.

### v0.13.46 — 2026-12-21

- **Show or hide passwords.** Every password field now has an eye button inside it: the admin sign-in, the verification passkey, the organizer passcode and the locked-channel password.

### v0.13.45 — 2026-12-20

- **Drive files moved to the 500 GB drive.** The Files page and event pictures now use the `1TB_1-copy` folder on `500GB_M2_1`, and the **Drive** menu link is back on.

### v0.13.44 — 2026-12-20

- **Claude page: copy the session ID.** The session info panel has a copy button next to the **Session ID**, so you can paste it when telling Claude which session to resume.

### v0.13.43 — 2026-12-20

- **Drive link turned off for now.** The **Drive** menu link is greyed out while its files are being moved between drives. Set `_FILES_LINK_ENABLED` to `True` in `common/constants.py` to turn it back on.

### v0.13.42 — 2026-12-20

- **`!last` by DM with the password.** DM the bot `!last 5 Dayton800 <password>` (the `ChatPassword`) to get a private channel's messages. Five wrong tries lock that sender (by IP address on the web) out for 15 minutes, and the password is blanked from the bot's logs.

- **Lockouts follow the visitor.** Wrong tries at every web sign-in (chat, admin, mesh admin, Drive, Events) and the passkey and event-submission limits now count against each visitor's own IP address, so one person's mistakes no longer lock out everyone coming through the proxy. Expired records are cleared from memory every minute.

### v0.13.41 — 2026-12-20

- **`!last` defaults to your channel.** Sent on a channel, `!last 5` returns that channel's messages without naming it. A channel name still wins if you give one. DMs and the Messages page still need the name.

### v0.13.40 — 2026-12-19

- **`!last` stays on its channel.** `!last` for the monitored channel now works only when sent on that channel. By DM, another channel or the Messages page, the bot replies that it is only allowed on the channel. `!last` for Primary works from anywhere.

### v0.13.39 — 2026-12-19

- **Locked channel chat.** Only the Primary channel's chat is public on the web. Opening the monitored channel's tab asks for the `ChatPassword` set in `meshbot.config` before its messages show, and until then you can't send to it from the web or read it with `!last` on the Messages page.

### v0.13.38 — 2026-12-18

- **Menus above the map.** On the Map and Mesh pages, the navigation menus now open on top of the map instead of behind it.

### v0.13.37 — 2026-12-15

- **Drive — camera upload.** The Files page has a **Take photo** button that opens the phone or tablet camera and uploads the picture to the folder you are viewing.
- **Drive — Scan to PDF.** Take one photo per page (or pick several from the gallery), remove any you don't want, name the file, and the pages are saved as a single multi-page PDF. The PDF is built in the browser, so no server changes or new software are needed.

### v0.13.36 — 2026-12-12

- Code cleanup: the "photos can only be added…" message moved to `common/constants.py`. No change in behavior.

### v0.13.35 — 2026-12-12

- **Joy page — Past Events & Photos** now lists every event with a date that has finished, as soon as it ends, including repeating events with or without photos. The events API adds `last_ended_start` / `last_ended_end` to each event.
- Signed-in organizers can now add photos to an event after it has happened. Visitors can still add them only while it is happening.

### v0.13.34 — 2026-12-11

- Review fixes for the Expand / Drive changes (v0.13.30–33): browser storage failures no longer break the Files page; the Files preview actions wrap on narrow screens; a saved Expand choice is ignored on phones; **Continue this session** and **Back** leave the expanded conversation so the Ask Claude form is not covered; Continue and Expand no longer spread apart in the header; and a test now guards the plain Drive link.

### v0.13.33 — 2026-12-11

- **Expand button placement.** On the Claude page the conversation header now reads: session name, **Continue this session**, then **Expand** / **Shrink** pinned to the right. On the Files page the **Expand** button moved up into the preview header, just left of the close button.

### v0.13.32 — 2026-12-11

- **Drive menu is now a single link.** **Drive** goes straight to the Files page instead of opening a one-item dropdown. The Drive **Sign out** link (for visitors not signed in as admin) moved to the Files page header.

### v0.13.31 — 2026-12-11

- **Claude page: Expand button on the conversation.** Pick a session, then press **Expand** to read the conversation filling the whole browser window (**Shrink** or Esc puts it back).

### v0.13.30 — 2026-12-11

- **Files page: Expand button.** The file preview and editor now have an **Expand** button that makes the window fill the whole browser page, so you can view and edit files full size without opening a new tab (**Shrink** puts it back). The choice is remembered.

### v0.13.29 — 2026-12-11

- **Files page: edit text files.** Opening a `.md`, `.txt`, `.csv`, `.log` or `.json` file now has an **Edit** button. Markdown files get a formatting toolbar (bold, italic, heading, lists, checkbox, quote, link, code; Ctrl/Cmd+B, I, K and S work too) and a live formatted preview beside the text, and the Markdown is written for you. **Save** replaces the file safely (new text is written to a temp file, then swapped in); Cancel discards. Files up to 1 MB; new endpoint `POST /api/files/save`.

### v0.13.28 — 2026-12-11

- New **Drive** menu for the Files page, with its own login (`FileAccessUsername` / `FileAccessPassword` in `meshbot.config`), so your cloud files no longer need the site admin login. Files moved out of the **Administration** menu. With either key blank the Drive is closed to everyone, admin included, and its pages redirect to https://www.omalleyland.com/.

### v0.13.27 — 2026-12-11

- **Nodes** page: the filter works again. A node whose hardware model the radio library has no name for (shown as a number, e.g. `129`) made every search fail, so nothing filtered.
- The node list now always stores role and hardware model as text.

### v0.13.26 — 2026-12-11

- New **mesh admin** login (`MeshAdminUsername` / `MeshAdminPassword`), separate from the site admin, for managing the mesh. Sign in from the **Mesh** menu. A site admin counts as a mesh admin.
- First mesh admin tool: **Purge** a node from the **Nodes** page. It removes the node from the bot's node list and the bot radio's NodeDB; it comes back if heard again.

### v0.13.25 — 2026-12-11

- **Files** page: Markdown (`.md`) files now preview formatted (headings, lists, tables, code, links) instead of as plain text. **Show source** switches to the raw text and back.
- The formatted view is drawn in a sandboxed frame with scripts off, so HTML inside a Markdown file can't run on the page. Links open in a new tab.

### v0.13.23 — 2026-12-11

- **Mesh** menu now holds **Settings** and **Bot Test**, since they are the node's settings and a test of the bot over the mesh.
- The gear dropdown at the right of the nav bar is gone; it is now a plain ⓘ icon that links straight to **About**.

### v0.13.22 — 2026-12-11

- `WebUrl` can be a full URL such as `https://www.example.com/mesh` (for a reverse proxy). It is shared on the mesh (`!web`, welcome message) and shown in the console as given, with no `:port` added.
- A blank `WebPort =` in `meshbot.config` now uses the default port instead of stopping the bot at startup.
- After a radio reconnect, `!web` by direct message returns the dashboard address again.

### v0.13.21 — 2026-12-11

- **Files** page: upload whole folders. Use the new **Upload folder** button or drop folders onto the list; subfolders are kept. Each folder shows one progress row with files done and bytes sent, and lists any files that failed.
- Folders are made on the drive only once a file in them has arrived. Uploading into a folder that already exists asks first, and never replaces a file (`(1)` copies instead). `Thumbs.db`, `desktop.ini` and `.DS_Store` are skipped.
- Each part of an uploaded path is checked like any other name, at most 32 levels deep, and a file or symlink in the way of a subfolder is refused rather than followed.

### v0.13.20 — 2026-12-10

- **Files** page: upload, new folder, rename and delete.
  - **Upload** with the button or by dropping files on the list. Big files (the home videos are 2–7 GB) go up in 16 MB pieces with a progress bar and carry on after a dropped connection. Nothing is ever overwritten: a taken name becomes `name (1).ext`.
  - **Delete** moves the item to `.files-trash/<date_time>/` on the drive instead of erasing it, so it can be put back by hand.
  - Names that Windows can't read are refused. Every change needs the admin sign-in plus a header only the page sends, so other websites can't trigger changes.
- The home videos that were loose at the top of the drive are now in `Files/Home Videos`.

### v0.13.19 — 2026-12-10

- New **Files** page (`/files`, in the **Administration** menu, admin only): browse the personal files in `Files/` on the 1 TB external drive (the unpacked Google Drive export). Open folders, sort by name, size or date, and search every file and folder by name.
- Pictures, videos, music, PDFs and text files open in a preview, and every file can be downloaded, as can a whole folder as a ZIP. Videos can be skipped through.
- Only files inside `Files/` can be reached. Downloads are sandboxed, marked so Cloudflare and other caches never keep a copy, and file types that can't be previewed always download instead of opening in the browser. The page shows a clear message when the drive is unplugged.

### v0.13.18 — 2026-12-06

- **Events** pictures (the event's own picture and participant photos, with their thumbnails and EXIF) are now stored on the 1 TB external drive in `media/events/<event id>/`, so the event history always loads from the drive. `media/photos` and `media/videos` are created beside it for general use. The drive is named by `_EVENTS_MEDIA_DRIVE_LABEL` in `common/constants.py`.
- Pictures already kept in `data/Events/images` are moved onto the drive the first time the drive is available (each file is copied and checked before the original is removed).
- If the drive is unplugged, the Events page shows a "drive not connected" warning, pictures do not load, and uploads are refused with a clear message instead of being saved somewhere else. Deleting an event, and removing its picture, are also refused while the drive is away, so no picture is ever left behind on the drive.

### v0.13.17 — 2026-12-06

- **Storage** page: the top is now two panels. **Drives** keeps the size, free space and usage bar of every disk together (the system disk and the two external drives), and **Storage overview** keeps what MeshBot itself stores (total stored, largest folder, data and log sizes, last change, and the file-type bar).

### v0.13.16 — 2026-12-06

- The **Claude** panel on the admin dashboard and a new **Plan usage** panel on the Claude page now show how much of your plan is used: the **session** (5 hour) and **weekly** percentages, each with the date and time it resets (in your browser's time zone) and a bar that turns amber at 75% and red at 90%.
- The numbers come from the same account usage endpoint Claude Code's `/usage` uses, read by the server through the new `web/claude_usage.py` and served at `/api/claude/usage` (admin only). The sign-in token never leaves the server, the reading is cached for a minute, and an expired or missing sign-in shows "unavailable" with the reason instead of breaking the page.

### v0.13.15 — 2026-12-06

- **Storage** page and the admin overview's Storage panel now show the two external drives (`1TB_1` and `500GB_M2_1`): free space, size and percent in use, or **Not connected** if one is unplugged. Files and pictures will move onto them later. The drives are listed in `_STORAGE_EXTERNAL_DRIVES` in `common/constants.py`.

### v0.13.14 — 2026-12-06

- **Ask Claude** panel on the Claude page: the folder box is gone. Every new request runs in the `claude` folder in the home directory (`~/claude`), set by `_CLAUDE_RUN_DEFAULT_FOLDER` in `common/constants.py`. Continuing a session still runs in that session's own folder. The permission mode is still picked on the page.
- The panel is now collapsible and starts collapsed; click its title bar to open or close it. Its title bar still shows **Claude is working…** while a request runs, and **Continue this session** opens it.

### v0.13.13 — 2026-12-06

- New **admin dashboard** (`/admin`): the first item in the Administration menu, and where signing in from the menu now lands (a page you were sent to sign in from still returns you there).
- Three overview panels, each a link to its own page: **Claude** (sessions, running now, lifetime cost of the sessions active this week, last active, latest session), **Storage** (total stored, disk free, largest file type, last change) and **Pi-hole** (blocking on/off, queries and blocked in the last 24 hours, active clients, blocklist size and age; opens the Pi-hole admin page). Each panel loads on its own and refreshes every 30 seconds.
- Pi-hole data comes from the Pi-hole v6 API, read by the web server. Set its URL in `PIHOLE_API_URL` in `common/constants.py` (base URL ending in `/api`); the Pi-hole admin page link is made from it, so no other Pi-hole address is written anywhere. New `PiholeEnabled` entry in `meshbot.config`: `yes` (or `true`, `on`, `1`) when there is a Pi-hole on the network shows the Pi-Hole Admin menu item and the dashboard panel; `no` or missing hides both. If the Pi-hole has a password, put it in `meshbot.config` as `PiholePassword`; the session is reused so the Pi-hole's session limit is not used up.
- Administration menu: Pi-hole Admin gets its own icon and reuses one browser tab.

### v0.13.12 — 2026-12-06

- Claude page: new **Ask Claude** panel. A signed-in admin types a request, picks a folder and a permission mode, and the web server runs Claude Code (`claude -p --output-format stream-json`) on this computer. The whole response streams into the page as it happens: Claude's replies, each tool call with its input, each tool result (collapsed, up to 4,000 characters), and a closing summary with cost, time, turns, tokens and any tools the permission mode denied. **Stop** ends the request and every command it started.
- Permission modes: **Read only** (`dontAsk`, the default: edits and shell commands are denied), **Plan**, and **Allow file edits** (`acceptEdits`). **Allow everything** (`bypassPermissions`) is only offered when `ClaudeAllowBypassPermissions = yes` is in `meshbot.config`. Headless runs cannot ask for permission, so anything a mode would ask about is denied and listed in the summary.
- **Continue this session** on any conversation sends the next request into that session (in its own folder). After a request finishes, the next one continues it until you pick **New session**.
- Limits: two requests at a time, one hour each, and the newest 20 finished requests stay on the page (Claude Code also saves them, so they appear in the session list). Running requests survive a web hot reload. Each request is logged to the console with its folder and mode. The prompt is sent on stdin, never on the command line.
- New optional `ClaudePath` config entry for when `claude` is not on the service's `PATH` (`~/.local/bin/claude` is found on its own).
- Starting and stopping requests accept only JSON, so a form on another site cannot submit one for a signed-in admin.
- Tests: the stream parser, request validation, a full streamed run, `--resume`, failures, Stop, the time limit, the two-request limit, the admin-only and JSON-only API, the bypass setting, and the runner surviving a reload (using a stand-in `claude` script).

### v0.13.11 — 2026-11-30

- New verification code page with no menu entry or links, on whenever `EncryptionKey` is set. A visitor enters any passkey (short ones are fine) and sees a six-digit code, split into two groups of three, that changes every 60 seconds. Each passkey is combined with `EncryptionKey` (HMAC-SHA256) into its own ID, which is the secret for a standard TOTP code. Everyone who enters the same passkey on this bot sees the same code at the same time; different passkeys, or a bot with a different `EncryptionKey`, give unrelated codes. No new config entry. A passkey's ID is kept on the server only while a session is actually using it: the open page checks in every 20 seconds, a session not seen for 90 seconds (or that picks a different passkey) is dropped, and when a passkey's last session goes the passkey is deleted from the server; entering it again creates it again, with the same code. The browser cookie holds only a random session token, never the passkey or its ID. Active sessions survive a web hot reload but not a bot restart. One address can enter 10 passkeys per 15 minutes. Changing `EncryptionKey` changes every code and sends visitors back to the prompt.
- Tests: code generation against the RFC 4226/6238 test vectors, same passkey → same code across visitors, different passkeys or secrets → different codes, the page staying off without `EncryptionKey`, the passkey limit, switching passkeys, a passkey being deleted with its last session and recreated when entered again, idle sessions being dropped, and sessions surviving a hot reload.

### v0.13.10 — 2026-11-27

- Storage page: the disk-space tile now only looks at folders the scan accepted. A symlinked root (for example `log` pointing elsewhere) was already left out of the folder totals, but its target's disk could still be reported as free/used space; now it is skipped there too.
- Tests: new checks that a symlinked root is never asked for disk usage, and type annotations on the storage test scanners.

### v0.13.9 — 2026-11-27

- MeshBot can now run as a systemd user service that starts at boot: `service/install_service.sh` installs and enables `service/meshbot.service`. It restarts the bot after a crash or if the radio wasn't plugged in yet, and stops it with SIGINT so the signoff message, node settings restore and node database save still happen. See **Running as a Service** above.
- `reload_web.sh` now says to watch the hot reload with `journalctl` when the bot runs as a service.

### v0.13.8 — 2026-11-27

- Added `CLAUDE.md` with project notes for Claude Code: every change merged into `main` gets its own version and release notes, the coding standards and PR workflow, how to run the tests, and that `~/source/MeshBot` is a symlink to the same checkout.
- The **Settings** section of this README now lists the firmware version under **Device Settings**.

### v0.13.7 — 2026-11-27

- The **Settings** page's **Device Settings** panel now shows the connected node's **Firmware Version** as its first row. It comes from the device metadata the node sends when the bot connects, and shows "—" if the node didn't report one.

### v0.13.6 — 2026-11-27

- The **Events** page's **Agenda** view has a **Hide past events** checkbox next to the month selector. It is ticked each time the page opens, so the agenda shows only events still to come or happening now, with a note saying how many past events are hidden. Untick it to see that month's past events too, listed below the upcoming ones under a **Past events** heading.

### v0.13.5 — 2026-11-27

- The **Dashboard**'s Joy panel is about a third shorter, giving **Mesh Chat** and **Today in History** more room. **Coming up** now shows the next 3 events instead of 4, and on wide screens Joy is as tall as that list: its text is a bit smaller, and a long joke scrolls inside the panel rather than making it taller. When Joy and Coming up stack on narrower screens, Joy keeps its full height.

### v0.13.4 — 2026-11-27

- On the **Joy** page, **Open photo album →** under a past event now opens the event with its photo viewer already showing, starting at the newest photo, so you don't have to click a photo first. Clicking one of the card's photo thumbnails opens the viewer on that photo, and the **+N** tile opens it on the first photo not shown on the card. Closing the viewer leaves the event's details open. The event's title still just opens the event.
- Event links can now name a photo: `/events?id=<event id>&photo=<photo id>` opens the event and then that photo in the viewer. Links without `photo`, such as **Copy link**, work as before.

### v0.13.3 — 2026-11-27

- Photo EXIF details are no longer encrypted, even with an `EncryptionKey`. They are saved as plain `<photo id>_exif.json` beside each photo, like the photos themselves. The existing encrypted EXIF files were converted once by hand. Event pictures, photos and EXIF now have no encrypted form at all: the bot neither writes nor reads `.enc` files for them any more, so no leftover encrypted copies can build up when a picture is replaced or removed.
- The Storage page no longer has an **Encrypted** (`.enc`) file-type group, since the bot doesn't create `.enc` files any more.
- Event details, chat history, favourites and the node database are still encrypted when an `EncryptionKey` is set.
- The **Dashboard**'s chat panel is titled **Mesh Chat** (it said "Chat history"), matching the Mesh dashboard.

### v0.13.2 — 2026-11-27

- Links in chat are now clickable. Any `http://` or `https://` address, or a bare `www.` address, in a message on the **Dashboard**, the **Mesh** dashboard's Mesh Chat, the **Chat** page and the **Bot Test** page opens in a new tab. A full stop, comma or closing bracket straight after a link is not treated as part of it. Only web links are made clickable; the rest of the message is shown exactly as before.

### v0.13.1 — 2026-11-27

- Event pictures and participant photos are no longer encrypted, even with an `EncryptionKey`. They are saved exactly as uploaded (`cover.jpg`, `<photo id>_thumb.png`, ...), so they open straight from `data/Events/images/` in any image viewer and download as-is. Event details, chat history, the node database and photo EXIF stay encrypted. Existing encrypted images were converted once by hand; the bot does not read `.enc` images anymore.

### v0.13.0 — 2026-11-26

- New **Storage** page (`/storage`, under **Administration**): an overview of the bot's `data/` and `log/` folders (total size, largest folder, free disk space, last change, size by file type), a left panel that switches between a folder tree and file-type groups, and details for each folder or type (subfolders, file-type mix, largest and newest files). Read-only.

### v0.12.0 — 2026-11-26

- New mesh commands for events: `!event` (the next event in one message), `!events` (numbered list of the next 5) and `!eventinfo [N|name]` (full details, split into several messages when long).
- The About page's command reference now covers them, plus `!affirm`, `!tih` and `!tih_link`, which were missing. The Bot Test page has Event, Events and Event Info buttons.
- New **Settings** menu: a gear at the right end of the menu bar holds Settings, Bot Test and About.
- **Administration** now needs an admin login (`AdminUsername` and `AdminPassword` in `meshbot.config`): clicking it opens a sign-in page, and it holds Console, Claude and Sign out. The Console is admin-only now, and the admin login replaces `ClaudePasscode` for the Claude page.

### v0.11.1 — 2026-11-26

- The Claude page opens with an **All sessions** summary: recorded cost, tokens in, cache reads, tokens out, and the date range from the first session to the latest activity.
- Session token counts now include the work done by each session's subagents.

### v0.11.0 — 2026-11-26

**Claude sessions page**

- New **Claude** page (`/claude`, under **Administration**) lists the Claude Code sessions on this computer: title, folder, last activity, turns, tokens, and whether each one is open right now. Click one to read the conversation and its tool calls; tool output and thinking are never shown.
- Protected by its own passcode, `ClaudePasscode` in `meshbot.config`, separate from the Events passcode. With none set, the page is off.

### v0.10.3 — 2026-11-26

**Mobile layout fixes**

- **Event pop-ups** no longer slide under the phone's address bar. They leave a gap above the top edge, size themselves to the part of the screen you can actually see, and on phones the **×** close button is larger and stays pinned to the top while you scroll through a long event.
- **Mesh dashboard** on phones: Mesh Chat is no longer squeezed down to a single line. Panels now stack as Mesh Chat (most of the screen), Nodes, Map, then Bot Node details last. The desktop layout is unchanged.

### v0.10.2 — 2026-11-26

**Event photo downloads (organizers only)**

- Signed-in organizers get a **⬇ Download all (.zip)** button in an event's Photos section. It downloads every participant photo at full size in one ZIP (`<Event-Name>-photos.zip`), numbered in upload order and named for the uploader (`001-Sam-Smith-<photo id>.jpg`). The event's own picture isn't included.
- The photo viewer has a **⬇ Download** link beside **Full size ↗** that saves the photo being viewed as `<Event-Name>-001-Sam-Smith-<photo id>.jpg`.
- Both are hidden unless you're signed in with the organizer passcode, and appear or disappear straight away when you sign in or out. The server refuses `/events/<event id>/photos.zip` and `/events/<event id>/photos/<photo id>/download` with a 403 unless the session is signed in. Viewing photos is unchanged for everyone.

### v0.10.1 — 2026-11-26

- The **About** page is split into three tabs: **General** (about the bot and the release notes), **Interaction** (command reference, web dashboard guide and usage notes) and **Configuration** (configuration reference). The tab is kept in the address (`/about#interaction`), so links and reloads open the same tab; arrow keys move between tabs.
- Removed the one-time `.img` image rename from v0.9.1 now that all images use their real file type. Startup no longer scans the event image folders, and `.img` files are no longer read.
- Photo viewer fixes:
  - Large EXIF sets that were accepted on upload no longer vanish when read back. EXIF is stored as compact JSON and the size limit is applied to that stored form.
  - Flipping quickly between photos (A → B → A) no longer shows the details twice.
  - A failed details request (a brief server error, say) shows **Try again** instead of "No details were saved", and it isn't remembered for the rest of the visit.
  - EXIF is now read from PNGs that keep it after the image data, and Unicode UserComments from big-endian (Motorola) files decode correctly.
  - The keyboard focus ring now shows on the selected thumbnail in the photo strip.

### v0.10.0 — 2026-11-26

**Event photo viewer**

- Clicking a participant photo opens it large in a pop-up on top of the event details (no more new browser tab), with a carousel strip of all the event's photos underneath. Switch photos with the ‹ › buttons, the arrow keys, a swipe on phones, or by clicking any thumbnail. The strip keeps the current photo highlighted and in view. **Full size ↗** still opens the photo in its own tab. Escape or a click outside closes the viewer and leaves the event open.
- A **Photo details** panel lists the uploader and upload time, the stored copy's size, the original file's name, type, size, dimensions and modified time, and every EXIF tag from the original photo (camera and lens, exposure time, aperture, ISO, focal length, flash, dates and more) in readable form. On phones the panel sits under the photo.
- EXIF is read in the browser before the photo is resized (resizing removes all metadata) and saved beside the photo as `<photo id>_exif.json`, encrypted when an `EncryptionKey` is set. It loads from `/api/events/<event id>/photos/<photo id>/exif` only when a photo is opened, so event lists don't get heavier. Works for JPEG, PNG and WebP originals.
- **GPS location is never saved.** The browser never reads the GPS block, and the server drops any GPS tag it receives anyway. Photos uploaded before this version have no saved details.

### v0.9.1 — 2026-11-26

- Event pictures and participant photos are saved with their real file type, worked out from the image itself: `cover.jpg`, `<photo id>_thumb.png`, and so on, instead of `.img` for everything. Encrypted images end in `.enc` (`cover.jpg.enc`), so you can tell what each file is; without an `EncryptionKey` they open directly from disk.
- Images saved by older versions as `.img` are renamed automatically when the bot (or web reload) starts. Encrypted files are renamed, not re-encrypted. A file that can't be read with the current key keeps its `.img` name.
- Replacing a picture with one of a different type (JPEG to PNG, say) removes the old file.

### v0.9.0 — 2026-11-26

**Events, grown up**

- **Repeating events**: weekly, every other week, monthly or yearly, with an optional "Until" date. Repeats keep their local time across daylight saving; monthly on the 31st skips shorter months and Feb 29 only falls in leap years. Every date shows on the calendar, agenda, dashboard and Joy page, and a series moves to history only after its last date.
- **Delete a single date** of a repeating event ("Delete this date only"). Skipped dates disappear everywhere, including the `.ics` file, and can be restored from the event's details.
- **All-day events**: an "All-day event" checkbox switches to date-only inputs. All-day events show on the same dates in every time zone and export as true all-day entries.
- **Add to calendar** on event details: Google Calendar, Outlook.com and Outlook (work or school) open pre-filled; Apple Calendar and other apps download a standard `.ics` file from `/events/<id>/calendar.ics`. Repeating events export the full series to Google and `.ics`.
- **Live camera capture on desktop**: "Take a photo" opens a camera dialog with live preview, capture and camera switching on laptops and tablets. Phones and plain-HTTP pages keep the native camera button.
- Show/hide eye button on the organizer passcode box.
- History and Events pages open on today's date (a shared `/events?id=` link still opens that event).

**Joy page** (`/joy`)

- New page with an affirmation, a quote and a joke, each with its own 🎲 button for another one.
- **Past Events & Photos**: finished events (and repeating ones that have photos), newest first, with a thumbnail strip and photo count linking to the album.
- A **Happening now** banner leads the page while an event is on, with "Share photos" and "Details" buttons.

**Dashboard redesign**

- Joy is the headline: the affirmation in large serif type, then the quote and the joke.
- A **Coming up** rail beside Joy shows a picture card for each upcoming event date in the next 30 days (up to 8, repeats expanded).
- A full-width **Happening now** banner appears above everything while an event is on; events in progress show only there.
- Chat history and Today in History sit below as quieter reading panels; Today in History is now a year/event timeline.
- Panel titles link to their full pages; the Events panel gets a ↻ refresh button.
- Short laptop screens scroll instead of clipping; narrow screens stack.

**Mesh menu and `/mesh` dashboard**

- Nodes, Map and Chat are grouped under a new **Mesh** dropdown.
- New `/mesh` page with node counts, the bot's own node and the mini-map (moved off the main dashboard).

**Fixes**

- Events API returns every happening-now date and applies `limit` only to upcoming ones, so live events can't crowd out the dashboard rail.
- Recurrence labels come from one place on the server (`recurrence_label`).
- Mesh page Refresh re-fetches the bot's node info, so it recovers from an initial `/api/settings` failure.
- Camera dialog no longer leaks streams, cycles through real device IDs, has an accessible name, and doesn't restart in a loop when device listing fails.
- Fixed a `map.js` refresh recursion.

### v0.8.0 — 2026-11-24

**Events page** (`/events`)

- Month calendar or agenda view (your choice is remembered). Click a day to list its events, or an event to see its details: map links for addresses, meeting links, website, and organizer call/text/Signal links.
- Create, edit and delete events with a name, description, times, in-person address or online link, website, picture and organizer contact details. Events without a picture use a default image.
- While an event is happening, participants can take or upload photos. Images are resized in the browser, which also strips EXIF location data.
- Signed-in organizers can download one photo or all of an event's photos as a ZIP file.
- Events and images are stored in `data/Events/` and encrypted with the same `EncryptionKey` as the chat logs. Events move to the history file once they end.
- **Organizer passcode** (`EventsPasscode` in `meshbot.config`, applied without a restart) protects adding, editing and deleting. Wrong guesses are rate-limited, and changing the passcode signs everyone out.
- **Visitor submissions**: anyone can submit an upcoming event for review (5 per hour per address). Organizers see a review bar to approve or reject submissions. Unapproved submissions are deleted when they end.

**Dashboard and web UI**

- **Hot reload**: HTML/JS/CSS edits show up on a browser refresh. `reload_web.sh` (SIGUSR1) swaps in new web server code without restarting the radio or monitors; if the new code fails, the previous dashboard keeps serving.
- On phones the menu moves behind a ☰ hamburger button, with Administration pages under their own heading.
- The dashboard Joy panel gets a ↻ refresh button and lists events that are happening now.
- An Events panel sits beside Joy on the dashboard, backed by a new `/api/events/upcoming` endpoint.
- Today in History lists events newest year first.
- The History page panel stays full width on days with no events.

**Bot and nodes**

- The node list stays current from all mesh traffic, not just NodeInfo packets: any packet updates last-seen, position packets update location, and hop counts come from the packet.
- Restarts no longer stamp every remembered node as "seen now"; the radio's own last-heard time is used instead.
- Stale nodes are pruned hourly while running, not just at launch. The node file is saved at most once a minute (atomically) and flushed on shutdown.
- CLI flags accept lowercase (`--channel` as well as `--Channel`), and `meshbot.config` keys are case-insensitive with tolerant true/false parsing.
- The startup message names the joined channel. The check-in interval is now 7 days instead of 6 hours.
- The bot writes `data/meshbot.pid` so `reload_web.sh` only signals a bot that supports hot reload.
- Runtime logs, local config backups (`*.bak-*`) and editor swap files are kept out of git.

### v0.7.2 — 2026-03-30

- The hop limit applied to the node on startup is raised from 5 to 7.
- `!trace` catches traceroute send errors and logs them instead of crashing the command handler.
- Channel lookup falls back to the primary channel when no channel name is given.

### v0.7.1 — 2026-03-20

- Added `--HideSecondaryChannels` CLI/config option. When enabled, only the primary channel is shown in the Chat, Dashboard, and Settings pages of the web dashboard. Secondary channels are hidden from all web UI.

### v0.7.0 — 2026-03-16

- All pages are now viewport-locked: the browser document never scrolls; only the content panels within each page scroll internally.
- The last panel on every page (node table, chat history, console terminal, DM conversation) fills the remaining viewport height, eliminating dead space at page bottom.
- The **About** page retains natural document scrolling so the long README can be read without restriction.
- Added **Settings** page (`/settings`) to the README documentation: shows LoRa, device, owner, and channel configuration from the connected device.
- Added **Bot Test** page (`/dm`) to the README documentation: interactive DM session with quick-command buttons for all built-in and user commands.
- `scrollbar-gutter: stable` added to primary scroll areas to prevent layout shift when a scrollbar appears or disappears.

### v0.6.0 — 2026-03-15

- Added live bot console terminal page (`/console`): polls every 2 s and renders new output in a 1980s-style green-on-black CRT terminal.
- All bot console output (stdout + stderr) is tee'd to a timestamped log file in `log/` at startup; one file is created per session.
- Added web user identity: each browser session is assigned a persistent fake Meshtastic node ID derived from the session token. Users can customise their long name (up to 20 chars) and short name (2–4 alphanumeric chars, must start with `W`).
- Messages sent from the web portal are prefixed with `[SHORT]` on the mesh and attributed to the user's full display name in the chat history viewer.
- Node table: hop count is now shown in parentheses alongside the last-seen time when reported by the device.
- Trace popup now opens to the left of the icon and is rendered globally (no longer clipped by table overflow or active filter state).

### v0.5.0 — 2026-03-15

- Added `--BotDescription` CLI argument and `bot_description` config key; displayed in the web header beneath the bot name.
- Bot name in the web header is now a hyperlink back to `/`.
- Extracted shared navigation header to `partials/_header.html`; all pages now include the same partial.
- Added `/about` page showing bot name, description, version, and repository link.
- Node table: added **Position** column with a Google Maps pin link when GPS coordinates are available.
- Node table: added **Traceroute** column; clicking **Trace** sends a live traceroute request from the bot to that node, shows a spinner while in-flight, and displays an inline result card with route, SNR readings, and elapsed time.
- Node table: added live **filter** input above the table; filters by long name, short name, or device type instantly. Panel header updates to show filtered vs. total count.
- Node table: added **Export CSV** button to download the current (filtered or unfiltered) node list as `nodes.csv`.
- Removed the **Last Seen Delta** column from the node table.
- Fixed `onclick` HTML-attribute escaping for the favourite toggle and channel tab buttons (node IDs containing `!` were breaking the attribute boundary).
- Fixed traceroute spinner: cell now updates in place rather than triggering a full table re-render.
- Fixed `bot_description` config file key being silently ignored (was never mapped to the argument parser).

### v0.4.0 — 2026-03-14

- Added `--WebUrl` and `--WebPort` CLI arguments (and config file equivalents) to configure the web dashboard address.
- Welcome message now includes the web dashboard URL.
- Trace response includes SNR readings (forward and return) and elapsed time.
- Fixed command matching to be correctly case-insensitive for mixed-case command names (e.g. `!cmdList`).
- Renamed `!list` command to `!cmdList`.

### v0.3.0 — 2026-03-14

- Multi-page web dashboard: `/` (dashboard), `/nodes` (full-page nodes), `/chat` (full-page chat with send form).
- Navigation bar across all pages with active-page indicator.
- Collapsible node panel on the dashboard.
- Send Message removed from dashboard; moved to dedicated `/chat` page.
- Chat history timestamps shown in browser local time (HH:MM:SS only); days separated by a date line.
- Node table: added Role and Device columns.
- Node table: added ★ favourite toggle column; favourites float to the top and are persisted to `data/favorites.json` (optionally encrypted).
- Node table: Node ID removed from column view; shown on row hover as a tooltip.
- Node panel header shows total node count and known-name count.

### v0.2.0 — 2026-03-14

- Added `!trace` command: sends a Meshtastic traceroute to the requester and formats the result with relay count, SNR readings, and elapsed time.
- Added `!last N CHANNEL` command: returns the last N messages from a channel's history as DMs (max 5).
- Added node monitor: tracks node announcements and persists records to `data/nodes.json`.
- Added optional AES encryption for node database and chat history via `--EncryptionKey`.
- Added `--NodeRetentionDays` argument to control stale-node pruning.
- Added verbose mode (`--Verbose`) with console output for received messages, dispatched commands, and sent notifications.
- Added stop messages on Ctrl+C before each monitor is halted.

### v0.1.0 — initial release

- Serial connection to a Meshtastic device.
- Channel monitoring with `!hello`, `!ping`, `!test` built-in commands.
- DM monitoring with `!cmdList` support.
- Periodic check-in messages and welcome/signoff lifecycle messages.
- Chat history logging to `data/<channel_name>.txt`.
- Flask web dashboard on port `7331` with node list, chat history, and message send.
- `commands/user_commands.py` extensibility point for custom commands.
- `meshbot.config` INI file support with CLI argument overrides.
