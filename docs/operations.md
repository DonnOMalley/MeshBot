# Operations

How to run the installation as it is today. Installing the service and every config key are in the
[project README](../README.md).

## Releasing a change

The service runs from the working checkout: whatever branch is checked out there is what a restart
puts live.

1. Run the tests: `.venv/bin/python -m unittest discover -s tests -t .`
2. Merge the pull request, then `git pull` on `main` in the checkout.
3. Apply it:

| What changed | What to do | The mesh sees |
|---|---|---|
| Templates, static JS or CSS, documentation | Nothing; refresh the browser | Nothing |
| `web/` Python, `common/constants.py` | `./reload_web.sh` | Nothing |
| Anything else in Python, new dependencies, startup config keys | `systemctl --user restart meshbot` | Sign-off and welcome messages; everyone is signed out |

Passwords, passcodes, Pocket ID clients and the Pi-hole and Claude keys are read from
`meshbot.config` or their secret files on each use, so changing a value needs neither. Moving to
secret files for the first time needs `systemctl --user restart meshbot` before `meshbot.config`
is changed; `./reload_web.sh` is not enough.

Deploying v0.13.124 also needs that full restart: after only a web reload, main site pages fail.

## Checking health

| Question | Look at |
|---|---|
| Is it running? | `systemctl --user status meshbot` |
| What happened? | `journalctl --user -u meshbot -f`, `log/console_*.log`, or the **Console** page |
| Did a reload work? | The log says whether the new dashboard started or the old one was kept |

## Pocket ID setup

Two confidential clients. A missing or misspelled address makes sign-in or sign-out fail.

| Client | Config keys | Callback URLs | Logout callback URLs |
|---|---|---|---|
| Main site | `MeshBotOidcClientId`, `MeshBotOidcClientSecret` | `https://www.omalleyland.com/oidc/callback` | `https://www.omalleyland.com/` |
| Drive | `DriveOidcClientId`, `DriveOidcClientSecret` | `https://drive.omalleyland.com/drive/oidc/callback`, `https://www.omalleyland.com/drive/oidc/callback` | `https://www.omalleyland.com/`, `https://drive.omalleyland.com/drive/signed-out` |

Drive admin also reads Pocket ID's user list with `PocketIdApiKey` (an admin API key, read access to users) to remove inactive users. The key expires; replace it in its secret file.

Create the groups `meshbot_admin`, `selbtoria` and `omalleyland` as needed; see
[Access control](architecture/access-control.md). Allow on the Drive's client only the groups that
should have every file.

## Secrets

Passwords, tokens and keys live in `~/.config/meshbot/secrets/` (folder mode 700, files 600), one
per file. `meshbot.config` names each with `<key>File`, such as `AppApiTokenFile`. To change a
secret, edit its file; `EncryptionKeyFile` is read only at startup. The glasses agent reads
`AppApiTokenFile` too.

If `meshbot.config` itself can't be read (a repeated line, a missing `[meshbot]` header), the main
site stays in the limited view until the file is fixed, and the log says so. Once sign-in has been on,
only a blank `MeshBotOidcClientId =` line turns it off; deleting the line needs a restart.

## Getting back in

If Pocket ID is down or misconfigured:

- **Administration:** set `AdminUsername`, put the password in the file `AdminPasswordFile` names
  (or set `AdminPassword` if there is no `AdminPasswordFile`), and blank `MeshBotOidcClientId`.
  The password login returns at once. **While the key is blank every page is open to the public**,
  so put it back as soon as Pocket ID works.
- **Drive:** there is no other way in. The files are still on the external drive.

## Backups

A nightly backup runs at 3:30 AM and saves an encrypted file to the Drive's `Backups` folder
(`1TB_1-copy/Files/Backups`), keeping the newest 14. Set it up once with
`./service/install_backup.sh`.

**Save `~/.config/meshbot-backup/recovery-key.asc` somewhere off this computer.** It has no
passphrase, and without it no backup can be opened. Anyone who has both it and a backup can read
every secret, so don't put it on the Drive.

| In the backup | Not in the backup |
|---|---|
| `meshbot.config` | Drive files and event pictures on the external drive |
| `~/.config/meshbot/secrets/` | |
| `data/`, including `data/salt.bin` | `data/tiles`, a map download cache |
| Pocket ID's databases, uploads and settings | |
| The web server's `Caddyfile` | |
| The musings folder (`1TB_1-copy/musings-data`) | |
| Claude instructions, settings, skills, agents, hooks and memory | Claude and GitHub sign-ins |

The backups sit on the same computer's external drive. If that drive is lost with the computer, only
a copy you downloaded elsewhere survives.

If the musings folder is missing or only partly copied, the backup is still saved, but the run is
marked failed and no older backup is deleted. On a computer without musings-agent, set `MUSINGS_DIR`
to nothing (`Environment=MUSINGS_DIR=` in `systemctl --user edit meshbot-backup`), or every night's
run will fail.

| Question | Command |
|---|---|
| Did last night's run work? | `journalctl --user -u meshbot-backup -n 20` |
| Back up now | `systemctl --user start meshbot-backup` |

### Restoring on a new computer

1. Install Python, Git, GnuPG, and Docker and Caddy if you want Pocket ID and the web server.
2. Clone this repository.
3. Take a backup file from the external drive (or one you downloaded) and your recovery key.
4. Run `./service/restore.sh <backup> <recovery-key.asc>`. It does not start the bot; follow the
   steps it prints.
