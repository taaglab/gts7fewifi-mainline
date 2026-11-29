#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Make the per-device speaker calibration files from YOUR tablet's sec_efs.

Reads only. Run as root on the tablet:
  prepare-speaker-calibration.py [/dev/disk/by-partlabel/sec_efs] [OUTPUT_DIR]
Never copy another tablet's calibration: the amplifiers' protection uses it.
"""
import os, struct, subprocess, sys, zlib
from pathlib import Path

dev = sys.argv[1] if len(sys.argv) > 1 else '/dev/disk/by-partlabel/sec_efs'
root = Path(sys.argv[2] if len(sys.argv) > 2 else '/usr/lib/firmware/cirrus/gts7fewifi')
values = {}
for name in ('rdc_cal', 'rdc_cal_r', 'temp_cal', 'vsc_cal', 'vsc_cal_r', 'isc_cal', 'isc_cal_r'):
    data = subprocess.check_output(['debugfs', '-R', 'cat /cirrus/' + name, dev], stderr=subprocess.DEVNULL)
    raw = data.rstrip(b'\0\r\n\t ')
    if not raw.isdigit():
        sys.exit(f'{name}: not the expected decimal text; stopping')
    values[name] = int(raw, 10)
if values['rdc_cal'] == values['rdc_cal_r'] or not all(
        0 < values[n] < 0x1000000 and values[n] != 8580 for n in ('rdc_cal', 'rdc_cal_r')):
    sys.exit('calibration looks like a default or is out of range; stopping')
if any(values[n] for n in ('vsc_cal', 'vsc_cal_r', 'isc_cal', 'isc_cal_r')):
    sys.exit('this unit has VSC/ISC calibration, which was not handled or tested; stopping')

root.mkdir(parents=True, exist_ok=True)
os.chmod(root, 0o700)
for side, addr, key in (('left', 0x30, 'rdc_cal'), ('right', 0x31, 'rdc_cal_r')):
    prefix = struct.pack('>4sHHIIII', b'GT7C', 1, addr, 0x35a460, 0x4fa00, values[key], values['temp_cal'])
    path = root / f'{side}-calibration.bin'
    if path.exists():
        sys.exit(f'{path} already exists; not overwriting')
    path.write_bytes(prefix + struct.pack('>I', zlib.crc32(prefix)))
    os.chmod(path, 0o600)
    print(f'{side}: written')
