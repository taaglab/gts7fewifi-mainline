#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Build the SM-T733 BOOT image from a stock kernel tarball and this repository.
# It only writes files under $WORK. It never touches a tablet.
#
# Host tools: clang/lld/llvm 18, aarch64-linux-gnu binutils and gcc (with static
# libc), make, gcc, flex, bison, bc, libssl-dev, libelf-dev, python3, cpio, openssl.
#
# Required environment:
#   LINUX_TARBALL  linux-7.3.5.tar.xz from kernel.org
#   UNILOADER_GIT  clone (or URL) of https://github.com/ivoszbg/uniLoader
#   FIRMWARE       directory made by tools/extract-firmware.py from YOUR tablet
#   STOCK_BOOT     a boot image of YOUR tablet that currently boots (its header,
#                  outer ramdisk and DTBs are reused)
#   BUSYBOX        static aarch64 busybox
#   E2FSCK         static aarch64 e2fsck
#   AVBTOOL        AOSP avbtool.py
#   AVB_KEY        your own RSA-4096 key (openssl genrsa -out key.pem 4096)
# Optional:
#   WORK=./build   JOBS=$(nproc)   GTS7FE_USER=tablet
#   MERGE_ROOT="userdata super cache"  join these partitions into one root, userdata
#                  first. DESTROYS Android once the filesystem is grown. Off by
#                  default. DANGER: do not list "prism" (see docs/INSTALL.md).
#   DEBUG_CONSOLE=1  passwordless root shell on the USB serial port. Off by default.
set -euo pipefail
repo=$(cd "$(dirname "$0")/.." && pwd)
: "${LINUX_TARBALL:?}" "${UNILOADER_GIT:?}" "${FIRMWARE:?}" "${STOCK_BOOT:?}"
: "${BUSYBOX:?}" "${E2FSCK:?}" "${AVBTOOL:?}" "${AVB_KEY:?}"
WORK=$(mkdir -p "${WORK:-build}" && cd "${WORK:-build}" && pwd)
JOBS=${JOBS:-$(nproc)}
GTS7FE_USER=${GTS7FE_USER:-tablet}
[[ $GTS7FE_USER =~ ^[a-z_][a-z0-9_-]*$ ]] || { echo "bad GTS7FE_USER" >&2; exit 1; }
src=$WORK/linux-7.3.5 kout=$WORK/kernel loader=$WORK/uniloader out=$WORK/out
[ -d /usr/lib/llvm-18/bin ] && PATH=/usr/lib/llvm-18/bin:$PATH
mkdir -p "$out"

echo "== kernel sources"
if [ ! -f "$src/.gts7fe-patched" ]; then
    rm -rf "$src"
    tar -xf "$LINUX_TARBALL" -C "$WORK"
    while read -r p; do patch -p1 -s --fuzz=0 -d "$src" -i "$repo/kernel/patches/$p"; done < "$repo/kernel/patches/series"
    touch "$src/.gts7fe-patched"
fi
echo "== kernel"
mkdir -p "$kout"
cp "$repo/kernel/config/gts7fewifi-full.config" "$kout/.config"
make -C "$src" O="$kout" ARCH=arm64 LLVM=1 olddefconfig >/dev/null
make -C "$src" O="$kout" ARCH=arm64 LLVM=1 -j"$JOBS" Image > "$out/kernel-build.log" 2>&1
release=$(cat "$kout/include/config/kernel.release")
case $release in 7.3.5-gts7fe*) ;; *) echo "unexpected release $release" >&2; exit 1 ;; esac

echo "== device tree"
gcc -E -nostdinc -I "$src/include" -I "$src/arch/arm64/boot/dts/qcom" -I "$repo/kernel/dts" \
    -undef -D__DTS__ -x assembler-with-cpp "$repo/kernel/dts/board.dts" -o "$out/payload.dts"
printf '&{/chosen} {\n bootargs = "%s";\n s7fe,uniloader-handoff = "SM-T733 uniLoader private device tree";\n};\n' \
    "$(cat "$repo/boot/bootargs.txt")" >> "$out/payload.dts"
"$kout/scripts/dtc/dtc" -q -I dts -O dtb -o "$out/payload.dtb" "$out/payload.dts"

echo "== initramfs"
root=$(mktemp -d "$WORK/initramfs.XXXXXX")
trap 'rm -rf -- "$root"' EXIT
mkdir -p "$root/bin" "$root"/{dev,proc,sys,root,run} "$root/s7fe-v16" "$root/lib/firmware/ath11k/WCN6750/hw1.0"
install -m 755 "$BUSYBOX" "$root/bin/busybox"
install -m 755 "$E2FSCK" "$root/e2fsck.static"
aarch64-linux-gnu-gcc -static -O2 -Wall -o "$root/s7fe-dmlinear" "$repo/boot/initramfs/s7fe-dmlinear.c"
install -m 755 "$repo/boot/initramfs/init.sh" "$root/init"
install -m 755 "$repo/boot/initramfs/s7fe-bluetooth-mainline" "$root/s7fe-bluetooth-mainline"
cp "$repo"/boot/initramfs/ram-overlay/* "$root/s7fe-v16/"
sed -i "s/@GTS7FE_USER@/$GTS7FE_USER/g" "$root"/s7fe-v16/*.service
install -m 644 "$FIRMWARE/tsp_focaltech/ft8203_gts7xllite.bin" "$root/s7fe-v16/ft8203.bin"
# Wi-Fi firmware is needed before Debian's root is mounted.
install -m 644 "$FIRMWARE"/wpss.mdt "$FIRMWARE"/wpss.b0[0-7] "$root/lib/firmware/"
install -m 644 "$FIRMWARE/qca6750/bdwlan.elf" "$root/lib/firmware/ath11k/WCN6750/hw1.0/board.bin"
install -m 644 "$FIRMWARE/qca6750/regdb.bin" "$root/lib/firmware/ath11k/WCN6750/hw1.0/regdb.bin"
if [ -n "${MERGE_ROOT:-}" ]; then
    case $MERGE_ROOT in "userdata "*) echo "$MERGE_ROOT" > "$root/merge-root" ;; *) echo "MERGE_ROOT must start with userdata" >&2; exit 1 ;; esac
fi
if [ "${DEBUG_CONSOLE:-0}" = 1 ]; then touch "$root/debug-console"; fi
(cd "$root" && find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --quiet --owner 0:0 | gzip -n) > "$out/initramfs.cpio.gz"

echo "== uniLoader"
rm -rf "$loader"
git clone -q "$UNILOADER_GIT" "$loader"
git -C "$loader" checkout -q a3933a2
patch -p1 -s -d "$loader" -i "$repo/boot/uniloader/0001-add-samsung-gts7fewifi.patch"
# Keep loader, kernel and initramfs above the range Samsung's ABL loads into.
# With ThinLTO, perf and tracing enabled the kernel Image is ~30 MB, so place
# the kernel at 0xa8000000 and initramfs at 0xaa000000 (all below 0xaf000000).
sed -i -e 's/0xa1000000/0xa4000000/' -e 's/0xa2000000/0xa8000000/' -e 's/0xa3000000/0xaa000000/' \
    "$loader/configs/gts7fewifi_defconfig"
make -C "$loader" ARCH=aarch64 LLVM=1 gts7fewifi_defconfig >/dev/null
for want in TEXT_BASE=0xa4000000 PAYLOAD_ENTRY=0xa8000000 RAMDISK_ENTRY=0xaa000000; do
    grep -qx "CONFIG_$want" "$loader/.config" || { echo "uniLoader address $want not set" >&2; exit 1; }
done
mkdir -p "$loader/blob"
cp "$kout/arch/arm64/boot/Image" "$loader/blob/Image"
cp "$out/payload.dtb" "$loader/blob/dtb"
cp "$out/initramfs.cpio.gz" "$loader/blob/ramdisk"
make -C "$loader" ARCH=aarch64 LLVM=1 LD="$(command -v aarch64-linux-gnu-ld)" -j"$JOBS" > "$out/uniloader-build.log" 2>&1

echo "== boot image"
python3 "$repo/boot/pack-boot.py" "$STOCK_BOOT" "$loader/uniLoader" "$loader/blob" "$out/boot.img"
size=$(stat -c %s "$STOCK_BOOT")
python3 "$AVBTOOL" add_hash_footer --image "$out/boot.img" --partition_name boot \
    --partition_size "$size" --algorithm SHA256_RSA4096 --key "$AVB_KEY"
python3 "$AVBTOOL" verify_image --image "$out/boot.img" --key "$AVB_KEY" >/dev/null
(cd "$out" && sha256sum boot.img > SHA256SUMS)
echo "built $out/boot.img ($release). It contains firmware from your tablet: do not redistribute it."
echo "Nothing was flashed. Read docs/INSTALL.md first."
