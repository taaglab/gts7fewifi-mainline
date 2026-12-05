# Changelog

## 2026-12-05 (later) — Quick Settings power modes and FurMark investigation

- **`s7fe-power-modes@s7fe.local` GNOME Shell extension:** extends the stock Quick Settings "Power
  Mode" tile to Automatic plus the six profiles, with live state, auto/manual indicators and icons. It
  only calls `org.s7fe.PowerManager`; standard power-profiles-daemon API unchanged. See
  `docs/POWER-MANAGEMENT.md`. Tested on one SM-T733, GNOME Shell 48.7.
- **FurMark findings (`docs/PERFORMANCE.md`):** ~7 FPS at 1280x800 is the workload (fixed ~100 ms
  per-frame geometry cost), not a regression; the legacy GLX readback shim cost ~30% on mainline and is
  now 5.4-only. FurMark Vulkan faults the GPU (unresolved).
- **Limitations:** extension reboot persistence and finger-tap selection are unverified. Future work: native
  touchscreen, hardware gesture wake, more refresh rates, dynamic DDR scaling, further standby optimization.

## 2026-12-05 — Native DRM/MSM Display & Phase Four Energy Management

### Kernel & Device Tree
- **Native Qualcomm DRM/MSM display pipeline:** Enabled `msm_dpu`, `ae94000.dsi`, `ae94400.phy`, `dispcc`, `CONFIG_REGULATOR_QCOM_REFGEN=y`, and native FocalTech `FT8203` BOE `TS124QDM` 1600×2560 @ 60 Hz DSC 1.1 panel driver (`patches/0018..0020`, `kernel/dts/display-panel.dtsi`).
- **Native DSI LP-mode backlight:** Added Samsung `WRCTRLD` (`0x53 0x24`), CABC UI (`0x55 0x01`), and 12-bit `ss_tft_pwm` backlight control at `/sys/class/backlight/ae94000.dsi.0` (`0` `dsi_err`).
- **Fallback preserved:** Kept `simple-framebuffer` in DT as an early-boot and rollback fallback, hidden from Mutter via udev when `msm_dpu` is active.

### Userspace Energy Management, Charging & Sleep/Wake
- **Six operating profiles & automatic policy (`gts7fe-power-profiles` v7 + `s7fe-power`):** Added `extra-performance`, `performance`, `balanced`, `adaptive-efficiency`, `battery-saver`, and `extreme-battery-saver`, event-driven `Gio.FileMonitor`, logind sleep hook, calibrated ALS adaptive brightness, and automatic post-boot `msm.xfer_skip_clk_rate=1`.
- **SM5714 battery preservation (`gts7fe-chargectl`):** Added configurable charge limits (default `80%`, `5%` hysteresis), `full-once` override, `ENQ4FET=0` external-power VSYS operation with charging inhibited (`0.0 mA` battery draw), and adaptive battery polling (−92.4% `a80000.i2c` IRQs).
- **Selectable sleep & wake (`gts7fe-powerkey`):** Added `display` (0.639 W screen-off awake with FT8203 single/double-tap touch-to-wake), `regular` (`s2idle` with BT wake), and `deep` (`s2idle` without BT wake; 900 s unattended RTC-wake verified with 0 spurious wakes).
- **GNOME/Mutter native display selection (`62-s7fe-mutter-prefer-dpu.rules`):** Ensures Mutter uses `msm_dpu` (`DSI-1`) as the sole primary built-in display for proper accelerometer auto-rotation and scaling.
- **Documentation:** Added `docs/DISPLAY.md`, `docs/POWER-MANAGEMENT.md`, and updated `README.md` and `CREDITS.md`.

## Earlier Milestones (Included on `main`)
- **SM7325 Performance Tuning (`b7e4e09`):** Dynamic in-kernel EPSS L3 cache scaling (`patch 0017`, 1190–1517 MHz), ThinLTO, high-resolution timers + `SCHED_HRTICK`, `UCLAMP_TASK` + `ENERGY_MODEL`, zstd zram + MGLRU, `CONFIG_NTSYNC`, `cpu4`-only prime-core idle fix, and `s7fe-game-boost`.
- **S-Pen Hover Fix (`3578815`):** `gts7fe-penpark` workaround for GNOME 48 stale pen hover.
- **USB 3 SuperSpeed (`121460b`):** 5 Gb/s host & device mode in both plug orientations via PS5169 redriver (`patch 0016`, `kernel/dts/usb3.dtsi`).
- **Base Mainline Port:** Linux 7.3.5 on SM-T733 with Wi-Fi, Bluetooth, speakers/mics, cameras, GPS, sensors, USB-PD charging, and microSD.
