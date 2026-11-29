# SPDX-License-Identifier: GPL-2.0-only
import sys
from gi.repository import Gio, GLib

name = "org.gnome.Mutter.DisplayConfig"
path = "/org/gnome/Mutter/DisplayConfig"
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

def call(method, args=None):
    return bus.call_sync(name, path, name, method, args, None,
                         Gio.DBusCallFlags.NONE, 4000, None).unpack()

serial, monitors, logical, properties = call("GetCurrentState")
if len(monitors) != 1 or len(logical) != 1 or len(logical[0][5]) != 1:
    raise SystemExit("expected exactly one display")
spec, modes, _ = monitors[0]
mode, = [item[0] for item in modes if item[-1].get("is-current", False)]
x, y, scale, old, primary, specs, _ = logical[0]
assert specs[0] == spec and old in range(4)
new = (old + int(sys.argv[1])) % 4
opts = {}
if properties.get("supports-changing-layout-mode", False):
    opts["layout-mode"] = GLib.Variant("u", properties["layout-mode"])
args = GLib.Variant("(uua(iiduba(ssa{sv}))a{sv})",
                    (serial, 1, [(x, y, scale, new, primary, [(spec[0], mode, {})])], opts))
call("ApplyMonitorsConfig", args)
actual = call("GetCurrentState")[2][0][3]
print(f"{spec[0]} {mode}: transform {old} -> {actual}")
assert actual == new
