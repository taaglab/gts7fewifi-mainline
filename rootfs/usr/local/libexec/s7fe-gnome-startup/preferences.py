# SPDX-License-Identifier: GPL-2.0-only
from gi.repository import Gio

def add_setting(schema, key, value):
    settings = Gio.Settings.new(schema)
    current = settings.get_strv(key)
    if value not in current and not settings.set_strv(key, [*current, value]):
        raise RuntimeError(f"Could not update {schema} {key}")

add_setting("org.gnome.mutter", "experimental-features", "scale-monitor-framebuffer")
add_setting("org.gnome.shell", "enabled-extensions", "desktop-at-login@s7fe.local")
Gio.Settings.sync()
