#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Run tqftpserv in a private mount namespace where its read-only lookup finds the modem's files.
# tqftpserv maps "/readonly/firmware/image/<f>" to /lib/firmware/<dir of /sys/class/remoteproc/*/firmware>/<f>.
# This kernel boots the modem through msm_subsys (no remoteproc), so give tqftpserv a stand-in remoteproc
# entry and a private /lib/firmware pointing into the read-only modem partition. Nothing outside changes.
FW=$1
set -e
mount --make-rprivate /
mount -t tmpfs s7fe-rproc /sys/class
mkdir -p /sys/class/remoteproc/remoteproc0
printf 's7fe-modem/modem.mdt' > /sys/class/remoteproc/remoteproc0/firmware
printf 'running' > /sys/class/remoteproc/remoteproc0/state
printf 'mpss' > /sys/class/remoteproc/remoteproc0/name
FWD=$(readlink -f /lib/firmware)
mount -t tmpfs s7fe-fw "$FWD"
ln -s "$FW/image" "$FWD/s7fe-modem"
for e in "$FW"/image/*; do ln -sf "$e" "$FWD/$(basename "$e")"; done
for f in "$FW"/image/modem_pr/so/*.mbn "$FW"/image/modem_pr/*.mbn; do
  [ -e "$f" ] && ln -sf "$f" "$FWD/$(basename "$f")"
done
set +e
exec tqftpserv
