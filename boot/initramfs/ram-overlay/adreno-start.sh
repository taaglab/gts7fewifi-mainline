#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu

case "$(uname -r)" in 7.3.5-gts7fe*) ;; *) exit 1 ;; esac
test -f /run/s7fe-persistent-boot
test "$(findmnt -n -o FSTYPE --target /)" = ext4
gpu=/sys/bus/platform/devices/3d00000.gpu
driver=/sys/bus/platform/drivers/adreno
hold=/sys/module/msm/parameters/defer_gpu_probe
test -d "$gpu"
if [ "$(readlink -f "$gpu/driver")" != "$driver" ]; then
    test ! -L "$gpu/driver"
    echo 0 > "$hold"
    if ! echo 3d00000.gpu > "$driver/bind"; then
        echo 1 > "$hold"
        exit 1
    fi
fi
test "$(readlink -f "$gpu/driver")" = "$driver"
for node in "$gpu"/drm/renderD*; do
    [ -c "/dev/dri/${node##*/}" ] || continue
    printf 'Adreno ready at /dev/dri/%s\n' "${node##*/}"
    exit 0
done
echo 'Adreno bound without a render node' >&2
exit 1
