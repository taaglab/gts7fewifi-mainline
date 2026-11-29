#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Copy the proprietary firmware this port needs from YOUR OWN tablet.

Nothing proprietary is shipped in this repository. Mount (read-only) or unpack
your tablet's partitions, BEFORE repartitioning or overwriting Android:

  apnhlos, modem   vfat partitions of the same names
  dsp              ext4 partition "dsp"
  vendor, odm      logical partitions inside "super" (see tools/lp_extents.py)

then run, for example:

  extract-firmware.py --out ./firmware apnhlos=/mnt/apnhlos modem=/mnt/modem \\
      dsp=/mnt/dsp vendor=/mnt/vendor odm=/mnt/odm

Copy the contents of ./firmware to /usr/lib/firmware on the Debian system.
The per-device speaker calibration is made by prepare-speaker-calibration.py.
"""
import argparse, hashlib, pathlib, shutil, sys

a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument('--out', required=True, type=pathlib.Path)
a.add_argument('sources', nargs='+', metavar='NAME=DIR')
args = a.parse_args()
src = {k: pathlib.Path(v) for k, v in (s.split('=', 1) for s in args.sources)}

missing, different, copied = [], [], 0
for line in (pathlib.Path(__file__).parent / 'firmware-map.tsv').read_text().splitlines():
    if line.startswith('#'):
        continue
    dest, name, rel, want = line.split('\t')
    path = src[name] / rel if name in src else None
    if path is None or not path.is_file():
        missing.append(f'{dest}  <-  {name}:{rel}')
        continue
    out = args.out / dest
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, out)
    copied += 1
    if hashlib.sha256(out.read_bytes()).hexdigest() != want:
        different.append(dest)
print(f'copied {copied}, missing {len(missing)}, different from the tested firmware version {len(different)}')
for m in missing:
    print('  missing', m)
for d in different:
    print('  differs', d)
if any('cs35l45' in d for d in different):
    print('WARNING: the speaker driver accepts only the tested cs35l45 firmware; speakers will stay off.')
sys.exit(1 if missing else 0)
