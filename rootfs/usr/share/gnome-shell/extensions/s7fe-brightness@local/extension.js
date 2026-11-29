// SPDX-License-Identifier: GPL-2.0-only
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {QuickSlider, SystemIndicator} from 'resource:///org/gnome/shell/ui/quickSettings.js';

// Lowest allowed level, so the screen can never be dimmed to unusable black.
const MIN_LEVEL = 0.05;
const STATE_FILE = GLib.build_filenamev([GLib.get_user_config_dir(), 's7fe-brightness.json']);

function loadLevel() {
    try {
        const [ok, bytes] = GLib.file_get_contents(STATE_FILE);
        if (ok) {
            const v = JSON.parse(new TextDecoder().decode(bytes)).level;
            if (typeof v === 'number') return Math.min(1, Math.max(MIN_LEVEL, v));
        }
    } catch (_e) { /* first run */ }
    return 1.0;
}

function saveLevel(level) {
    try {
        GLib.file_set_contents(STATE_FILE, JSON.stringify({level}));
    } catch (e) {
        console.error(`s7fe-brightness: cannot save state: ${e}`);
    }
}

const BrightnessSlider = GObject.registerClass(
class BrightnessSlider extends QuickSlider {
    _init(level, onChange) {
        super._init({
            iconName: 'display-brightness-symbolic',
            iconLabel: 'Brightness',
        });
        this._onChange = onChange;
        this.slider.accessible_name = 'Screen brightness';
        this.slider.value = level;
        this._id = this.slider.connect('notify::value', () => {
            const v = Math.min(1, Math.max(MIN_LEVEL, this.slider.value));
            this._onChange(v);
        });
    }
});

const BrightnessIndicator = GObject.registerClass(
class BrightnessIndicator extends SystemIndicator {
    _init(level, onChange) {
        super._init();
        this.slider = new BrightnessSlider(level, onChange);
        this.quickSettingsItems.push(this.slider);
    }
});

export default class S7feBrightness extends Extension {
    enable() {
        this._level = loadLevel();

        this._overlay = new St.Widget({
            style: 'background-color: black;',
            reactive: false,
            can_focus: false,
            track_hover: false,
            opacity: 0,
        });
        this._overlay.add_constraint(new Clutter.BindConstraint({
            source: global.stage,
            coordinate: Clutter.BindCoordinate.ALL,
        }));
        Main.layoutManager.addTopChrome(this._overlay, {
            affectsInputRegion: false,
            affectsStruts: false,
            trackFullscreen: false,
        });
        this._apply(this._level);

        this._indicator = new BrightnessIndicator(this._level, v => {
            this._apply(v);
            this._scheduleSave();
        });
        const qs = Main.panel.statusArea.quickSettings;
        qs.addExternalIndicator(this._indicator, 2);

        // Place it right under the first row of toggles' sliders if possible
        // (next to the volume slider), otherwise leave it at the end.
        try {
            const grid = qs.menu._grid;
            const vol = qs._volumeOutput?.quickSettingsItems?.[0];
            if (vol && vol.get_parent() === grid)
                grid.set_child_above_sibling(this._indicator.slider, vol);
        } catch (e) {
            console.error(`s7fe-brightness: placement: ${e}`);
        }
    }

    _apply(level) {
        this._level = level;
        // level 1.0 -> fully transparent overlay, MIN_LEVEL -> ~95% black.
        this._overlay.opacity = Math.round((1 - level) * 255);
    }

    _scheduleSave() {
        if (this._saveId)
            GLib.source_remove(this._saveId);
        this._saveId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 500, () => {
            this._saveId = 0;
            saveLevel(this._level);
            return GLib.SOURCE_REMOVE;
        });
    }

    disable() {
        if (this._saveId) {
            GLib.source_remove(this._saveId);
            this._saveId = 0;
            saveLevel(this._level);
        }
        this._indicator?.quickSettingsItems.forEach(i => i.destroy());
        this._indicator?.destroy();
        this._indicator = null;
        if (this._overlay) {
            Main.layoutManager.removeChrome(this._overlay);
            this._overlay.destroy();
            this._overlay = null;
        }
    }
}
