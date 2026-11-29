# USB 3 on the USB-C port

## How it works

- `kernel/dts/usb3.dtsi` turns on the Qualcomm QMP combo PHY and raises the controller to SuperSpeed.
- The tablet has a Parade PS5169 redriver. There is no Type-C port driver in the kernel; the port
  controller is run from userspace (`gts7fe-chargectl`) and drives a plug-direction line to gpio140.
- `gts7fe_ps5169` (patch 0016) follows that line and sets the redriver and the PHY.
- The redriver's I2C bus is not started at boot. `gts7fe-usb3-bus.service` starts it. Without the
  service, SuperSpeed was seen to work in one plug direction only in host mode.
- `cat /sys/bus/i2c/devices/*-0028/orientation` shows the state. Writing `auto`, `normal` or
  `reverse` to it overrides the line.

## Measured on one SM-T733 (2026-11-29)

| Case | Before (USB 2) | With USB 3 |
|---|---|---|
| `iperf3` over the USB network, computer to tablet | 252 Mbit/s | 1.86 to 1.98 Gbit/s |
| `iperf3` over the USB network, tablet to computer | 328 Mbit/s | 1.65 to 1.70 Gbit/s |

- Link speed 5000 in device and host mode, both plug directions, including flips while running.
- Host mode was tested with a USB-C hub and one slow flash drive (about 23 MB/s, the same as on a
  PC), so host throughput above that has not been measured.
- Sleep of about 40 s: device mode came back at 5000; with the hub, the port stayed powered and the
  drive came back at 5000.

## Known issues and not tested

- With the hub, the SuperSpeed drive **disconnects and reconnects on every wake** (it is remounted).
  Do not sleep during a file transfer. The cause is not established.
- The kernel log shows `aux_bridge.aux_bridge.0` waiting for a DRM bridge. DisplayPort is not used.
- Not tested: long sleeps, booting with a device already attached, video out, fast drives.
- A phone (Pixel 8a) plugged straight into the tablet was not enumerated with the tablet as host.
  This was seen on USB 2 and has not been retested since.
