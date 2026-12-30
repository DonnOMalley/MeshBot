# Migration plan

Status at v0.13.83: step 3 is partly done through sign-in and access rules; no process has been
split out. Each step ends with a working system and can be its own set of pull requests.

```mermaid
flowchart LR
    s0["0 Protect"] --> s1["1 Fix"] --> s2["2 Tidy"] --> s3["3 Split private"] --> s4["4 Gateway"] --> s5["5 Storage and bot"] --> s6["6 Move hosts"] --> s7["7 Gadgets"]
```

| Step | Work | Done when | Size | Status |
|---|---|---|---|---|
| 0. Protect | Nightly and off-site backups; restore test; external uptime check; private network set up | A file and `data/` have been restored from backup | Small | Not started in this repository |
| 1. Fix | The defects in [findings](../architecture/findings.md); pin dependency versions; CI running the tests | Reconnect test passes; CI is green | Small | Not started |
| 2. Tidy | Break `web_server.py` into blueprints by area; split `constants.py`; access rules declared on routes; host and group names in config | Tests unchanged and passing | Medium | Not started |
| 3. Split private | Drive, administration and Claude become their own apps; Claude on a private address | The public site's process has no code for any of them | Medium | Partly: the Drive has its host name and client, Administration has passkey and group protection |
| 4. Gateway | New service owns the radio and publishes to MQTT; bot and web stop importing `meshtastic` | Restarting the site leaves the radio connected | Large | Not started; the primary-channel guard moves with it |
| 5. Storage and bot | SQLite with a one-time import; bot becomes its own service; remove hot reload | Old JSON files are archived, not read | Medium | Not started |
| 6. Move hosts | Gateway to the Pi; server roles to the mini PC | A week of normal use; old unit disabled | Medium | Not started |
| 7. Gadgets | Health beacon, then e-paper display | Pulling the gateway's power turns the beacon red | Small each | Not started |

Do steps 0 and 1 next. They are small, they protect what is already in use, and step 2 is safer
with CI behind it.

## Notes for step 4, the risky one

1. Define the message shapes in `packages/core` and test them without a radio.
2. Run the gateway in **listen-only** mode beside a recorded packet log and compare results.
3. Move receiving first, sending second. Only one process may open the radio, so switch over in one
   restart and keep the previous release ready.
4. Pace all sends in the gateway, with a per-requester limit, so no client can flood the mesh.
5. Test on a private channel so the public mesh sees no test traffic.

## What to keep

The command classes, `EventStore`, the file manager, the Pocket ID client, the group rules, the Claude modules and the templates move
largely as they are. This is a re-arrangement, not a rewrite.
