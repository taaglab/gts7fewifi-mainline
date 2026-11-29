# SPDX-License-Identifier: GPL-2.0-only
import importlib.machinery, importlib.util
l = importlib.machinery.SourceFileLoader('pk', 'gts7fe-powerkey')
pk = importlib.util.module_from_spec(importlib.util.spec_from_loader('pk', l)); l.exec_module(pk)
assert pk.Panel.pwm(2) == 32 and pk.Panel.pwm(125) == 1199 and pk.Panel.pwm(187) >> 4 == 0x87
calls = []
class P:
    def set(self, v): calls.append(('level', v))
pk.Panel = P
pk.STATE = pk.Path('state.json')
pk.get_profile = lambda: 'balanced'
pk.set_profile = lambda n: calls.append(('profile', n))
pk.mutter_power = lambda m: calls.append(('mutter', m))
pk.event_nodes = lambda: iter(())
s = pk.Screen(); s.turn_off(); assert s.off and pk.STATE.exists()
s.turn_on(); assert not s.off and not pk.STATE.exists()
assert calls == [('level', 2), ('mutter', 3), ('profile', 'power-saver'), ('profile', 'balanced'), ('mutter', 0), ('level', 125)], calls
print('offline checks pass')

d = pk.Path('bl'); d.mkdir(exist_ok=True); (d / 'bl_power').write_text('0')
pk.KernelBacklight.PATH = d
s = pk.Screen(); assert isinstance(s.panel, pk.KernelBacklight)
s.turn_off(); assert (d / 'bl_power').read_text() == '4'
s.turn_on(); assert (d / 'bl_power').read_text() == '0'
print('kernel backlight checks pass')
