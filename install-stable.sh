#!/bin/bash
set -euo pipefail

# --- CONFIGURATION ---
INSTALL_DIR="/opt/egis-driver"
STATE_DIR="/var/lib/open-fprintd/egis"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_DIR="$SCRIPT_DIR/open-fprintd-eh575"

if [ ! -d "$SOURCE_DIR" ]; then
    echo "Error: Expected package source directory at $SOURCE_DIR" >&2
    exit 1
fi

echo "[*] Starting installation from $SOURCE_DIR..."

# 1. Stop old services and clean legacy /usr/bin wrappers
echo "[*] Cleaning up old services and paths..."
sudo systemctl stop open-fprintd egis-bridge 2>/dev/null || true
sudo systemctl disable open-fprintd egis-bridge 2>/dev/null || true
sudo rm -f /usr/bin/open-fprintd /usr/bin/egis-bridge

# 2. Create directory structure
echo "[*] Creating $INSTALL_DIR and $STATE_DIR..."
sudo rm -rf "$INSTALL_DIR"
sudo mkdir -p "$INSTALL_DIR"
sudo install -d -m 700 "$STATE_DIR"

# 3. Copy executables and packages
echo "[*] Copying executables and Python packages..."
sudo install -m 755 "$SOURCE_DIR/bin/open-fprintd" "$INSTALL_DIR/open-fprintd"
sudo install -m 755 "$SOURCE_DIR/bin/egis-bridge" "$INSTALL_DIR/egis-bridge"
sudo install -m 755 "$SOURCE_DIR/bin/egis-migrate-templates" "$INSTALL_DIR/egis-migrate-templates"
sudo cp -r "$SOURCE_DIR/openfprintd" "$INSTALL_DIR/"
sudo cp -r "$SOURCE_DIR/egis_driver" "$INSTALL_DIR/"

# 4. Install system configuration files
echo "[*] Installing system configs (udev, D-Bus, Polkit, systemd)..."
sudo install -D -m 644 "$SOURCE_DIR/70-egis-eh575.rules" /etc/udev/rules.d/70-egis-eh575.rules
sudo install -D -m 644 "$SOURCE_DIR/io.github.uunicorn.Fprint.Device.Egis.conf" /usr/share/dbus-1/system.d/io.github.uunicorn.Fprint.Device.Egis.conf
sudo install -D -m 644 "$SOURCE_DIR/net.reactivated.fprint.policy" /usr/share/polkit-1/actions/net.reactivated.fprint.policy
sudo install -D -m 644 "$SOURCE_DIR/open-fprintd.service" /etc/systemd/system/open-fprintd.service
sudo install -D -m 644 "$SOURCE_DIR/egis-bridge.service" /etc/systemd/system/egis-bridge.service

# 5. Migrate legacy .npy templates (if any) and reload services
echo "[*] Migrating legacy fingerprint templates (if present)..."
sudo "$INSTALL_DIR/egis-migrate-templates" || true

echo "[*] Reloading udev, D-Bus, and systemd..."
sudo udevadm control --reload-rules && sudo udevadm trigger
sudo systemctl reload dbus || true
sudo systemctl daemon-reload
sudo systemctl enable open-fprintd egis-bridge
sudo systemctl restart open-fprintd egis-bridge

echo "[SUCCESS] Installation complete."
echo "Services installed in $INSTALL_DIR; fingerprint state stored in $STATE_DIR."
