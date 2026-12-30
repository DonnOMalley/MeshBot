# Findings from the review

Found by reading the code at v0.13.56 and checked again at v0.13.82. The defects were not reproduced on the radio.

## Coupling

1. **One failure domain.** A crash, hang, memory leak or full disk in any feature takes the mesh
   bot down too, and the reverse.
2. **One permission set.** Public pages run in the same process, as the same user, as features that
   can change files and run commands on the host.
3. **The radio has many users.** Monitors, command handlers, broadcaster and web server each hold
   the serial interface directly. Nothing owns sending or limits airtime centrally.
4. **`web_server.py` holds everything web.** About 3,200 lines: every route, every sign-in and much
   of the logic. `constants.py` (about 1,200 lines) is imported by all layers. Both are growing.
5. **Hot reload is compensating for the coupling.** The module-reload machinery is needed only
   because a web edit would otherwise restart the radio.
6. **Command handlers know about the web.** They test for web packets and write replies into them.
7. **Access rules are lists of paths** kept apart from the routes they protect. The public list
   fails safe, but a new Mesh or Events route has to be added to its list by hand.
8. **Host names and group names are constants in the code**, so another installation would have to
   edit `common/constants.py`.

## Defects

| Where | Problem | Effect |
|---|---|---|
| `meshbot.py`, reconnect block | `NodeInitializer.update_iface` is not called | After a reconnect, restoring radio settings at shutdown uses the closed interface |
| `commands/user_command_helper.py` | Each `UserCommands` creates its own `TodayInHistoryApi`, which starts a poll thread | Several pollers write the same cache; more are added by each reconnect and reload |
| `meshbot.py`, shutdown | Radio settings are restored only when a bot channel was found | A primary-only setup leaves the bot's settings on the radio |
| `meshbot.py`, startup | Parts of setup assume the primary channel and a bot channel were found | Unusual configurations can fail with an unrelated error |

## Operations

- No automated backup is part of this repository.
- No continuous integration runs the tests, and dependency versions are not pinned.
- The web server is Werkzeug's development server.
- Nothing watches the service from outside the host; a hung radio link or a powered-off machine
  is noticed by a person.
- Deployment is manual and runs from the development checkout.
