# Architecture overview

MeshBot began as a Meshtastic channel bot with a status page. It is now one Python process that
does all of this:

| Area | What it does | Needs the radio? |
|---|---|---|
| Mesh bot | Channel and direct-message commands, welcome / check-in / sign-off | Yes |
| Mesh tracking | Node database, chat history, traceroute, radio settings | Yes |
| Mesh web pages | Mesh dashboard, nodes, map, chat | Yes (live data, send, trace) |
| Community pages | Dashboard, Joy, History, Events with photos, Survival | No |
| Personal cloud drive (O'Malley Land) | Browse, upload, rename and delete files on an external drive; Pocket ID sign-in; its own host name | No |
| Host administration | Console, storage sizes, Pi-hole summary | Only the console shows radio output |
| Claude Code remote | Run requests, read or delete sessions on the host, daily cleanup of leftovers | No |
| Verification codes | Time-based codes from a passkey | No |

Only the first three areas need the radio. All eight share one process, one port, one restart
and one set of permissions. That is the main architectural fact behind the
[recommendation](../recommendation/target-architecture.md).

## Context

```mermaid
flowchart LR
    mesh["Meshtastic mesh<br/>(other nodes)"]
    visitor["Public visitors"]
    owner["Owner and organizers"]
    subgraph home["Home"]
        radio["LoRa radio"]
        bot["MeshBot<br/>(one Python process)"]
        pihole["Pi-hole"]
        drives["External drives"]
        claude["Claude Code CLI<br/>and ~/.claude"]
        idp["Pocket ID<br/>(sign-in service)"]
        immich["Immich<br/>photo library"]
    end
    cf["Cloudflare"]
    apis["Quote, joke, affirmation,<br/>history and map-tile services"]

    mesh <-->|LoRa| radio
    radio <-->|USB serial| bot
    visitor --> cf
    owner --> cf
    cf --> bot
    bot --> pihole
    bot --> drives
    bot --> claude
    bot --> idp
    cf --> idp
    cf --> immich
    bot -. menu link .-> immich
    bot --> apis
```

## Hosting today

```mermaid
flowchart TB
    internet(("Internet")) --> cf["Cloudflare proxy and TLS"]
    cf --> caddy
    subgraph laptop["One x86 laptop running Ubuntu (also used for development)"]
        caddy["Caddy reverse proxy :443"]
        svc["meshbot.service<br/>systemd user unit, linger on<br/>Flask/Werkzeug on :7331"]
        immich["Immich photo library<br/>(Docker, own subdomain)"]
        idp["Pocket ID<br/>(Docker, own subdomain)"]
        code["Git checkout<br/>(the service runs from it)"]
    end
    usb["LoRa radio<br/>USB-serial bridge"] --- svc
    d1[("Drive 1TB_1<br/>Immich library, photos, files")] --- immich
    d2[("Drive 500GB_M2_1<br/>Drive page files, event media")] --- svc
    caddy --> svc
    caddy --> immich
    caddy --> idp
    svc -->|Drive sign-in| idp
    pi["Raspberry Pi running Pi-hole"] --- svc
```

The bot answers on more than one host name. `drive.omalleyland.com` reaches the same service, which
serves only the Drive there.

The service runs straight from the working checkout, so the branch checked out there is what a
restart puts live.

## Components

```mermaid
flowchart TB
    main["meshbot.py<br/>wiring, lifecycle, reconnect"]
    subgraph messaging["messaging/ and commands/"]
        mon["Channel, DM, node and<br/>connection monitors"]
        reg["CommandRegister<br/>BotCommands, UserCommands"]
        bc["BotBroadcaster"]
    end
    subgraph webpkg["web/"]
        ws["WebServer<br/>(about 2,900 lines, all routes)"]
        ev["EventStore"]
        files["FileBrowser, FileManager"]
        cl["Claude runner, reader,<br/>guard, purger, usage"]
        sso["PocketIdClient"]
        other["TileCache, storage scanners,<br/>Pi-hole client, MFA"]
    end
    subgraph common["common/"]
        db["NodeDatabase"]
        hist["ChatHistory"]
        api["ApiService feeds"]
        util["constants (about 1,100 lines),<br/>config, encryption, logging"]
    end
    lib["meshtastic library<br/>SerialInterface + pypubsub"]

    main --> mon & bc & ws
    mon --> reg
    mon <--> lib
    reg --> lib
    bc --> lib
    ws --> lib
    ws --> reg
    ws --> ev & files & cl & sso & other
    mon --> db & hist
    reg --> ev & api & hist
    ws --> db & hist
```

## Source layout

| Folder | Role |
|---|---|
| `meshbot.py` | Entry point: connect, configure the radio, start everything, reconnect |
| `configuration/` | Identity and channels read from the radio |
| `messaging/` | Packet monitors, command dispatch, built-in commands, broadcasts |
| `commands/` | Added commands (jokes, affirmations, tips, history, events, range test) |
| `common/` | Shared storage, encryption, logging, outside feeds, constants |
| `web/` | Flask server, page templates, static JS and CSS, feature back ends |
| `service/` | systemd user unit and installer |
| `survival/` | Survival tip data |
| `tests/` | unittest suite, including a few JavaScript tests run with Node |

The front end is server-rendered templates with plain JavaScript that polls JSON routes. There is
no build step and no front-end framework.
