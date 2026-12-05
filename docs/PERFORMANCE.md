# Performance tuning on SM-T733 (`gts7fewifi`)

Summary of three rounds of performance engineering on the Snapdragon 778G (SM7325) Galaxy Tab S7 FE
Wi-Fi running Debian 13 ARM64 and mainline Linux 7.3.5. All numbers below were measured on one
SM-T733 unit.

## What was changed

### 1. Kernel configuration (`kernel/config/gts7fewifi-full.config`)

- **Tickless + high-resolution timers:** `CONFIG_NO_HZ_IDLE`, `CONFIG_HIGH_RES_TIMERS`,
  `CONFIG_SCHED_HRTICK`. Previously `HZ_PERIODIC` (250 Hz) without high-res timers rounded every
  sleep shorter than 4 ms up to ~4 ms.
- **Heterogeneous scheduler & power awareness:** `CONFIG_SCHED_MC`, `CONFIG_SCHED_CLUSTER`,
  `CONFIG_ENERGY_MODEL` (EAS in Balanced), `CONFIG_UCLAMP_TASK` / `CONFIG_UCLAMP_TASK_GROUP`,
  `CONFIG_PREEMPT_DYNAMIC` (default `lazy`), `CONFIG_CPU_IDLE_GOV_TEO` (available; `menu` kept as
  default after A/B testing), `CONFIG_CPU_THERMAL` / `CONFIG_CPU_FREQ_THERMAL`.
- **Memory under 4 GB RAM:** `CONFIG_TRANSPARENT_HUGEPAGE` (`madvise` default; `always` in
  Performance), `CONFIG_ARM64_CONTPTE`, `CONFIG_COMPACTION`, `CONFIG_LRU_GEN` (MGLRU, enabled at
  boot by `gts7fe-mglru.service`), `CONFIG_ZRAM_BACKEND_ZSTD` / `LZ4HC` / `MULTI_COMP`, `CONFIG_PSI`.
- **Compiler & platform:** `CONFIG_LTO_CLANG_THIN`, `CONFIG_NTSYNC` (kernel NT synchronization
  for Wine/Proton 11), `CONFIG_PERF_EVENTS` / `CONFIG_ARM_PMUV3`, `CONFIG_CRYPTO_CMAC` (native
  BlueZ IRK), `CONFIG_HID_MICROSOFT` (Xbox BLE rumble quirk), and Cortex-A55/A78 silicon errata
  workarounds (`1024718`, `2441007`, `3194386`, `4118414`).
- **`boot/build.sh`:** moved `uniLoader` `PAYLOAD_ENTRY` to `0xa8000000` and `RAMDISK_ENTRY` to
  `0xaa000000` to keep the ~30 MB ThinLTO + tracing kernel clear of loader relocation and below
  `0xaf000000`.

### 2. Dynamic in-kernel EPSS L3 cache scaling (patch `0017`)

- `kodiak.dtsi` lists `compatible = "qcom,sc7280-epss-l3", "qcom,epss-l3"`, which caused mainline
  `osm-l3.c` to vote through `EPSS_REG_PERF_STATE` (`0x320`). On SM7325, CPUCP firmware ignores
  `0x320` completely and leaves L3 stuck at `1190.4 MHz`, while honouring `EPSS_REG_L3_VOTE`
  (`0x90`) across the LUT up to `1516.8 MHz` (`860 mV`).
- `osm-l3.c` also lacked `provider->get_bw`, keeping `init_peak = INT_MAX` because unrelated SoC
  NoC providers do not complete global `icc_sync_state()`.
- Patch `0017` selects `EPSS_REG_L3_VOTE` (`0x90`) on SM7325 and implements `qcom_osm_l3_get_bw()`
  returning `0, 0`. Hardware L3 now scales dynamically from `1190.4 MHz / 756 mV` (idle) through
  `1305.6 / 1401.6 MHz` up to `1516.8 MHz / 860 mV` driven directly by CPU OPP votes, with no
  userspace `/dev/mem` writes.

### 3. Prime-core idle fix & power profiles (`gts7fe-power-profiles`)

- Per-task PMU cycle counters and fixed-work timing histograms showed the Prime core (`cpu7`) drops
  one EPSS LUT row (`2400 -> 2208 MHz`, −7%) only when **all three Gold cores (`cpu4-6`)** enter
  `state2` (`big-rail-power-down`, PSCI `0x40000004`) simultaneously. Silver idle state is
  irrelevant.
- Blocking `state2` on **`cpu4` alone** restores full `2400 MHz` while keeping deep sleep enabled on
  six of seven cores (`cpu0-3`, `cpu5-6`), with zero measurable idle power penalty on battery.
- Four selectable modes (GNOME Power Mode D-Bus API + `gts7fe-extra-performance`):
  - **Power Saver:** `schedutil` + EAS capped at 1516.8 MHz, all cores `state2` enabled (`00000000`),
    dynamic L3 (`1190.4 MHz` idle), `NO_HRTICK`, THP `madvise`, GPU `315-550 MHz`. Automatically
    selected by `gts7fe-powerkey` before `s2idle` suspend.
  - **Balanced:** `schedutil` + EAS at stock ceilings (`1804.8 / 2400 / 2400 MHz`), `cpu4` `state2`
    disabled (`00001000`), dynamic L3 (`1190.4 -> 1516.8 MHz`), `NO_HRTICK`, THP `madvise`, GPU
    `315-550 MHz`.
  - **Performance:** `performance` governor, `cpu4` `state2` disabled (`00001000`), kernel L3 at
    `1516.8 MHz`, `HRTICK` enabled, THP `always`, GPU `315-550 MHz`.
  - **Extra Performance (`gts7fe-extra-performance on`):** Performance + GPU floor pinned at
    `550 MHz` + PM QoS `cpu_dma_latency=0` (beneficial for latency-bound / bursty GPU workloads:
    `vkmark` +7.4%, latency-bound `vkcube` ~2x; +0.06 W at idle).

### 4. Memory (`gts7fe-zram.service`, `gts7fe-mglru.service`)

- `gts7fe-zram.service` selects `zstd` when available (falling back to `lz4` on older kernels).
- `gts7fe-mglru.service` enables `/sys/kernel/mm/lru_gen/enabled` when compiled in.
- Live desktop/gaming zram compression ratio measured 5.9-6.8x (vs ~3x LZ4).

### 5. Gaming & translation helper (`s7fe-game-boost`)

- `s7fe-game-boost <cmd>` launches a game and all child threads with `uclampset -m 1024`, keeping
  render/driver threads on Gold/Prime cores (`cpu4-7`) and raising L3 to `1516.8 MHz` even in
  Balanced while background tasks remain energy-efficient.
- `s7fe-game-boost --gl <cmd>` additionally exports `vblank_mode=0 mesa_glthread=true` for OpenGL /
  WineD3D games under Wayland/XWayland. Because Wayland compositors already present tear-free,
  avoiding GL `SwapInterval(1)` prevents 60 Hz vblank quantization stalls on ~20 ms frames.
- Mesa `26.1.6` from `trixie-backports` provides +12-18% Vulkan throughput over Debian 13's `25.0.7`.

## Measured gains (one SM-T733 unit)

Genuine head-to-head comparison between the earlier Phase One performance kernel (`HZ=250`, no
`HIGH_RES_TIMERS`, no ThinLTO, L3 stuck at 1190 MHz, LZ4 zram, classic LRU, `cpu0-6` `state2` off)
and the final Phase Three kernel + userspace:

| Benchmark | Earlier kernel | Final kernel + tuning | Change |
|---|---:|---:|---:|
| `nanosleep(1 ms)` overshoot | 3,000 us | 54 us (p99 55 us) | -98% |
| 60 Hz absolute pacing late (p50 / p99) | 2,231 / 4,082 us | 246 / 595 us | ~9x lower |
| `cyclictest` RT idle (avg / max) | 2,521 / 4,092-5,410 us | 6 / 2,029 us | -99.8% avg |
| `cyclictest` RT under `hackbench` (avg) | 2,748 us | 21 us | -99.2% |
| 7-Zip prime / 8-thread | 4,811 / 23,351 | 4,840 / 23,497-24,013 | +0.6% / +1.7% |
| Native `xz` 8-thread | 3.37 s | 3.05-3.06 s | -9.4% |
| FEX `xz` 8-thread | 4.25 s | 3.85-3.97 s | -8.0% |
| DRAM pointer chase (64 MiB / 16 MiB) | 133.1 / 111.6 ns | 128.2 / 106.6 ns | -3.7% / -4.5% |
| `vkmark` (Adreno 642L auto 315-550 MHz) | 3,903 | 4,073 | +4.4% (+17% vs Mesa 25.0.7) |
| `vkmark` (GPU pinned 550 MHz) | — | 4,327 | +10.9% |
| Memory pressure throughput (2.6 GB on 3.2 GiB) | 18.2-18.6 M ops/s | 35.5-35.6 M ops/s | ~2x |
| Memory pressure full-stall / 30 s | 4.0-4.2 s | 0.19-0.38 s | -90% |
| MudRunner (Proton 11 ARM64 / FEX / WineD3D, 3x default) | 36.36 FPS (1% low 30.06) | 38.40 FPS (1% low 34.73) | +5.6% (+15.5% 1% low) |
| MudRunner (`s7fe-game-boost --gl`, 3x) | 36.36 FPS (p99 51-65 ms) | 47.76 FPS (1% low 46.13, p99 25-27 ms) | +31.4% (+53.5% 1% low, -57% p99) |

## Power, thermals and suspend (on battery)

- **Desktop idle (brightness 78/255):** Power Saver `2.210 W`, Balanced `2.221 W`, Performance
  `2.222 W`, Extra Performance `2.280 W`.
- **Screen-off awake (Balanced):** `1.106 W`.
- **Sustained 4x big-core + GPU load (60 s):** `7.078 W`, `cpu7` 66 C, GPU 56 C, DDR 58 C.
- **Unattended 60 s `s2idle` suspend/resume (RTC wake):** 59.92 / 60.16 s suspended, 0 spurious
  wakes (`suspend_stats 1/0`), Wi-Fi, Bluetooth, GPU and dynamic L3 all recovered cleanly.
- **Balanced + `s7fe-game-boost` under 60 Hz load:** 4.2x faster frame completion (`10.6 -> 2.5 ms`
  p50) at virtually identical battery draw (`2.28-2.30 W` vs `2.28-2.29 W`).

## FurMark on the Adreno 642L (investigation, one SM-T733 unit)

FurMark 2.11 `furmark-gl` (native AArch64, no translation, no Flatpak) runs on **freedreno** (OpenGL
4.6 compatibility, Mesa 26.1.6, renderer name `Adreno 7c+ Gen 3`, chip id 0x06030500). About 6-7 FPS
at 1280x800 is **expected for this workload, not a regression or a bottleneck in the driver**:

| Window | FPS (no shim) | GPU at 550 MHz |
|---|---|---|
| 320x200 | 9 | 99% |
| 640x400 | 9 | 99% |
| 1280x800 | 7 | 99% |
| 1920x1200 | 5 | 99% |

- **Not pixel-bound.** A 36x pixel range changes FPS by under 2x: roughly 100 ms per frame is
  resolution-independent geometry/vertex work. The `furmark-knot-gl` demo runs at 2 FPS.
- **Same as before the native display work.** 5.4 + Zink/Turnip (Mesa 25.0.7) recorded 9 FPS at
  800x600 and 3 FPS at 1920x1080; 7.3.5 + freedreno gives 9 FPS at 640x400 and 5 FPS at 1920x1200.
- **Not CPU, thermal, profile, memory-mode or compositor limited.** FurMark uses 4-5% of one core;
  GPU 44-58 C against a 95 C passive trip point; Balanced, Performance and Extra Performance all give
  7 FPS (the GPU ceiling is 550 MHz in all three); `FD_MESA_DEBUG=gmem` vs `nogmem` both 9 FPS (`nobin`
  halves it); `--vsync 0` no change; backface culling (`--furmark-bfc 1`) +11%.
- **The old GLX readback shim was costing ~30%.** The FurMark launcher preloaded
  `s7fe-glx-readback.so` (written for 5.4 Zink/KGSL, where presenting was broken). It replaces
  `glXSwapBuffers` with a blocking `glReadPixels`, a CPU flip and `XPutImage`. On mainline it is
  unnecessary: without it the window displays correctly. Measured 5 -> 7 FPS at 1280x800 and the GPU
  went from 89% to 99% busy. The FurMark launcher now loads it on 5.4.* kernels only
  (`S7FE_FURMARK_SHIM=1` forces it).
- **Vulkan (`furmark-vk`) is not usable.** At 1280x720 and 640x480 it raised Adreno faults
  (`gpu fault ... hangcheck recover!`), each followed by about 20 s of stuttering desktop resets
  (Turnip 26.1.6 on this kernel). No Vulkan FPS exists to compare, and Zink/Turnip was not re-run
  for the same reason. Root cause is unresolved.
- **Status:** FurMark OpenGL improved from about 5 to 7 FPS at 1280x800 (launcher change only). FurMark
  Vulkan currently produces GPU faults and needs further investigation.
- No comparable published FurMark 2 result for an Adreno 642L was found. Not measured: shader ALU
  vs vertex split inside the GPU, DDR bandwidth counters (the GPU interconnect vote was a constant
  8.37 GB/s peak, avg 0). No clock or voltage settings were changed.

## Overclocking ceilings and caveats

- **CPU:** The SM7325 CPUCP firmware holds higher frequency tables (`2016 / 2611 / 3014.4 MHz`),
  but signed boot firmware (XBL) selects the `1804.8 / 2400 / 2400 MHz` table (selector 3) from
  hardware fuses; the Linux-visible EPSS LUT is read-only.
- **GPU:** Speed-bin fuse 117 (`0x75`) places the tested Adreno 642L in the `550 MHz` bin. `552 MHz`
  at `L224` runs, while `566 MHz` and `608 MHz` (`L192`/`L224`/`L256`) lock up or hit GMU watchdog.
- **DXVK on 4 GB RAM:** Games making >128 MiB single Vulkan allocations (such as MudRunner's
  170.7 MiB request) can exhaust Turnip's 1.6 GiB heap budget; WineD3D OpenGL +
  `s7fe-game-boost --gl` avoids this.
- **Not yet physically re-verified after the final kernel:** touchscreen/S Pen drawing, speaker/mic
  output, Xbox BLE controller rumble (`CONFIG_HID_MICROSOFT`), USB-C hotplug, and overnight sleep
  battery drain.
