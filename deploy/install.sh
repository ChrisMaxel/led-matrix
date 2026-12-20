#!/usr/bin/env bash
# Sets up the ticker's services on the Raspberry Pi, or puts updated ones in place:
#   ledmatrix.service         runs the ticker from boot
#   ledmatrix-update.timer    every night around 4 AM: get the latest code from GitHub
#
# Run it once from the project folder:   sudo ./deploy/install.sh
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "Run it with sudo:  sudo $0"
  exit 1
fi
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [ ! -x "$REPO/.venv/bin/python" ]; then
  echo "There's no Python environment at $REPO/.venv yet (see the build guide, part 2)."
  exit 1
fi

for unit in ledmatrix.service ledmatrix-update.service ledmatrix-update.timer; do
  sed "s|@REPO@|$REPO|g" "$REPO/deploy/$unit" > "/etc/systemd/system/$unit"
done
systemctl daemon-reload
systemctl enable --quiet ledmatrix.service ledmatrix-update.timer
systemctl start ledmatrix-update.timer
systemctl restart ledmatrix.service

echo "Done. The ticker runs from $REPO and checks GitHub for updates every night."
systemctl list-timers ledmatrix-update.timer --no-pager | head -n 2 || true
