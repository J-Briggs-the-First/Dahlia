// @APP_NAME@ in the GNOME top bar.
//
// A monochrome dahlia second from the left (straight after Activities). Its
// menu lists the images you pinned as Important, then your most-viewed ones,
// then Open Image…, New Window and Settings. It reads the same small JSON
// files the viewer keeps in ~/.local/state/dahlia, fresh each time it opens.

import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import GObject from 'gi://GObject';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const APP_ID = '@APP_ID@';
const APP_NAME = '@APP_NAME@';
const STATE_DIR = GLib.build_filenamev([GLib.get_user_state_dir(), 'dahlia']);
const MAX_PINNED = 10;
const MAX_RECENT = 5;

function readJson(name) {
    try {
        const [ok, bytes] = GLib.file_get_contents(GLib.build_filenamev([STATE_DIR, name]));
        return ok ? JSON.parse(new TextDecoder().decode(bytes)) : {};
    } catch {
        return {};
    }
}

const isFile = path => GLib.file_test(path, GLib.FileTest.IS_REGULAR);

export function pinnedImages() {
    const images = readJson('pins.json').images ?? {};
    return Object.entries(images)
        .sort((a, b) => (b[1].pinned_at ?? 0) - (a[1].pinned_at ?? 0))
        .map(([path]) => path)
        .filter(isFile);
}

export function mostViewed(skip = new Set()) {
    const images = readJson('recent.json').images ?? {};
    return Object.entries(images)
        .filter(([path]) => !skip.has(path))
        .sort((a, b) => ((b[1].count ?? 0) - (a[1].count ?? 0)) || ((b[1].last ?? 0) - (a[1].last ?? 0)))
        .map(([path]) => path)
        .filter(isFile);
}

function shortName(path) {
    const name = GLib.path_get_basename(path);
    return name.length > 44 ? `${name.slice(0, 21)}…${name.slice(-20)}` : name;
}

const DahliaIndicator = GObject.registerClass(
class DahliaIndicator extends PanelMenu.Button {
    _init(extension) {
        super._init(0.0, APP_NAME, false);
        this.add_child(new St.Icon({
            gicon: Gio.icon_new_for_string(`${extension.path}/icons/dahlia-symbolic.svg`),
            style_class: 'system-status-icon',
        }));
        // Rebuilt every time it opens, so it always matches the viewer.
        this.menu.connect('open-state-changed', (_menu, open) => {
            if (open)
                this._rebuild();
        });
        this._rebuild();
    }

    _appInfo() {
        try {
            return Gio.DesktopAppInfo.new(`${APP_ID}.desktop`);
        } catch {
            return null;
        }
    }

    _openImages(paths) {
        const app = this._appInfo();
        try {
            if (app)
                app.launch(paths.map(p => Gio.File.new_for_path(p)), global.create_app_launch_context(0, -1));
            else
                Gio.Subprocess.new(['dahlia', ...paths], Gio.SubprocessFlags.NONE);
        } catch (e) {
            Main.notifyError(APP_NAME, e.message);
        }
    }

    _runAction(action, flag) {
        const app = this._appInfo();
        try {
            if (app && app.list_actions().includes(action))
                app.launch_action(action, global.create_app_launch_context(0, -1));
            else
                Gio.Subprocess.new(['dahlia', flag], Gio.SubprocessFlags.NONE);
        } catch (e) {
            Main.notifyError(APP_NAME, e.message);
        }
    }

    _addImage(path, icon, styleClass) {
        const item = new PopupMenu.PopupImageMenuItem(shortName(path), icon);
        if (styleClass)
            item.add_style_class_name(styleClass);
        item.connect('activate', () => this._openImages([path]));
        this.menu.addMenuItem(item);
    }

    _addHint(text) {
        const item = new PopupMenu.PopupMenuItem(text, {reactive: false});
        item.add_style_class_name('dahlia-hint');
        this.menu.addMenuItem(item);
    }

    _rebuild() {
        this.menu.removeAll();

        const pinned = pinnedImages();
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem('Important'));
        if (pinned.length === 0)
            this._addHint(`Press S in ${APP_NAME} to pin an image here`);
        for (const path of pinned.slice(0, MAX_PINNED))
            this._addImage(path, 'starred-symbolic', 'dahlia-pinned');

        const recent = mostViewed(new Set(pinned)).slice(0, MAX_RECENT);
        if (recent.length > 0) {
            this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem('Most viewed'));
            for (const path of recent)
                this._addImage(path, 'image-x-generic-symbolic');
        }

        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        const actions = [
            ['Open Image…', 'document-open-symbolic', 'open', '--open-dialog'],
            ['New Window', 'window-new-symbolic', 'new-window', '--new-window'],
            ['Settings', 'emblem-system-symbolic', 'settings', '--settings'],
        ];
        for (const [text, icon, action, flag] of actions) {
            const item = new PopupMenu.PopupImageMenuItem(text, icon);
            item.connect('activate', () => this._runAction(action, flag));
            this.menu.addMenuItem(item);
        }
    }
});

export default class DahliaExtension extends Extension {
    enable() {
        this._indicator = new DahliaIndicator(this);
        // Second from the left: index 1 in the left box, straight after Activities.
        Main.panel.addToStatusArea(this.uuid, this._indicator, 1, 'left');
    }

    disable() {
        this._indicator?.destroy();
        this._indicator = null;
    }
}
