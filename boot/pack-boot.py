#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""Put uniLoader into an Android v2 boot image, keeping the stock header,
outer ramdisk, recovery DTBO and DTBs.  pack-boot.py STOCK SHIM BLOBDIR OUT"""
import hashlib, struct, sys
from pathlib import Path

stock, shim_path, blobs, out = sys.argv[1:]
old = Path(stock).read_bytes()
shim = bytearray(Path(shim_path).read_bytes())
header = bytearray(old[:4096])
assert old[:8] == b'ANDROID!' and shim[56:60] == b'ARMd', 'unexpected stock image or loader'
struct.pack_into('<Q', shim, 8, struct.unpack_from('<Q', old, 4096 + 8)[0])
kernel, _, ramdisk, _, second = struct.unpack_from('<5I', old, 8)
dtbo, off, _, dtb = struct.unpack_from('<IQII', old, 1632)
align = lambda n: (n + 4095) & ~4095
ram_off = 4096 + align(kernel)
assert second == 0 and dtbo == 0 and off == 0, 'stock image has parts this packer does not handle'
dtb_off = ram_off + align(ramdisk)
marker = old[dtb_off + align(dtb):][:16]
assert marker == b'SEANDROIDENFORCE', 'Samsung trailer not found'
parts = (shim, old[ram_off:][:ramdisk], b'', b'', old[dtb_off:][:dtb])
for name in ('Image', 'dtb', 'ramdisk'):
    assert Path(blobs, name).read_bytes() in shim, f'loader does not contain {name}'
digest = hashlib.sha1()
for p in parts:
    digest.update(p)
    digest.update(struct.pack('<I', len(p)))
struct.pack_into('<I', header, 8, len(shim))
header[576:608] = digest.digest().ljust(32, b'\0')
payload = header + b''.join(p + bytes(-len(p) % 4096) for p in parts) + marker
assert len(payload) + 65536 < len(old), 'image too large for the partition'
Path(out).write_bytes(payload)
print(f'packed {len(payload):,} bytes')
