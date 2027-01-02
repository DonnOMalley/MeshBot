#!/bin/bash
# Nightly backup of everything a rebuild needs that is not in Git, encrypted and
# saved to the Drive's Backups folder. Installed by service/install_backup.sh.
# Restore with service/restore.sh. Every path can be overridden for tests.
set -euo pipefail
umask 077

MESHBOT_DIR="${MESHBOT_DIR:-$(dirname "$(dirname "$(readlink -f "$0")")")}"
BACKUP_DRIVE="${BACKUP_DRIVE:-/run/media/$(id -un)/500GB_M2_1}"
BACKUP_DIR="${BACKUP_DIR:-$BACKUP_DRIVE/1TB_1-copy/Files/Backups}"
PUBLIC_KEY="${PUBLIC_KEY:-$HOME/.config/meshbot-backup/public.asc}"
POCKET_ID_HOME="${POCKET_ID_HOME:-$HOME/pocket-id}"
CADDYFILE="${CADDYFILE:-/etc/caddy/Caddyfile}"
KEEP="${KEEP:-14}"
SECRETS_DIR="${SECRETS_DIR:-$HOME/.config/meshbot/secrets}"
# Set it to nothing where there is no musings-agent.
MUSINGS_DIR="${MUSINGS_DIR-$BACKUP_DRIVE/1TB_1-copy/musings-data}"

fail() { echo "Backup failed: $*" >&2; exit 1; }

# An unmounted drive leaves an ordinary folder that would fill the system disk.
mountpoint -q "$BACKUP_DRIVE" || fail "$BACKUP_DRIVE is not mounted"
[ -s "$PUBLIC_KEY" ] || fail "no public key at $PUBLIC_KEY (run service/install_backup.sh)"

work=$(mktemp -d)
partial=""
trap 'rm -rf "$work" ${partial:+"$partial"}' EXIT
stage="$work/stage"
mkdir -p "$stage/meshbot"

cp "$MESHBOT_DIR/meshbot.config" "$stage/meshbot/"
# A problem here is reported after saving, and keeps every older backup.
secrets_problem=""
if [ -d "$SECRETS_DIR" ]; then
    mkdir -p "$stage/secrets"
    cp -rL "$SECRETS_DIR/." "$stage/secrets/" || secrets_problem="the secret files could not all be copied"
    chmod -R u+rwX "$stage/secrets"
fi
# Every secret file the config names must be in the folder that was just copied.
secret_keys='EncryptionKey|ChatPassword|AdminPassword|MeshAdminPassword|DriveOidcClientSecret|MeshBotOidcClientSecret|PocketIdApiKey|PiholePassword|AppApiToken'
while read -r name secret; do
    secret="${secret/#\~/$HOME}"
    [[ $secret == /* ]] || secret="$MESHBOT_DIR/$secret"
    # The value is left out of the message: it may be a secret pasted into the wrong line.
    [[ $secret == "$SECRETS_DIR"/* && -r $secret && -s $secret ]] \
        || secrets_problem="the file named by ${name}File is empty or not in the backup"
done < <(sed -nE "s/^($secret_keys)File[[:space:]]*[=:][[:space:]]*(.*[^[:space:]])[[:space:]]*\$/\1 \2/Ip" "$MESHBOT_DIR/meshbot.config")
# Map tiles are a download cache.
tar -C "$MESHBOT_DIR" --exclude=data/tiles --exclude=data/meshbot.pid -cf - data | tar -C "$stage/meshbot" -xf -

if [ -x "$POCKET_ID_HOME/backup.sh" ] || [ -f "$POCKET_ID_HOME/backup.sh" ]; then
    POCKET_ID_HOME="$POCKET_ID_HOME" bash "$POCKET_ID_HOME/backup.sh" "$stage/pocket-id"
    mkdir -p "$stage/pocket-id/scripts"
    cp "$POCKET_ID_HOME"/*.sh "$stage/pocket-id/scripts/"
fi

if [ -r "$CADDYFILE" ]; then
    cp "$CADDYFILE" "$stage/Caddyfile"
fi

# The musings-agent's documents and raw logs. The Drive only holds a partial copy.
# A problem here must not cost the night's backup of everything else.
musings_problem=""
if [ -z "$MUSINGS_DIR" ]; then
    :
elif [ ! -d "$MUSINGS_DIR" ]; then
    musings_problem="there is no musings folder at $MUSINGS_DIR"
else
    mkdir -p "$stage/musings"
    cp -r "$MUSINGS_DIR/." "$stage/musings/" || musings_problem="the musings could not all be copied"
    # A folder that could not be read is copied unreadable too, which would stop tar.
    chmod -R u+rwX "$stage/musings"
fi

# Claude setup: instructions, settings, skills, agents, hooks and memory. No sign-in tokens.
(
    cd "$HOME"
    shopt -s nullglob
    items=(.claude/CLAUDE.md .claude/settings.json .claude/settings.local.json .claude/skills
           .claude/agents .claude/hooks .claude/projects/*/memory .config/git/accounts)
    found=()
    for item in "${items[@]}"; do [ -e "$item" ] && found+=("$item"); done
    if [ "${#found[@]}" -gt 0 ]; then
        mkdir -p "$stage/home"
        tar --exclude=.claude/skills/synced -cf - "${found[@]}" | tar -C "$stage/home" -xf -
    fi
)

mkdir -p "$BACKUP_DIR"
target="$BACKUP_DIR/meshbot-$(date +%Y-%m-%d_%H%M%S).tar.gz.gpg"
partial="$target.partial"
tar -C "$stage" -czf - . \
    | gpg --homedir "$work" --batch --quiet --trust-model always \
          --recipient-file "$PUBLIC_KEY" --encrypt > "$partial"
mv "$partial" "$target"
partial=""
echo "Saved $target"
# An older backup may hold the only good copy of what this one is missing.
[ -z "$secrets_problem" ] || fail "$secrets_problem; saved without it and kept every older backup"
[ -z "$musings_problem" ] || fail "$musings_problem; saved without all of them and kept every older backup"

# Names sort by date, so everything before the newest $KEEP is old.
find "$BACKUP_DIR" -maxdepth 1 -name 'meshbot-*.tar.gz.gpg' | sort | head -n "-$KEEP" | xargs -r -d '\n' rm --
