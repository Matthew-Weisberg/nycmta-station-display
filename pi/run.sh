#!/bin/bash
# Runs the display fullscreen, starting it again if it crashes. Press Escape to quit for good.
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1

exec 9> "${XDG_RUNTIME_DIR:-/tmp}/nycmta-station-display.lock"
if ! flock -n 9; then
    echo "The display is already running."
    exit 1
fi

until venv/bin/python src/nycmta-station-display/core.py --fullscreen; do
    echo "The display stopped unexpectedly; restarting in 5 seconds."
    sleep 5
done
