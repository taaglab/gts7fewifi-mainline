# Credits and provenance

| Item | Origin |
|---|---|
| Linux 7.3.5 | kernel.org, GPL-2.0 |
| uniLoader | https://github.com/ivoszbg/uniLoader, GPL-2.0 |
| GC5035 driver | ChromeOS driver, copyright Bitland Inc. and Google LLC |
| W9021 packet handling | Samsung's GPL 5.4 kernel |
| CS35L45 tuning values | Samsung's device tree and register maps |
| PS5169 redriver register values (patch 0016) | Samsung's GPL 5.4 kernel (`ps5169.c`) |
| Debian base and installer | Anthony Karantonis |
| TWRP | Bush-cat |
| Boot layout approach | https://github.com/kubierend/sm-x700-linux |

## Provenance notes (traced 2026-11-28)

- `rootfs/etc/libcamera/ipa/simple/{imx355,gc5035}.yaml`: the colour-correction matrices were decoded
  from Samsung's camera tuning files for these sensors; the black levels were measured by the author.
  No licence is claimed or granted over Samsung's numbers. They will be removed if the rights holder asks.

- `boot/initramfs/s7fe-bluetooth-mainline`: grew from a userspace bridge written on 2026-11-17 while
  bringing up Bluetooth on the author's tablet, first as a trial and then installed. It is not in the
  S7 FE Linux Alpha 1 source archive and carries no third-party notice. The transcript of the first
  writing was not found, so borrowing from other code cannot be ruled out from the records. Released by the author under
  GPL-2.0-only.
- `rootfs/usr/local/lib/s7fe-gnss/stock_init.json`: 30 start-up messages (603 bytes) that the stock
  location stack sends to the modem, recorded for interoperability: configuration values, including
  Samsung's RF settings. No device identifiers or location were seen. It is observed data, not code
  written here: it is included for interoperability and no licence is claimed or granted over it. The GPS service starts without the file;
  whether it still gets a fix without it has not been tested.

## Native display driver credits (added 2026-12-05)

- `kernel/patches/0018-drm-msm-dpu-dsc-round-up-active-width.patch` and
  `kernel/patches/0020-drm-panel-add-ft8203-ts124qdm-wqxga.patch`: adapted from
  `vishalbala-nps/linux` (`panel` branch) and `Marker284/samsung-gts7xllite-display-touch`,
  updated for Linux 7.3.5 `MIPI_DSI_MODE_DSC_ALL_SLICES_IN_PKT` and SM-T733 PWM backlight control.
- `kernel/patches/0019-drm-msm-dsi-short-vblank-and-xfer-skip-clk-rate.patch`: adapted from
  `VickytheWicked/omarchy-tab-s7fe` patches 0010 and 0011.
