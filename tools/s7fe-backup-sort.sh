#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Build a sorted, browsable tree from the raw partition images (run after
# s7fe-backup-raw.sh). Reads only the image files; the tablet's internal
# storage is not touched. Usage: sudo ./s7fe-backup-sort.sh <backup folder>
set -uo pipefail
DEST=${1:?destination folder}
RAW=$DEST/raw/partitions
S=$DEST/sorted
mkdir -p "$S"/{1-firmware,2-device-unique,3-android-userspace/images,4-boot-reference}
exec > >(tee -a "$DEST/sort-backup.log") 2>&1
echo "== start $(date -Is)"
img() { ls "$RAW"/sd[a-f][0-9]*_"$1".img 2>/dev/null | grep -E "/sd[a-f][0-9]+_$1\.img$" | head -1; }
rdump() { # rdump <ext4 image> <dest dir>: copy a whole ext4 filesystem out without mounting
    mkdir -p "$2"; debugfs -R "rdump / $2" "$1" >/dev/null 2>>"$S/debugfs-warnings.txt" \
        && echo "   $(du -sh "$2" | cut -f1) from ${1##*/}"
}
vfat_copy() { # vfat_copy <image> <dest dir>: read-only loop mount of the image FILE
    local m; m=$(mktemp -d /run/s7fe-sort.XXXX)
    mount -o ro,loop "$1" "$m" && { mkdir -p "$2"; cp -a "$m"/. "$2"/; umount "$m"; \
        echo "   $(du -sh "$2" | cut -f1) from ${1##*/}"; }
    rmdir "$m"
}

echo "-- 1. firmware (needed by any kernel on this model)"
vfat_copy "$(img apnhlos)" "$S/1-firmware/apnhlos"     # ADSP, CDSP, WPSS, Venus, GPU zap, IPA...
vfat_copy "$(img modem)"   "$S/1-firmware/modem"       # modem / GNSS firmware
rdump "$(img dsp)"         "$S/1-firmware/dsp"         # ADSP/CDSP userspace libs (fastrpc, sensors)

echo "-- carve Android logical partitions out of super"
SUPER=$(img super)
python3 -I /usr/local/lib/s7fe-camera/lp_extents.py "$SUPER" | while read -r name off size; do
    dd if="$SUPER" of="$S/3-android-userspace/images/$name.img" bs=1M \
       iflag=skip_bytes,count_bytes skip="$off" count="$size" status=none
    echo "   $name.img $((size / 1048576)) MiB"
done
I=$S/3-android-userspace/images
echo "-- 3. Android vendor/odm/product file trees (system kept as image only)"
rdump "$I/vendor.img"  "$S/3-android-userspace/vendor"
rdump "$I/odm.img"     "$S/3-android-userspace/odm"
rdump "$I/product.img" "$S/3-android-userspace/product"
# Convenience copies of the parts most likely needed on mainline.
V=$S/3-android-userspace/vendor
mkdir -p "$S/1-firmware/vendor-firmware" "$S/1-firmware/audio-config"
cp -a "$V/firmware/." "$S/1-firmware/vendor-firmware/" 2>/dev/null
cp -a "$V"/etc/acdbdata "$V"/etc/audio* "$V"/etc/mixer_paths* "$V"/etc/*cs35l45* \
      "$S/1-firmware/audio-config/" 2>/dev/null
find "$V" -iname '*cs35l4*' -o -iname '*.wmfw' -o -iname 'bdwlan*' -o -iname 'regdb*' \
     -o -iname '*sensors*registry*' -o -iname '*.tlv' -o -iname 'msnv*' 2>/dev/null \
     > "$S/1-firmware/interesting-vendor-files.txt"

echo "-- 2. device-unique data (MACs, calibration, keys): NEVER put in a shared image"
rdump "$(img persist)" "$S/2-device-unique/persist"
rdump "$(img efs)"     "$S/2-device-unique/efs"
rdump "$(img sec_efs)" "$S/2-device-unique/sec_efs"
cp "$(img param)" "$(img modemst1)" "$(img modemst2)" "$(img fsg)" "$(img fsc)" \
   "$S/2-device-unique/" 2>/dev/null

echo "-- 4. boot reference: split DTBs/DTBOs, headers, command lines"
python3 -I - "$RAW" "$S/4-boot-reference" <<'EOF'
import struct, sys, glob, os
raw, out = sys.argv[1], sys.argv[2]
def part(label):  # exact label match: '*_boot.img' would also match vendor_boot
    hits = [f for f in glob.glob(f'{raw}/*.img') if os.path.basename(f).split('_', 1)[1] == label + '.img']
    assert len(hits) == 1, (label, hits)
    return hits[0]
def split_fdts(blob, prefix):
    n, i = 0, blob.find(b'\xd0\x0d\xfe\xed')
    while i >= 0:
        size = struct.unpack('>I', blob[i+4:i+8])[0]
        if 0 < size <= len(blob) - i:
            open(f'{out}/{prefix}-{n:02d}.dtb', 'wb').write(blob[i:i+size]); n += 1
            i = blob.find(b'\xd0\x0d\xfe\xed', i + size)
        else:
            i = blob.find(b'\xd0\x0d\xfe\xed', i + 4)
    return n
for name in ('boot', 'recovery'):
    d = open(part(name), 'rb').read()
    ks, ka, rs, ra, ss, sa, ta, ps, hv, osv = struct.unpack('<10I', d[8:48])
    cmd = d[64:576].split(b'\0')[0] + d[608:1632].split(b'\0')[0]
    dtbs = struct.unpack('<I', d[1648:1652])[0]
    pg = lambda x: (x + ps - 1) // ps * ps
    roff = struct.unpack('<I', d[1632:1636])[0]
    dtb_off = ps + pg(ks) + pg(rs) + pg(ss) + pg(roff)
    open(f'{out}/{name}-kernel.bin', 'wb').write(d[ps:ps+ks])
    open(f'{out}/{name}-ramdisk.gz', 'wb').write(d[ps+pg(ks):ps+pg(ks)+rs])
    n = split_fdts(d[dtb_off:dtb_off+dtbs], f'{name}-dtb')
    with open(f'{out}/{name}-header.txt', 'w') as f:
        f.write(f'header_version={hv} pagesize={ps} kernel={ks} ramdisk={rs} dtb={dtbs} '
                f'kernel_addr={ka:#x} ramdisk_addr={ra:#x} tags_addr={ta:#x} os_version={osv:#x}\n'
                f'cmdline={cmd.decode(errors="replace")}\ndtbs_split={n}\n')
    print(f'   {name}: {n} DTBs')
for name in ('dtbo', 'vendor_boot'):
    d = open(part(name), 'rb').read()
    print(f'   {name}: {split_fdts(d, name)} device trees')
EOF
cp "$DEST/live-state/live-merged.dtb" "$S/4-boot-reference/" 2>/dev/null

echo "== checksums"
( cd "$S" && find . -type f | sort | xargs -d '\n' sha256sum ) > "$S/SHA256SUMS"
echo "== done $(date -Is)  $(du -sh "$S" | cut -f1)"
