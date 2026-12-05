# Power Management, Charging & Sleep/Wake on SM-T733 (`gts7fewifi`)

This document covers the userspace energy-management stack installed by `./install.sh` (`gts7fe-powerd`, `gts7fe-power-profiles`, `gts7fe-chargectl`, `gts7fe-powerkey`, and the `s7fe-power` CLI).

## 1. Six Operating Profiles (`gts7fe-power-profiles` + `s7fe-power`)

`gts7fe-power-profiles` exposes GNOME's 3-profile D-Bus API (`net.hadess.PowerProfiles` / `org.freedesktop.UPower.PowerProfiles`) alongside a companion D-Bus interface (`org.s7fe.PowerManager`) and `/run/gts7fe-power-profiles/status.json`:

| Profile | GNOME Mapping | CPU Policy / Ceilings | `cpu4` `state2` | GPU Floor–Max | Intended Use |
|---|---|---|---|---|---|
| `extra-performance` | `performance` | `performance` (1804/2400/2400), `HRTICK`, THP `always`, `cpu_dma_latency=0` | Off (full 2400 MHz) | `550–550 MHz` | Latency-bound / bursty gaming |
| `performance` | `performance` | `performance` (1804/2400/2400), `HRTICK`, THP `always` | Off | `315–550 MHz` | Sustained compute & gaming |
| `balanced` | `balanced` | `schedutil` + EAS (1804/2400/2400), THP `madvise` | Off | `315–550 MHz` | General desktop / AC default |
| `adaptive-efficiency` | `balanced` | `schedutil` + EAS (1804/2400/2400), dynamic `cpu4 state2` | Dynamic (on at idle) | `315–550 MHz` | Default unplugged battery mode |
| `battery-saver` | `power-saver` | `schedutil` + EAS capped at 1516.8 MHz | On | `315–550 MHz` | Extended battery life / screen-off |
| `extreme-battery-saver` | `power-saver` | `schedutil` + EAS low ceilings + aggressive inactivity dim/off | On | `315–550 MHz` | Maximum endurance |

### Automatic Policy, Manual Overrides & Temporary Holds
- **Automatic mode (default):** Selects `balanced` on external AC power, `adaptive-efficiency` on battery, and drops to `battery-saver` below low-battery thresholds.
- **Manual override:** Choosing a profile explicitly switches policy to manual until `s7fe-power auto on` is run.
- **Adaptive brightness (ALS):** Calibrated ambient-light curve via `net.hadess.SensorProxy` (`iio-sensor-proxy`), controllable via `s7fe-power als on|off`.

### Quick Settings: all seven modes (`s7fe-power-modes@s7fe.local`)

GNOME 48's Quick Settings "Power Mode" tile only knows the three standard profiles. The
`s7fe-power-modes` extension extends that same tile (no extra control) to seven entries:
**Automatic**, Extreme Battery Saver, Battery Saver, Adaptive Efficiency, Balanced, Performance and
Extra Performance, each with its own icon.

- **Display:** the tile subtitle always shows the profile actually running. The title reads
  `Power · Auto` while the daemon is choosing and `Power Mode` once a manual selection is in force
  (the tile is lit in that case). In the menu, `Automatic` is ticked in automatic mode with a dot on
  the profile the daemon picked; with a manual selection, that profile is ticked. The header shows the
  daemon's own transition reason (`TransitionReason`).
- **Single policy:** the extension only calls `SetProfile` / `SetAutoMode` on `org.s7fe.PowerManager`
  (exactly what `s7fe-power set` / `auto` call) and listens to its `PropertiesChanged`. It never
  writes the standard `ActiveProfile`, so `power-profiles-daemon` clients are unaffected. Changes
  from the CLI, GNOME or other apps, and automatic transitions, appear live.
- **Tile tap:** returns to Automatic when a manual selection is active; otherwise selects the last
  manual choice (default Performance).
- **Fallback:** if `org.s7fe.PowerManager` is absent the extension leaves the stock tile alone, and
  disabling it restores the stock three-entry menu.

Install (the rootfs copy puts it in `/usr/local/share/gnome-shell/extensions/`). A running Wayland
shell only discovers new extensions at start-up, so log out and in (the tablet's session restarts
itself):

```sh
sudo cp -r rootfs/usr/local/share/gnome-shell/extensions/s7fe-power-modes@s7fe.local \
     /usr/local/share/gnome-shell/extensions/
# as the desktop user: add it to the enabled list, then log out and in
gnome-extensions enable s7fe-power-modes@s7fe.local   # works once the shell has seen it
# or: gsettings set org.gnome.shell enabled-extensions "[... existing ..., 's7fe-power-modes@s7fe.local']"
```

Tested on one SM-T733 (GNOME Shell 48.7, with Dash to Panel): all seven GUI selections reached the
daemon and its state matched; `s7fe-power set` and `auto off/on` updated the open menu; a
policy-driven automatic transition updated the tile and menu; the standard `ActiveProfile` property
still works and its 3-entry `Profiles` list is unchanged; stopping and restarting the service hid and
then restored the tile without restarting the shell; disabling the extension restored the stock menu.
Selecting Extreme Battery Saver applies its short dim/off/suspend timers, as the CLI does.

**Not yet verified:** that the extension stays enabled across a full reboot, and selecting the modes
by finger on the touchscreen (all testing used keyboard navigation of the real menu).

## 2. Battery Preservation & Charge Limiting (`gts7fe-chargectl`)

Managed via `/etc/gts7fe-power/charge.json` and `s7fe-power charge ...`:

- **Configurable charge limit & hysteresis:** Default `80%` limit with `5%` hysteresis (charging stops at `80%`, resumes at `<= 75%`). Supports custom limits (e.g. `70`, `80`, `85`, `90`, `100%`).
- **Temporary full-charge override:** `s7fe-power charge full-once` allows a single `100%` charge cycle and automatically reverts to the configured limit once unplugged or reached.
- **External-power operation with charging inhibited:** When the limit is reached on USB-PD external power, `gts7fe-chargectl` sets SM5714 `ENQ4FET=0` so USB-PD powers `VSYS` while battery charge current drops to `0.0 mA` (`0.000 W`). **Note:** this is firmware/register-level charge inhibition, not a physical mechanical battery disconnect.

## 3. Selectable Sleep States & Wake Policies (`gts7fe-powerkey`)

Three sleep policies are configurable via `s7fe-power sleep-mode display|regular|deep` and `/etc/gts7fe-power/wake.json`:

| Mode | Underlying Mechanism | Measured Power (Battery) | Wake Sources |
|---|---|---|---|
| `display` | Screen-off awake (`Mutter PowerSaveMode=3` + native backlight off + `battery-saver`) | **`0.639 W`** (`sd=0.120 W`) | Power key, **FT8203 single/double-tap touch-to-wake** (with multi-touch/palm rejection), S-Pen, keyboard/mouse, volume keys |
| `regular` | **`s2idle` (`freeze`)** with `ttyHS0` Bluetooth UART wake enabled | Low standby | Power key, RTC alarm, Bluetooth HID (`99c000.serial`), USB (`a600000.usb`), volume keys |
| `deep` | **`s2idle` (`freeze`)** with `ttyHS0` Bluetooth UART wake disabled | **`~0.31 ± 0.15 W`** (`0.2%` / 15 min) | Power key, RTC alarm (`pm8xxx_rtc_alarm`), optional USB/volume policy |

> **Important accuracy notes:**
> - Both `regular` and `deep` sleep currently use Linux **`s2idle` (`freeze`)**; they differ in wake-source configuration rather than entering a separate PSCI/hardware suspend-to-RAM state.
> - **Touch-to-wake works in Display Sleep only.** Hardware gesture wake from `s2idle` suspend is **not** yet implemented because touch currently runs via userspace `ft8203-id.py` over SPI.

### Verified 15-Minute Unattended Deep Sleep (`s2idle`) Test
On the `p4d` native display kernel (unplugged battery):
- Suspended residency: **`900.29 / 900.46 s` (99.98%)**, `CYCLES=1`, `IRQS=['pm8xxx_rtc_alarm']` (**0 spurious wakes**).
- Battery delta: `70.7% → 70.5%` (`ΔSoC = 0.2%`, `~0.31 ± 0.15 W` given `0.1%` fuel-gauge quantization), battery cooled `22.7 °C → 21.4 °C`.
- Post-wake recovery: `systemd=running`, Wi-Fi/Bluetooth/display (`0` `dsi_err`, exact brightness restored) all recovered cleanly.

## 4. `s7fe-power` Command Examples

```bash
# Inspect current profile, battery telemetry, charge control, and CPU/GPU state
s7fe-power status

# Switch profile manually or re-enable automatic AC/battery policy
s7fe-power set adaptive-efficiency
s7fe-power set performance
s7fe-power auto on

# Configure battery charge limits and temporary 100% override
s7fe-power charge limit 80
s7fe-power charge full-once

# Configure ambient-light adaptive brightness
s7fe-power als on
s7fe-power als off

# Configure sleep policy and trigger sleep/wake
s7fe-power sleep-mode display
s7fe-power sleep-mode regular
s7fe-power sleep-mode deep
s7fe-power sleep
```

## Known limitations and future work

- GNOME extension `s7fe-power-modes` persistence across reboot is unverified.
- Physical touchscreen selection of the extended power modes is untested.
- Future engineering objectives: native touchscreen support, hardware gesture wake (suspend-level),
  additional display refresh rates, dynamic DDR scaling, and further standby optimization.
