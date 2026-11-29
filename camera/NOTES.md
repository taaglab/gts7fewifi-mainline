# SM-T733 cameras on mainline Linux 7.3.5 (camera stage 1 → SCAM 2.2)

> The tuning files are in `rootfs/etc/libcamera/ipa/simple/` in this repository.

Built 2026-11-24 by Claude Code with the owner. Running on the tablet with BOOT **protected22**
(`a741c4ed…`). The full history is in `S7FE fixes/S7FE Kernel Migration/S7FE-MAINLINE-LOG.md`.

## What works
- **Rear IMX355** 3280×2464, 30 fps (CSIPHY0, 4 lanes, 19.2 MHz) and **front GC5035** 2592×1944, 20 fps
  (CSIPHY4, 2 lanes, 24 MHz), through mainline CAMSS + CCI + `SC_CAMCC_7280`.
- libcamera 0.7.1 (trixie-backports) simple pipeline, software ISP on the Adreno GPU, Samsung colour matrices.
- PipeWire sources "Tablet Front Camera" / "Tablet Rear Camera" for Snapshot, browsers and calls.
- **SCAM 2.2**:
  - photo (full resolution, instant) and video (1080p/720p + sound);
  - zoom, grid, saturation/contrast/gamma;
  - **rear tap-to-focus and manual focus**;
  - black/red interface.

## Files here
| File | Installed as / used for |
|---|---|
| `camera.config` | kernel config fragment (merged into protected16+) |
| `camera.dtsi` | board DT: camcc, cci0/cci1, CAMSS, GPIO rails, both sensors |
| `gc5035.c`, `gc5035-port.patch` | ChromeOS `chromeos-6.6` GC5035 driver ported to 7.3 (one API change) |
| `rootfs/etc/libcamera/ipa/simple/{imx355,gc5035}.yaml` | `/etc/libcamera/ipa/simple/` (black level + Samsung CCMs) |
| `70-s7fe-dma-heap.rules` | `/etc/udev/rules.d/`: video group may use `/dev/dma_heap/system` (Soft ISP buffers) |
| `70-s7fe-cameras.conf` | `/etc/wireplumber/wireplumber.conf.d/`: camera names, hide raw CAMSS V4L2 nodes |
| `pipewire-1.4.2-libcamera-0.7.patch` | builds `libspa-libcamera.so` for PipeWire 1.4.2 against libcamera 0.7 (`/var/local/s7fe-build/pw/` on the tablet) |
| `scam2/scam.py` | `/usr/local/bin/scam` (SCAM 2.2; `scam --selftest` takes a photo with each camera) |
| `scam2/scam_helper.c` | `/usr/local/lib/s7fe-camera/libscam2.so` (`gcc -O3 -march=armv8.2-a -shared -fPIC`) |
| `scam2/71-s7fe-camera-i2c.rules` | `/etc/udev/rules.d/`: video group may use CCI1's `/dev/i2c-*` (rear lens) |

## Rear lens (DW9808)
- Bus: CCI1 master 1 (`/dev/i2c-19` on this boot), address 0x0c, powered only while the rear camera streams.
- Registers: `0x00` = 0xE1 (IC info); `0x02` control (0 = active, no extra setup needed); 10-bit position in `0x03` (bits 9–8) and `0x04` (bits 7–0).
- Range: 0 is the rest/far end; about 300 focuses at ~30 cm.
- SCAM's AF is contrast detection: a coarse pass 0–720 in steps of 48, then a fine pass of ±36 in steps of 12, waiting 2 frames for the lens to settle at each step. It takes about 2 s.

## Known limits / ideas
- Grain in dim light: both sensors reach maximum gain at 30 fps. Possible fixes: lower fps (`vertical_blanking`) or multi-frame noise reduction.
- No lens-shading correction (slight corner tint); libcamera's simple pipeline exposes only Saturation/Contrast/Gamma.
- Manual ISO/shutter would need an Agc-less tuning file plus the sensor subdev controls.
- A PipeWire package update may require rebuilding `libspa-libcamera.so` with the patch above.
