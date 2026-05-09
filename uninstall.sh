#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -ne 0 ]] && exec sudo -E "$0" "$@"

REAL_USER="${SUDO_USER:-$USER}"
REAL_HOME="$(getent passwd "$REAL_USER" | cut -d: -f6)"

systemctl disable --now montechd 2>/dev/null || true
rm -f /etc/systemd/system/montechd.service
rm -f /etc/udev/rules.d/99-montech.rules
rm -rf "$REAL_HOME/montech"
systemctl daemon-reload
udevadm control --reload-rules

echo "✓ Uninstalled"
