"""Gtk.Application: menus, accelerators, styling and dev hooks."""

import os
import signal
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from . import APP_ID, APP_NAME, DATA_DIR, PACKAGE_DIR  # noqa: E402
from .dialogs import SettingsWindow, about_dialog  # noqa: E402
from .settings import RecentImages, Settings  # noqa: E402
from .window import DahliaWindow, save_widget_png  # noqa: E402

# (label, action, accel shown in the menu).  Keys that the window handles
# itself are only *displayed* here, so they are never processed twice.
MENU = [
    ("_File", [
        [("_Open…", "win.open", None), "RECENT"],
        [("_Save", "win.save", None), ("_Export As…", "win.save-as", None)],
        [("_Print…", "win.print", None), ("Set as _Wallpaper", "win.wallpaper", None)],
        [("Open _With…", "win.open-with", None), ("Show in _Folder", "win.show-in-folder", None)],
        [("_Properties", "win.file-properties", None)],
        [("Move to _Trash", "win.trash", "Delete")],
        [("_Close", "win.close", None)],
    ]),
    ("_Edit", [
        [("_Copy Image", "win.copy", None), ("Copy _Path", "win.copy-path", None)],
        [("_Settings", "app.settings", None)],
    ]),
    ("_View", [
        [("Zoom _In", "win.zoom-in", "plus"), ("Zoom _Out", "win.zoom-out", "minus"),
         ("Best _Fit", "win.zoom-fit", "f"), ("_Actual Size", "win.zoom-100", "1")],
        [("_Slideshow", "win.slideshow", "F5"), ("F_ullscreen", "win.fullscreen", "F11")],
    ]),
    ("_Go", [
        [("_Previous Image", "win.prev", "Left"), ("_Next Image", "win.next", "Right")],
        [("_First Image", "win.first", "Home"), ("_Last Image", "win.last", "End")],
    ]),
    ("_Image", [
        [("Rotate _Left", "win.rotate-left", "<Shift>r"), ("Rotate _Right", "win.rotate-right", "r")],
        [("Flip _Horizontally", "win.flip-h", "h"), ("Flip _Vertically", "win.flip-v", "v")],
        [("Image _Properties", "win.image-properties", None)],
    ]),
    ("_Help", [
        [("_Keyboard Shortcuts", "app.shortcuts", "F1")],
        [(f"_About {APP_NAME}", "app.about", None)],
    ]),
]

ACCELS = {
    "win.open": ["<Ctrl>o"],
    "win.save": ["<Ctrl>s"],
    "win.save-as": ["<Ctrl><Shift>s"],
    "win.print": ["<Ctrl>p"],
    "win.wallpaper": ["<Ctrl>F8"],
    "win.file-properties": ["<Alt>Return"],
    "win.image-properties": ["<Ctrl>i"],
    "win.close": ["<Ctrl>w"],
    "win.copy": ["<Ctrl>c"],
    "win.copy-path": ["<Ctrl><Shift>c"],
    "win.zoom-in": ["<Ctrl>plus", "<Ctrl>equal"],
    "win.zoom-out": ["<Ctrl>minus"],
    "win.zoom-100": ["<Ctrl>0"],
    "app.quit": ["<Ctrl>q"],
    "app.settings": ["<Ctrl>comma"],
}


def build_menu():
    """The menu bar, plus the (empty) model the window fills with recent images."""
    bar = Gio.Menu()
    recent = Gio.Menu()
    for title, sections in MENU:
        menu = Gio.Menu()
        for section in sections:
            sec = Gio.Menu()
            for entry in section:
                if entry == "RECENT":
                    sec.append_submenu("Open _Recent", recent)
                    continue
                label, action, accel = entry
                item = Gio.MenuItem.new(label, action)
                if accel:
                    item.set_attribute_value("accel", GLib.Variant.new_string(accel))
                sec.append_item(item)
            menu.append_section(None, sec)
        bar.append_submenu(title, menu)
    return bar, recent


class DahliaApp(Gtk.Application):
    def __init__(self):
        flags = Gio.ApplicationFlags.HANDLES_OPEN
        if os.environ.get("DAHLIA_NON_UNIQUE"):
            flags |= Gio.ApplicationFlags.NON_UNIQUE
        super().__init__(application_id=APP_ID, flags=flags)
        self.window = None
        self.settings = Settings()
        self.recent = RecentImages()
        self.settings_window = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        GLib.set_application_name(APP_NAME)
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)

        display = Gdk.Display.get_default()
        css = Gtk.CssProvider()
        css.load_from_path(os.path.join(PACKAGE_DIR, "style.css"))
        Gtk.StyleContext.add_provider_for_display(
            display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        # Find our icon even when running straight from the source folder.
        Gtk.IconTheme.get_for_display(display).add_search_path(os.path.join(DATA_DIR, "icons"))
        Gtk.Window.set_default_icon_name(APP_ID)

        for name, fn in (("about", self._about), ("shortcuts", self._shortcuts),
                         ("settings", self._settings), ("quit", self._quit)):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda *_a, fn=fn: fn())
            self.add_action(action)
        for action, accels in ACCELS.items():
            self.set_accels_for_action(action, accels)

        self._install_dev_hooks()

    def _get_window(self):
        if self.window is None:
            menubar, recent_menu = build_menu()
            self.window = DahliaWindow(self, menubar, recent_menu, self.settings, self.recent)
            self.window.connect("close-request", self._on_close)
        return self.window

    def do_activate(self):
        win = self._get_window()
        win.present()
        if not win.files:
            win.canvas.show_message("Open an image with Ctrl+O, or drop one here")

    def do_open(self, files, _n_files, _hint):
        win = self._get_window()
        paths = [f.get_path() for f in files if f.get_path()]
        win.present()
        if paths:
            win.open_path(paths[0])
        else:
            win.canvas.show_message(f"{APP_NAME} can only open local files")

    def _on_close(self, win):
        win.loader.shutdown()
        self.window = None
        return False

    def _about(self):
        about_dialog(self.window).present()

    def _shortcuts(self):
        self._settings("shortcuts")

    def _settings(self, page="general"):
        if self.window is None:
            return
        if self.settings_window is not None:
            self.settings_window.get_child().set_visible_child_name(page)
            self.settings_window.present()
            return
        win = SettingsWindow(self.window, self.settings, self.recent, page)
        self.settings_window = win

        def closed(*_):
            self.settings_window = None
            if self.window is not None:
                self.window._write_state()
            return False

        win.connect("close-request", closed)
        win.present()
        self.window._write_state()

    def _quit(self):
        if self.window is not None:
            self.window.close()
        self.quit()

    def _install_dev_hooks(self):
        """SIGUSR1 saves a screenshot of the window (used by tools/devkit.py)."""
        shot = os.environ.get("DAHLIA_SCREENSHOT")
        if not shot:
            return

        def on_signal():
            if self.window is None:
                return True
            # extras first: the main window's file appearing means "all done"
            stem = shot[:-4]
            if self.settings_window is not None:
                save_widget_png(self.settings_window, f"{stem}-settings.png")
            for i, pop in enumerate(self.window.open_popovers()):
                save_widget_png(pop, f"{stem}-menu{i}.png")
            ok = self.window.save_screenshot(shot)
            print(f"dahlia: screenshot {'saved' if ok else 'FAILED'}: {shot}",
                  file=sys.stderr, flush=True)
            return True

        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, on_signal)


def main(argv=None):
    app = DahliaApp()
    return app.run(argv if argv is not None else sys.argv)
