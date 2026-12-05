# Native Qualcomm DRM/MSM Display on SM-T733 (`gts7fewifi`)

This document describes the native Qualcomm DRM/MSM display pipeline implemented for the Samsung Galaxy Tab S7 FE Wi-Fi (`SM-T733`, Snapdragon 778G / `SM7325`, BOE `TS124QDM` 1600×2560 LCD + FocalTech `FT8203` TDDI).

## 1. Architecture: From `simple-framebuffer` to Native `msm_dpu`

Earlier builds relied on the bootloader-initialized `simple-framebuffer` (`simpledrm`) with a standalone DSI backlight shim (`patch 0015`). This release enables the native mainline Qualcomm display pipeline while retaining `simple-framebuffer` in the device tree as an early-boot and rollback fallback:

- **Display Processing Unit (`msm_dpu`):** `ae01000.display-controller` (`card0`, 4 hardware DPU planes `plane-0..3`, `crtc-0/1`, `DSI-1`, `Writeback-1`).
- **DSI Host & PHY:** `ae94000.dsi` (`vdda-supply = <&pm7325_l6>`, 1.2 V) and `ae94400.phy` (`vdds-supply = <&pm8350c_l10>`, 0.88 V), with `CONFIG_REGULATOR_QCOM_REFGEN=y` required for DSI PHY `refgen`.
- **Display Clock Controller (`dispcc`):** `af00000.clock-controller` enabled and verified synced (`state_synced=1`).
- **Panel (`focaltech,ft8203-ts124qdm`):** BOE `TS124QDM` (`lcd_id=876270`), 1600×2560 @ 60 Hz, 4-lane DSI video mode, DSC 1.1 (`slice_width=800`, `slice_height=40`, `slice_count=2`, `slice_per_pkt=2`, `bpc=8`, `bpp=8`, `block_pred=0`, `MIPI_DSI_MODE_DSC_ALL_SLICES_IN_PKT`).
- **Panel Power & Reset (`kernel/dts/display-panel.dtsi`):**
  - `vddi-supply`: `pm8350c_l8` (`panel_ldo_en`, 1.904 V)
  - `avdd-supply`: fixed regulator `panel_avdd` (TLMM GPIO 96)
  - `avee-supply`: fixed regulator `panel_avee` (TLMM GPIO 97)
  - `panel_boost`: fixed regulator `panel_boost` (TLMM GPIO 98, `regulator-always-on`)
  - `reset-gpios`: TLMM GPIO 44 (`GPIO_ACTIVE_LOW`)

## 2. Kernel Patches & Scope Caveats

| Patch | File(s) | Purpose & Scope Caveat |
|---|---|---|
| `0018-drm-msm-dpu-dsc-round-up-active-width.patch` | `drivers/gpu/drm/msm/disp/dpu1/dpu_encoder_phys_vid.c` | Rounds up DSC active interface width to prevent horizontal shift on DSC video-mode panels. **Experimental / broad DPU path:** tested only on SM-T733. |
| `0019-drm-msm-dsi-short-vblank-and-xfer-skip-clk-rate.patch` | `drivers/gpu/drm/msm/dsi/dsi_host.c` | Skips the 2–4 ms `usleep_range` on short-vblank panels (`vblank < 25` lines) and adds runtime parameter `msm.xfer_skip_clk_rate` (automatically enabled 15 s post-boot by `gts7fe-power-profiles`) to avoid DSI clock-rate glitches during LP-mode DCS backlight transfers. **Experimental / broad DSI host path:** tested only on SM-T733. |
| `0020-drm-panel-add-ft8203-ts124qdm-wqxga.patch` | `drivers/gpu/drm/panel/panel-ft8203-ts124qdm-wqxga.c` | Device-specific panel driver for BOE `TS124QDM` / FT8203 with `keep_powered=1`, `0x53 0x24` (`WRCTRLD` PWM enable), `0x55 0x01` (CABC UI), and Samsung `ss_tft_pwm` 12-bit LP-mode DCS backlight (`2..255`). |

## 3. Native Backlight & Display Selection Under GNOME/Mutter

- **Backlight:** Exposed at `/sys/class/backlight/ae94000.dsi.0` (`2..255`). Sending Samsung's `0x53 0x24` (`WRCTRLD`) and `0x55 0x01` (CABC UI) commands enables full PWM brightness scaling with `0` `dsi_err` across brightness sweeps and screen-off/on cycles.
- **GNOME/Mutter Selection (`rootfs/etc/udev/rules.d/62-s7fe-mutter-prefer-dpu.rules`):** Because `simple-framebuffer` (`card1`) remains present as a fallback, Mutter would otherwise see two built-in displays (`DSI-1` and `DSI-2`) and apply accelerometer auto-rotation to the ghost framebuffer. The udev rule tags `simple-framebuffer` with `mutter-device-ignore` and `msm_dpu` with `mutter-device-preferred-primary` **only when `ae01000.display-controller` is active**, so rolling back to a non-DPU kernel automatically restores `simple-framebuffer`.

## 4. Measured Impact (SM-T733 on Battery)

| Metric | `simple-framebuffer` (`p3a`) | Native `msm_dpu` (`p4d`) | Change |
|---|---:|---:|---:|
| True screen-off awake (`battery-saver`) | `1.106 W` | **`0.639 W`** | **−42.2%** |
| Desktop idle (`br=78`, 30%) | `2.221 W` | **`1.899 W`** | **−14.5%** |
| Desktop idle (`br=125`, 50%) | `3.034 W` | **`2.441 W`** | **−19.5%** |
| Desktop idle (`br=255`, 100%) | `6.295 W` | **`5.338 W`** | **−15.2%** |
| `vkmark` (`performance`, Adreno 642L) | `3,815` | **`5,317`** | **+39.4%** |

## 5. Current Limitations

- **60 Hz only:** Samsung's stock panel timing table defines only a single `1600×2560 @ 60 Hz` mode (`252.704 MHz` pixel clock). Lower/higher refresh rates (30/40/48/75/90 Hz) and PSR are **not** currently verified or unlocked.
- **Panel power-off:** The panel driver defaults to `keep_powered=1` and `panel_boost` has `regulator-always-on` to keep display/touch handover stable with the userspace FT8203 touch daemon. Full coordinated LCD+touch power-off is planned for a future pass alongside an in-kernel FT8203 SPI driver.
- **NoC / DDR `sync_state()`:** Enabling `dispcc` synced `af00000.clock-controller` (`state_synced=1`), but global `qcom-rpmhpd` / NoC `sync_state()` remains held by 4 unvoted consumers (`a84000.i2c`, `1dfa000.crypto`, `9091000.pmu`, `90b6400.pmu`) because forcing global sync collapses DRAM bandwidth (`7.9 GB/s → 29–65 MB/s`).
