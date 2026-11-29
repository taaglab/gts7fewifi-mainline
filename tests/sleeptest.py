#!/usr/bin/python3 -IB
# SPDX-License-Identifier: GPL-2.0-only
"""sleeptest.py SECONDS TAG: real s2idle with an RTC wake alarm, VT switching locked."""
import fcntl, os, sys, time
secs, tag = int(sys.argv[1]), sys.argv[2]
log = open(f'/var/log/s7fe-sleeptest-{tag}.log', 'w')
def say(*m): print(time.strftime('%T'), *m, file=log, flush=True); os.fsync(log.fileno())
def r(p):
    try: return open(p).read().strip()
    except OSError as e: return f'({e.strerror})'
def w(p, v): open(p, 'w').write(v)
STATS = '/sys/kernel/debug/qcom_stats/'
def stats(): return {n: ' '.join(r(STATS + n).split()) for n in ('aosd', 'cxsd', 'ddr', 'apss', 'adsp', 'wpss')}
wake = '/sys/class/rtc/rtc0/wakealarm'
# Visible cue: dim the backlight for as long as the tablet is asleep.
import importlib.machinery, importlib.util
l = importlib.machinery.SourceFileLoader('pk', '/usr/local/sbin/gts7fe-powerkey')
pk = importlib.util.module_from_spec(importlib.util.spec_from_loader('pk', l)); l.exec_module(pk)
panel = pk.Panel()
before = stats()
tty = os.open('/dev/tty0', os.O_RDWR | os.O_NOCTTY)
os.sync(); say('starting', secs, 's')
try:
    fcntl.ioctl(tty, 0x560B)
    w('/sys/power/pm_debug_messages', '1')
    w(wake, '0'); w(wake, f'+{secs}')
    say('alarm set, now', r('/sys/class/rtc/rtc0/since_epoch'), 'alarm', r(wake))
    panel.set(2)
    m, b = time.clock_gettime(time.CLOCK_MONOTONIC), time.clock_gettime(time.CLOCK_BOOTTIME)
    try:
        w('/sys/power/state', 'freeze')
        say('write returned OK')
    except OSError as e:
        say('FAILED', e)
    dm, db = time.clock_gettime(time.CLOCK_MONOTONIC) - m, time.clock_gettime(time.CLOCK_BOOTTIME) - b
    say(f'elapsed {db:.1f}s, of which suspended {db - dm:.1f}s')
    say('pm_wakeup_irq', r('/sys/power/pm_wakeup_irq'))
    irq = r('/sys/power/pm_wakeup_irq')
    for line in open('/proc/interrupts'):
        if line.split(':')[0].strip() == irq: say('irq:', ' '.join(line.split()[9:]))
finally:
    panel.set(125)
    w(wake, '0')
    fcntl.ioctl(tty, 0x560C)
    after = stats()
    for n in before: say(n, 'before:', before[n], '| after:', after[n])
    say('done')
