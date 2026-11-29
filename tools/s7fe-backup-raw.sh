#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Read-only raw image of every internal UFS partition except userdata (the live
# Debian root), plus whole-LUN images of the small boot/firmware LUNs and the
# GPT regions of every LUN. Nothing on internal storage is written.
# Usage: sudo ./s7fe-backup-raw.sh /mnt/sdcard/s7fe-backup-20261121
set -euo pipefail
DEST=${1:?destination folder}
RAW=$DEST/raw
mkdir -p "$RAW/partitions" "$RAW/luns" "$RAW/gpt"
LOG=$DEST/raw-backup.log
exec > >(tee -a "$LOG") 2>&1
echo "== start $(date -Is) on $(uname -r)"

# Partition table listing for every LUN (text, human-readable).
lsblk -b -o NAME,KNAME,SIZE,START,PARTLABEL,PARTUUID,PARTTYPE,FSTYPE /dev/sd? > "$RAW/gpt/lsblk.txt"
for disk in /dev/sd[a-f]; do
    n=${disk##*/}
    bs=$(cat /sys/block/$n/queue/logical_block_size)
    sectors=$(( $(blockdev --getsize64 "$disk") / bs ))
    echo "$n logical_block_size=$bs sectors=$sectors" >> "$RAW/gpt/geometry.txt"
    # Primary GPT (first 1 MiB) and backup GPT (last 1 MiB) of each LUN.
    dd if="$disk" of="$RAW/gpt/${n}-head-1MiB.bin" bs=1M count=1 status=none
    dd if="$disk" of="$RAW/gpt/${n}-tail-1MiB.bin" bs=$bs \
       skip=$(( sectors - 1048576 / bs )) count=$(( 1048576 / bs )) status=none
done

# Whole images of the small LUNs (bootloaders, CDT/DDR, TZ, etc.).
for n in sdb sdc sdd sde sdf; do
    echo "-- whole LUN $n"
    dd if=/dev/$n of="$RAW/luns/$n.img" bs=4M status=none conv=fsync
done

# Every partition except userdata, named <kname>_<partlabel>.img.
for part in /sys/class/block/sd[a-f][0-9]*; do
    kname=${part##*/}
    label=$(grep -m1 '^PARTNAME=' "$part/uevent" | cut -d= -f2)
    [ "$label" = userdata ] && { echo "-- skip $kname userdata (live root)"; continue; }
    echo "-- $kname $label $(( $(cat $part/size) * 512 / 1048576 )) MiB"
    dd if=/dev/$kname of="$RAW/partitions/${kname}_${label}.img" bs=4M status=none conv=fsync
done

echo "== checksums"
( cd "$RAW" && find . -type f -name '*.img' -o -type f -name '*.bin' | sort | xargs sha256sum ) > "$RAW/SHA256SUMS"
# Second read of the source devices, to prove the copies match the hardware.
fail=0
while read -r sum file; do
    name=${file##*/}; name=${name%.img}
    case "$file" in
        ./partitions/*) src=/dev/${name%%_*} ;;
        ./luns/*) src=/dev/$name ;;
        *) continue ;;
    esac
    now=$(sha256sum "$src" | cut -d' ' -f1)
    [ "$now" = "$sum" ] || { echo "MISMATCH $file vs $src"; fail=1; }
done < "$RAW/SHA256SUMS"
echo "== source re-read verification: $([ $fail = 0 ] && echo OK || echo FAILED)"
sync
echo "== done $(date -Is)"
exit $fail
