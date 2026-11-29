// SPDX-License-Identifier: GPL-2.0-only
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const decoder = new TextDecoder();

export default class BatteryStatus extends Extension {
    enable() {
        this._toggles = new Map();
        this._refresh();
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 2, () => {
            this._refresh();
            return GLib.SOURCE_CONTINUE;
        });
    }

    _refresh() {
        // GNOME sets up Quick Settings asynchronously. Dash to Panel can
        // also create replacement Quick Settings actors for its panels.
        const panels = [Main.panel, ...(global.dashToPanel?.panels ?? [])];
        const seen = new Set();
        for (const panel of panels) {
            const toggle = panel.statusArea?.quickSettings?._system?._systemItem?.powerToggle;
            if (!toggle?._proxy || typeof toggle._sync !== 'function' || seen.has(toggle))
                continue;

            seen.add(toggle);
            if (!this._toggles.has(toggle))
                this._attach(toggle);
            toggle._sync();
        }
    }

    _attach(toggle) {
        const path = '/run/s7fe-power/state.json';
        const file = Gio.File.new_for_path(path);
        const nativeSync = toggle._sync;
        const format = new Intl.NumberFormat(undefined, {style: 'percent'});
        const destroyId = toggle.connect('destroy', () => this._toggles.delete(toggle));
        this._toggles.set(toggle, {nativeSync, destroyId});
        let reported = false;
        toggle._sync = function () {
            if (this._proxy.IsPresent) {
                nativeSync.call(this);
                return;
            }

            let sample;
            try {
                const [, bytes] = file.load_contents(null);
                sample = JSON.parse(decoder.decode(bytes));
            } catch {
                nativeSync.call(this);
                return;
            }
            const age = Date.now() / 1000 - sample.time;
            if (!sample.ok || !Number.isFinite(sample.soc_pct) || !(age >= 0 && age <= 5)) {
                nativeSync.call(this);
                return;
            }

            const charge = Math.max(0, Math.min(100, sample.soc_pct));
            const level = 10 * Math.floor(charge / 10);
            const charging = sample.charging || sample.power_w > 0.05;
            const name = sample.full ? 'battery-level-100-charged-symbolic'
                : `battery-level-${level}${charging ? '-charging' : ''}-symbolic`;
            this.title = `≈${format.format(charge / 100)}`;
            this.fallback_icon_name = 'battery-symbolic';
            if (this.gicon?.names?.[0] !== name)
                this.gicon = new Gio.ThemedIcon({name, use_default_fallbacks: false});
            this.show();
            if (!reported) {
                console.info("S7 FE battery estimate attached to Quick Settings");
                reported = true;
            }
        };
    }

    disable() {
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = null;
        for (const [toggle, {nativeSync, destroyId}] of this._toggles) {
            toggle.disconnect(destroyId);
            delete toggle._sync;
            nativeSync.call(toggle);
        }
        this._toggles.clear();
    }
}
