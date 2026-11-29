#!/bin/busybox sh
# SPDX-License-Identifier: GPL-2.0-only
# Mount the existing Debian filesystem directly, while protecting other slots.
PATH=/bin
export PATH
/bin/busybox --install -s /bin

mount -t devtmpfs devtmpfs /dev || exec sleep infinity

log() {
    echo "s7fe-diag: $*" > /dev/kmsg
    echo "$*" >> /run/report
}

fallback() {
    log "FALLBACK: $* -- staying in initramfs with the serial shell"
    while :; do
        if [ -c /dev/ttyGS0 ]; then
            stty -F /dev/ttyGS0 raw -echo 2>/dev/null
            timeout 5 sh -c 'cat /run/report > /dev/ttyGS0; echo "=== s7fe-diag shell ready ===" > /dev/ttyGS0'
            setsid sh -c 'exec sh -i < /dev/ttyGS0 > /dev/ttyGS0 2>&1'
        fi
        sleep 3
    done
}

log "init started (persistent Debian BOOT)"
mount -t proc proc /proc || log "proc mount failed"
mount -t sysfs sysfs /sys || log "sysfs mount failed"
log "SM-T733 diagnostic boot $(uname -r)"

# USB ACM gadget first, so the fallback shell is always reachable.
if mount -t configfs configfs /sys/kernel/config; then
    gadget=/sys/kernel/config/usb_gadget/s7fe_diag
    if mkdir -p "$gadget" && cd "$gadget"; then
        echo 0x1d6b > idVendor
        echo 0x0104 > idProduct
        mkdir -p strings/0x409 configs/c.1 functions/acm.usb0
        echo 'SM-T733 Linux diagnostics' > strings/0x409/product
        ln -s functions/acm.usb0 configs/c.1/acm.usb0
        if mkdir functions/ncm.usbnet &&
           echo 02:53:37:00:19:01 > functions/ncm.usbnet/dev_addr &&
           echo 02:53:37:00:19:02 > functions/ncm.usbnet/host_addr &&
           ln -s functions/ncm.usbnet configs/c.1/ncm.usbnet; then
            log "USB NCM available alongside ACM"
        else
            log "USB NCM setup failed; retaining ACM"
        fi
        bound=
        for i in $(seq 1 20); do
            for udc in /sys/class/udc/*; do
                [ -e "$udc" ] || continue
                if echo "${udc##*/}" > UDC; then
                    bound=${udc##*/}
                    break 2
                fi
            done
            sleep 1
        done
        log "gadget UDC: ${bound:-none after 20 s}"
        cd /
        # v9: keep the USB controller out of runtime suspend. dwc3 autosuspends
        # after 5 s, and an idle/suspended link then never answers the host again.
        if [ -n "$bound" ]; then
            udcdev=$(readlink -f "/sys/class/udc/$bound/device" 2>/dev/null)
            for d in "$udcdev" "${udcdev%/*}"; do
                [ -w "$d/power/control" ] || continue
                echo on > "$d/power/control" &&
                    log "runtime PM forbidden: ${d##*/} ($(cat "$d/power/runtime_status"))"
            done
        fi
    fi
else
    log "configfs mount failed"
fi

# Find userdata.
root_device=
for i in $(seq 1 20); do
    for uevent in /sys/class/block/*/uevent; do
        [ -f "$uevent" ] || continue
        grep -qx 'PARTNAME=userdata' "$uevent" || continue
        name=$(sed -n 's/^DEVNAME=//p' "$uevent")
        [ -b "/dev/$name" ] || continue
        if [ -n "$root_device" ]; then
            fallback "multiple userdata partitions"
        fi
        root_device="/dev/$name"
    done
    [ -z "$root_device" ] || break
    sleep 1
done
[ -n "$root_device" ] || fallback "userdata not found after 20 s"
log "userdata: $root_device"

root_name=${root_device##*/}
root_disk=$(readlink -f "/sys/class/block/$root_name")
root_disk=${root_disk%/*}
root_disk=${root_disk##*/}
case "$root_disk" in
    sd[a-z]) ;;
    *) fallback "userdata is not on expected UFS disk" ;;
esac

# protected24: merged root. Join userdata + super + prism + cache (in that order,
# userdata first so the existing ext4 keeps offset 0) into dm "s7fe-root".
# Each member is found by its unique GPT partition name on the same disk; the
# PARTUUIDs are not unique on this tablet (prism shares keyrefuge's), so they
# are never used. Creating the mapping writes nothing. If it cannot be built,
# boot userdata alone (works until the filesystem has been grown into it).
merge_parts=
merge_devs=
# OFF by default. build.sh adds /merge-root only when MERGE_ROOT lists partitions;
# joining and then growing the filesystem destroys Android's super partition.
merge_labels=
[ -f /merge-root ] && merge_labels=$(cat /merge-root)
for label in $merge_labels; do
    found=
    for uevent in /sys/block/$root_disk/$root_disk*/uevent; do
        grep -qx "PARTNAME=$label" "$uevent" || continue
        [ -z "$found" ] || { found=dup; break; }
        found=$(sed -n 's/^DEVNAME=//p' "$uevent")
    done
    case "$found" in
        ""|dup) log "merged root: partition '$label' ${found:-missing}"; merge_parts=; break ;;
    esac
    merge_parts="$merge_parts $found"
    merge_devs="$merge_devs /dev/$found"
done
merge_parts=${merge_parts# }
case "$merge_parts" in
    "$root_name "*) ;;
    *) [ -z "$merge_parts" ] || log "merged root: userdata is not first"; merge_parts= ;;
esac
if [ -n "$merge_parts" ] && /s7fe-dmlinear s7fe-root $merge_devs > /run/dmlinear.log 2>&1; then
    while read -r line; do log "$line"; done < /run/dmlinear.log
    dm=
    for d in /sys/block/dm-*; do
        [ "$(cat "$d/dm/name" 2>/dev/null)" = s7fe-root ] && dm=${d##*/}
    done
    want=0
    for p in $merge_parts; do want=$((want + $(cat /sys/class/block/$p/size))); done
    if [ -n "$dm" ] && [ "$(cat /sys/block/$dm/size)" = "$want" ] &&
       [ "$(ls /sys/block/$dm/slaves | sort | tr '\n' ' ')" = "$(echo $merge_parts | tr ' ' '\n' | sort | tr '\n' ' ')" ]; then
        for i in $(seq 1 10); do [ -b "/dev/$dm" ] && break; sleep 1; done
        [ -b "/dev/$dm" ] || fallback "merged root: /dev/$dm node missing"
        root_device=/dev/$dm
        log "merged root: $root_device = $merge_parts ($want sectors)"
    else
        fallback "merged root: $dm does not match $merge_parts ($want sectors)"
    fi
else
    while read -r line; do log "$line"; done < /run/dmlinear.log 2>/dev/null
    log "merged root not assembled; booting userdata alone"
    merge_parts=
fi

for b in /sys/class/block/sd* /sys/class/block/mmcblk*; do
    [ -e "$b" ] || continue
    name=${b##*/}
    [ -b "/dev/$name" ] || continue
    case "$name" in "$root_name"|"$root_disk") continue ;; esac
    case " $merge_parts " in *" $name "*) continue ;; esac
    blockdev --setro "/dev/$name" || fallback "setro failed on $name"
    [ "$(cat "$b/ro")" = 1 ] || fallback "$name remained writable"
done

# protected24: check the root filesystem before every mount (the 7.3.5 boot
# never did, and it accumulated bitmap checksum errors). Preen first; if preen
# cannot fix it, repair with -fy (no keyboard here, and a backup exists on the
# SD card). Anything worse stays in the rescue shell without mounting.
mkdir -p /etc
printf '[options]\n\tbroken_system_clock = 1\n' > /etc/e2fsck.conf
log "fsck: e2fsck -p $root_device"
/e2fsck.static -p "$root_device" > /run/fsck.log 2>&1
rc=$?
if [ $((rc & 4)) -ne 0 ]; then
    log "fsck: preen stopped (rc=$rc); running e2fsck -fy"
    /e2fsck.static -fy "$root_device" >> /run/fsck.log 2>&1
    rc=$?
fi
tail -n 15 /run/fsck.log | while read -r line; do log "fsck: $line"; done
log "fsck: rc=$rc"
[ "$rc" -lt 4 ] || fallback "root filesystem check failed (rc=$rc); see /run/fsck.log"

R=/newroot
mkdir -p "$R"
mount -t ext4 -o ro,noload "$root_device" "$R" ||
    fallback "read-only identification mount failed"
if [ "$(cat "$R/etc/s7fe-release" 2>/dev/null)" != twrp-alpha1 ] ||
   [ ! -x "$R/lib/systemd/systemd" ]; then
    fallback "Debian root markers missing"
fi
umount "$R" || fallback "could not unmount identification mount"
mount -t ext4 -o rw "$root_device" "$R" || fallback "writable root mount failed"
mount -t tmpfs -o mode=0755,nosuid,nodev tmpfs "$R/run" ||
    fallback "could not mount runtime tmpfs"

# Early generator masks outrank on-disk units. Keep the saved 5.4 setup intact.
mkdir -p "$R/run/systemd/system-generators" || fallback "generator directory failed"
cat > "$R/run/systemd/system-generators/s7fe-persistent-boot" <<'EOF'
#!/bin/sh
set -eu
early=$2
mask() {
    for unit do
        ln -sfn /dev/null "$early/$unit"
    done
}
for dir in /etc/systemd/system /usr/lib/systemd/system; do
    for file in "$dir"/s7fe-*.service "$dir"/s7fe-*.socket "$dir"/s7fe-*.timer "$dir"/s7fe-*.path; do
        [ -e "$file" ] || [ -L "$file" ] || continue
        mask "${file##*/}"
    done
done
mask smaps-gps.service smaps-gps.socket rmtfs.service tqftpserv.service \
     gdm.service gdm3.service display-manager.service \
     swapfile.swap 'swapfile\x2dextra.swap' ModemManager.service systemd-pstore.service
EOF
chmod 0755 "$R/run/systemd/system-generators/s7fe-persistent-boot" ||
    fallback "generator permissions failed"
sh /s7fe-v16/install.sh "$R" || fallback "7.3.5 runtime units could not be installed"
log "installed USB SSH, Adreno, touchscreen and native GNOME startup"

# Heartbeat into kmsg (reaches pstore and, from v10, the screen console):
# uptime, USB controller state, dwc3 IRQ counts and link state, hottest zone.
cat > "$R/run/s7fe-diag-heartbeat.sh" <<'EOF'
#!/bin/sh
u=/sys/class/udc/a600000.usb
while :; do
    d=$(readlink -f $u/device)
    irq=$(grep -E 'dwc3|hs_phy|ss_phy|pwr_event' /proc/interrupts |
          awk '{s=0; for (i=2; i<=NF; i++) { if ($i ~ /^[0-9]+$/) s+=$i; else break }; printf "%s:%d ", $NF, s}')
    link=$(cat /sys/kernel/debug/usb/a600000.usb/link_state 2>/dev/null)
    t=$(cat /sys/class/thermal/thermal_zone*/temp 2>/dev/null | sort -n | tail -1)
    freq=""
    for policy in 0 6; do
        f=/sys/devices/system/cpu/cpufreq/policy$policy
        cur=$(cat "$f/scaling_cur_freq" 2>/dev/null)
        max=$(cat "$f/scaling_max_freq" 2>/dev/null)
        freq="${freq}policy${policy}:${cur:-?}/${max:-?}kHz "
    done
    echo "s7fe-diag: heartbeat up=$(cut -d' ' -f1 /proc/uptime) udc=$(cat $u/state 2>/dev/null) rpm=$(cat $d/power/runtime_status 2>/dev/null)/$(cat $d/power/control 2>/dev/null) link=${link:-?} irq=[${irq% }] tmax=$(( ${t:-0} / 1000 ))C cpufreq=[${freq% }] load=$(cut -d' ' -f1-3 /proc/loadavg)" > /dev/kmsg
    sleep 5
done
EOF
chmod 0755 "$R/run/s7fe-diag-heartbeat.sh"
cat > "$R/run/systemd/system/s7fe-diag-heartbeat.service" <<'EOF'
[Unit]
Description=s7fe diagnostic heartbeat
DefaultDependencies=no
After=systemd-journald.service

[Service]
Type=simple
ExecStart=/bin/sh /run/s7fe-diag-heartbeat.sh

[Install]
WantedBy=sysinit.target
EOF
mkdir -p "$R/run/systemd/system/sysinit.target.wants"
ln -sf ../s7fe-diag-heartbeat.service "$R/run/systemd/system/sysinit.target.wants/s7fe-diag-heartbeat.service"

# OFF by default (build.sh DEBUG_CONSOLE=1): anyone with a USB cable gets root.
if [ -f /debug-console ]; then
# Root autologin on the USB serial gadget (RAM only, reachable over the cable only).
mkdir -p "$R/run/systemd/system/getty.target.wants" \
         "$R/run/systemd/system/serial-getty@ttyGS0.service.d"
ln -sf /lib/systemd/system/serial-getty@.service \
    "$R/run/systemd/system/getty.target.wants/serial-getty@ttyGS0.service"
cat > "$R/run/systemd/system/serial-getty@ttyGS0.service.d/s7fe-autologin.conf" <<'EOF'
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin root --noclear --keep-baud 115200,57600,38400,9600 %I $TERM
EOF
fi

cat > "$R/run/s7fe-persistent-boot" <<EOF
kernel=$(uname -r)
root=$root_device (ext4,rw)
startup=/run (regenerated each boot)
EOF
cp /run/report "$R/run/s7fe-persistent-boot.report" 2>/dev/null
cp /run/fsck.log /run/dmlinear.log "$R/run/" 2>/dev/null

if [ -f /debug-console ]; then
# v11 HOLD: stay in the initramfs with a root shell on the USB gadget until
# /run/s7fe-go exists (touch it from that shell) or 60 s pass. This shows
# whether USB works under this kernel before Debian starts, and lets the
# switch happen at a known moment.
log "HOLD: initramfs shell on ttyGS0; touch /run/s7fe-go to start Debian (auto after 8 s)"
(
    while [ ! -e /run/s7fe-go ]; do
        if [ -c /dev/ttyGS0 ]; then
            stty -F /dev/ttyGS0 raw -echo 2>/dev/null
            setsid sh -c 'echo $$ > /run/s7fe-hold-shell.pid; exec sh -i < /dev/ttyGS0 > /dev/ttyGS0 2>&1'
        fi
        sleep 1
    done
) &
holder=$!
i=0
while [ ! -e /run/s7fe-go ] && [ "$i" -lt 8 ]; do
    sleep 1
    i=$((i + 1))
done
touch /run/s7fe-go
kill "$holder" 2>/dev/null
[ -f /run/s7fe-hold-shell.pid ] && kill "$(cat /run/s7fe-hold-shell.pid)" 2>/dev/null
sleep 1
log "HOLD released after ${i}s; udc=$(cat /sys/class/udc/*/state 2>/dev/null)"
fi

# Mask the unsupported legacy camera bridge only in this boot's user managers.
mkdir -p "$R/run/systemd/user-generators"
cat > "$R/run/systemd/user-generators/s7fe-mainline-user" <<'EOF'
#!/bin/sh
set -eu
ln -sfn /dev/null "$2/s7fe-camera-bridge.service"
EOF
chmod 0755 "$R/run/systemd/user-generators/s7fe-mainline-user"

# Private hybrid loader exists only for this candidate boot.
cp /s7fe-bluetooth-mainline "$R/run/s7fe-bluetooth-mainline"
chmod 0755 "$R/run/s7fe-bluetooth-mainline"
mkdir -p "$R/run/systemd/system/multi-user.target.wants"
cat > "$R/run/systemd/system/s7fe-hybrid-bluetooth.service" <<'EOF'
[Unit]
Description=SM-T733 Samsung Bluetooth loader on mainline
After=systemd-udev-trigger.service
Before=bluetooth.service
ConditionPathExists=/dev/ttyHS0
ConditionPathExists=/dev/btpower
[Service]
Type=notify
NotifyAccess=main
ExecStartPre=/usr/sbin/rfkill unblock bluetooth
ExecStart=/usr/bin/python3 /run/s7fe-bluetooth-mainline
TimeoutStartSec=50
Restart=no
EOF
ln -sf ../s7fe-hybrid-bluetooth.service "$R/run/systemd/system/multi-user.target.wants/s7fe-hybrid-bluetooth.service"

log "switching root to Debian (systemd)"
mount --move /dev "$R/dev" || fallback "move /dev failed"
mount --move /proc "$R/proc"
mount --move /sys "$R/sys"
exec switch_root "$R" /lib/systemd/systemd
