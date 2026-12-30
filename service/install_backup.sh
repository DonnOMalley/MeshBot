#!/bin/bash
# Set up the nightly backup: make the key pair once, then install a systemd user timer.
set -euo pipefail
umask 077

MESHBOT_DIR="$(dirname "$(dirname "$(readlink -f "$0")")")"
KEY_DIR="$HOME/.config/meshbot-backup"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

mkdir -p "$KEY_DIR" "$UNIT_DIR"
if [ ! -s "$KEY_DIR/public.asc" ]; then
    keys=$(mktemp -d)
    trap 'gpgconf --homedir "$keys" --kill all 2>/dev/null || true; rm -rf "$keys"' EXIT
    gpg --homedir "$keys" --batch --quiet --pinentry-mode loopback --passphrase '' \
        --quick-generate-key 'MeshBot backup' rsa3072 encr never
    gpg --homedir "$keys" --batch --armor --export-secret-keys > "$KEY_DIR/recovery-key.asc"
    gpg --homedir "$keys" --batch --armor --export > "$KEY_DIR/public.asc"
    echo "Made a new key. SAVE $KEY_DIR/recovery-key.asc somewhere off this computer:"
    echo "without it the backups cannot be opened."
fi

cat > "$UNIT_DIR/meshbot-backup.service" <<UNIT
[Unit]
Description=Encrypted MeshBot backup to the Drive

[Service]
Type=oneshot
ExecStart=/bin/bash "$MESHBOT_DIR/service/backup.sh"
UNIT
cat > "$UNIT_DIR/meshbot-backup.timer" <<UNIT
[Unit]
Description=Nightly MeshBot backup

[Timer]
OnCalendar=*-*-* 03:30
Persistent=true

[Install]
WantedBy=timers.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now meshbot-backup.timer
echo "Nightly backup installed (3:30 AM)."
