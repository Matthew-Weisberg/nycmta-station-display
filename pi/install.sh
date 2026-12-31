#!/bin/bash
# Sets up the display on Raspberry Pi OS (64-bit, with desktop) and starts it at boot.
# Safe to run again, such as after an update. To undo starting at boot: pi/install.sh --remove
set -euo pipefail

project="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
autostart="$HOME/.config/labwc/autostart"
marker="# nycmta-station-display"

remove_autostart() {
    if [ -f "$autostart" ]; then
        sed -i "/$marker\$/d" "$autostart"
    fi
}

if [ "${1:-}" = "--remove" ]; then
    remove_autostart
    echo "The display won't start at boot any more. Nothing else was changed."
    exit 0
fi

if [ "$(id -u)" -eq 0 ]; then
    echo "Run this as your normal user, without sudo. It asks for your password when needed." >&2
    exit 1
fi
if [ "$(dpkg --print-architecture)" != arm64 ]; then
    echo "This needs the 64-bit version of Raspberry Pi OS." >&2
    exit 1
fi
if ! command -v labwc > /dev/null; then
    echo "This needs Raspberry Pi OS with desktop (Bookworm or newer), not the Lite version." >&2
    exit 1
fi

echo "== Installing system packages"
sudo apt-get update
sudo apt-get install -y python3-venv fonts-liberation

echo "== Installing Python packages"
[ -x "$project/venv/bin/python" ] || python3 -m venv "$project/venv"
"$project/venv/bin/python" -m pip install -r "$project/requirements.txt"

echo "== Logging in to the desktop at boot, and keeping the screen on"
sudo raspi-config nonint do_boot_behaviour B4
sudo raspi-config nonint do_blanking 1

echo "== Starting the display at boot"
mkdir -p "$(dirname "$autostart")"
remove_autostart
# Finish the last line if it isn't finished, so ours starts on its own
if [ -s "$autostart" ] && [ -n "$(tail -c 1 "$autostart")" ]; then
    echo >> "$autostart"
fi
printf 'bash %q > "$HOME/.cache/nycmta-station-display.log" 2>&1 & %s\n' "$project/pi/run.sh" "$marker" >> "$autostart"
mkdir -p "$HOME/.cache"

if [ "$(date +%Z)" != EST ] && [ "$(date +%Z)" != EDT ]; then
    echo
    echo "Note: this Pi's clock isn't on New York time. To change it:"
    echo "  sudo timedatectl set-timezone America/New_York"
fi
echo
echo "Done. Restart to see the display: sudo reboot"
