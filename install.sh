#!/usr/bin/env bash
# Install montechd: Montech HyperFlow Digital 360 LCD driver

set -euo pipefail

if [[ $EUID -ne 0 ]]; then
    echo "Re-running with sudo..."
    exec sudo -E "$0" "$@"
fi

# Determine the actual user (not root)
REAL_USER="${SUDO_USER:-$USER}"
REAL_HOME="$(getent passwd "$REAL_USER" | cut -d: -f6)"

echo "Installing montechd for user: $REAL_USER ($REAL_HOME)"
echo

# 1. udev rule
echo "[1/4] Installing udev rule..."
install -m 644 99-montech.rules /etc/udev/rules.d/99-montech.rules
udevadm control --reload-rules
udevadm trigger

# 2. Daemon
echo "[2/4] Installing daemon..."
sudo -u "$REAL_USER" mkdir -p "$REAL_HOME/montech"
install -m 755 -o "$REAL_USER" -g "$REAL_USER" \
    montechd.py "$REAL_HOME/montech/montechd.py"

# 3. systemd service
echo "[3/4] Installing systemd service..."
sed "s|__USER__|$REAL_USER|g; s|__HOME__|$REAL_HOME|g" \
    montechd.service > /etc/systemd/system/montechd.service
systemctl daemon-reload

# 4. Enable + start
echo "[4/4] Enabling and starting service..."
systemctl enable --now montechd

echo
echo "✓ Installed!"
echo
echo "Status:    sudo systemctl status montechd"
echo "Logs:      journalctl -u montechd -f"
echo "Config:    sudo systemctl edit montechd"
echo "Uninstall: sudo ./uninstall.sh"
