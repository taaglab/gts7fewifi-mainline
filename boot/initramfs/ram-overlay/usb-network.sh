#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
test -f /run/s7fe-persistent-boot
test "$(findmnt -n -o FSTYPE --target /)" = ext4
fn=/sys/kernel/config/usb_gadget/s7fe_diag/functions/ncm.usbnet
iface=$(cat "$fn/ifname")
test "$(cat "/sys/class/net/$iface/address")" = 02:53:37:00:19:01
# Only manage the private gadget interface. Leave existing LAN profiles alone.
if command -v nmcli >/dev/null; then
    nmcli device set "$iface" managed no || true
fi
ip link set "$iface" up
ip addr replace 192.168.248.1/30 dev "$iface"
