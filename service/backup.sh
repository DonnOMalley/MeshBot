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
MUSINGS_DIR="${MUSINGS_DIR:-$BACKUP_DRIVE/1TB_1-copy/musings-data}"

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
if [ -d "$MUSINGS_DIR" ]; then
    mkdir -p "$stage/musings"
    cp -r "$MUSINGS_DIR/." "$stage/musings/"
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

# Names sort by date, so everything before the newest $KEEP is old.
find "$BACKUP_DIR" -maxdepth 1 -name 'meshbot-*.tar.gz.gpg' | sort | head -n "-$KEEP" | xargs -r -d '\n' rm --
echo "Saved $target"
