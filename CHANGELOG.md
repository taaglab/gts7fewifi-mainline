# Changelog

## 2026-12-11 — USB-C PD Hard Reset recovery & unified fast charging (`gts7fe-chargectl`)

- **SM5714 USB-PD Hard Reset & attach hardening (`rootfs/usr/local/sbin/gts7fe-chargectl`):**
  - On USB-C attach while the daemon is in its low-power 250 ms idle poll, fast PD sources can
    issue a Hard Reset (`INT4.HRST_RCVD`) if a `Request` is not returned within `tSenderResponse`.
    Because the SM5714 clears `PD_CNTL1` (`0x38`) to `0x00` on Hard Reset, `after_hard_reset()`
    now notifies the protocol layer (`PD_CNTL4 = 0x01`), flushes any stale RX buffer
    (`RX_BUF_ST = 0x10`), re-enables `PD_CNTL1 = 0x08`, and skips stale pre-reset `RX_DONE`
    interrupts before entering fast polling for the source's fresh `Source_Capabilities`.
  - Wakes immediately on `INT1_ATTACH` / `INT1_DETACH` and guards `PD_CNTL1` while attached in
    sink mode so PD negotiation completes cleanly on cold plug-in.
  - Adds `TX_SOP_ERR` / `TX_DISCARD` handling and `wait_accept` (1.0 s) / `wait_ps_rdy` (1.5 s)
    timeouts with up to 2 Hard Reset retries; if a non-PD or unresponsive source never establishes
    a contract, the daemon cleanly releases the pending state so Type-C Rp (up to 3.0 A) and MUIC
    fallback (AFC 9 V / QC 2.0 9 V / BC1.2 DCP 1.8 A) take over automatically.
  - Selects the highest-power fixed 9 V or 5 V PD offer within stock SM5714 limits (capped at
    9 V / 3.0 A input, 3.2 A battery charge).
- **Verification (`tests/test_chargectl.py`):** 28/28 unit tests pass (3 new `PdRecoveryTests`,
  and the test runner now resolves `rootfs/usr/local/sbin/gts7fe-chargectl` directly from `tests/`).
  Verified live on SM-T733 across physical hotplug transitions:
  - USB-C to USB-C PD hotplug: negotiated `9 V / 2220 mA` PD contract (`+12.95 W` / `+3194 mA`
    into battery, `PD_CNTL1=0x08`, `CHG_STATUS3=0x00`).
  - USB-A to USB-C hotplug: negotiated `qc20_9v` (`vbus 8800 mV`, `9 V / 1650 mA` input / `3200 mA`
    charge, `+9.43 W` / `+2332 mA` into battery), alongside previously verified `afc_9v`.

## 2026-12-11 — S Pen palm rejection (`gts7fe-ft8203-id.py` + libinput touch arbitration)

- **Driver-level palm rejection (`rootfs/usr/local/libexec/gts7fe-ft8203-id.py`):** Added
  `PalmRejector` watching the `Wacom W9021 S Pen` evdev node in the FT8203 `select()` loop
  (auto-attaches if `gts7fe-spen.service` starts later). Immediately drops and suppresses all
  FT8203 touch contacts while `BTN_TOOL_PEN` or `BTN_TOOL_RUBBER` is active, holds a 400 ms
  cooldown after `proximity-out` to bridge transient W9021 QUP I2C DMA hiccups (`prep_slave_sg
  failed`, ~86 ms) and brief lifts between strokes, and keeps touch suppressed until a resting
  palm lifts.
- **libinput device grouping (`rootfs/etc/udev/rules.d/99-s7fe-spen-touch-arbitration.rules`):**
  Pairs `Wacom W9021 S Pen` and `FT8203 diagnostic touchscreen` into `LIBINPUT_DEVICE_GROUP=gts7fe-display-input`
  so libinput's native touch arbitration is also active for Wayland compositors.
- **Verification (`tests/test_ft8203_palm.py`):** 8/8 unit tests pass; live on SM-T733 verified
  `touch-arbitration: activated` in `libinput debug-events --verbose`, `FT8203 palm rejection
  attached to /dev/input/event6`, and owner confirmed drawing with hand resting on screen works
  much better.
- **Limitations:** reboot persistence, eraser end, and palm-size filtering when a hand lands
  before the S Pen enters hover range are untested.

## 2026-12-09 — USB-A-to-C fast charging (`gts7fe-chargectl` BC1.2 + AFC / QC 2.0)

- **SM5714 MUIC BC1.2 & HV 9 V support (`rootfs/usr/local/sbin/gts7fe-chargectl`):** Added BC1.2
  charger classification (`DCP`/`U200` 1800 mA, `CDP` 1500 mA, `SDP`/`LO_TA` 500 mA from stock
  device-tree limits) and 9 V AFC / QC 2.0 negotiation (capped at 9 V, 1650 mA input / 3200 mA
  charge after MUIC ADC VBUS verification). USB-PD (C-to-C) retains priority; MUIC runs only after
  `PD_WAIT_S` with no PD contract and not in OTG/host-data mode. Added `muic_type` to
  `/run/s7fe-charge/state.json`.
- **Verification (`tests/test_chargectl.py`):** 25/25 unit tests pass (8 new `MuicTests`). Live on
  SM-T733 over a USB-A-to-C cable: negotiated `afc_9v`, increasing net battery charging power from
  0.29–0.80 W (+82–229 mA) to +10.20 W (+2724 mA) at 21.6 °C battery thermistor.
- **Limitations:** plain 5 V non-HVDCP USB-A brick, QC 2.0-only brick, computer SDP port, C-to-C PD
  replug, and reboot persistence with an A-to-C cable attached are untested.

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
