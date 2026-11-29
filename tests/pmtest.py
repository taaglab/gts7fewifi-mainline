#!/usr/bin/python3 -I
# SPDX-License-Identifier: GPL-2.0-only
"""pmtest.py LEVEL: one /sys/power/pm_test cycle (auto-resumes), VT switching locked."""
import fcntl, os, sys, time
level = sys.argv[1]
log = open(f'/var/log/s7fe-pmtest-{level}.log', 'w')
def say(m): print(time.strftime('%T'), m, file=log, flush=True); os.fsync(log.fileno())
def w(p, v): open(p, 'w').write(v)
k = os.open('/dev/kmsg', os.O_RDONLY | os.O_NONBLOCK); os.lseek(k, 0, os.SEEK_END)
tty = os.open('/dev/tty0', os.O_RDWR | os.O_NOCTTY)
os.sync(); say(f'starting {level}')
try:
    fcntl.ioctl(tty, 0x560B)                      # VT_LOCKSWITCH (Mutter leak on 5.4)
    w('/sys/power/pm_debug_messages', '1')
    w('/sys/power/pm_test', level)
    t = time.monotonic()
    try:
        w('/sys/power/state', 'freeze')
        say(f'returned OK after {time.monotonic() - t:.1f}s')
    except OSError as e:
        say(f'FAILED: {e}')
finally:
    w('/sys/power/pm_test', 'none')
    fcntl.ioctl(tty, 0x560C)
    while True:
        try: r = os.read(k, 8192).decode(errors='replace')
        except BlockingIOError: break
        except OSError: continue
        msg = r.split(';', 1)[-1].split('\n')[0]
        if not any(x in msg for x in ('_set_opp', 'fwnode', 'bus: ', 'device: ')):
            print(msg, file=log)
    say('done')
