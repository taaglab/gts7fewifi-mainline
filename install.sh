#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Install the userspace part on the tablet (Debian 13). Run as root:
#   ./install.sh DESKTOP_USER            install and enable
#   DESTDIR=/tmp/x ./install.sh USER     only copy, to inspect
# It does not partition, flash, or copy firmware. Existing files are saved
# under /var/backups/gts7fe-install.<time>/ first.
set -euo pipefail
repo=$(cd "$(dirname "$0")" && pwd)
user=${1:?usage: $0 DESKTOP_USER}
dest=${DESTDIR:-}
if [ -z "$dest" ]; then
    [ "$(id -u)" = 0 ] || { echo "run as root" >&2; exit 1; }
    grep -q samsung,gts7fewifi /proc/device-tree/compatible 2>/dev/null ||
        grep -qi 'SM-T733\|gts7fewifi' /proc/device-tree/model 2>/dev/null ||
        echo "WARNING: this does not look like an SM-T733 running this kernel" >&2
fi
uid=$(id -u "$user") home=$(getent passwd "$user" | cut -d: -f6)
backup=$dest/var/backups/gts7fe-install.$(date +%Y%m%d-%H%M%S)

put() { # source target
    if [ -e "$2" ]; then mkdir -p "$backup/$(dirname "${2#"$dest"}")"; cp -a "$2" "$backup${2#"$dest"}"; fi
    local mode=644
    case "${2#"$dest"}" in
        /usr/local/bin/*|/usr/local/sbin/*|/usr/local/libexec/*|/usr/local/lib/s7fe-*|\
        /usr/lib/systemd/system-sleep/*|/etc/systemd/user-generators/*|*/.local/bin/*) mode=755 ;;
    esac
    install -D -m "$mode" "$1" "$2"
    sed -i "s/@GTS7FE_USER@/$user/g; s/@GTS7FE_UID@/$uid/g" "$2"
}

cd "$repo/rootfs"
while read -r f; do
    case $f in
        etc/skel-user/*) put "$f" "$dest$home/${f#etc/skel-user/}"
            [ -n "$dest" ] || chown "$user:" "$dest$home/${f#etc/skel-user/}" ;;
        etc/gts7fe-gnss.conf|etc/s7fe-gnss.conf|etc/s7fe-sensors.conf|etc/default/gts7fe-regdom)
            [ -e "$dest/$f" ] || put "$f" "$dest/$f" ;;
        *) put "$f" "$dest/$f" ;;
    esac
done < <(find . -type f | sed 's|^\./||' | sort)

# Symbolic links are copied as links.
while read -r f; do
    case $f in etc/skel-user/*) target=$dest$home/${f#etc/skel-user/} ;; *) target=$dest/$f ;; esac
    mkdir -p "$(dirname "$target")"
    cp -P --remove-destination "$f" "$target"
done < <(find . -type l | sed 's|^\./||')

mkdir -p "$dest/usr/local/lib/s7fe-camera"
if command -v gcc >/dev/null; then
    gcc -O2 -shared -fPIC -o "$dest/usr/local/lib/s7fe-camera/libscam2.so" "$repo/camera/scam_helper.c"
else
    echo "NOTE: gcc not found; the SCAM camera app needs libscam2.so (camera/scam_helper.c)"
fi

[ -z "$dest" ] || { echo "copied to $dest; nothing enabled"; exit 0; }
systemctl daemon-reload
# Not enabled here: gts7fe-usbconsole (passwordless root on USB), gts7fe-sdcard and
# gts7fe-sdapps (need your own microSD set-up). Enable them yourself if wanted.
for unit in gts7fe-adsp.service gts7fe-audio-mic.service gts7fe-gnssd.service gts7fe-hexagonrpcd.service gts7fe-mglru.service gts7fe-penpark.service \
    gts7fe-power-profiles.service gts7fe-powerd.service gts7fe-sensord.service gts7fe-speakers.service \
    gts7fe-spen.service gts7fe-usb3-bus.service gts7fe-zram.service wifi-regdom.service gts7fe-smaps-gps.socket \
    gts7fe-chargectl.timer gts7fe-powerkey.timer; do
    systemctl enable "$unit" || echo "could not enable $unit"
done
udevadm control --reload
command -v dconf >/dev/null && dconf update || echo "NOTE: dconf not found; run 'dconf update' later so the /etc/dconf defaults (including the Power Mode extension) apply"
systemd-hwdb update
echo "Done. Set COUNTRY in /etc/default/gts7fe-regdom, then reboot."
