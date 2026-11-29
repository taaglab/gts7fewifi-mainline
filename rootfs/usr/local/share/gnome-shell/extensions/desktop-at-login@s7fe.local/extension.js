// SPDX-License-Identifier: GPL-2.0-only
import GLib from 'gi://GLib';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

export default class S7feDesktopAtLogin extends Extension {
    enable() {
        this._startup = Main.layoutManager.connect('startup-complete', () => {
            this._idle = GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
                this._idle = 0;
                Main.overview.hide();
                console.log('S7 FE: desktop shown at login');
                return GLib.SOURCE_REMOVE;
            });
        });
    }

    disable() {
        if (this._startup) {
            Main.layoutManager.disconnect(this._startup);
            this._startup = 0;
        }
        if (this._idle) {
            GLib.Source.remove(this._idle);
            this._idle = 0;
        }
    }
}
