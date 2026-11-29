#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
gnome-shell --wayland --display-server --no-x11 &
shell=$!
trap 'kill "$shell" 2>/dev/null || true' EXIT
trap 'exit 0' HUP INT TERM
for second in 1 2 3 4 5 6 7 8 9 10; do
    kill -0 "$shell" 2>/dev/null || break
    if /usr/bin/python3 /run/s7fe-diag-v16/rotate.py 3 > "$XDG_RUNTIME_DIR/s7fe-rotation.log" 2>&1; then
        cat "$XDG_RUNTIME_DIR/s7fe-rotation.log"
        break
    fi
    sleep 1
done
wait "$shell"
