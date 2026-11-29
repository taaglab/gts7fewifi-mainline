# SPDX-License-Identifier: GPL-2.0-only
"""Ensure the built-in panel is upright (transform 3). If Mutter already restored
that from ~/.config/monitors.xml, do nothing, so the owner's own scale choice is
kept. Otherwise apply transform 3 at the owner's 5.4 scale (1.75) TEMPORARILY
(method 1): a persistent apply makes GNOME show "Keep these display settings?" and
revert after 20 s if nobody confirms. With the built-in panel (base4+) GNOME restores
the owner's saved scale itself and the accelerometer handles rotation."""
import time
from gi.repository import Gio, GLib

NAME = "org.gnome.Mutter.DisplayConfig"; PATH = "/org/gnome/Mutter/DisplayConfig"
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

def call(method, args=None):
    return bus.call_sync(NAME, PATH, NAME, method, args, None,
                         Gio.DBusCallFlags.NONE, 4000, None).unpack()

for _ in range(90):
    try:
        state = call("GetCurrentState"); break
    except GLib.Error:
        time.sleep(1)
else:
    raise SystemExit("Mutter DisplayConfig did not appear")

serial, monitors, logical, properties = state
if len(monitors) != 1 or len(logical) != 1:
    raise SystemExit("expected exactly one display")
x, y, scale, transform, primary, specs, _ = logical[0]
print(f"current transform {transform}, scale {scale}")
if transform == 3 or abs(scale - 1.0) > 0.01:
    print("saved configuration restored by GNOME; leaving it alone")
    raise SystemExit(0)
spec, modes, _ = monitors[0]
mode, = [m[0] for m in modes if m[-1].get("is-current", False)]
scales = [m for m in modes if m[0] == mode][0][-2]
scale = min(scales, key=lambda v: abs(v - 1.75))
opts = {}
if properties.get("supports-changing-layout-mode", False):
    opts["layout-mode"] = GLib.Variant("u", properties["layout-mode"])
args = GLib.Variant("(uua(iiduba(ssa{sv}))a{sv})",
                    (serial, 1, [(x, y, scale, 3, primary, [(spec[0], mode, {})])], opts))
call("ApplyMonitorsConfig", args)
now = call("GetCurrentState")[2][0]
print(f"applied temporarily: transform {now[3]}, scale {now[2]}")
