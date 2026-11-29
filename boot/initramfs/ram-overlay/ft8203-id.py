#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Start the FT8203 RAM application and publish diagnostic touch events."""

import ctypes
import fcntl
import glob
import hashlib
from pathlib import Path
import os
import re
import struct
import sys
import time

_TRANSFER = struct.Struct("=QQIIHBBBBBB")
# Linux SPI_IOC_MESSAGE(1) on arm64: SPI magic and one spi_ioc_transfer.
_SPI_MESSAGE = 0x40006B00 | (_TRANSFER.size << 16)

def wire_crc(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0x8408 if crc & 1 else 0)
    return crc

def transfer_spi(fd: int, request: bytes, count: int) -> bytes:
    tx = ctypes.create_string_buffer(request, count)
    rx = ctypes.create_string_buffer(count)
    transfer = bytearray(_TRANSFER.pack(
        ctypes.addressof(tx), ctypes.addressof(rx), count, 6_000_000,
        0, 8, 0, 0, 0, 0, 0,
    ))
    if fcntl.ioctl(fd, _SPI_MESSAGE, transfer) != count:
        raise OSError(f"short SPI transfer for register 0x{request[0]:02x}")
    time.sleep(0.0002)
    if rx.raw[3] & 0xA0:
        raise ValueError(f"invalid status: {rx.raw.hex()}")
    return rx.raw

def read_register(fd: int, address: int, size: int = 1) -> bytes:
    reply = transfer_spi(fd, bytes((address, 0xA0, 0, size)), 9 + size)
    value = reply[7:7 + size]
    if int.from_bytes(reply[-2:], "little") != wire_crc(value):
        raise ValueError(f"invalid CRC for 0x{address:02x}: {reply.hex()}")
    return value

def reset_line() -> int:
    chips = []
    for path in glob.glob("/dev/gpiochip*"):
        device = os.stat(path).st_rdev
        sysfs = os.path.realpath(f"/sys/dev/char/{os.major(device)}:{os.minor(device)}")
        # Shared GPIO proxy devices are descendants of TLMM too. Select
        # the real controller by its own firmware node, then check the
        # chip line count before requesting the unchanged reset line 50.
        provider = os.path.realpath(os.path.join(sysfs, "of_node"))
        if provider != "/sys/firmware/devicetree/base/soc@0/pinctrl@f100000":
            continue
        info = bytearray(68)
        with open(path, "rb") as chip:
            fcntl.ioctl(chip, 0x8044B401, info)
        if struct.unpack_from("=I", info, 64)[0] == 176:
            chips.append(path)
    if len(chips) != 1:
        raise OSError("could not uniquely identify the Snapdragon TLMM gpiochip")
    request = bytearray(592)
    struct.pack_into("=I", request, 0, 50)
    request[256:267] = b"s7fe-ft8203"
    # OUTPUT, one OUTPUT_VALUES attribute, initial physical level high.
    struct.pack_into("=QI", request, 288, 8, 1)
    struct.pack_into("=IIQQ", request, 320, 2, 0, 1, 1)
    struct.pack_into("=I", request, 560, 1)
    with open(chips[0], "rb") as chip:
        fcntl.ioctl(chip, 0xC250B407, request)
    return struct.unpack_from("=i", request, 588)[0]

def boot_id(fd: int) -> bytes:
    line = reset_line()
    try:
        fcntl.ioctl(line, 0xC010B40F, struct.pack("=QQ", 0, 1))
        try:
            time.sleep(0.001)
        finally:
            fcntl.ioctl(line, 0xC010B40F, struct.pack("=QQ", 1, 1))
        time.sleep(0.012)
        transfer_spi(fd, bytes.fromhex("55 00 00 01 00 00 00 aa"), 8)
        time.sleep(0.012)
        return read_register(fd, 0x90, 2)
    finally:
        os.close(line)

FIRMWARE_SHA = "5f5b1154760cf0a167dab08ca118511a37f80fae1edb66411feb20d0e77a9b34"

def firmware() -> bytes:
    image = Path(__file__).with_name("ft8203.bin").read_bytes()
    if hashlib.sha256(image).hexdigest() != FIRMWARE_SHA:
        raise ValueError("unexpected FT8203 firmware hash")
    length, complement = struct.unpack_from(">HH", image, 0x100)
    if length + complement != 0xFFFF or length * 2 != len(image):
        raise ValueError("unexpected FT8203 PRAM layout")
    return image

def command(fd: int, code: int, data: bytes = b"") -> None:
    header = bytes((code, 0)) + len(data).to_bytes(2, "big")
    request = header + (bytes(3) + data if data else b"")
    transfer_spi(fd, request, len(request))

def ecc(data: bytes) -> int:
    result = 0
    for (word,) in struct.iter_unpack(">H", data):
        result ^= word
        for _ in range(16):
            result = (result >> 1) ^ (0x8408 if result & 1 else 0)
    return result

def load_application(fd: int) -> None:
    image = firmware()
    chip = boot_id(fd)
    print(f"FT8203 boot ID {chip.hex(' ')}")
    if chip != bytes.fromhex("82 01"):
        raise ValueError("RAM loading requires vendor ROM ID 82 01")
    # A 4088-byte payload plus the seven-byte SPI header fits spidev's 4 KiB buffer.
    for offset in range(0, len(image), 4088):
        command(fd, 0xAD, offset.to_bytes(3, "big"))
        command(fd, 0xAE, image[offset:offset + 4088])
    for offset in range(0, len(image), 128 * 1024):
        data = image[offset:offset + 128 * 1024]
        command(fd, 0xCC, offset.to_bytes(3, "big") + len(data).to_bytes(3, "big"))
        time.sleep(0.002)
        for _ in range(100):
            if read_register(fd, 0xCE) == b"\xa5":
                break
            time.sleep(0.001)
        else:
            raise ValueError("FT8203 RAM ECC timed out")
        if int.from_bytes(read_register(fd, 0xCD, 2), "big") != ecc(data):
            raise ValueError("FT8203 RAM ECC mismatch")
    command(fd, 0x08)
    time.sleep(0.010)

def application_id(fd: int) -> bytes:
    return read_register(fd, 0xA3)

ABS_X, ABS_Y, MT_SLOT, MT_X, MT_Y, MT_ID = 0, 1, 47, 53, 54, 57
BTN_TOUCH = 330

def open_input() -> int:
    fd = os.open("/dev/uinput", os.O_WRONLY | os.O_CLOEXEC)
    try:
        for kind in (1, 3):
            fcntl.ioctl(fd, 0x40045564, kind)  # UI_SET_EVBIT
        fcntl.ioctl(fd, 0x40045565, BTN_TOUCH)
        fcntl.ioctl(fd, 0x4004556E, 1)  # UI_SET_PROPBIT: INPUT_PROP_DIRECT
        maxima = [0] * 64
        for axis, limit in ((ABS_X, 1599), (ABS_Y, 2559), (MT_SLOT, 9),
                            (MT_X, 1599), (MT_Y, 2559), (MT_ID, 65535)):
            fcntl.ioctl(fd, 0x40045567, axis)
            maxima[axis] = limit
        os.write(fd, struct.pack("=80sHHHHI256i", b"FT8203 diagnostic touchscreen",
                                 0x1C, 0, 0x8203, 1, 0, *maxima, *([0] * 192)))
        fcntl.ioctl(fd, 0x5501)  # UI_DEV_CREATE
        return fd
    except BaseException:
        os.close(fd)
        raise

def contacts(report: bytes) -> dict[int, tuple[int, int]]:
    count = report[1] & 15
    if count > 10:
        raise ValueError("invalid touch count")
    points = {}
    for index in range(10):
        xh, xl, yh, yl, _, _ = report[2 + index * 6:8 + index * 6]
        slot = yh >> 4
        if slot >= 10:
            break
        if xh >> 6 not in (0, 2):
            continue
        x, y = ((xh & 15) << 8) | xl, ((yh & 15) << 8) | yl
        if x >= 1600 or y >= 2560 or slot in points:
            raise ValueError("invalid touch coordinates or slot")
        points[slot] = (x, y)
    if len(points) != count:
        raise ValueError("touch count mismatch")
    return points

def publish(fd: int, previous: dict, current: dict, sequence: int) -> int:
    if current == previous:
        return sequence
    events = [(1, BTN_TOUCH, int(bool(current)))]
    for slot in sorted(previous.keys() | current.keys()):
        events.append((3, MT_SLOT, slot))
        if slot not in current:
            events.append((3, MT_ID, -1))
            continue
        if slot not in previous:
            sequence = (sequence + 1) & 65535
            events.append((3, MT_ID, sequence))
        x, y = current[slot]
        events.extend(((3, MT_X, x), (3, MT_Y, y)))
    if current:
        x, y = current[min(current)]
        events.extend(((3, ABS_X, x), (3, ABS_Y, y)))
    events.append((0, 0, 0))
    os.write(fd, b"".join(struct.pack("=qqHHi", 0, 0, *event) for event in events))
    return sequence

def report_touches(spi: int) -> None:
    fd = open_input()
    previous, sequence, errors = {}, 0, 0
    print("FT8203 diagnostic input ready", flush=True)
    try:
        while True:
            try:
                report = read_register(spi, 0x01, 90)
                current = contacts(report)
            except (ValueError, OSError) as exc:
                if errors == 0:
                    print(f"Waiting for a valid report: {exc}; prefix={locals().get('report', b'')[:16].hex()}", flush=True)
                errors += 1
                if errors >= 3:
                    sequence = publish(fd, previous, {}, sequence)
                    previous = {}
            else:
                sequence = publish(fd, previous, current, sequence)
                previous, errors = current, 0
            time.sleep(0.016)
    finally:
        os.close(fd)

def main() -> int:
    if sys.argv[1:] == ["--self-test"]:
        firmware()
        return int(wire_crc(b"123456789") != 0x6F91 or _SPI_MESSAGE != 0x40206B00)
    if len(sys.argv) != 2 or not re.fullmatch(r"/dev/spidev[0-9]+\.1", sys.argv[1]):
        return 2
    try:
        fd = os.open(sys.argv[1], os.O_RDWR | os.O_CLOEXEC)
        try:
            try:
                active = application_id(fd) == bytes.fromhex("82")
            except (OSError, ValueError):
                active = False
            if not active:
                load_application(fd)
                for attempt in range(100):
                    try:
                        if application_id(fd) == bytes.fromhex("82"):
                            break
                    except (OSError, ValueError) as exc:
                        if attempt in (0, 49, 99):
                            print(f"APP poll {attempt}: {exc}", flush=True)
                    time.sleep(0.010)
                else:
                    raise ValueError("application high ID 82 did not appear after RAM start")
            print("FT8203 application high ID 82", flush=True)
            try:
                print(f"Application low ID: {read_register(fd, 0x9F).hex()}", flush=True)
            except (OSError, ValueError) as exc:
                print(f"Application low ID unavailable: {exc}", flush=True)
            report_touches(fd)
        finally:
            os.close(fd)
    except (OSError, ValueError) as exc:
        print(f"FT8203 diagnostic failed: {exc}", file=sys.stderr, flush=True)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
