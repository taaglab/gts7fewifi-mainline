#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# SM-T733 mainline: full GNOME session (gnome-session + gnome-settings-daemon)
# with the persistent home configuration. Replaces the diagnostic bare
# gnome-shell start that kept XDG config/data/cache in RAM.
# Rollback: remove /etc/systemd/system/s7fe-diag-native-gnome.service.d/70-s7fe-full-session.conf
set -eu
case "$(uname -r)" in 7.*) ;; *) echo "S7 FE: session.sh is for mainline kernels only" >&2; exit 1 ;; esac
test -c /dev/dri/renderD128
# Codex's GPU safety checks: both GPU thermal zones cool and bound to GPU devfreq cooling.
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
    if grep -Fxqs 'FT8203 diagnostic touchscreen' /sys/class/input/event*/device/name; then ready=yes; break; fi
    sleep 1
done
test "$ready" = yes
unset XDG_CONFIG_HOME XDG_DATA_HOME XDG_CACHE_HOME
export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
export XDG_CURRENT_DESKTOP=GNOME XDG_SESSION_DESKTOP=gnome DESKTOP_SESSION=gnome
systemctl --user unset-environment XDG_CONFIG_HOME XDG_DATA_HOME XDG_CACHE_HOME || true
base=/usr/local/libexec/s7fe-gnome-startup
python3 "$base/preferences.py" || echo "S7 FE: could not set GNOME startup preferences" >&2
python3 "$base/display-once.py" > "$XDG_RUNTIME_DIR/s7fe-display.log" 2>&1 &
exec gnome-session --session=gnome
