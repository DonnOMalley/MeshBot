# Recommended target architecture

Status: **target design, partly in place**. Checked against v0.13.83. The process split has not
started; the sign-in and access pieces it depends on have.

## Goals

1. A web change or crash never interrupts the mesh, and a radio problem never takes down the site.
2. A fault or bug in the public pages cannot reach files, commands or the host.
3. The mesh bot and community pages keep working when the internet is down.
4. One person can run it. No Kubernetes, broker clusters or per-page microservices.
5. One place to manage people: accounts and groups in Pocket ID, no passwords in config files.

## Where we are

| Goal or piece | Today | Still missing |
|---|---|---|
| Single sign-on | Pocket ID for the site and the Drive | Mesh admin, organizers and the chat password are still shared secrets |
| Authorization | Three groups, default-deny path lists | Rules live apart from routes, in one process |
| Drive isolation | Own host name, own client, Drive paths only | Same process, user and port as everything else |
| Private features | Passkey and group protect Administration and Claude | Still served by the public process |
| Protecting the public mesh | The radio connection refuses primary-channel broadcasts | No send queue or rate limit |
| Failure isolation | None: one process | Everything in this document |
| Safety net | A test suite, run by hand | CI, pinned versions, backups, outside health check |

Much of what has arrived since the first version of this design was new features in the single
process. `web_server.py` grew with them, so splitting it gets more expensive each month.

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
        site["meshbot-site<br/>public, mesh and community pages"]
        drive["meshbot-drive<br/>O'Malley Land files"]
        priv["meshbot-admin<br/>console, storage, Pi-hole"]
        idp["Pocket ID<br/>accounts and groups"]
    end
    subgraph dev["Development laptop"]
        claude["claude-remote<br/>Claude page"]
    end
    pubu["Visitors and members"] --> cf["Cloudflare + Caddy"]
    cf --> site
    cf --> drive
    cf --> priv
    site --> idp
    drive --> idp
    priv --> idp
    me["You"] --> vpn["Private network (Tailscale)"]
    vpn --> claude
    radio --- gw
    gw <--> hub
    hub <--> bot
    hub <--> site
    esp["ESP32 gadgets"] <--> hub
```

| Service | Owns | Exposed to | Who gets in | Restart impact |
|---|---|---|---|---|
| `meshbot-gateway` | Radio, `nodes`, `messages`, send rate limit | Local only | Services, with their own credentials | Brief mesh outage; should be rare |
| `meshbot-bot` | Commands, welcome and check-ins | Local only | The mesh | Commands pause |
| `meshbot-site` | `events`, `favorites`, content caches, map tiles | Internet | Anyone; Mesh and Events need `selbtoria` | Site pause only |
| `meshbot-drive` | Drive files | Internet, its own host name | Its Pocket ID client's allowed groups | Drive pause only |
| `meshbot-admin` | Nothing; reads host state | Internet, its own host name | `meshbot_admin` | No public effect |
| `claude-remote` | Nothing; reads `~/.claude` | Private network only | `meshbot_admin` | No public effect |

The first version put all private features behind a private network only. Administration now has
passkey and group protection that you use from anywhere, so it can stay public **as its own
process**. The Claude page runs commands on a computer, so keeping it off the internet is still
recommended: a second barrier that does not depend on MeshBot's own code.

The verification-code page stays with `meshbot-site`.

## Sign-in across services

Today one signed cookie per client, made by one process, carries the group flags. Once split:

- Each web service is its **own Pocket ID client** with its own cookie, as the Drive is now. A
  compromised service cannot make sessions for another.
- The sign-in code, group checks and default-deny rule move to `packages/core`.
- Each service declares what a route needs next to the route (a decorator), and refuses a route
  that declares nothing. That replaces the path lists.
- Host names and group names move from constants to config.

The alternative is one sign-in check in Caddy (forward auth) in front of every service. It is less
code, but route-level rules would live in two places and the site's mix of public and member pages
fits it poorly.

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
  services/admin/
  services/claude/
  firmware/            ESP32 projects
  deploy/              unit files or compose file, Caddyfile example, backup scripts
  docs/
```

## Alternatives considered

| Option | For | Against |
|---|---|---|
| Keep one process, tidy the modules (Flask blueprints) | Least work; fixes the 3,200-line file | Keeps one failure domain and one permission set |
| **Two processes: radio+bot and web** | Much of the benefit for modest work | Public and private features still share a process |
| **Five services (recommended)** | Clear failure and trust boundaries | More units to deploy; a contract to maintain |
| Many microservices, or move to the cloud | Independent scaling you do not need | Operational weight; cloud loses offline use |

If time is short, stop after step 4 of the [migration plan](migration-plan.md): the radio is
separate and the private features are out of the public process, which is most of the value.

## Open decisions

| Question | Recommendation |
|---|---|
| Does the Claude page move to a private network? | Yes |
| Do organizers and mesh admins become Pocket ID groups? | Yes, and drop those passwords |
| Should a blank sign-in client open the site, as decision 6 does? | Make "open" an explicit setting when the code moves to `core` |
| Do further features wait for the split? | Let step 2 go first; add new areas as separate blueprints |

## Build or buy

The Drive page and event photos overlap with Immich, which you already run, and with off-the-shelf
file managers. Keep your own Drive code if you enjoy it, but once it is its own service you can
swap it for a maintained product without touching the mesh.
