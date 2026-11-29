#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu

case "$(uname -r)" in 7.3.5-gts7fe*) ;; *) exit 1 ;; esac
test -f /run/s7fe-persistent-boot
test "$(findmnt -n -o FSTYPE --target /)" = ext4
device=
for candidate in /sys/bus/spi/devices/spi*.1; do
    [ -L "$candidate/of_node" ] || continue
    case "$(readlink -f "$candidate/of_node")" in
        */spi@a98000/touchscreen@1) ;;
        *) continue ;;
    esac
    tr '\000' '\n' < "$candidate/of_node/compatible" | grep -Fxq 'focaltech,ft8203' || continue
    test -z "$device"
    device="$candidate"
done
if [ -z "$device" ]; then
    echo 'FT8203 on a98000 CS1 did not enumerate' >&2
    exit 1
fi
test ! -L "$device/driver"
test -z "$(cat "$device/driver_override")"
driver=/sys/bus/spi/drivers/spidev
name=${device##*/}
node=/dev/spidev${name#spi}
cleanup() {
    status=$?
    if [ "$(readlink -f "$device/driver")" = "$driver" ]; then
        printf '%s\n' "$name" > "$driver/unbind" || status=1
    fi
    printf '\n' > "$device/driver_override" || status=1
    exit "$status"
}
trap cleanup EXIT
trap 'exit 1' HUP INT TERM
printf 'spidev\n' > "$device/driver_override"
printf '%s\n' "$name" > "$driver/bind"
for attempt in 1 2 3; do
    [ ! -c "$node" ] || break
    sleep 1
done
test -c "$node"
/usr/bin/python3 -I /run/s7fe-diag-v16/ft8203-id.py "$node"
