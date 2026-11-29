#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
case "$(uname -r)" in 7.3.5-gts7fe*) ;; *) exit 1 ;; esac
test -f /run/s7fe-persistent-boot
test -c /dev/dri/renderD128
zones=0
for zone in /sys/class/thermal/thermal_zone*; do
    case "$(cat "$zone/type")" in gpuss0-thermal|gpuss1-thermal) ;; *) continue ;; esac
    test "$(cat "$zone/temp")" -lt 45000
    grep -Fxqs devfreq-3d00000.gpu "$zone"/cdev*/type
    zones=$((zones + 1))
done
test "$zones" = 2
: "${XDG_RUNTIME_DIR:?No session runtime directory}"
ready=no
for second in 1 2 3 4 5; do
    if grep -Fxqs 'FT8203 diagnostic touchscreen' /sys/class/input/event*/device/name; then
        ready=yes
        break
    fi
    sleep 1
done
test "$ready" = yes
export XDG_CONFIG_HOME="$XDG_RUNTIME_DIR/config" XDG_CACHE_HOME="$XDG_RUNTIME_DIR/cache"
export XDG_DATA_HOME="$XDG_RUNTIME_DIR/data"
case "$1" in
    native)
        exec dbus-run-session -- /bin/sh /run/s7fe-diag-v16/gnome-session-start.sh
        ;;
    nested)
        export HOME="$XDG_RUNTIME_DIR"
        weston --xwayland --backend=drm --renderer=gl --drm-device=card0 --no-config --idle-time=0 --socket=s7fe-parent --log="$XDG_RUNTIME_DIR/weston.log" &
        parent=$!
        trap 'kill "$parent" 2>/dev/null || true' EXIT
        for second in 1 2 3 4 5; do
            display=$(sed -n 's/.*xserver listening on display \(:[0-9][0-9]*\).*/\1/p' "$XDG_RUNTIME_DIR/weston.log" 2>/dev/null | tail -1)
            if [ -S "$XDG_RUNTIME_DIR/s7fe-parent" ] && [ -n "$display" ]; then break; fi
            sleep 1
        done
        test -S "$XDG_RUNTIME_DIR/s7fe-parent"
        export WAYLAND_DISPLAY=s7fe-parent DISPLAY="${display:?No Weston Xwayland display}"
        if ! dbus-run-session -- gnome-shell --wayland --nested --no-x11 --wayland-display s7fe-gnome; then
            echo 'GNOME nested session failed; keeping Weston available' >&2
            wait "$parent"
        fi
        ;;
    *)
        exit 2
        ;;
esac
