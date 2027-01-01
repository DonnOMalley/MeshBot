#!/bin/bash
# Install the Drive's video converter as a systemd user service and start it.
# Needs ffmpeg (sudo apt install ffmpeg). Safe to run more than once.
set -euo pipefail

SERVICE_NAME="meshbot-video.service"
SCRIPT_DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
MESHBOT_DIR="$(dirname "$SCRIPT_DIR")"
PYTHON="$MESHBOT_DIR/.venv/bin/python"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

if [ ! -x "$PYTHON" ]; then
  echo "No virtualenv Python at $PYTHON - create .venv and install requirements.txt first." >&2
  exit 1
fi
if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then
  echo "ffmpeg is not installed: sudo apt install ffmpeg" >&2
  exit 1
fi

# Escape characters that are special in a sed replacement (\, & and the | delimiter).
sed_escape() {
  printf '%s' "$1" | sed -e 's/[\\&|]/\\&/g'
}

mkdir -p "$UNIT_DIR"
sed -e "s|@MESHBOT_DIR@|$(sed_escape "$MESHBOT_DIR")|g" -e "s|@PYTHON@|$(sed_escape "$PYTHON")|g" \
  "$SCRIPT_DIR/$SERVICE_NAME" > "$UNIT_DIR/$SERVICE_NAME"
echo "Wrote $UNIT_DIR/$SERVICE_NAME"

systemctl --user daemon-reload
systemctl --user enable --now "$SERVICE_NAME"
echo "Converting in the background."
echo "  Progress:  journalctl --user -u meshbot-video -f"
echo "  Stop:      systemctl --user stop meshbot-video"
