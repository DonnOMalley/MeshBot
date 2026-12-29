# Migration plan

Status: **proposal**. Each step ends with a working system and can be its own set of pull requests.

```mermaid
flowchart LR
    s0["0 Protect"] --> s1["1 Fix"] --> s2["2 Tidy"] --> s3["3 Split private"] --> s4["4 Gateway"] --> s5["5 Storage and bot"] --> s6["6 Move hosts"] --> s7["7 Gadgets"]
```

| Step | Work | Done when | Size |
|---|---|---|---|
| 0. Protect | Nightly and off-site backups; restore test; external uptime check; private network set up | A file and `data/` have been restored from backup | Small |
| 1. Fix | The defects in [findings](../architecture/findings.md); pin dependency versions; CI running the tests | Reconnect test passes; CI is green | Small |
| 2. Tidy | Break `web_server.py` into blueprints by area; split `constants.py`; no behaviour change | Tests unchanged and passing | Medium |
| 3. Split private | Drive becomes its own app on its own host name; console, storage, Pi-hole and Claude move to private addresses | The public site has no route to any of them | Medium |
| 4. Gateway | New service owns the radio and publishes to MQTT; bot and web stop importing `meshtastic` | Restarting the site leaves the radio connected | Large |
| 5. Storage and bot | SQLite with a one-time import; bot becomes its own service; remove hot reload | Old JSON files are archived, not read | Medium |
| 6. Move hosts | Gateway to the Pi; server roles to the mini PC | A week of normal use; old unit disabled | Medium |
| 7. Gadgets | Health beacon, then e-paper display | Pulling the gateway's power turns the beacon red | Small each |

## Notes for step 4, the risky one

1. Define the message shapes in `packages/core` and test them without a radio.
2. Run the gateway in **listen-only** mode beside a recorded packet log and compare results.
3. Move receiving first, sending second. Only one process may open the radio, so switch over in one
   restart and keep the previous release ready.
4. Pace all sends in the gateway, with a per-requester limit, so no client can flood the mesh.
5. Test on a private channel so the public mesh sees no test traffic.

## What to keep

The command classes, `EventStore`, the file manager, the Pocket ID client, the Claude modules and the templates move
largely as they are. This is a re-arrangement, not a rewrite.
