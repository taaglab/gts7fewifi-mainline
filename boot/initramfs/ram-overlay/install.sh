#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu

target="$1/run"
source=/s7fe-v16
mkdir -p "$target/s7fe-diag-v16" "$target/systemd/system/multi-user.target.wants"
cp "$source"/adreno-start.sh "$source"/touch-probe.sh "$source"/ft8203-id.py "$source"/ft8203.bin "$source"/desktop-start.sh "$source"/gnome-session-start.sh "$source"/rotate.py "$source"/usb-network.sh "$target/s7fe-diag-v16/"
cp "$source"/*.service "$source"/*.timer "$target/systemd/system/"
ln -sfn ../s7fe-diag-adreno.timer "$target/systemd/system/multi-user.target.wants/s7fe-diag-adreno.timer"
ln -sfn ../s7fe-boot-usb-network.service "$target/systemd/system/multi-user.target.wants/s7fe-boot-usb-network.service"
ln -sfn ../s7fe-boot-desktop.timer "$target/systemd/system/multi-user.target.wants/s7fe-boot-desktop.timer"
