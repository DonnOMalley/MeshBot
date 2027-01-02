#!/bin/bash
# Rebuild MeshBot on a new computer from a nightly backup. Run from a fresh clone:
#   ./service/restore.sh <backup.tar.gz.gpg> <recovery-key.asc>
# It never overwrites existing settings and never starts the bot.
set -euo pipefail
umask 077

[ $# -eq 2 ] || { echo "usage: $0 <backup.tar.gz.gpg> <recovery-key.asc>" >&2; exit 2; }
MESHBOT_DIR="${MESHBOT_DIR:-$(dirname "$(dirname "$(readlink -f "$0")")")}"
POCKET_ID_HOME="${POCKET_ID_HOME:-$HOME/pocket-id}"
OUT="${RESTORE_DIR:-$HOME/meshbot-restore}"
SECRETS_DIR="${SECRETS_DIR:-$HOME/.config/meshbot/secrets}"

for existing in "$MESHBOT_DIR/meshbot.config" "$MESHBOT_DIR/data/salt.bin" "$SECRETS_DIR" "$OUT"; do
    [ ! -e "$existing" ] || { echo "$existing already exists; move it first" >&2; exit 1; }
done

keys=$(mktemp -d)
trap 'gpgconf --homedir "$keys" --kill all 2>/dev/null || true; rm -rf "$keys"' EXIT
gpg --homedir "$keys" --batch --quiet --import "$2"
mkdir -p "$OUT"
gpg --homedir "$keys" --batch --quiet --decrypt "$1" | tar -C "$OUT" -xzf -

cp "$OUT/meshbot/meshbot.config" "$MESHBOT_DIR/"
if [ -d "$OUT/secrets" ]; then
    mkdir -p "$SECRETS_DIR"
    chmod 700 "$SECRETS_DIR"
    cp -r "$OUT/secrets/." "$SECRETS_DIR/"
fi
mkdir -p "$MESHBOT_DIR/data"
cp -r "$OUT/meshbot/data/." "$MESHBOT_DIR/data/"

if [ -d "$OUT/pocket-id" ] && [ ! -e "$POCKET_ID_HOME" ]; then
    mkdir -p "$POCKET_ID_HOME/data" "$POCKET_ID_HOME/cache"
    cp "$OUT"/pocket-id/*.db "$POCKET_ID_HOME/data/"
    [ ! -d "$OUT/pocket-id/uploads" ] || cp -r "$OUT/pocket-id/uploads" "$POCKET_ID_HOME/data/"
    cp "$OUT/pocket-id/.env" "$OUT/pocket-id/docker-compose.yml" "$POCKET_ID_HOME/"
    cp "$OUT"/pocket-id/scripts/*.sh "$POCKET_ID_HOME/"
    touch "$POCKET_ID_HOME/started"
fi

if [ -z "${SKIP_INSTALL:-}" ]; then
    python3 -m venv "$MESHBOT_DIR/.venv"
    "$MESHBOT_DIR/.venv/bin/pip" install -r "$MESHBOT_DIR/requirements.txt"
    "$MESHBOT_DIR/service/install_service.sh"
fi

echo
echo "Restored. MeshBot has not been started."
echo "Still to do by hand (copies are in $OUT):"
echo "  - Mount the external drive with the same label."
echo "  - Start Pocket ID:  cd $POCKET_ID_HOME && docker compose up -d"
echo "  - Web server:       sudo cp $OUT/Caddyfile /etc/caddy/ && sudo systemctl reload caddy"
if [ -d "$OUT/musings" ]; then
    echo "  - Musings:         if <drive>/1TB_1-copy/musings-data has musings in it, keep it; it is newer."
    echo "                     Otherwise stop musings-agent (systemctl --user stop musings-agent), then:"
    echo "                     mkdir -p <drive>/1TB_1-copy/musings-data && cp -r $OUT/musings/. <drive>/1TB_1-copy/musings-data/"
fi
echo "  - Claude setup:     copy what you want from $OUT/home"
echo "  - Nightly backup:   $MESHBOT_DIR/service/install_backup.sh"
echo "  - Start the bot:    systemctl --user start meshbot"
echo "Delete $OUT when done; it holds secrets."
