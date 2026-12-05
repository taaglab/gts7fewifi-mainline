# Mainline Linux on the Samsung Galaxy Tab S7 FE Wi-Fi (SM-T733, `gts7fewifi`)

Linux 7.3.5 with Debian 13 and GNOME on a Snapdragon 778G (SM7325) tablet.

> **Warning.** This can brick or erase your tablet. It was developed and tested on **one** SM-T733.
> Read [docs/INSTALL.md](docs/INSTALL.md) completely first. The charging service raises the USB input
> to 9 V, and the speaker code drives amplifiers that depend on protection firmware and your own
> unit's calibration. No warranty. SM-T730, T735 and T736B are untested.

> **Status of this repository.** It documents a working tablet. The files were collected from that
> tablet and its build machine, then cleaned up. A boot image builds from them, and its device tree is
> byte-identical to the one in use, but **no image built from this repository has been booted**, and
> `install.sh` has not been run on a tablet. The table below describes the original working system.

## How to get there

TWRP, then Anthony Karantonis's Debian 13 on the 5.4 kernel, then this mainline upgrade. See
[docs/INSTALL.md](docs/INSTALL.md). We recommend doing the upgrade together with Claude Code or Codex:
[docs/AI-ASSISTED-INSTALL.md](docs/AI-ASSISTED-INSTALL.md).

## What works (on the tested unit)

| Part | State |
|---|---|
| Display | Native Qualcomm DRM/MSM (`msm_dpu` + `ae94000.dsi` + `FT8203` BOE `TS124QDM` 1600×2560 60 Hz DSC 1.1 panel, 4 hardware planes) with Adreno 642L acceleration and `simple-framebuffer` fallback; auto-rotate |
| Brightness | Native DSI LP-mode 12-bit PWM backlight (`/sys/class/backlight/ae94000.dsi.0`) with WRCTRLD/CABC enabled, GNOME slider persistence, and calibrated ambient-light (ALS) adaptive brightness via `iio-sensor-proxy` |
| Touch, S Pen | Working (FT8203 userspace touch + Wacom W9021 S Pen). Single/double-tap touch-to-wake in Display Sleep; GNOME 48 stale pen hover worked around by `gts7fe-penpark` ([docs/SPEN-HOVER.md](docs/SPEN-HOVER.md)) |
| Wi-Fi, Bluetooth | Working (WCN6750). Configurable Bluetooth/USB/volume wake policies (`/etc/gts7fe-power/wake.json`) |
| Speakers, microphone | Working, 16-bit |
| Cameras | Rear 8 MP with autofocus, front 5 MP, via libcamera and the SCAM app |
| GPS, accelerometer, light sensor | Working |
| Charging | 9 V USB PD with Samsung's limits, configurable charge limits (70/80/85/90/100%) with hysteresis, `full-once` override, and SM5714 `ENQ4FET=0` external-power operation with charging inhibited |
| Sleep & Power | Six operating profiles (`ultra-low-power` through `extra-performance`), automatic policy + Adaptive Efficiency (`s7fe-power`), selectable `display` / `regular` / `deep` sleep states, true screen-off awake at ~0.64 W, and `s2idle` RTC-wake verified with 0 spurious wakes |
| USB-C | Device and host mode (hub, flash drive, keyboard, mouse, gamepad with rumble tested) |
| USB 3 | SuperSpeed (5 Gb/s) in both plug directions, device and host. See [docs/USB3.md](docs/USB3.md) for numbers, limits and untested cases |
| microSD, volume keys, CPU/L3 scaling | Working. Dynamic EPSS L3 scaling (1190-1517 MHz), high-res timers, ThinLTO, zstd zram + MGLRU, power profiles and `s7fe-game-boost`; see [docs/PERFORMANCE.md](docs/PERFORMANCE.md) |

Work in progress (not working yet): USB-C DisplayPort video out, kernel-level FT8203 touch driver with suspend-level gesture wake, and safe `qcom-rpmhpd` / NoC `sync_state()` DDR scaling (currently held by 4 consumers because global sync collapses DRAM bandwidth).

Not tested: USB Ethernet with a cable (the adapter's network chip is detected), long sleeps with
USB devices attached, multi-hour overnight battery drain.

## Layout

| Path | Contents |
|---|---|
| `kernel/patches/` | Patch series against linux-7.3.5, order in `series` |
| `kernel/dts/`, `kernel/config/` | Device tree and kernel config |
| `boot/` | `build.sh`, initramfs, uniLoader patch, image packer |
| `rootfs/`, `install.sh` | Services and configuration, laid out like `/` |
| `tools/` | Firmware, sensor and calibration extraction from **your own** tablet |
| `camera/` | SCAM helper source, PipeWire plugin patch, notes |
| `desktop-settings/` | Optional GNOME settings and changed system config |
| `tests/` | Offline tests for the charging and power services |

## Parts that may help other devices

| Part | Where |
|---|---|
| CS35L45/46 speaker protection | patch 0003 |
| Qualcomm q6asm/q6afe stop and re-prepare fixes | patches 0005, 0006 |
| GalaxyCore GC5035 sensor on 7.3 | patch 0001 |
| Wacom W9021 digitizer (read-only) | patch 0002 |
| GENI UART CTS and RX buffer changes | patch 0007 |
| Backlight over a boot-loader-initialised DSI link, without a display driver | patch 0015 |
| USB 3 plug orientation (PS5169 redriver) without an in-kernel Type-C port driver | patch 0016, `kernel/dts/usb3.dtsi` |
| SM7325 dynamic EPSS L3 cache scaling (`0x90` vote + `get_bw`) | patch 0017 |
| MSM DPU DSC width rounding & DSI short-vblank/clock fixes | patches 0018, 0019 |
| Native FocalTech FT8203 BOE TS124QDM 1600×2560 DSC panel driver & DT | patch 0020, `kernel/dts/display-panel.dtsi` |
| Energy management, 6 profiles, ALS adaptive brightness & selectable sleep/wake | [docs/PERFORMANCE.md](docs/PERFORMANCE.md), `rootfs/usr/local/sbin/gts7fe-power-profiles`, `rootfs/usr/local/sbin/gts7fe-powerd`, `rootfs/usr/local/sbin/gts7fe-powerkey`, `rootfs/usr/local/bin/s7fe-power`, `rootfs/usr/local/bin/s7fe-game-boost` |
| SM5714 USB PD, charging, charge limits/hysteresis & OTG from userspace | `rootfs/usr/local/sbin/gts7fe-chargectl` |
| GNOME 48 keeping a tablet pen's hover after it leaves range | `rootfs/usr/local/sbin/gts7fe-penpark` |
| Sensor-hub orientation through iio-sensor-proxy's D-Bus API | `rootfs/usr/local/lib/s7fe-sensors/` |
| GPS from the Qualcomm modem to GeoClue | `rootfs/usr/local/sbin/s7fe-gnssd` |

No proprietary firmware is included. Built with substantial help from Claude Code and OpenAI Codex.

Licence: GPL-2.0-only; device tree files BSD-3-Clause; recorded GPS start-up data and Samsung-derived camera colour matrices carry no licence from us. Exceptions are listed in [CREDITS.md](CREDITS.md).
