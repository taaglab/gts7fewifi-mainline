#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Complete file-level backup of the live Debian root (userdata, /dev/sda34),
# streamed in one pass to the SD card and to the workstation.
#
# Reads a read-only, non-recursive bind mount of / so the archive contains
# exactly what is on disk: no /proc, /sys, /dev or /run contents, no SD card,
# and the real files hidden under bind mounts (e.g. the stock platform_dlkm.ko).
# Keeps owners (numeric), modes, ACLs, all xattrs (incl. file capabilities),
# hard links, sparse files. Swapfile CONTENTS are excluded (recreate with mkswap).
#
# Run as the normal user (ssh uses the user's key); uses sudo -n for root reads.
# Usage: ./s7fe-backup-rootfs.sh <SD backup folder> <ssh host> <remote folder>
set -uo pipefail
SD=${1:?SD backup folder}; HOST=${2:?ssh host}; REMOTE=${3:?remote folder}
NAME=debian-rootfs-20261121.tar
OUT=$SD/debian-rootfs
META=$OUT/meta
SNAP=/run/s7fe-rootsnap
LOG=/tmp/s7fe-rootfs-backup.log
exec > >(tee -a "$LOG") 2>&1
echo "== start $(date -Is)"

sudo -n mkdir -p "$META" || exit 1

# Restore metadata: everything needed to recreate an identical filesystem.
{
  sudo -n tune2fs -l /dev/sda34
  echo; echo "## partition"; lsblk -b -o NAME,SIZE,PARTLABEL,PARTUUID,FSTYPE,LABEL,UUID /dev/sda34
  echo; echo "## swapfiles (contents not archived; recreate with these sizes)"
  ls -l --time-style=full-iso /swapfile /swapfile-extra
  echo; echo "## live mounts at backup time"; findmnt -rn -o TARGET,SOURCE,FSTYPE,OPTIONS
  echo; echo "## usage"; df -B1 /; sudo -n df -i /
  echo; echo "## /etc/s7fe-release (checked by the boot initramfs)"; cat /etc/s7fe-release
} 2>&1 | sudo -n tee "$META/filesystem.txt" >/dev/null
cat <<'EOF' | sudo -n tee "$META/RESTORE.txt" >/dev/null
Restore onto the userdata partition (from TWRP, a rescue system, or the workstation):
  mkfs.ext4 -L s7fe-linux -U <original-root-uuid> -b 4096 -I 256 /dev/<userdata>
  mount /dev/<userdata> /mnt/r
  tar -xpf debian-rootfs-20261121.tar -C /mnt/r --numeric-owner --xattrs --xattrs-include='*' --acls
  fallocate -l 4294967296 /mnt/r/swapfile       && chmod 600 /mnt/r/swapfile       && mkswap /mnt/r/swapfile
  fallocate -l 3221225472 /mnt/r/swapfile-extra && chmod 600 /mnt/r/swapfile-extra && mkswap /mnt/r/swapfile-extra
  umount /mnt/r
The boot initramfs requires label s7fe-linux, /etc/s7fe-release = twrp-alpha1 and
/usr/lib/firmware/a660_gmu.bin. The matching boot image is raw/partitions/sda19_boot.img.
EOF

# Read-only snapshot view of the root filesystem (no submounts).
sudo -n mkdir -p "$SNAP"
mountpoint -q "$SNAP" || sudo -n mount --bind / "$SNAP" || exit 1
sudo -n mount -o remount,bind,ro "$SNAP" || { sudo -n umount "$SNAP"; exit 1; }
trap 'sudo -n umount "$SNAP" 2>/dev/null; sudo -n rmdir "$SNAP" 2>/dev/null' EXIT
echo "snapshot view: $(findmnt -n -o SOURCE,OPTIONS "$SNAP")"

echo "== streaming to $OUT/$NAME and $HOST:$REMOTE/$NAME"
ssh -o BatchMode=yes "$HOST" "mkdir -p \"$REMOTE\"" || exit 1
SUMFILE=/tmp/s7fe-rootfs-stream.sha256
sudo -n tar -C "$SNAP" -cf - --numeric-owner --xattrs --xattrs-include='*' --acls \
        --sparse --one-file-system --exclude=./swapfile --exclude=./swapfile-extra \
        --warning=no-file-ignored . 2>"/tmp/s7fe-rootfs-tar-warnings.txt" \
  | sudo -n tee "$OUT/$NAME" \
  | tee >(sha256sum | cut -d' ' -f1 > "$SUMFILE") \
  | ssh -o BatchMode=yes -o ServerAliveInterval=30 "$HOST" "cat > \"$REMOTE/$NAME\""
rc=("${PIPESTATUS[@]}")
sleep 3
echo "exit codes: tar=${rc[0]} (1 = some files changed while read; normal on a live system) sd=${rc[1]} sum=${rc[2]} ssh=${rc[3]}"
sudo -n cp /tmp/s7fe-rootfs-tar-warnings.txt "$META/tar-warnings.txt"
STREAM=$(cat "$SUMFILE")
echo "$STREAM  $NAME" | sudo -n tee "$OUT/$NAME.sha256" >/dev/null

echo "== verify"
SDSUM=$(sudo -n sha256sum "$OUT/$NAME" | cut -d' ' -f1)
WSSUM=$(ssh -o BatchMode=yes "$HOST" "sha256sum \"$REMOTE/$NAME\"" | cut -d' ' -f1)
echo "stream      $STREAM"; echo "sd card     $SDSUM"; echo "workstation $WSSUM"
[ "$STREAM" = "$SDSUM" ] && [ "$STREAM" = "$WSSUM" ] && echo "CHECKSUMS MATCH" || echo "CHECKSUM MISMATCH"
COUNT=$(ssh -o BatchMode=yes "$HOST" "tar -tf \"$REMOTE/$NAME\" | wc -l") && echo "workstation archive readable: $COUNT entries"
ssh -o BatchMode=yes "$HOST" "cd \"$REMOTE\" && echo '$STREAM  $NAME' > $NAME.sha256 && mkdir -p meta" \
  && sudo -n cat "$META/filesystem.txt" | ssh -o BatchMode=yes "$HOST" "cat > \"$REMOTE/meta/filesystem.txt\"" \
  && sudo -n cat "$META/RESTORE.txt"    | ssh -o BatchMode=yes "$HOST" "cat > \"$REMOTE/meta/RESTORE.txt\"" \
  && sudo -n cat "$META/tar-warnings.txt" | ssh -o BatchMode=yes "$HOST" "cat > \"$REMOTE/meta/tar-warnings.txt\""
echo "== done $(date -Is)"
