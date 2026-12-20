#!/usr/bin/env bash
# Gets the latest code from GitHub and restarts the ticker with it.
#
# Runs every night from ledmatrix-update.timer. To update right now:
#     sudo ~/stock-sports-screen/deploy/update.sh
# (or double-click update-pi.bat on the PC). What it did: journalctl -u ledmatrix-update
#     sudo ~/stock-sports-screen/deploy/update.sh --force    restarts the ticker even if
#                                                            nothing changed
#
# It notes which version the ticker was last restarted with (state/installed). If an
# update stopped partway (a package download failed, the power went), the next run
# finishes it, even though the code on disk is already the latest.
#
# Your settings are safe: config.toml isn't part of the code on GitHub, so updating
# never touches it. New screens and settings from config.example.toml are added to it
# (ledmatrix/config_update.py), and nothing you've set is changed. Any edits made to
# the code on the Pi itself are replaced by GitHub's version.
set -uo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OWNER="$(stat -c %U "$REPO")"
INSTALLED="$REPO/state/installed"
FORCE=0
[ "${1:-}" = "--force" ] && FORCE=1
cd "$REPO" || exit 1

# git and pip run as the folder's owner (pi), so the files stay theirs.
as_owner() {
  if [ "$(id -un)" = "$OWNER" ]; then "$@"; else runuser -u "$OWNER" -- "$@"; fi
}
restart() {
  if [ "$(id -u)" -eq 0 ]; then systemctl restart ledmatrix; else sudo systemctl restart ledmatrix; fi
}

exec 9>/tmp/ledmatrix-update.lock
flock -n 9 || { echo "Another update is already running."; exit 0; }

echo "Checking GitHub for a new version..."
if ! as_owner git fetch --quiet origin main; then
  echo "Couldn't reach GitHub (is the internet working?). Nothing changed."
  exit 1
fi
on_disk="$(as_owner git rev-parse HEAD)"
latest="$(as_owner git rev-parse origin/main)"
running="$(cat "$INSTALLED" 2>/dev/null || echo "$on_disk")"

if [ "$on_disk" = "$latest" ] && [ "$running" = "$latest" ] && [ "$FORCE" -eq 0 ]; then
  echo "Already up to date (${latest:0:7})."
  exit 0
fi

if [ "$on_disk" != "$latest" ]; then
  as_owner git reset --hard --quiet origin/main || { echo "Couldn't put the new version in place."; exit 1; }
  echo "Downloaded ${on_disk:0:7} -> ${latest:0:7}."
elif [ "$running" != "$latest" ]; then
  echo "Finishing the last update (the ticker is still on ${running:0:7})."
fi

# What changed since the version the ticker runs (for packages and services).
changed="$(as_owner git diff --name-only "$running" "$latest" 2>/dev/null || as_owner git diff --name-only "$on_disk" "$latest")"
[ -n "$changed" ] && sed 's/^/  /' <<<"$changed"

if grep -qx 'requirements.txt' <<<"$changed"; then
  echo "Installing Python packages..."
  if ! as_owner "$REPO/.venv/bin/pip" install --quiet -r requirements.txt; then
    echo "Couldn't install every package (try again later); carrying on without them."
  fi
fi

echo "Adding any new settings to config.toml..."
"$REPO/.venv/bin/python" -m ledmatrix.config_update || echo "Couldn't update config.toml; the ticker keeps its settings."
# Compile the new code now, so the ticker doesn't have to while it starts up.
"$REPO/.venv/bin/python" -m compileall -q "$REPO/ledmatrix" >/dev/null 2>&1 || true

echo "Restarting the ticker..."
if grep -q '^deploy/' <<<"$changed" && [ "$(id -u)" -eq 0 ]; then
  bash "$REPO/deploy/install.sh" || restart     # the services changed: put the new ones in place (restarts the ticker)
else
  restart
fi
mkdir -p "$REPO/state" && echo "$latest" > "$INSTALLED"
echo "The ticker restarted with version ${latest:0:7}."
