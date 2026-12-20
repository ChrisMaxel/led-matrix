#!/usr/bin/env bash
# Gets the latest code from GitHub and restarts the ticker if anything changed.
#
# Runs every night from ledmatrix-update.timer. To update right now:
#     sudo ~/stock-sports-screen/deploy/update.sh
# (or double-click update-pi.bat on the PC). What it did: journalctl -u ledmatrix-update
#
# Your settings are safe: config.toml isn't part of the code on GitHub, so updating
# never touches it. New screens and settings from config.example.toml are added to it
# (ledmatrix/config_update.py), and nothing you've set is changed. Any edits made to
# the code on the Pi itself are replaced by GitHub's version.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OWNER="$(stat -c %U "$REPO")"
cd "$REPO"

# git and pip run as the folder's owner (pi), so the files stay theirs.
as_owner() {
  if [ "$(id -un)" = "$OWNER" ]; then "$@"; else runuser -u "$OWNER" -- "$@"; fi
}

exec 9>/tmp/ledmatrix-update.lock
flock -n 9 || { echo "Another update is already running."; exit 0; }

before="$(as_owner git rev-parse HEAD)"
as_owner git fetch --quiet origin main
after="$(as_owner git rev-parse origin/main)"
if [ "$before" = "$after" ]; then
  echo "Already up to date (${before:0:7})."
  exit 0
fi

changed="$(as_owner git diff --name-only "$before" "$after")"
as_owner git reset --hard --quiet origin/main
echo "Updated ${before:0:7} -> ${after:0:7}:"
sed 's/^/  /' <<<"$changed"

if grep -qx 'requirements.txt' <<<"$changed"; then
  echo "requirements.txt changed: installing Python packages..."
  as_owner "$REPO/.venv/bin/pip" install --quiet -r requirements.txt
fi

"$REPO/.venv/bin/python" -m ledmatrix.config_update || echo "Couldn't update config.toml; the ticker keeps its settings."
# Compile the new code now, so the ticker doesn't have to while it starts up.
"$REPO/.venv/bin/python" -m compileall -q "$REPO/ledmatrix" >/dev/null || true

if grep -q '^deploy/' <<<"$changed" && [ "$(id -u)" -eq 0 ]; then
  bash "$REPO/deploy/install.sh"          # the services changed: put the new ones in place (restarts the ticker)
elif [ "$(id -u)" -eq 0 ]; then
  systemctl restart ledmatrix
else
  sudo systemctl restart ledmatrix
fi
echo "The ticker restarted with the new version."
