# Install and recovery

These steps are assembled from the work on one tablet. **They have not been followed start to
finish on a second tablet.** Treat them as a guide for experienced users.

## The route that was taken

Stock Android -> TWRP -> Debian 13 on Samsung's 5.4 kernel -> mainline 7.3.5. This repository covers
only the last step. Do the earlier steps first and check that the 5.4 system works.

| Step | What | From |
|---|---|---|
| 1 | TWRP recovery | Bush-cat, https://github.com/Bush-cat/android_device_samsung_gts7fewifi-twrp/releases (3.7.1_12-2 was used) |
| 2 | Native Debian 13, 5.4 kernel | Anthony Karantonis, https://www.karantonisa.com/tablet.html (**Alpha 1** of 2026-10-07 was used) |
| 3 | Optional fixes for the 5.4 system | the author's 5.4 add-on packages |
| 4 | Mainline kernel and userspace | this repository |

A newer **Alpha 2** of the Debian release (2026-11-18) exists. This work was **not** developed or
tested on it. Follow Anthony's own instructions for steps 1 and 2.

## Before you start

- An unlocked SM-T733. Unlocking erases the tablet.
- The 5.4 Debian system from step 2. The initramfs expects its root partition label and
  `/etc/s7fe-release` (the value is checked in `boot/initramfs/init.sh`; another release needs that
  line reviewed).
- A computer with `samloader` or Odin, and you have **already proven** you can restore your
  boot and recovery images through Download Mode.
- Help from a coding assistant is recommended: see [AI-ASSISTED-INSTALL.md](AI-ASSISTED-INSTALL.md).

## 1. Back up

Image every partition except `userdata`, especially `efs`, `sec_efs`, `persist`, `boot`,
`recovery`, `vbmeta`, `dtbo`, and keep a copy off the tablet. See `tools/s7fe-backup-*.sh`.
Never write `xbl`, `abl`, `tz` or similar: Samsung's anti-rollback can hard-brick the device.

## 2. Collect your own firmware (before touching Android partitions)

    tools/extract-firmware.py --out firmware apnhlos=DIR modem=DIR dsp=DIR vendor=DIR odm=DIR
    sudo tools/setup-sensors.sh VENDOR_DIR PERSIST_DIR
    sudo tools/prepare-speaker-calibration.py

Copy `firmware/` into `/usr/lib/firmware/` on the tablet. The speaker driver accepts only the
exact Cirrus firmware that was tested; with another Samsung firmware version the speakers stay off.

## 3. Build the boot image

See the header of `boot/build.sh` for tools and variables. The image contains firmware from your
tablet, so do not share it.

## 4. Install the userspace

Packages (use `--no-install-recommends`; installing `hexagonrpcd` with recommends pulled in
packages that could write to partitions): `hexagonrpcd wireless-regdb i2c-tools geoclue-2.0
libdbus-1-dev`, plus libcamera 0.7 from trixie-backports (`libcamera-tools libcamera-ipa
libspa-0.2-libcamera python3-libcamera`). PipeWire stayed at 1.4.2; the libcamera plugin was rebuilt
with `camera/pipewire-1.4.2-libcamera-0.7.patch`. See `tools/packages-on-tablet.txt`.

    sudo ./install.sh YOUR_USER

Set your country in `/etc/default/gts7fe-regdom`.

## 5. Flash and test

Write **only** `boot`, after checking the partition label, size and current checksum, and read it
back. Keep a known-good boot image ready.

## Recovery

Enter Download Mode and restore your saved `boot` (or `recovery`) image with `samloader` or Odin.

## Joining partitions into one root (optional, destructive)

By default only `userdata` is used. `MERGE_ROOT="userdata ..."` joins more partitions; growing the
filesystem afterwards cannot be undone and destroys Android.

**Do not include `prism` unless you know why.** Samsung's boot loader still verifies it. On the
tested unit, overwriting its verification data sent the tablet to Download Mode; two filesystem
blocks now have to be held by an immutable file. The block numbers are specific to that unit and
no tool for this is included. The tested layout was `userdata super prism cache`; a layout without
`prism` is **untested**.

## Debug console

`DEBUG_CONSOLE=1` (build) or `gts7fe-usbconsole.service` gives a root shell, without a password,
to anyone who plugs in a USB cable. Both are off by default. If the boot itself fails (root not
found or not repairable), the initramfs still stays in a root shell on USB so you can recover.
