# What is not reproducible from this repository

Checked on 2026-12-05 against one SM-T733 running 7.3.5 (`-s7fe-protected38-epss1`). The kernel
config, the 20 kernel patches, the device trees and the power/charge/sleep/wake userspace in this
repository match what runs on that tablet (the running kernel config is identical apart from its
version suffix; the patch series applies to vanilla linux-7.3.5 with `--fuzz=0`). The items below are
**not** in the repository.

- **Firmware, speaker/camera/ISP calibration, Wi-Fi/BT data, EFS contents:** never published. Extract
  your own with `tools/` (see `docs/INSTALL.md`).
- **Runtime state:** `/etc/gts7fe-power/policy.json`, `charge.json` and `wake.json` are written by the
  services from built-in defaults; the persisted profile is under `/var/lib/gts7fe-power-profiles/`.
- **User-chosen settings:** the user's own dconf (enabled extensions list, wallpaper, scaling), Dash to
  Panel, appindicator and on-screen-keyboard extensions (third-party, install them yourself).
- **5.4-era pieces (held back, no licence yet):** `app-gpu-5.4.env`, the GLX readback shim
  (`s7fe-glx-readback`), KGSL/Zink setup.
- **Diagnostic and legacy helpers on the tablet:** the epss1 release-string guard
  (`/usr/local/libexec/gts7fe-epss1-release-guard` and its `81-epss1-release.conf` drop-ins), game
  helpers (`s7fe-game-telemetry`, `s7fe-beamng-*`), `s7fe-gdm-*`, `s7fe-native-shell`,
  `s7fe-native-wifi`, `s7fe-firstboot-identity`, and the masked `s7fe-power-manager`.
- **FurMark:** the Geeks3D application and its configuration. A corrected launcher is provided as
  `desktop-settings/furmark-wrapper.example`.
- **Sanitised on purpose:** published scripts use `@GTS7FE_USER@`/`@GTS7FE_UID@` placeholders and read
  the SD-card UUID from `/etc/fstab`; `install.sh` fills them in.
