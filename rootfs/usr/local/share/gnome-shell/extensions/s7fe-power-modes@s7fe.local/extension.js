// S7 FE Power Modes: extends GNOME 48's own Quick Settings "Power Mode" tile
// from three profiles to the tablet's seven modes. The tile and its menu are
// the stock ones, patched per instance and fully restored by disable().
//
// All decisions stay in gts7fe-power-profiles. This file only calls the same
// org.s7fe.PowerManager methods as `s7fe-power` (SetProfile, SetAutoMode) and
// shows its properties. The standard net.hadess/UPower PowerProfiles
// interface is never touched, so other applications are unaffected.
//
// If the extended interface is missing, the stock tile is left alone.

import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

// No translation catalogue is shipped; keep labels as plain strings.
const _ = s => s;

const BUS_NAME = 'org.freedesktop.UPower.PowerProfiles';
const OBJECT_PATH = '/org/s7fe/PowerManager';
const REASON = 'GNOME Quick Settings';

const ManagerProxy = Gio.DBusProxy.makeProxyWrapper(`
<node><interface name="org.s7fe.PowerManager">
  <method name="SetProfile"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="b" direction="out"/></method>
  <method name="SetAutoMode"><arg type="b" direction="in"/><arg type="b" direction="out"/></method>
  <property name="ActiveExtendedProfile" type="s" access="read"/>
  <property name="AutoMode" type="b" access="read"/>
  <property name="ManualOverride" type="b" access="read"/>
  <property name="TransitionReason" type="s" access="read"/>
</interface></node>`);

// `icon` is a stock theme icon name, or a file in icons/ (resolved at runtime).
const AUTO = 'auto';
// `short` is for the narrow tile subtitle (about 14 characters fit).
const MODES = [
    {id: AUTO, label: _('Automatic'), short: _('Automatic'), icon: 's7fe-automatic-symbolic.svg'},
    {id: 'extreme-battery-saver', label: _('Extreme Battery Saver'), short: _('Extreme Saver'), icon: 's7fe-extreme-battery-saver-symbolic.svg'},
    {id: 'battery-saver', label: _('Battery Saver'), short: _('Battery Saver'), icon: 'power-profile-power-saver-symbolic'},
    {id: 'adaptive-efficiency', label: _('Adaptive Efficiency'), short: _('Adaptive'), icon: 's7fe-adaptive-efficiency-symbolic.svg'},
    {id: 'balanced', label: _('Balanced'), short: _('Balanced'), icon: 'power-profile-balanced-symbolic'},
    {id: 'performance', label: _('Performance'), short: _('Performance'), icon: 'power-profile-performance-symbolic'},
    {id: 'extra-performance', label: _('Extra Performance'), short: _('Extra Perf.'), icon: 's7fe-extra-performance-symbolic.svg'},
];
const PROFILES = new Map(MODES.map(m => [m.id, m]));

// Patches one PowerProfilesToggle instance.
class ToggleController {
    constructor(toggle, proxy, iconFor, onToggleDestroyed) {
        this._toggle = toggle;
        this._proxy = proxy;
        this._iconFor = iconFor;
        this._items = new Map();
        this._lastManual = 'performance';
        this._active = false;
        this._dead = false;

        toggle._sync = () => this._sync();
        toggle._syncProfiles = () => this._rebuild();

        // Stock click handler writes GNOME's 3-profile property. Block it
        // (reversible) and use ours, which keeps Automatic reachable.
        GObject.signal_handlers_block_matched(toggle, {signalId: 'clicked'});
        this._clickedId = toggle.connect('clicked', () => this._onClicked());
        this._destroyId = toggle.connect('destroy', () => {
            this._dead = true;
            onToggleDestroyed();
        });

        this._rebuild();
        this._sync();
    }

    destroy() {
        const t = this._toggle;
        if (this._dead)
            return;
        this._dead = true;
        t.disconnect(this._clickedId);
        t.disconnect(this._destroyId);
        GObject.signal_handlers_unblock_matched(t, {signalId: 'clicked'});
        delete t._sync;
        delete t._syncProfiles;
        t._profileSection.removeAll();
        t._profileItems.clear();
        // The stock code never resets the title or a file-based icon, so do it
        // here, then let it rebuild its own three entries and state.
        t.set({title: _('Power Mode'), gicon: null});
        t.menu.setHeader('power-profile-balanced-symbolic', _('Power Mode'));
        try {
            if (t._proxy.g_name_owner)
                t._syncProfiles();
            t._sync();
        } catch (e) {
            console.error(`s7fe-power-modes: stock restore failed: ${e.message}`);
        }
    }

    get _auto() {
        return this._proxy.AutoMode && !this._proxy.ManualOverride;
    }

    _rebuild() {
        const t = this._toggle;
        this._active = true;
        t._profileSection.removeAll();
        t._profileItems.clear();
        this._items.clear();

        for (const mode of MODES) {
            const item = new PopupMenu.PopupImageMenuItem(mode.label, this._iconFor(mode.icon));
            item.connect('activate', () => this._select(mode.id));
            this._items.set(mode.id, item);
            t._profileSection.addMenuItem(item);
        }
        t.menuEnabled = true;
    }

    _call(method, args) {
        this._proxy[`${method}Async`](...args).then(([ok]) => {
            if (!ok)
                console.warn(`s7fe-power-modes: ${method} refused`);
        }).catch(e => console.error(`s7fe-power-modes: ${method} failed: ${e.message}`));
    }

    _select(id) {
        if (id === AUTO)
            this._call('SetAutoMode', [true]);
        else
            this._call('SetProfile', [id, REASON]);
    }

    _onClicked() {
        // Lit tile = a manual selection is in force. Click returns to Automatic;
        // an unlit tile jumps to the last manually chosen profile.
        if (this._auto)
            this._select(this._lastManual);
        else
            this._select(AUTO);
    }

    _sync() {
        const t = this._toggle;
        const p = this._proxy;
        t.visible = p.g_name_owner !== null && p.ActiveExtendedProfile !== null;
        if (this._dead || !t.visible || !this._active)
            return;

        const active = p.ActiveExtendedProfile;
        const auto = this._auto;
        const mode = PROFILES.get(active);
        const short = mode?.short ?? active;

        for (const [id, item] of this._items) {
            let ornament = PopupMenu.Ornament.NONE;
            if (id === AUTO && auto)
                ornament = PopupMenu.Ornament.CHECK;
            else if (id === active)
                ornament = auto ? PopupMenu.Ornament.DOT : PopupMenu.Ornament.CHECK;
            item.setOrnament(ornament);
        }

        if (!auto && PROFILES.has(active))
            this._lastManual = active;

        const icon = this._iconFor(mode?.icon ?? 'power-profile-balanced-symbolic');
        // Tile: the profile actually running. The title says whether the
        // daemon is choosing (Automatic) or a manual selection is in force.
        t.set({
            title: auto ? _('Power · Auto') : _('Power Mode'),
            subtitle: short,
            gicon: typeof icon === 'string' ? null : icon,
            iconName: typeof icon === 'string' ? icon : null,
            checked: !auto,
        });
        t.menu.setHeader(icon, _('Power Mode'), (p.TransitionReason ?? '').replace(' -> ', ' → '));
    }
}

export default class S7PowerModes extends Extension {
    enable() {
        this._controllers = new Map();
        this._icons = new Map();
        this._retries = 0;
        this._proxy = null;
        this._cancellable = new Gio.Cancellable();

        new ManagerProxy(Gio.DBus.system, BUS_NAME, OBJECT_PATH, (proxy, error) => {
            if (this._cancellable.is_cancelled())
                return;
            if (error) {
                console.error(`s7fe-power-modes: ${error.message}`);
                return;
            }
            this._proxy = proxy;
            this._propsId = proxy.connect('g-properties-changed', () => this._syncAll());
            this._ownerId = proxy.connect('notify::g-name-owner', () => this._attachAll());
            this._attachAll();
        }, this._cancellable);

        // Quick Settings (and Dash to Panel's copies) appear asynchronously.
        this._scan = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 2, () => {
            this._attachAll();
            this._retries++;
            if (this._retries < 15)
                return GLib.SOURCE_CONTINUE;
            this._scan = 0;
            return GLib.SOURCE_REMOVE;
        });
    }

    disable() {
        this._cancellable?.cancel();
        this._cancellable = null;
        if (this._scan) {
            GLib.source_remove(this._scan);
            this._scan = 0;
        }
        for (const controller of this._controllers.values())
            controller.destroy();
        this._controllers = null;
        if (this._proxy) {
            this._proxy.disconnect(this._propsId);
            this._proxy.disconnect(this._ownerId);
            this._proxy = null;
        }
        this._icons = null;
    }

    _iconFor(name) {
        if (!name.endsWith('.svg'))
            return name;
        let icon = this._icons.get(name);
        if (!icon) {
            icon = Gio.FileIcon.new(this.dir.get_child('icons').get_child(name));
            this._icons.set(name, icon);
        }
        return icon;
    }

    _toggles() {
        const panels = [Main.panel, ...(global.dashToPanel?.panels ?? [])];
        const found = new Set();
        for (const panel of panels) {
            const toggle = panel.statusArea?.quickSettings?._powerProfiles?.quickSettingsItems?.[0];
            if (toggle?._profileSection && typeof toggle._syncProfiles === 'function')
                found.add(toggle);
        }
        return found;
    }

    _attachAll() {
        if (!this._proxy)
            return;
        const usable = this._proxy.g_name_owner !== null && this._proxy.ActiveExtendedProfile !== null;
        const toggles = this._toggles();

        for (const [toggle, controller] of this._controllers) {
            if (!usable || !toggles.has(toggle)) {
                controller.destroy();
                this._controllers.delete(toggle);
            }
        }
        if (!usable)
            return;
        for (const toggle of toggles) {
            if (!this._controllers.has(toggle)) {
                this._controllers.set(toggle, new ToggleController(
                    toggle, this._proxy, n => this._iconFor(n),
                    () => this._controllers?.delete(toggle)));
            }
        }
    }

    _syncAll() {
        for (const controller of this._controllers.values())
            controller._sync();
    }
}
