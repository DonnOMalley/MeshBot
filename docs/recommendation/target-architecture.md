# Recommended target architecture

Status: **proposal**. Nothing described here is built.

## Goals

1. A web change or crash never interrupts the mesh, and a radio problem never takes down the site.
2. Public pages cannot reach files, commands or the host.
3. The mesh bot and community pages keep working when the internet is down.
4. One person can run it. No Kubernetes, broker clusters or per-page microservices.

## Recommendation: five services and one small hub

Keep **one repository**. Split by failure and trust boundary, not by page.

```mermaid
flowchart TB
    radio["LoRa radio"]
    subgraph meshzone["Mesh zone (radio gateway host)"]
        gw["meshbot-gateway<br/>sole owner of the radio<br/>node db, chat log, send queue"]
    end
    subgraph core["Server"]
        hub["Mosquitto<br/>local MQTT hub"]
        bot["meshbot-bot<br/>commands, broadcasts"]
        site["meshbot-site<br/>public mesh and community pages"]
        drive["meshbot-drive<br/>O'Malley Land files"]
        priv["meshbot-private<br/>console, storage, Pi-hole"]
        idp["Pocket ID"]
    end
    subgraph dev["Development laptop"]
        claude["claude-remote<br/>Claude page"]
    end
    pubu["Public"] --> cf["Cloudflare + Caddy"] --> site
    cf --> drive
    drive --> idp
    me["You"] --> vpn["Private network (Tailscale)"]
    vpn --> priv
    vpn --> claude
    radio --- gw
    gw <--> hub
    hub <--> bot
    hub <--> site
    esp["ESP32 gadgets"] <--> hub
```

| Service | Owns | Exposed to | Restart impact |
|---|---|---|---|
| `meshbot-gateway` | Radio, `nodes`, `messages`, send rate limit | Local only | Brief mesh outage; should be rare |
| `meshbot-bot` | Commands, welcome and check-ins | Local only | Commands pause |
| `meshbot-site` | `events`, `favorites`, content caches, map tiles | Internet | Site pause only |
| `meshbot-drive` | Drive files | Internet, its own host name, Pocket ID sign-in | Drive pause only |
| `meshbot-private` | Nothing; reads host state | Private network only | No public effect |
| `claude-remote` | Nothing; reads `~/.claude` | Private network only | No public effect |

The Drive is already reachable on `drive.omalleyland.com` behind Pocket ID and limited to the Drive's
pages there. Making it its own service turns that limit into a process boundary. Today a site admin
can also open the Drive; after the split it would accept Pocket ID only.

The verification-code page stays with `meshbot-site` if you need it from anywhere, otherwise move
it to `meshbot-private`.

## The gateway contract

The gateway is the only code that imports `meshtastic`. Everything else talks to it over MQTT. It
must keep today's rule: refuse any broadcast on the primary channel.

| Topic | Direction | Content |
|---|---|---|
| `mesh/rx/text` | gateway out | sender, channel, to, text, message id, time |
| `mesh/rx/node` | gateway out | node record changes |
| `mesh/rx/traceroute` | gateway out | route and SNR |
| `mesh/tx/text` | in | text, channel or destination, reply id, requester |
| `mesh/tx/traceroute` | in | destination, requester |
| `mesh/status` | gateway out, retained, with last-will | radio connected, queue depth, version |

MQTT carries events and commands. For reads, the gateway also serves a small local HTTP API:
message history, the node list and the radio settings. Mesh-admin node purges go through the same
API, with their own credential.

This MQTT hub is private to your home. It is **not** Meshtastic's MQTT uplink, which the bot
keeps off (`config_ok_to_mqtt` is false).

Why MQTT and not direct HTTP calls: several consumers want every packet, ESP32 boards speak it
well, and the retained status with a last-will gives free health monitoring. The cost is one more
service to run. Give each client its own account and topic permissions, so a gadget can read
status without being able to transmit.

```mermaid
sequenceDiagram
    participant N as Mesh node
    participant G as gateway
    participant H as MQTT hub
    participant B as bot
    N->>G: "!events"
    G->>H: mesh/rx/text
    H->>B: deliver
    B->>H: mesh/tx/text (reply parts)
    H->>G: deliver
    G->>N: queued and paced over LoRa
```

## Storage

Move records from JSON files to **SQLite** in WAL mode, one file per owning service (mesh,
site). Other services on the same host may read it; only the owner writes. A service on another
host asks the owner over HTTP instead of sharing the file. Photos and Drive files stay as ordinary
files. Keep encrypting chat, node and event content as today.

## Repository layout

```text
meshbot/
  packages/core/       config, encryption, models, MQTT client
  services/gateway/
  services/bot/
  services/site/
  services/drive/
  services/private/
  services/claude/
  firmware/            ESP32 projects
  deploy/              unit files or compose file, Caddyfile example, backup scripts
  docs/
```

## Alternatives considered

| Option | For | Against |
|---|---|---|
| Keep one process, tidy the modules (Flask blueprints) | Least work; fixes the 2,800-line file | Keeps one failure domain and one permission set |
| **Two processes: radio+bot and web** | Much of the benefit for modest work | Public and private features still share a process |
| **Five services (recommended)** | Clear failure and trust boundaries | More units to deploy; a contract to maintain |
| Many microservices, or move to the cloud | Independent scaling you do not need | Operational weight; cloud loses offline use |

If time is short, stop after step 4 of the [migration plan](migration-plan.md): the radio is
separate and the private features are off the public site, which is most of the value.

## Build or buy

The Drive page and event photos overlap with Immich, which you already run, and with off-the-shelf
file managers. Keep your own Drive code if you enjoy it, but once it is its own service you can
swap it for a maintained product without touching the mesh.
