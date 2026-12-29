# Findings from the review

Found by reading the code at v0.13.56 and checked again at v0.13.66. The defects were not reproduced on the radio.

## Coupling

1. **One failure domain.** A crash, hang, memory leak or full disk in any feature takes the mesh
   bot down too, and the reverse.
2. **One permission set.** Public pages run in the same process, as the same user, as features that
   can change files and run commands on the host.
3. **The radio has many users.** Monitors, command handlers, broadcaster and web server each hold
   the serial interface directly. Nothing owns sending or limits airtime centrally.
4. **`web_server.py` holds everything web.** About 2,900 lines: every route, every sign-in and much
   of the logic. `constants.py` (about 1,100 lines) is imported by all layers.
5. **Hot reload is compensating for the coupling.** The module-reload machinery is needed only
   because a web edit would otherwise restart the radio.
6. **Command handlers know about the web.** They test for web packets and write replies into them.

## Defects

| Where | Problem | Effect |
|---|---|---|
| `meshbot.py`, reconnect block | The primary channel monitor is stopped but not recreated | After a USB reconnect, primary chat is no longer logged until a restart |
| `meshbot.py`, reconnect block | `NodeInitializer.update_iface` is not called | After a reconnect, restoring radio settings at shutdown uses the closed interface |
| `meshbot.py`, reconnect block | With no separate bot channel (none configured, or secondary channels hidden), the lookup returns the primary channel and builds the bot's monitors on it | After a USB reconnect the bot answers commands and sends check-ins on the primary channel |
| `commands/user_command_helper.py` | Each `UserCommands` creates its own `TodayInHistoryApi`, which starts a poll thread | Several pollers write the same cache; more are added by each reconnect and reload |
| `meshbot.py`, shutdown | Radio settings are restored only when a bot channel was found | A primary-only setup leaves the bot's settings on the radio |
| `meshbot.py`, startup | Parts of setup assume the primary channel and a bot channel were found | Unusual configurations can fail with an unrelated error |

## Operations

- No automated backup is part of this repository.
- Nothing watches the service from outside the host; a hung radio link or a powered-off machine
  is noticed by a person.
- Deployment is manual and runs from the development checkout.
