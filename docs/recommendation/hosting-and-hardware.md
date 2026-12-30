# Hosting and hardware

Status: **proposal**. Prices change; check them before buying.

## Recommendation: stay at home, separate the roles

```mermaid
flowchart TB
    net(("Internet")) --> cf["Cloudflare"]
    subgraph home["Home network"]
        subgraph server["Always-on mini PC (wired, on a UPS)"]
            caddy["Caddy"]
            site["site, bot, MQTT hub"]
            drive["Drive"]
            priv["admin app"]
            idp["Pocket ID"]
            immich["Immich"]
            disks[("Data drives")]
        end
        subgraph gwbox["Radio gateway Pi, near the antenna"]
            gw["gateway"] --- radio["LoRa radio"]
        end
        pihole["Pi-hole Pi<br/>(unchanged)"]
        lap["Laptop: development and Claude"]
        cal["Wall calendar Pi<br/>(unchanged)"]
    end
    backup[("Off-site backup")]
    cf --> caddy
    caddy --> site
    caddy --> drive
    caddy --> priv
    caddy --> idp
    caddy --> immich
    gw -->|MQTT| site
    disks --> backup
    you["You, away from home"] -->|Tailscale| lap
```

| What | Where | Why |
|---|---|---|
| Public site, bot, hub, Drive, admin app, Immich, Pocket ID | A small x86 mini PC (Intel N100/N150 class, 16 GB, SSD) | Frees production from your development laptop; low power; runs Docker and Immich comfortably |
| Radio gateway | A Raspberry Pi beside the antenna | Put the radio where reception is best; server work never touches it |
| Claude page | The laptop, where the sessions are | It only makes sense beside `~/.claude` |
| Public entry | Cloudflare and Caddy, as now | Already works |
| Private entry | Tailscale (or Cloudflare Access) | For the Claude page. The Drive and administration stay public behind Pocket ID |
| Backups | Nightly to a second drive, plus an off-site copy | Photos and files cannot be recreated |

Not recommended: moving the site to a cloud server. The radio and the large files are at home, so
you would still run the home machine, pay for a second one, and lose the site when your internet
link is down. A tiny external uptime check is the useful cloud piece.

**You do not have to buy the mini PC first.** Steps 1 to 4 of the
[migration plan](migration-plan.md) run on the laptop.

## Deploying

Run the services as systemd units or one Docker Compose file, from a **release checkout or tagged
image**, never from the folder you are editing, and serve the web apps with a production WSGI
server (waitress or gunicorn) instead of Werkzeug's development server. A small deploy script (fetch tag, test, restart one
service, check health) replaces `reload_web.sh`.

## Backups (do this before anything else)

| Data | Method |
|---|---|
| `data/`, config and key | `restic` nightly; keep the key somewhere else too |
| Drive files and event media | `restic` to another drive and to off-site storage |
| Immich | Its database dump plus the library folder |
| Pocket ID | Its data folder, which holds the accounts and passkeys |
| Pi-hole, calendar Pi | Configuration export; an SD card image |

Test a restore once. A backup that has not been restored is a guess.

## Purpose-built electronics

In order of value.

### 1. Radio gateway appliance (Pi) — build this

Two ways to make it:

| Option | Parts | Notes |
|---|---|---|
| **A. Reuse your radio** | Pi 4 or Zero 2 W, the existing radio on USB | Cheapest and quickest; the current `SerialInterface` code works unchanged |
| B. Pi with a LoRa HAT | Pi 4, a HAT listed for [meshtasticd](https://meshtastic.org/docs/meshtasticd/hardware/) such as MeshAdv-Pi, SD or SSD | One neat box; meshtasticd replaces the radio firmware and is reached over TCP |

Start with A. For B, check the HAT's module rating and power settings against your licence and the
HAT's documentation before transmitting. Add a UPS HAT or small UPS, a proper outdoor antenna run,
and an SD card image you can restore.

A WiFi-capable ESP32 radio reached over TCP (port 4403) would also remove the USB cable. Test how
it copes with reconnects before relying on it.

### 2. Health beacon (ESP32) — a good first firmware project

An ESP32 with three LEDs (or a small OLED) and a buzzer, subscribed to `mesh/status`. Green: all
well. Amber: queue backing up or feed stale. Red: gateway gone (MQTT last-will). Parts are a few
dollars.

### 3. Mesh and events display (ESP32 with e-paper) — for enjoyment

Shows the next event, the latest primary-channel messages and node counts; wakes, subscribes,
refreshes, sleeps. Good on battery. Your existing wall calendar Pi could show the same from a
small `meshbot-site` feed without new hardware.

### 4. Coverage, not computing

If you want better mesh reach, buy an off-the-shelf low-power (nRF52-based) solar repeater rather
than building a Linux box for the roof.

### Not worth building

A custom server, a custom router, or hardware for the Drive. Buy those.
