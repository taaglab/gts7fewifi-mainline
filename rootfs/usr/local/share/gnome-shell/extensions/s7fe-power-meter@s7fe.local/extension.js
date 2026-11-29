// SPDX-License-Identifier: GPL-2.0-only
// S7 FE Power Meter: live battery power in/out in the panel.
// Data comes from /run/s7fe-power/state.json, written once a second by gts7fe-powerd (root).
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import GObject from 'gi://GObject';
import St from 'gi://St';
import Clutter from 'gi://Clutter';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const STATE = '/run/s7fe-power/state.json';
const STALE_S = 5;
const decoder = new TextDecoder();

function fmtHours(h) {
    const m = Math.round(h * 60);
    return `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')} min`;
}

const PowerIndicator = GObject.registerClass(
class PowerIndicator extends PanelMenu.Button {
    _init() {
        super._init(0.5, 'S7 FE Power Meter');
        const box = new St.BoxLayout({style_class: 'panel-status-menu-box'});
        this._icon = new St.Icon({icon_name: 'battery-symbolic', style_class: 'system-status-icon'});
        this._label = new St.Label({
            text: '… W', y_align: Clutter.ActorAlign.CENTER,
            style_class: 's7fe-power-label s7fe-power-stale',
        });
        box.add_child(this._icon);
        box.add_child(this._label);
        this.add_child(box);

        this._rows = {};
        for (const [key, title] of [
            ['flow', 'Battery'], ['power', 'Power (1 s)'], ['avg', 'Power (fuel gauge avg)'],
            ['volt', 'Voltage'], ['curr', 'Current'], ['soc', 'Charge'],
            ['time', 'Estimate'], ['temp', 'Battery temp'], ['usb', 'USB power'],
        ]) {
            const item = new PopupMenu.PopupMenuItem(title, {reactive: false});
            const val = new St.Label({text: '–', x_expand: true, x_align: Clutter.ActorAlign.END});
            item.add_child(val);
            this.menu.addMenuItem(item);
            this._rows[key] = val;
        }
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        const note = new PopupMenu.PopupMenuItem(
            'Measured at the battery: + into it, − out of it.\nCharge % reads about 30% high (known SM5714 offset).',
            {reactive: false});
        note.label.add_style_class_name('s7fe-power-stale');
        this.menu.addMenuItem(note);

        this._cancel = new Gio.Cancellable();
        this._file = Gio.File.new_for_path(STATE);
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 1, () => {
            this._refresh();
            return GLib.SOURCE_CONTINUE;
        });
        this._refresh();
    }

    _refresh() {
        this._file.load_contents_async(this._cancel, (file, res) => {
            let s;
            try {
                const [, bytes] = file.load_contents_finish(res);
                s = JSON.parse(decoder.decode(bytes));
            } catch (e) {
                if (e instanceof GLib.Error && e.matches(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
                    return;
                this._show(null, 'power meter service not running');
                return;
            }
            if (!s.ok)
                this._show(null, s.error ?? 'no data');
            else if (Date.now() / 1000 - s.time > STALE_S)
                this._show(null, 'data is stale');
            else
                this._show(s);
        });
    }

    _show(s, why) {
        const label = this._label;
        label.remove_style_class_name('s7fe-power-in');
        label.remove_style_class_name('s7fe-power-out');
        label.remove_style_class_name('s7fe-power-stale');
        if (!s) {
            label.text = '– W';
            label.add_style_class_name('s7fe-power-stale');
            this._icon.icon_name = 'battery-missing-symbolic';
            for (const v of Object.values(this._rows))
                v.text = '–';
            this._rows.flow.text = why;
            return;
        }
        const w = s.power_w;
        const charging = w > 0.05;
        const sign = w > 0.05 ? '+' : w < -0.05 ? '−' : '';
        label.text = `${sign}${Math.abs(w).toFixed(Math.abs(w) < 10 ? 2 : 1)} W`;
        label.add_style_class_name(charging ? 's7fe-power-in' : 's7fe-power-out');

        const lvl = Math.min(100, Math.max(0, Math.round(s.soc_pct / 10) * 10));
        this._icon.icon_name = s.full ? 'battery-level-100-charged-symbolic'
            : `battery-level-${lvl}${charging ? '-charging' : ''}-symbolic`;

        this._rows.flow.text = s.full ? 'Full' : charging ? 'Charging (power in)'
            : w < -0.05 ? 'Discharging (power out)' : 'Idle';
        this._rows.power.text = `${w >= 0 ? '+' : '−'}${Math.abs(w).toFixed(3)} W`;
        this._rows.avg.text = `${s.power_avg_w >= 0 ? '+' : '−'}${Math.abs(s.power_avg_w).toFixed(2)} W`;
        this._rows.volt.text = `${s.voltage_v.toFixed(3)} V`;
        this._rows.curr.text = `${s.current_ma >= 0 ? '+' : '−'}${Math.abs(Math.round(s.current_ma))} mA`;
        this._rows.soc.text = `${s.soc_pct.toFixed(1)} %`;
        this._rows.time.text = s.hours_left !== undefined ? `${fmtHours(s.hours_left)} left`
            : s.hours_to_full !== undefined ? `${fmtHours(s.hours_to_full)} to full` : '–';
        this._rows.temp.text = `${s.temp_c.toFixed(1)} °C`;
        this._rows.usb.text = s.usb_power ? 'Connected' : 'Not connected';
    }

    destroy() {
        if (this._timer) {
            GLib.source_remove(this._timer);
            this._timer = 0;
        }
        this._cancel.cancel();
        super.destroy();
    }
});

export default class S7fePowerMeter extends Extension {
    enable() {
        this._indicator = new PowerIndicator();
        Main.panel.addToStatusArea(this.uuid, this._indicator, 0, 'right');
    }

    disable() {
        this._indicator?.destroy();
        this._indicator = null;
    }
}
