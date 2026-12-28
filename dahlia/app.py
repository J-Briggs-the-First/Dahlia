"""Gtk.Application: windows, menus, accelerators, the command line and dev hooks."""

import os
import signal
import sys
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from . import APP_ID, APP_NAME, DATA_DIR, PACKAGE_DIR, VERSION  # noqa: E402
from . import phone  # noqa: E402
from .dialogs import SettingsWindow  # noqa: E402
from .hidden import Hidden  # noqa: E402
from .media import MediaKeys  # noqa: E402
from .settings import Categories, OpenImages, PinnedImages, RecentImages, Settings  # noqa: E402
from .shortcuts import Shortcuts, apply_accels  # noqa: E402
from .window import DahliaWindow, save_widget_png  # noqa: E402

# Command-line options: (long name, short letter or "", help text)
OPTIONS = [
    ("new-window", "n", "Open in a new window"),
    ("fullscreen", "f", "Start in fullscreen"),
    ("slideshow", "s", "Start a slideshow of the folder"),
    ("open-dialog", "o", "Show the Open dialog"),
    ("settings", "", "Show Settings"),
    ("fluidity-settings", "", "Show Settings ▸ Fluidity (the desktop in motion)"),
    ("studio", "", "Open Fluidity Studio (with a .fluidity file, or a picture or GIF for inspiration)"),
    ("starred", "", "Open your starred images (add -s -f for a fullscreen slideshow)"),
    ("curated", "", "Show your curated images, to open, add, edit or remove them"),
    ("pin", "p", "Pin FILEs as Important (doesn't open them)"),
    ("unpin", "u", "Unpin FILEs"),
    ("list-pinned", "", "Print the pinned images, newest first"),
    ("send-starred", "", "Copy your starred images into FOLDER/Dahlia Starred, for the phone app"),
    ("list-recent", "", "Print the most-viewed images"),
    ("version", "v", "Print the version"),
]


class DahliaApp(Gtk.Application):
    def __init__(self):
        flags = Gio.ApplicationFlags.HANDLES_COMMAND_LINE
        if os.environ.get("DAHLIA_NON_UNIQUE"):
            flags |= Gio.ApplicationFlags.NON_UNIQUE
        # tests run as their own private instance next to a real Dahlia
        app_id = APP_ID + os.environ.get("DAHLIA_APP_ID_SUFFIX", "")
        super().__init__(application_id=app_id, flags=flags)
        self.windows = []
        self.settings = Settings()
        self.settings.watch()
        self.shortcuts = Shortcuts(self.settings)
        self.recent = RecentImages()
        self.recent.set_limit(self.settings["recent_limit"])
        self.settings.connect(lambda key: key == "recent_limit"
                              and self.recent.set_limit(self.settings[key]))
        self.pins = PinnedImages()
        self.categories = Categories()
        self.hidden = Hidden()
        self.media = MediaKeys(self)
        self.open_images = OpenImages()
        self.settings_window = None
        self._sending = False
        self.set_option_context_parameter_string("[FILE or FOLDER…]")
        self.set_option_context_summary(
            f"{APP_NAME} — a minimalist image viewer.\n\n"
            "  dahlia photo.jpg            open an image (and its folder)\n"
            "  dahlia ~/Pictures           open the first image in a folder\n"
            "  dahlia -n a.jpg             open in a new window\n"
            "  dahlia --pin a.jpg          pin as Important without opening\n"
            "  dahlia --send-starred DIR   copy your starred images to DIR/Dahlia Starred")
        for name, short, text in OPTIONS:
            self.add_main_option(name, ord(short) if short else 0, GLib.OptionFlags.NONE,
                                 GLib.OptionArg.NONE, text, None)

    # ------------------------------------------------------------ startup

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
                         ("settings", self._settings), ("quit", self._quit),
                         ("fluidity", lambda: self._settings("fluidity")),
                         ("studio", lambda: self.open_studio()),
                         ("new-window", self._new_window_from_active),
                         ("starred-slideshow", self._starred_slideshow),
                         ("send-to-phone", lambda: self.send_to_phone())):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda *_a, fn=fn: fn())
            self.add_action(action)
        apply_accels(self, self.shortcuts)
        self.shortcuts.connect(lambda: apply_accels(self, self.shortcuts))
        # not in the shortcuts list or the menus, on purpose (see hidden.py)
        self.set_accels_for_action("win.tuck", ["<Ctrl><Alt>h"])
        self.set_accels_for_action("win.tucked", ["<Ctrl><Shift><Alt>h"])

        self._install_dev_hooks()

    # ------------------------------------------------------------ windows

    @property
    def window(self):
        """The window the user is working in."""
        active = self.get_active_window()
        if isinstance(active, DahliaWindow):
            return active
        return self.windows[-1] if self.windows else None

    def new_window(self):
        win = DahliaWindow(self, self.settings, self.recent, self.pins)
        win.connect("close-request", self._on_close)
        self.windows.append(win)
        return win

    def window_showing(self, path):
        """The window that already shows PATH, if any (the active one first)."""
        path = os.path.realpath(path)
        ordered = ([self.window] if self.window else []) + [w for w in reversed(self.windows)
                                                            if w is not self.window]
        for win in ordered:
            current = win.current_path
            if current and os.path.realpath(current) == path:
                return win
        return None

    def _target_window(self, new=False, opening=False):
        """Reuse the current window, unless a new one was asked for, or
        'Open each image in its own window' is on and this one is in use."""
        current = self.window
        if new or current is None:
            return self.new_window()
        if opening and self.settings["multiple_windows"] and current.files:
            return self.new_window()
        return current

    def _new_window_from_active(self):
        """Ctrl+N: a second window on the same image (handy for comparing)."""
        path = self.window.current_path if self.window else None
        win = self.new_window()
        win.present()
        if path:
            win.open_path(path)
        else:
            win.canvas.show_message("Open an image with Ctrl+O, or drop one here")

    def _starred_slideshow(self, win=None):
        """Every starred image, fullscreen, one after another."""
        win = win or self.window or self.new_window()
        win.present()
        if win.open_collection(self.pins.list(), "Starred"):
            win.fullscreen()
            GLib.idle_add(lambda: win.start_slideshow() and False)

    # ---------------------------------------------------- send to phone

    def send_to_phone(self, parent=None):
        """Pick a folder (a phone plugged in by USB shows up in the picker),
        then copy the starred images into its Dahlia Starred folder."""
        parent = parent or self.window
        if self._sending:
            self._phone_status("Still sending your starred images…")
            return
        if not self.pins.list() and not len(self.hidden) and not any(
                self.categories.images(n) for n in self.categories.names()
                if self.categories.on_phone(n)):
            self._phone_status("Nothing to send yet: star an image (S) or put it in a "
                               "category (Ctrl+1…)", 3000)
            return
        dialog = Gtk.FileDialog(title="Send Starred to Phone", accept_label="Send Here",
                                modal=True)
        last = self.settings["phone_folder"]
        start = Gio.File.new_for_uri(last) if last else Gio.File.new_for_path(
            GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
            or GLib.get_home_dir())
        if start.get_basename() == phone.FOLDER and start.get_parent() is not None:
            start = start.get_parent()
        if start.query_exists(None):
            dialog.set_initial_folder(start)

        def chosen(dialog, res):
            try:
                folder = dialog.select_folder_finish(res)
            except GLib.Error:
                return                                    # cancelled
            self.send_starred(folder)

        dialog.select_folder(parent, None, chosen)

    def send_starred(self, folder):
        """Copy the starred images into FOLDER/Dahlia Starred in the background."""
        if self._sending:
            return
        self._sending = True
        self.settings["phone_folder"] = folder.get_uri()
        self._phone_status("Sending your starred images…", 60000)

        def progress(done, total):
            GLib.idle_add(lambda: self._phone_status(
                f"Sending your starred images… {done} of {total}", 60000) and False)

        sets = phone.collect(self.pins, self.categories, self.hidden)

        def work():
            try:
                result, error = phone.send(sets, folder, progress), None
            except GLib.Error as e:
                result, error = None, e.message
            GLib.idle_add(lambda: self._sent(result, error) and False)

        threading.Thread(target=work, daemon=True).start()

    def _sent(self, result, error):
        self._sending = False
        if error is not None:
            self._phone_status(f"Couldn't send to the phone: {error}", 5000)
            return
        text = phone.summary(result)
        if result["failed"]:
            name, message = result["failed"][0]
            text += f". {name}: {message}"
        folder = result["folder"]
        self._phone_status(text, 6000, show=folder)

    def _phone_status(self, text, ms=2500, show=None):
        """Tell the window (and Settings ▸ Pinned & Recent, if open) how it went."""
        win = self.window
        if win is not None:
            action = None
            if show is not None:
                def action():
                    Gtk.FileLauncher.new(show).launch(win, None, None)
            win.show_toast(text, ms, action=action, action_label="Show Folder")
        if self.settings_window is not None:
            self.settings_window.set_phone_status(text)

    def _on_close(self, win):
        if win in self.windows:
            self.windows.remove(win)
        GLib.idle_add(lambda: self.publish_open() and False)
        for other in self.windows:
            other._write_state()          # (for tests: how many windows are left)
        return False

    def publish_open(self):
        """Tell the top-bar menu which images are open (and which one is in front)."""
        front = self.window
        active = front.current_path if front is not None else None
        paths = [w.current_path for w in self.windows
                 if w.current_path and not self.hidden.contains(w.current_path)]
        self.open_images.publish(None if self.hidden.contains(active) else active, paths)

    def do_shutdown(self):
        self.open_images.clear()
        Gtk.Application.do_shutdown(self)

    def do_activate(self):
        """Started without a command line (e.g. over D-Bus)."""
        win = self.window or self.new_window()
        win.present()
        if not win.files:
            win.canvas.show_message("Open an image with Ctrl+O, or drop one here")

    # ------------------------------------------------------- command line

    def do_handle_local_options(self, options):
        """Options that only print something are answered here, in the
        terminal's own process, without starting or contacting Dahlia."""
        if options.contains("version"):
            print(f"{APP_NAME} {VERSION}")
            return 0
        if options.contains("list-pinned"):
            for path in PinnedImages().list():
                print(path)
            return 0
        if options.contains("list-recent"):
            for path, count in RecentImages().top(50):
                print(f"{count:5d}  {path}")
            return 0
        return -1

    def do_command_line(self, cmdline):
        opts = cmdline.get_options_dict()
        paths = []
        for arg in cmdline.get_arguments()[1:]:
            path = cmdline.create_file_for_arg(arg).get_path()
            if path and os.path.exists(path):
                paths.append(path)
            else:
                cmdline.printerr_literal(f"dahlia: can't find {arg}\n")

        if opts.contains("pin") or opts.contains("unpin"):
            pinned = opts.contains("pin")
            for path in paths:
                self.pins.set(path, pinned)
                cmdline.print_literal(f"{'Pinned' if pinned else 'Unpinned'}: {path}\n")
            return 0 if paths else 1

        if opts.contains("send-starred"):
            if len(paths) != 1 or not os.path.isdir(paths[0]):
                cmdline.printerr_literal("dahlia: --send-starred needs one folder\n")
                return 1
            try:
                result = phone.send(phone.collect(self.pins, self.categories, self.hidden),
                                    Gio.File.new_for_path(paths[0]))
            except GLib.Error as e:
                cmdline.printerr_literal(f"dahlia: {e.message}\n")
                return 1
            cmdline.print_literal(phone.summary(result) + "\n")
            for name, message in result["failed"]:
                cmdline.printerr_literal(f"  {name}: {message}\n")
            return 1 if result["failed"] else 0

        if opts.contains("starred"):
            win = self._target_window(new=opts.contains("new-window"))
            win.present()
            if not win.open_collection(self.pins.list(), "Starred"):
                if not win.files:
                    win.canvas.show_message("Nothing starred yet: press S on an image to star it")
                return 0
            if opts.contains("fullscreen"):
                win.fullscreen()
            if opts.contains("slideshow"):
                GLib.idle_add(lambda: win.start_slideshow() and False)
            return 0

        if opts.contains("studio"):
            target = paths[0] if paths else None
            if target and target.lower().endswith(".fluidity"):
                self.open_studio(path=target)
            else:
                self.open_studio(inspire=target)
            return 0

        if opts.contains("curated"):
            win = self.window or self.new_window()
            win.present()
            if not win.files:
                win.canvas.show_message("Open an image with Ctrl+O, or drop one here")
            win.manage_curated()
            return 0

        if opts.contains("settings") or opts.contains("fluidity-settings"):
            win = self.window or self.new_window()
            win.present()
            if not win.files:
                win.canvas.show_message("Open an image with Ctrl+O, or drop one here")
            self._settings("fluidity" if opts.contains("fluidity-settings") else "viewing")
            return 0

        new = opts.contains("new-window")
        targets = []
        if paths:
            # several files: each gets its own window when multiple windows are allowed
            spread = new or self.settings["multiple_windows"]
            for path in (paths if spread else paths[:1]):
                win = self.window_showing(path)
                if win is not None:           # already open: just bring it forward
                    win.present()
                    targets.append(win)
                    continue
                win = self._target_window(new=new or bool(targets), opening=True)
                win.present()
                win.open_path(path)
                targets.append(win)
        else:
            win = self._target_window(new=new)
            win.present()
            if not win.files:
                win.canvas.show_message("Open an image with Ctrl+O, or drop one here")
            targets.append(win)

        for win in targets:
            if opts.contains("fullscreen"):
                win.fullscreen()
            if opts.contains("slideshow"):
                GLib.idle_add(lambda w=win: w.start_slideshow() and False)
        if opts.contains("open-dialog"):
            targets[-1].on_open()
        return 0

    # ------------------------------------------------------------ dialogs

    def _about(self):
        self._settings("about")

    def open_studio(self, path=None, inspire=None):
        """Fluidity Studio: open PATH (a .fluidity file), or start a scene
        inspired by INSPIRE (a picture or GIF)."""
        from .studio import StudioWindow
        win = StudioWindow(self, self.settings, path=path, inspire=inspire)
        win.present()
        return win

    def open_fluidity_model(self, path):
        """A .fluidity file was opened: add it to your models and show it."""
        self._settings("fluidity")
        if self.settings_window is not None:
            self.settings_window.add_model(path)

    def _shortcuts(self):
        self._settings("shortcuts")

    def _settings(self, page="viewing"):
        parent = self.window
        if parent is None:
            return
        if self.settings_window is not None:
            self.settings_window.show_page(page)
            self.settings_window.present()
            return
        win = SettingsWindow(parent, self.settings, self.recent, self.pins, page)
        self.settings_window = win

        def closed(*_):
            self.settings_window = None
            if self.window is not None:
                self.window._write_state()
            return False

        win.connect("close-request", closed)
        win.present()
        parent._write_state()

    def _quit(self):
        for win in list(self.windows):
            win.close()
        self.quit()

    def _install_dev_hooks(self):
        """SIGUSR1 saves screenshots of the window, Settings and open menus
        (used by tools/devkit.py)."""
        shot = os.environ.get("DAHLIA_SCREENSHOT")
        if not shot:
            return

        def capture(win):
            # extras first: the main window's file appearing means "all done"
            stem = shot[:-4]
            if self.settings_window is not None:
                save_widget_png(self.settings_window, f"{stem}-settings.png")
            for i, pop in enumerate(win.open_popovers()):
                save_widget_png(pop, f"{stem}-menu{i}.png")
            others = [w for w in Gtk.Window.list_toplevels()
                      if w.get_visible() and w is not self.settings_window
                      and w.get_transient_for() in (win, self.settings_window)]
            for i, dialog in enumerate(others):
                save_widget_png(dialog, f"{stem}-dialog{i}.png")
            tools = [w for w in self.get_windows()
                     if w.get_visible() and not isinstance(w, DahliaWindow)
                     and w is not self.settings_window and w.get_transient_for() is None]
            for i, other in enumerate(tools):          # Fluidity Studio …
                save_widget_png(other, f"{stem}-window{i}.png")
            return win.save_screenshot(shot)

        def on_signal():
            # the window in front; after a window closes GTK can still name it,
            # so fall back to any Dahlia window that is showing
            candidates = [self.window] + list(reversed(self.windows)) + [
                w for w in self.get_windows() if isinstance(w, DahliaWindow)]
            win = next((w for w in candidates if w is not None and w.get_mapped()), None)
            if win is None:
                print("dahlia: screenshot FAILED: no window showing", file=sys.stderr, flush=True)
                return True
            # Snapshot straight after GTK paints a frame: before that a window
            # that is about to redraw (an animation, say) has nothing to give.
            clock = win.get_frame_clock()
            tries = {"left": 30, "done": False}

            def finish(ok):
                tries["done"] = True
                if handler and clock is not None:
                    clock.disconnect(handler)
                print(f"dahlia: screenshot {'saved' if ok else 'FAILED'}: {shot}",
                      file=sys.stderr, flush=True)

            def after_paint(_clock):
                if tries["done"]:
                    return
                ok = capture(win)
                tries["left"] -= 1
                if ok or tries["left"] <= 0:
                    finish(ok)
                else:
                    win.queue_draw()

            def fallback():
                # no frame came (a window that isn't being drawn just now):
                # the capture renders the widgets itself, so take it anyway
                if not tries["done"]:
                    finish(capture(win))
                return False

            handler = clock.connect("after-paint", after_paint) if clock is not None else 0
            win.queue_draw()
            GLib.timeout_add(1500, fallback)
            return True

        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, on_signal)


def main(argv=None):
    app = DahliaApp()
    return app.run(argv if argv is not None else sys.argv)
