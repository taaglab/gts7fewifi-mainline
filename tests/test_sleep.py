# SPDX-License-Identifier: GPL-2.0-only
import importlib.machinery, importlib.util, json, os, time
l = importlib.machinery.SourceFileLoader('pk', 'gts7fe-powerkey')
pk = importlib.util.module_from_spec(importlib.util.spec_from_loader('pk', l)); l.exec_module(pk)
pk.log = lambda *a: None
pk.allow_bluetooth_wake = lambda: None
pk.fcntl.ioctl = lambda *a: 0
real_open, real_close = os.open, os.close
pk.os.open = lambda p, f: real_open('/dev/null', os.O_RDONLY) if p == '/dev/tty0' else real_open(p, f)
pk.GRACE = 0
r, w = os.pipe()
def cycle(results):
    it = iter(results); pk.suspend_once = lambda: next(it)
    return pk.suspend_until_user_wake(r)
assert cycle([(True, 'pmic_pwrkey')]) == 'user'
assert cycle([(True, 'smp2p'), (True, 'pm8xxx_rtc_alarm'), (True, '99c000.serial:wakeup')]) == 'user'
assert cycle([(False, '99c000.serial:wakeup')] + [(False, 'unknown')] * 20) == 'failed'
assert cycle([(False, 'pmic_pwrkey')]) == 'user'
os.write(w, b'x'); assert cycle([]) == 'user'     # queued key press: do not suspend
pk.POWER_STATE = pk.Path('power.json'); pk.run = lambda *c: json.dumps({'data': [[['sleep', 'a', 'b', 'delay', 0, 1]]]})
real_read = pk.Path.read_text
pk.Path.read_text = lambda self, *a, **k: 'freeze mem' if str(self) == '/sys/power/state' else real_read(self, *a, **k)
def power(usb, age=0): pk.POWER_STATE.write_text(json.dumps({'ok': True, 'usb_power': usb, 'time': time.time() - age}))
power(False); assert pk.sleep_obstacle() is None
power(True); assert pk.sleep_obstacle() == 'on external power'
power(False, 60); assert pk.sleep_obstacle() == 'power state unknown'
power(False); pk.run = lambda *c: json.dumps({'data': [[['sleep', 'x', 'y', 'block', 0, 1]]]}); assert pk.sleep_obstacle().startswith('inhibited')
os.remove('power.json')
print('sleep logic checks pass')
