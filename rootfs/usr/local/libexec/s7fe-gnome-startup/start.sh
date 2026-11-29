#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Launch native GNOME with this tablet's display and startup preferences.
base=/usr/local/libexec/s7fe-gnome-startup
if ! python3 "$base/preferences.py"; then
    echo "S7 FE: could not set GNOME startup preferences" >&2
fi
# Identify the session as GNOME: gnome-control-center, portals and desktop
# integration refuse or misbehave without XDG_CURRENT_DESKTOP.
export XDG_CURRENT_DESKTOP=GNOME XDG_SESSION_DESKTOP=gnome DESKTOP_SESSION=gnome
dbus-update-activation-environment --systemd XDG_CURRENT_DESKTOP XDG_SESSION_DESKTOP DESKTOP_SESSION XDG_SESSION_TYPE WAYLAND_DISPLAY 2>/dev/null || true
# simpledrm has no cursor plane, so Mutter paints the pointer into the frame.
# With the rotated, fractionally scaled output, its clipped redraws leave cursor
# edge pixels behind. Repaint the whole frame instead.
CLUTTER_PAINT=disable-clipped-redraws gnome-shell --wayland --display-server --no-x11 &
shell=$!
trap 'kill "$shell" 2>/dev/null || true' EXIT
trap 'exit 0' HUP INT TERM
for second in 1 2 3 4 5 6 7 8 9 10; do
    kill -0 "$shell" 2>/dev/null || break
    if python3 "$base/scale.py" > "$XDG_RUNTIME_DIR/s7fe-rotation.log" 2>&1; then
        cat "$XDG_RUNTIME_DIR/s7fe-rotation.log"
        break
    fi
    sleep 1
done
wait "$shell"
