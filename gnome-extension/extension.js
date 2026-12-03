// @APP_NAME@ in the GNOME top bar.
//
// A monochrome dahlia second from the left (straight after Activities). Its
// menu shows the image open in @APP_NAME@ (if any), then Open Image…, New
// Window and Settings, then your starred and most-viewed images. Starred
// images that are open have a solid gold star; the others a gold outline.
// It reads the small JSON files the viewer keeps in ~/.local/state/dahlia,
// fresh each time it opens.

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
// A few of each sit right in the menu; the rest go into a submenu that
// expands in place (and scrolls when it is long), so the menu never grows
// past the screen however many images are starred or viewed.
const INLINE = 3;
const MAX_STARRED = 100;
const MAX_RECENT = 25;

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

// What the viewer has open: {active, open: Set}. Empty if it isn't running
// (the pid in the file must still be alive, so a crash leaves nothing stale).
export function openImages() {
    const data = readJson('open.json');
    const alive = Number.isInteger(data.pid) &&
        GLib.file_test(`/proc/${data.pid}`, GLib.FileTest.EXISTS);
    if (!alive)
        return {active: null, open: new Set()};
    const active = typeof data.active === 'string' && isFile(data.active) ? data.active : null;
    return {active, open: new Set(Array.isArray(data.open) ? data.open : [])};
}

function shortName(path) {
    const name = GLib.path_get_basename(path);
    return name.length > 44 ? `${name.slice(0, 21)}…${name.slice(-20)}` : name;
}

const DahliaIndicator = GObject.registerClass(
class DahliaIndicator extends PanelMenu.Button {
    _init(extension) {
        // 0.5: the menu opens centred under the icon, like GNOME's own top-bar menus
        super._init(0.5, APP_NAME, false);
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

    _runAction(action, flags) {
        const app = this._appInfo();
        try {
            if (app && app.list_actions().includes(action))
                app.launch_action(action, global.create_app_launch_context(0, -1));
            else
                Gio.Subprocess.new(['dahlia', ...[].concat(flags)], Gio.SubprocessFlags.NONE);
        } catch (e) {
            Main.notifyError(APP_NAME, e.message);
        }
    }

    // ICON: an icon name, or a function giving one for each path
    _imageItem(path, icon, styleClass) {
        const name = typeof icon === 'function' ? icon(path) : icon;
        const item = new PopupMenu.PopupImageMenuItem(shortName(path), name);
        if (styleClass)
            item.add_style_class_name(styleClass);
        item.connect('activate', () => this._openImages([path]));
        return item;
    }

    // Title, the first INLINE images, then "<more> (n)" holding the rest.
    _addImageSection(title, paths, icon, styleClass, moreLabel) {
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem(title));
        for (const path of paths.slice(0, INLINE))
            this.menu.addMenuItem(this._imageItem(path, icon, styleClass));
        const rest = paths.slice(INLINE);
        if (rest.length === 0)
            return;
        const more = new PopupMenu.PopupSubMenuMenuItem(`${moreLabel} (${rest.length})`);
        for (const path of rest)
            more.menu.addMenuItem(this._imageItem(path, icon, styleClass));
        this.menu.addMenuItem(more);
    }

    _addHint(text) {
        const item = new PopupMenu.PopupMenuItem(text, {reactive: false});
        item.add_style_class_name('dahlia-hint');
        this.menu.addMenuItem(item);
    }

    _rebuild() {
        this.menu.removeAll();

        const pinned = pinnedImages();
        const starred = new Set(pinned);
        const {active, open} = openImages();

        // The image open in the viewer right now: click to bring it forward.
        if (active) {
            const current = this._imageItem(active,
                starred.has(active) ? 'starred-symbolic' : 'image-x-generic-symbolic',
                starred.has(active) ? 'dahlia-pinned' : null);
            current.add_style_class_name('dahlia-current');
            this.menu.addMenuItem(current);
        }
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem(APP_NAME));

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

        if (pinned.length === 0) {
            this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem('Starred'));
            this._addHint(`Press S in ${APP_NAME} to star an image`);
        } else {
            // solid gold star: open in the viewer now; gold outline: not open
            this._addImageSection('Starred', pinned.slice(0, MAX_STARRED),
                path => (open.has(path) ? 'starred-symbolic' : 'non-starred-symbolic'),
                'dahlia-pinned', 'More');
        }

        const recent = mostViewed(new Set(pinned)).slice(0, MAX_RECENT);
        if (recent.length > 0) {
            this._addImageSection('Most viewed', recent, 'image-x-generic-symbolic', null,
                'More');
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
