#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Build /var/lib/gts7fe-sensors from YOUR OWN tablet's files (all copies; the
# source partitions are only read). Run before Android partitions are reused.
#   setup-sensors.sh VENDOR_DIR PERSIST_DIR [DESTDIR]
# VENDOR_DIR: mounted "vendor" logical partition. PERSIST_DIR: mounted "persist".
set -eu
[ $# -ge 2 ] || { echo "usage: $0 VENDOR_DIR PERSIST_DIR [DESTDIR]" >&2; exit 2; }
vendor=$1 persist=$2 root=${3:-}/var/lib/gts7fe-sensors
for d in "$vendor/etc/sensors/config" "$vendor/lib/rfsa/adsp" "$vendor/etc/acdbdata" "$persist/sensors/registry/registry"; do
    [ -d "$d" ] || { echo "missing: $d" >&2; exit 1; }
done
[ -e "$root/root" ] && { echo "$root/root already exists; not overwriting" >&2; exit 1; }
mkdir -p "$root/data_vendor" "$root/root/acdb" "$root/root/dsp" "$root/root/sensors"
cp "$vendor/etc/acdbdata/adsp_avs_config.acdb" "$root/root/acdb/"
cp -r "$vendor/lib/rfsa/adsp/." "$root/root/dsp/"
cp -r "$vendor/etc/sensors/config" "$root/root/sensors/"
cp "$vendor/etc/sensors/sns_reg_config" "$root/root/sensors/sns_reg.conf" 2>/dev/null ||
    cp "$vendor/etc/sensors/sns_reg.conf" "$root/root/sensors/"
cp -r "$persist/sensors/registry" "$root/root/sensors/"
echo "sensor files prepared in $root"
