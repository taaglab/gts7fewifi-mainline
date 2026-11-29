#!/usr/bin/python3
# SPDX-License-Identifier: GPL-2.0-only
"""lp_extents.py SUPER - prints 'name byte_offset byte_size' for each logical partition
(Android dynamic partitions, slot 0) that is a single linear extent. Read-only."""
import struct, sys
f = open(sys.argv[1], 'rb')
f.seek(4096); g = f.read(4096)
if struct.unpack_from('<I', g, 0)[0] != 0x616c4467: sys.exit('not an Android super partition')
f.seek(12288); h = f.read(256)
if struct.unpack_from('<I', h, 0)[0] != 0x414c5030: sys.exit('bad metadata header')
hsize = struct.unpack_from('<I', h, 8)[0]
tbl = lambda o: struct.unpack_from('<III', h, o)
parts_d, ext_d = tbl(80), tbl(92)
f.seek(12288 + hsize); t = f.read(struct.unpack_from('<I', h, 44)[0])
exts = [struct.unpack_from('<QIQI', t, ext_d[0] + i * ext_d[2]) for i in range(ext_d[1])]
for i in range(parts_d[1]):
    o = parts_d[0] + i * parts_d[2]
    name = t[o:o + 36].split(b'\0')[0].decode()
    attr, fe, ne, gi = struct.unpack_from('<IIII', t, o + 36)
    e = exts[fe:fe + ne]
    if ne == 1 and e[0][1] == 0:
        print(name, e[0][2] * 512, e[0][0] * 512)
