"""The Dahlia window: black canvas, auto-hiding menu strip and bottom bar."""

import json
import os
import shutil

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, GObject, Graphene, Gtk, Pango  # noqa: E402

from . import APP_NAME  # noqa: E402
from .canvas import WHEEL_STEP, ImageCanvas  # noqa: E402
from .dialogs import PropertiesWindow  # noqa: E402
from .loader import MIME_TYPES, WRITABLE_FORMATS, ImageLoader, list_images  # noqa: E402


# Plain keys handled directly (so nothing in the window can steal them).
KEYMAP = {
    "Right": "next", "KP_Right": "next", "Page_Down": "next", "KP_Page_Down": "next",
    "space": "next",
    "Left": "prev", "KP_Left": "prev", "Page_Up": "prev", "KP_Page_Up": "prev",
    "BackSpace": "prev",
    "Home": "first", "KP_Home": "first", "End": "last", "KP_End": "last",
    "plus": "zoom-in", "equal": "zoom-in", "KP_Add": "zoom-in",
    "minus": "zoom-out", "underscore": "zoom-out", "KP_Subtract": "zoom-out",
    "f": "zoom-fit", "0": "zoom-fit", "KP_0": "zoom-fit",
    "1": "zoom-100", "KP_1": "zoom-100",
    "F11": "fullscreen", "F5": "slideshow",
    "r": "rotate-right", "R": "rotate-left", "h": "flip-h", "v": "flip-v",
    "Delete": "trash", "KP_Delete": "trash",
    "F1": "app.shortcuts", "question": "app.shortcuts",
    "s": "pin",
}


class DahliaWindow(Gtk.ApplicationWindow):
    def __init__(self, app, menu_model, recent_menu, pinned_menu, settings, recent, pins):
        super().__init__(application=app, title=APP_NAME)
        self.add_css_class("dahlia")
        self.settings = settings
        self.recent = recent
        self.pins = pins
        self.recent_menu = recent_menu
        self.pinned_menu = pinned_menu

        self.loader = ImageLoader()
        self.files = []
        self.index = -1
        self.folder = None
        self.image = None          # LoadedImage currently shown
        self.edited = None         # rotated/flipped pixbuf, if any
        self._want = None          # path we are waiting for
        self._direction = 1
        self._hide_source = 0
        self._last_pointer = None
        self._hovered = set()     # bars the pointer is resting on
        self._slideshow_source = 0
        self._toast_source = 0
        self._monitor = None
        self._rescan_source = 0
        self._by_slideshow = False      # the current image change came from the slideshow
        self._fullscreen_toggles = 0
        self._state_file = os.environ.get("DAHLIA_STATE_FILE")

        self._size_to_screen()
        self._build_ui(menu_model)
        self._install_actions()
        self._update_ui()
        self._refresh_recent_menu()
        self._refresh_pinned_menu()
        recent.connect(self._refresh_recent_menu)
        pins.connect(self._on_pins_changed)
        settings.connect(self._on_setting_changed)
        self.connect("close-request", self._on_close_request)

        # Starts maximised; the maximise / restore button works as usual.
        self.connect("notify::fullscreened", self._on_fullscreen_changed)
        self.connect("notify::maximized", lambda *_: self._write_state())
        self.maximize()

    # ================================================================ layout

    def _size_to_screen(self):
        display = Gdk.Display.get_default()
        monitors = display.get_monitors() if display else None
        if monitors and monitors.get_n_items():
            geo = monitors.get_item(0).get_geometry()
            # the size it restores to from maximised
            self.set_default_size(round(geo.width * 0.75), round(geo.height * 0.75))
            self.loader.svg_edge = max(2048, 2 * max(geo.width, geo.height))
        else:
            self.set_default_size(1280, 800)

    def _build_ui(self, menu_model):
        # The real title bar is an empty, zero-height box (see style.css), so the
        # image runs edge to edge while the window keeps its resize edges.
        # The menu strip (menus, file name, window buttons) floats over the top
        # of the image and hides together with the bottom bar and the cursor.
        notitle = Gtk.Box()
        notitle.add_css_class("notitle")
        self.set_titlebar(notitle)
        header = Gtk.HeaderBar()
        header.set_decoration_layout(":minimize,maximize,close")
        self.menubar = Gtk.PopoverMenuBar.new_from_model(menu_model)
        header.pack_start(self.menubar)
        self.title_label = Gtk.Label(ellipsize=Pango.EllipsizeMode.MIDDLE, max_width_chars=60)
        self.title_label.add_css_class("title")
        # the star: a quiet outline until the image is pinned as Important
        self.star = Gtk.Button(icon_name="non-starred-symbolic", action_name="win.pin",
                               tooltip_text="Pin as Important (S)",
                               focusable=False, focus_on_click=False)
        self.star.add_css_class("flat")
        self.star.add_css_class("pin-star")
        title_box = Gtk.Box(spacing=4, halign=Gtk.Align.CENTER)
        title_box.append(self.title_label)
        title_box.append(self.star)
        header.set_title_widget(title_box)
        self._track_hover(header)

        self.overlay = Gtk.Overlay()
        self.canvas = ImageCanvas()
        self.canvas.connect("view-changed", self._on_view_changed)
        self.canvas.connect("swipe", lambda _c, d: self.go(d))
        self.canvas.connect("double-click", lambda *_: self.on_fullscreen())
        self.overlay.set_child(self.canvas)

        # Faded with CSS rather than a Gtk.Revealer: menus can't open from
        # inside a Revealer.
        header.set_valign(Gtk.Align.START)
        self.top = header
        self.top_visible = True
        self._set_top_visible(False)
        self.overlay.add_overlay(header)
        # A click on the strip while it is hidden just brings the bars back.
        wake = Gtk.GestureClick(button=0)
        wake.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        wake.connect("pressed", self._on_top_pressed)
        header.add_controller(wake)
        self._watch_menus()

        self.bar = Gtk.Revealer(
            transition_type=Gtk.RevealerTransitionType.CROSSFADE,
            transition_duration=220, valign=Gtk.Align.END, halign=Gtk.Align.FILL,
        )
        self.bar.set_child(self._build_bar())
        self.overlay.add_overlay(self.bar)

        # A small gold star stays in the corner of an Important image while the
        # bars are hidden.
        self.pin_badge = Gtk.Image(icon_name="starred-symbolic", pixel_size=18,
                                   halign=Gtk.Align.END, valign=Gtk.Align.START,
                                   margin_top=14, margin_end=16, can_target=False,
                                   visible=False, tooltip_text="Important")
        self.pin_badge.add_css_class("pin-badge")
        self.overlay.add_overlay(self.pin_badge)

        self.toast_label = Gtk.Label()
        self.toast_label.add_css_class("toast")
        self.toast = Gtk.Revealer(
            transition_type=Gtk.RevealerTransitionType.CROSSFADE, transition_duration=180,
            valign=Gtk.Align.START, halign=Gtk.Align.CENTER, margin_top=64, can_target=False,
        )
        self.toast.set_child(self.toast_label)
        self.overlay.add_overlay(self.toast)
        self.set_child(self.overlay)

        # Pointer activity reveals the bar and cursor; stillness hides both.
        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_pointer_motion)
        motion.connect("leave", lambda *_: self._schedule_hide(350))
        self.overlay.add_controller(motion)
        scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        scroll.connect("scroll", lambda *_: self._activity() or False)
        self.overlay.add_controller(scroll)

        # Navigation keys are caught before any child widget sees them.
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

        # Mouse back / forward buttons.
        side = Gtk.GestureClick(button=0)
        side.connect("pressed", self._on_side_button)
        self.overlay.add_controller(side)

        # Drag and drop an image (or a folder) onto the window.
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", self._on_drop)
        self.overlay.add_controller(drop)

    def _build_bar(self):
        def button(icon, action, tip):
            b = Gtk.Button(icon_name=icon, action_name=action, tooltip_text=tip,
                           focusable=False, focus_on_click=False)
            b.add_css_class("flat")
            return b

        def group(*widgets):
            box = Gtk.Box(spacing=2)
            box.add_css_class("group")
            for w in widgets:
                box.append(w)
            return box

        self.info_label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.info_label.add_css_class("info")
        self.zoom_button = Gtk.Button(label="100%", action_name="win.zoom-toggle",
                                      tooltip_text="Toggle best fit / actual size",
                                      focusable=False, focus_on_click=False)
        self.zoom_button.add_css_class("flat")
        self.zoom_button.add_css_class("zoom-label")
        self.play_button = button("media-playback-start-symbolic", "win.slideshow", "Slideshow (F5)")

        center = Gtk.Box(spacing=14)
        center.append(group(
            button("go-previous-symbolic", "win.prev", "Previous (←)"),
            button("go-next-symbolic", "win.next", "Next (→)"),
        ))
        center.append(group(
            button("zoom-out-symbolic", "win.zoom-out", "Zoom out (−)"),
            self.zoom_button,
            button("zoom-in-symbolic", "win.zoom-in", "Zoom in (+)"),
            button("zoom-fit-best-symbolic", "win.zoom-fit", "Best fit (F)"),
        ))
        center.append(group(
            button("object-rotate-left-symbolic", "win.rotate-left", "Rotate left (Shift+R)"),
            button("object-rotate-right-symbolic", "win.rotate-right", "Rotate right (R)"),
        ))
        center.append(group(self.play_button))

        end = Gtk.Box(spacing=2)
        end.append(button("document-properties-symbolic", "win.image-properties", "Properties (Ctrl+I)"))
        end.append(button("user-trash-symbolic", "win.trash", "Move to Trash (Delete)"))
        self.fullscreen_button = button("view-fullscreen-symbolic", "win.fullscreen", "Fullscreen (F11)")
        end.append(self.fullscreen_button)

        bar = Gtk.CenterBox()
        bar.add_css_class("dahlia-bar")
        self.info_label.set_size_request(260, -1)
        bar.set_start_widget(self.info_label)
        bar.set_center_widget(center)
        bar.set_end_widget(end)

        self._track_hover(bar)
        return bar

    def _set_top_visible(self, visible):
        if visible == self.top_visible:
            return
        self.top_visible = visible
        if visible:
            self.top.remove_css_class("faded")
        else:
            self.top.add_css_class("faded")
        if hasattr(self, "pin_badge"):
            self._update_star()

    def _on_top_pressed(self, gesture, *_):
        if not self.top_visible:
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self._activity()

    def _watch_menus(self):
        def walk(w):
            while w is not None:
                if isinstance(w, Gtk.Popover):
                    w.connect("notify::visible", lambda *_: self._write_state())
                walk(w.get_first_child())
                w = w.get_next_sibling()
        walk(self.menubar.get_first_child())

    def _track_hover(self, widget):
        """While the pointer rests on a bar, the bars stay up."""
        hover = Gtk.EventControllerMotion()
        hover.connect("enter", lambda *_: self._hovered.add(widget))
        hover.connect("leave", lambda *_: self._hovered.discard(widget))
        widget.add_controller(hover)

    def _menu_open(self):
        def walk(w):
            while w is not None:
                if isinstance(w, Gtk.Popover) and w.get_visible():
                    return True
                if walk(w.get_first_child()):
                    return True
                w = w.get_next_sibling()
            return False
        return walk(self.menubar.get_first_child())

    # =========================================================== settings

    def _on_setting_changed(self, key):
        if key == "slideshow_seconds" and self._slideshow_source:
            self._restart_slideshow()
        elif key == "remember_recent":
            self._refresh_recent_menu()
        elif key == "order":
            self._rescan()

    def _on_close_request(self, *_):
        self.recent.disconnect(self._refresh_recent_menu)
        self.pins.disconnect(self._on_pins_changed)
        self.settings.disconnect(self._on_setting_changed)
        for source in (self._hide_source, self._slideshow_source, self._toast_source,
                       self._rescan_source):
            if source:
                GLib.source_remove(source)
        self._hide_source = self._slideshow_source = self._toast_source = 0
        self._rescan_source = 0
        if self._monitor is not None:
            self._monitor.cancel()
        self.canvas.stop_animation()
        self.loader.shutdown()
        return False

    # ====================================================== pinned images

    def toggle_pin(self):
        path = self.current_path
        if path is None:
            return
        pinned = self.pins.toggle(path)
        self.show_toast("Pinned as Important" if pinned else "No longer pinned", 1200)

    def _on_pins_changed(self):
        self._refresh_pinned_menu()
        self._update_star()
        self._write_state()

    def _update_star(self):
        pinned = self.current_path is not None and self.current_path in self.pins
        self.star.set_icon_name("starred-symbolic" if pinned else "non-starred-symbolic")
        self.star.set_tooltip_text("Important: click to unpin (S)" if pinned
                                   else "Pin as Important (S)")
        if pinned:
            self.star.add_css_class("pinned")
        else:
            self.star.remove_css_class("pinned")
        action = self.lookup_action("pin")
        if action is not None:
            action.set_state(GLib.Variant.new_boolean(pinned))
        self.pin_badge.set_visible(pinned and not self.top_visible)

    def _refresh_pinned_menu(self):
        menu = self.pinned_menu
        menu.remove_all()
        items = self.pins.list()
        if not items:
            empty = Gio.Menu()
            empty.append("No pinned images — press S or click ☆ to pin one", "win.recent-none")
            menu.append_section(None, empty)
            return
        section = Gio.Menu()
        for path in items[:20]:
            item = Gio.MenuItem.new(_menu_label(path), None)
            item.set_action_and_target_value("win.open-path", GLib.Variant.new_string(path))
            section.append_item(item)
        menu.append_section("Important", section)

    # ======================================================= recent images

    def _refresh_recent_menu(self):
        menu = self.recent_menu
        menu.remove_all()
        items = self.recent.top() if self.settings["remember_recent"] else []
        if not items:
            empty = Gio.Menu()
            empty.append("No recent images" if self.settings["remember_recent"]
                         else "Recent images are turned off (Edit ▸ Settings)", "win.recent-none")
            menu.append_section(None, empty)
            return
        ranked = Gio.Menu()
        for path, _count in items:
            item = Gio.MenuItem.new(_menu_label(path), None)
            item.set_action_and_target_value("win.open-path", GLib.Variant.new_string(path))
            ranked.append_item(item)
        menu.append_section("Most viewed", ranked)
        tail = Gio.Menu()
        tail.append("Clear Recent Images", "win.clear-recent")
        menu.append_section(None, tail)

    def _on_open_recent(self, _action, param):
        path = param.get_string()
        if os.path.isfile(path):
            self.open_path(path)
        else:
            self.show_toast("That image has been moved or deleted", 2500)
            self._refresh_recent_menu()
            self._refresh_pinned_menu()

    # =============================================================== actions

    def _install_actions(self):
        simple = {
            "open": self.on_open, "save": self.on_save, "save-as": self.on_save_as,
            "print": self.on_print, "wallpaper": self.on_wallpaper,
            "show-in-folder": self.on_show_in_folder, "open-with": self.on_open_with,
            "trash": self.on_trash, "close": lambda: self.close(),
            "copy": self.on_copy, "copy-path": self.on_copy_path,
            "rotate-left": lambda: self.transform("ccw"),
            "rotate-right": lambda: self.transform("cw"),
            "flip-h": lambda: self.transform("h"), "flip-v": lambda: self.transform("v"),
            "zoom-in": lambda: self.canvas.zoom_by(WHEEL_STEP),
            "zoom-out": lambda: self.canvas.zoom_by(1 / WHEEL_STEP),
            "zoom-fit": self.canvas.zoom_fit, "zoom-100": self.canvas.zoom_actual,
            "zoom-toggle": self.on_zoom_toggle,
            "fullscreen": self.on_fullscreen,
            "prev": lambda: self.go(-1), "next": lambda: self.go(1),
            "first": lambda: self.go_to(0), "last": lambda: self.go_to(len(self.files) - 1),
            "image-properties": lambda: self.show_properties("image"),
            "file-properties": lambda: self.show_properties("file"),
        }
        for name, fn in simple.items():
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda _a, _p, fn=fn: fn())
            self.add_action(action)

        pin = Gio.SimpleAction.new_stateful("pin", None, GLib.Variant.new_boolean(False))
        pin.connect("activate", lambda *_: self.toggle_pin())
        self.add_action(pin)
        open_recent = Gio.SimpleAction.new("open-path", GLib.VariantType.new("s"))
        open_recent.connect("activate", self._on_open_recent)
        self.add_action(open_recent)
        clear_recent = Gio.SimpleAction.new("clear-recent", None)
        clear_recent.connect("activate", lambda *_: self.recent.clear())
        self.add_action(clear_recent)
        none = Gio.SimpleAction.new("recent-none", None)
        none.set_enabled(False)
        self.add_action(none)

        slideshow = Gio.SimpleAction.new_stateful("slideshow", None, GLib.Variant.new_boolean(False))
        slideshow.connect("change-state", self._on_slideshow_state)
        slideshow.connect("activate", lambda a, _p: a.change_state(
            GLib.Variant.new_boolean(not a.get_state().get_boolean())))
        self.add_action(slideshow)

    def _enable(self, name, on):
        action = self.lookup_action(name)
        if action is not None:
            action.set_enabled(bool(on))

    def _update_ui(self):
        has = self.image is not None and not self.image.error
        many = len(self.files) > 1
        static = has and self.image.animation is None
        for name in ("prev", "next", "first", "last", "slideshow"):
            self._enable(name, many)
        for name in ("save-as", "print", "wallpaper", "copy", "image-properties",
                     "zoom-in", "zoom-out", "zoom-fit", "zoom-100", "zoom-toggle"):
            self._enable(name, has)
        for name in ("rotate-left", "rotate-right", "flip-h", "flip-v"):
            self._enable(name, static)
        self._enable("save", has and self.edited is not None)
        current = self.current_path
        for name in ("show-in-folder", "open-with", "trash", "copy-path", "file-properties",
                     "pin"):
            self._enable(name, current is not None)
        self._update_star()

        if current:
            name = os.path.basename(current)
            self.title_label.set_label(("● " if self.edited is not None else "") + name)
            self.set_title(f"{name} — {APP_NAME}")
        else:
            self.title_label.set_label(APP_NAME)
            self.set_title(APP_NAME)
        self._update_info()

    def _update_info(self):
        parts = []
        if self.files and self.index >= 0:
            parts.append(f"{self.index + 1} / {len(self.files)}")
        if self.image is not None and not self.image.error:
            pb = self.edited
            w, h = (pb.get_width(), pb.get_height()) if pb else (self.image.width, self.image.height)
            parts.append(f"{w} × {h}")
        self.info_label.set_label("   ·   ".join(parts))
        self.zoom_button.set_label(f"{round(self.canvas.zoom * 100)}%" if self.canvas.has_image else "—")

    def _on_view_changed(self, *_):
        self._update_info()
        self._write_state()

    # ============================================================ navigation

    @property
    def current_path(self):
        if 0 <= self.index < len(self.files):
            return self.files[self.index]
        return None

    def open_path(self, path):
        path = os.path.abspath(path)
        if os.path.isdir(path):
            folder, target = path, None
        else:
            folder, target = os.path.dirname(path), path
        files = list_images(folder, self.settings["order"])
        if target and target not in files:
            files.append(target)  # unusual extension: still show it
        self._watch_folder(folder)
        self.files = files
        if not files:
            self.index = -1
            self.image = None
            self.edited = None
            self.canvas.show_message("No images in this folder")
            self._update_ui()
            return
        self.go_to(files.index(target) if target else 0)

    def go(self, step):
        if not self.files:
            return
        n = len(self.files)
        new = self.index + step
        loop = self.settings["loop"]
        if new >= n or new < 0:
            if not loop:
                self.show_toast("That’s the last image" if new >= n else "That’s the first image")
                if self._slideshow_source:
                    self.activate_action("win.slideshow")   # nothing more to show
                return
            new = 0 if new >= n else n - 1
            self.show_toast("Back to the first image" if new == 0 else "Last image")
        self._direction = 1 if step >= 0 else -1
        self.go_to(new)

    def go_to(self, index):
        if not self.files or not 0 <= index < len(self.files):
            return
        self.index = index
        self.edited = None
        path = self.files[index]
        self._want = path
        self._update_ui()                 # title and counter change at once
        self.loader.load(path, self._on_loaded)

    def _on_loaded(self, image):
        if image.path != self._want:
            return                        # user already moved on; it stays cached
        self.image = image
        self.edited = None
        by_slideshow, self._by_slideshow = self._by_slideshow, False
        if not image.error and self.settings["remember_recent"] and not by_slideshow:
            self.recent.record(image.path)
        if image.error:
            self.canvas.show_message(f"Can’t show “{os.path.basename(image.path)}”\n{image.error}")
        elif image.animation is not None:
            self.canvas.set_animation(image.animation)
        else:
            self.canvas.set_pixbuf(image.pixbuf)
        self._update_ui()
        self._write_state()
        self._preload()
        if self._slideshow_source:
            self._restart_slideshow()

    def _preload(self):
        n = len(self.files)
        if n < 2:
            return
        d = self._direction
        order = [self.index + d, self.index - d, self.index + 2 * d]
        self.loader.preload([self.files[i % n] for i in order])

    def _watch_folder(self, folder):
        if self.folder == folder:
            return
        self.folder = folder
        if self._monitor is not None:
            self._monitor.cancel()
        try:
            self._monitor = Gio.File.new_for_path(folder).monitor_directory(
                Gio.FileMonitorFlags.WATCH_MOVES, None)
            self._monitor.connect("changed", self._on_folder_changed)
        except GLib.Error:
            self._monitor = None

    def _on_folder_changed(self, _mon, gfile, _other, event):
        if event in (Gio.FileMonitorEvent.CHANGES_DONE_HINT, Gio.FileMonitorEvent.DELETED,
                     Gio.FileMonitorEvent.MOVED_IN, Gio.FileMonitorEvent.MOVED_OUT,
                     Gio.FileMonitorEvent.RENAMED, Gio.FileMonitorEvent.CREATED):
            if gfile is not None and gfile.get_path():
                self.loader.invalidate(gfile.get_path())
            if not self._rescan_source:
                self._rescan_source = GLib.timeout_add(400, self._rescan)

    def _rescan(self):
        self._rescan_source = 0
        if not self.folder:
            return False
        current = self.current_path
        files = list_images(self.folder, self.settings["order"])
        if files == self.files:
            return False
        self.files = files
        if current in files:
            self.index = files.index(current)
            self._update_ui()
        elif files:
            self.go_to(min(max(self.index, 0), len(files) - 1))
        else:
            self.index = -1
            self.image = None
            self.canvas.show_message("No images in this folder")
            self._update_ui()
        return False

    # ================================================================= input

    def _on_key(self, ctrl, keyval, _keycode, state):
        event = ctrl.get_current_event()
        if event is not None and event.get_surface() != self.get_surface():
            return False                  # a menu or popover has the keyboard
        if Gdk.keyval_name(keyval) in ("F10", "Alt_L", "Alt_R"):
            self._activity()              # bring the menus back for the keyboard
            return False
        if state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK
                    | Gdk.ModifierType.SUPER_MASK):
            return False                  # leave Ctrl/Alt combos to the menu accelerators
        name = Gdk.keyval_name(keyval)
        if name == "Escape":
            if self._slideshow_source:
                self.activate_action("win.slideshow")
                return True
            if self.is_fullscreen():
                self.unfullscreen()
                return True
            return False
        action = KEYMAP.get(name)
        if action is None:
            return False
        if action in ("next", "prev", "first", "last") and self._slideshow_source:
            self._restart_slideshow()
        if not action.startswith("app."):
            action = "win." + action
        self.activate_action(action)
        return True

    def _on_side_button(self, gesture, *_):
        button = gesture.get_current_button()
        if button == 8:
            self.go(-1)
        elif button == 9:
            self.go(1)

    def _on_drop(self, _target, value, *_):
        files = value.get_files()
        if files and files[0].get_path():
            self.open_path(files[0].get_path())
            return True
        return False

    # ====================================================== auto-hiding bar

    def _on_pointer_motion(self, _ctrl, x, y):
        last = self._last_pointer
        self._last_pointer = (x, y)
        if last is not None and abs(x - last[0]) < 2 and abs(y - last[1]) < 2:
            return                        # jitter / synthetic events
        self._activity()

    def _activity(self):
        if not self.bar.get_reveal_child():
            self.bar.set_reveal_child(True)
            self._set_top_visible(True)
            self._write_state()
        self.canvas.set_cursor_hidden(False)
        self._schedule_hide(self._hide_ms)

    @property
    def _hide_ms(self):
        return self.settings["hide_after_seconds"] * 1000

    def _schedule_hide(self, delay):
        if self._hide_source:
            GLib.source_remove(self._hide_source)
        self._hide_source = GLib.timeout_add(delay, self._hide_controls)

    def _hide_controls(self):
        self._hide_source = 0
        if self._hovered or self._menu_open():
            self._schedule_hide(self._hide_ms)
            return False
        self.bar.set_reveal_child(False)
        self._set_top_visible(False)
        self.canvas.set_cursor_hidden(True)
        self._write_state()
        return False

    def show_toast(self, text, ms=1500):
        self.toast_label.set_label(text)
        self.toast.set_reveal_child(True)
        if self._toast_source:
            GLib.source_remove(self._toast_source)

        def hide():
            self._toast_source = 0
            self.toast.set_reveal_child(False)
            return False

        self._toast_source = GLib.timeout_add(ms, hide)

    # ============================================================ slideshow

    def _on_slideshow_state(self, action, value):
        action.set_state(value)
        on = value.get_boolean()
        if on:
            self._restart_slideshow()
            if not self.is_fullscreen():
                self.fullscreen()
            self.show_toast("Slideshow — Esc to stop")
        else:
            if self._slideshow_source:
                GLib.source_remove(self._slideshow_source)
                self._slideshow_source = 0
        self.play_button.set_icon_name(
            "media-playback-pause-symbolic" if on else "media-playback-start-symbolic")

    def start_slideshow(self):
        action = self.lookup_action("slideshow")
        if action.get_enabled() and not action.get_state().get_boolean():
            action.change_state(GLib.Variant.new_boolean(True))

    def _restart_slideshow(self):
        if self._slideshow_source:
            GLib.source_remove(self._slideshow_source)

        def tick():
            self._direction = 1
            self._by_slideshow = True       # slideshow views don't count as "viewed"
            self.go(1)
            return True

        self._slideshow_source = GLib.timeout_add(self.settings["slideshow_seconds"] * 1000, tick)

    # ============================================================ view ops

    def on_zoom_toggle(self):
        if self.canvas.fit_mode and self.canvas.fit_zoom() < 1.0:
            self.canvas.zoom_actual()
        else:
            self.canvas.zoom_fit()

    def on_fullscreen(self):
        self._fullscreen_toggles += 1
        if self.is_fullscreen():
            self.unfullscreen()
        else:
            self.fullscreen()
        self._write_state()

    def _on_fullscreen_changed(self, *_):
        full = self.is_fullscreen()
        self.fullscreen_button.set_icon_name(
            "view-restore-symbolic" if full else "view-fullscreen-symbolic")
        self._write_state()

    @property
    def display_pixbuf(self):
        if self.edited is not None:
            return self.edited
        return self.image.pixbuf if self.image is not None else None

    def transform(self, kind):
        pb = self.display_pixbuf
        if pb is None or self.image.animation is not None:
            return
        if kind == "cw":
            pb = pb.rotate_simple(GdkPixbuf.PixbufRotation.CLOCKWISE)
        elif kind == "ccw":
            pb = pb.rotate_simple(GdkPixbuf.PixbufRotation.COUNTERCLOCKWISE)
        elif kind == "h":
            pb = pb.flip(True)
        else:
            pb = pb.flip(False)
        self.edited = pb
        self.canvas.set_pixbuf(pb)
        self._update_ui()

    def show_properties(self, page):
        if self.image is None:
            return
        PropertiesWindow(self, self.image, page, self.display_pixbuf).present()

    # ============================================================= file ops

    def _image_filters(self):
        store = Gio.ListStore.new(Gtk.FileFilter)
        images = Gtk.FileFilter(name="Images")
        for mime in MIME_TYPES:
            images.add_mime_type(mime)
        store.append(images)
        everything = Gtk.FileFilter(name="All files")
        everything.add_pattern("*")
        store.append(everything)
        return store

    def on_open(self):
        dialog = Gtk.FileDialog(title="Open Image", filters=self._image_filters())
        if self.folder:
            dialog.set_initial_folder(Gio.File.new_for_path(self.folder))

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            if f and f.get_path():
                self.open_path(f.get_path())

        dialog.open(self, None, done)

    def _save_pixbuf(self, pixbuf, path):
        ext = os.path.splitext(path)[1].lower().lstrip(".")
        fmt = next((n for n, exts in WRITABLE_FORMATS.items() if ext in exts), None)
        if fmt is None:
            raise ValueError(f"{APP_NAME} can’t write .{ext} files. Try PNG, JPEG, WebP, TIFF or BMP.")
        keys, values = [], []
        if fmt == "jpeg":
            keys, values = ["quality"], ["94"]
            if pixbuf.get_has_alpha():   # JPEG has no transparency: flatten onto black
                pixbuf = pixbuf.composite_color_simple(
                    pixbuf.get_width(), pixbuf.get_height(), GdkPixbuf.InterpType.NEAREST,
                    255, 8, 0x000000, 0x000000)
        elif fmt == "webp":
            keys, values = ["quality"], ["92"]
        elif fmt == "png":
            keys, values = ["compression"], ["6"]
        tmp = path + ".dahlia-tmp"
        pixbuf.savev(tmp, fmt, keys, values)
        os.replace(tmp, path)
        self.loader.invalidate(path)

    def on_save(self):
        path = self.current_path
        if self.edited is None or path is None:
            return
        try:
            self._save_pixbuf(self.edited, path)
        except (GLib.Error, ValueError, OSError) as e:
            msg = getattr(e, "message", None) or str(e)
            self.show_toast(f"Couldn’t save: {msg}", 3500)
            if isinstance(e, ValueError):
                self.on_save_as()
            return
        self.show_toast("Saved")
        self.edited = None
        self.loader.invalidate(path)
        self._update_ui()

    def on_save_as(self):
        pb = self.display_pixbuf
        path = self.current_path
        if pb is None or path is None:
            return
        stem, ext = os.path.splitext(os.path.basename(path))
        if ext.lower().lstrip(".") not in {e for v in WRITABLE_FORMATS.values() for e in v}:
            ext = ".png"
        dialog = Gtk.FileDialog(title="Export As", initial_name=f"{stem} (copy){ext}")
        dialog.set_initial_folder(Gio.File.new_for_path(os.path.dirname(path)))

        def done(d, res):
            try:
                f = d.save_finish(res)
            except GLib.Error:
                return
            if not f or not f.get_path():
                return
            try:
                self._save_pixbuf(pb, f.get_path())
                self.show_toast(f"Exported {os.path.basename(f.get_path())}")
            except (GLib.Error, ValueError, OSError) as e:
                self.show_toast(f"Couldn’t export: {getattr(e, 'message', None) or e}", 4000)

        dialog.save(self, None, done)

    def on_print(self):
        pb = self.display_pixbuf
        if pb is None:
            return
        op = Gtk.PrintOperation(n_pages=1, job_name=os.path.basename(self.current_path or APP_NAME),
                                embed_page_setup=True)
        setup = Gtk.PageSetup()
        setup.set_orientation(Gtk.PageOrientation.LANDSCAPE if pb.get_width() > pb.get_height()
                              else Gtk.PageOrientation.PORTRAIT)
        op.set_default_page_setup(setup)

        def draw_page(_op, ctx, _page):
            cr = ctx.get_cairo_context()
            pw, ph = ctx.get_width(), ctx.get_height()
            scale = min(pw / pb.get_width(), ph / pb.get_height())
            cr.translate((pw - pb.get_width() * scale) / 2, (ph - pb.get_height() * scale) / 2)
            cr.scale(scale, scale)
            Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
            cr.paint()

        op.connect("draw-page", draw_page)
        try:
            op.run(Gtk.PrintOperationAction.PRINT_DIALOG, self)
        except GLib.Error as e:
            self.show_toast(f"Couldn’t print: {e.message}", 3500)

    def on_wallpaper(self):
        path = self.current_path
        pb = self.display_pixbuf
        if path is None or pb is None:
            return
        schema = Gio.SettingsSchemaSource.get_default().lookup("org.gnome.desktop.background", True)
        if schema is None:
            self.show_toast("This desktop doesn’t support setting the wallpaper", 3000)
            return
        dest_dir = os.path.join(GLib.get_user_data_dir(), "backgrounds")
        os.makedirs(dest_dir, exist_ok=True)
        stem, ext = os.path.splitext(os.path.basename(path))
        plain = (self.edited is None and self.image.animation is None and not self.image.scalable
                 and self.image.format_name in ("jpeg", "png", "webp", "tiff", "bmp"))
        try:
            if plain:
                dest = os.path.join(dest_dir, f"dahlia-{stem}{ext.lower()}")
                shutil.copyfile(path, dest)
            else:
                dest = os.path.join(dest_dir, f"dahlia-{stem}.png")
                pb.savev(dest, "png", [], [])
        except (OSError, GLib.Error) as e:
            self.show_toast(f"Couldn’t set wallpaper: {getattr(e, 'message', None) or e}", 3500)
            return
        uri = GLib.filename_to_uri(dest, None)
        settings = Gio.Settings.new("org.gnome.desktop.background")
        settings.set_string("picture-uri", uri)
        if schema.has_key("picture-uri-dark"):
            settings.set_string("picture-uri-dark", uri)
        settings.set_string("picture-options", "zoom")
        Gio.Settings.sync()
        self.show_toast("Set as wallpaper")

    def on_show_in_folder(self):
        path = self.current_path
        if path:
            Gtk.FileLauncher.new(Gio.File.new_for_path(path)).open_containing_folder(self, None, None)

    def on_open_with(self):
        path = self.current_path
        if path:
            launcher = Gtk.FileLauncher.new(Gio.File.new_for_path(path))
            launcher.set_always_ask(True)
            launcher.launch(self, None, None)

    def on_trash(self):
        path = self.current_path
        if path is None:
            return
        if not self.settings["confirm_trash"]:
            self._trash(path)
            return
        dialog = Gtk.AlertDialog(
            message=f"Move “{os.path.basename(path)}” to the Trash?",
            detail="You can restore it later from the Trash in Files.",
            buttons=["Cancel", "Move to Trash"], cancel_button=0, default_button=1, modal=True)

        def done(d, res):
            try:
                if d.choose_finish(res) == 1:
                    self._trash(path)
            except GLib.Error:
                pass

        dialog.choose(self, None, done)

    def _trash(self, path):
        if path != self.current_path:
            return
        try:
            Gio.File.new_for_path(path).trash(None)
        except GLib.Error as e:
            self.show_toast(f"Couldn’t move to Trash: {e.message}", 3500)
            return
        self.loader.invalidate(path)
        idx = self.index
        self.files.remove(path)
        self.show_toast(f"Moved “{os.path.basename(path)}” to Trash")
        if self.files:
            self.go_to(min(idx, len(self.files) - 1))
        else:
            self.index = -1
            self.image = None
            self.edited = None
            self.canvas.show_message("No images left in this folder")
            self._update_ui()

    def on_copy(self):
        pb = self.display_pixbuf
        if pb is None:
            return
        value = _texture_value(Gdk.Texture.new_for_pixbuf(pb))
        self.get_clipboard().set_content(Gdk.ContentProvider.new_for_value(value))
        self.show_toast("Image copied")

    def on_copy_path(self):
        path = self.current_path
        if path:
            self.get_clipboard().set_content(Gdk.ContentProvider.new_for_value(path))
            self.show_toast("Path copied")

    # ========================================================= dev helpers

    def _write_state(self):
        """Used by tools/devkit.py to check behaviour in automated tests."""
        if not self._state_file:
            return
        state = {
            "index": self.index,
            "count": len(self.files),
            "path": self.current_path,
            "loaded": self.image.path if self.image else None,
            "error": self.image.error if self.image else None,
            "zoom": round(self.canvas.zoom, 4),
            "fit": self.canvas.fit_mode,
            "image_size": [self.canvas.img_w, self.canvas.img_h],
            "bar_visible": self.bar.get_reveal_child(),
            "top_visible": self.top_visible,
            "canvas_origin": self._canvas_origin(),
            "menu_open": self._menu_open(),
            "fullscreen": self.is_fullscreen(),
            "fullscreen_toggles": self._fullscreen_toggles,
            "maximized": self.is_maximized(),
            "recent": [p for p, _ in self.recent.top()],
            "settings_open": getattr(self.get_application(), "settings_window", None) is not None,
            "pinned": self.current_path is not None and self.current_path in self.pins,
            "pins": self.pins.list(),
            "badge_visible": self.pin_badge.get_visible(),
            "windows": len(getattr(self.get_application(), "windows", [])),
            "order": self.settings["order"],
            "edited": self.edited is not None,
            "slideshow": bool(self._slideshow_source),
        }
        tmp = self._state_file + ".tmp"
        with open(tmp, "w") as fh:
            json.dump(state, fh)
        os.replace(tmp, self._state_file)

    def _canvas_origin(self):
        ok, pt = self.canvas.compute_point(self, Graphene.Point().init(0, 0))
        return [round(pt.x), round(pt.y)] if ok else None

    def save_screenshot(self, path):
        # the window's contents, without the frame the desktop would draw around it
        return save_widget_png(self.get_child(), path)

    def open_popovers(self):
        found = []

        def walk(w):
            while w is not None:
                if isinstance(w, Gtk.Popover) and w.get_visible():
                    found.append(w)
                walk(w.get_first_child())
                w = w.get_next_sibling()
        walk(self.menubar.get_first_child())
        return found


def save_widget_png(widget, path):
    """Render a window or popover to a PNG with GTK itself (used by tools/devkit.py)."""
    w, h = widget.get_width(), widget.get_height()
    if w <= 0 or h <= 0:
        return False
    snapshot = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(widget).snapshot(snapshot, w, h)
    node = snapshot.to_node()
    if node is None:
        return False
    renderer = widget.get_native().get_renderer()
    texture = renderer.render_texture(node, Graphene.Rect().init(0, 0, w, h))
    return texture.save_to_png(path)



def _menu_label(path):
    """'name.jpg  —  Folder', with underscores kept literal (not mnemonics)."""
    folder = os.path.basename(os.path.dirname(path)) or "/"
    return f"{os.path.basename(path)}  —  {folder}".replace("_", "__")


def _texture_value(texture):
    value = GObject.Value()
    value.init(Gdk.Texture)
    value.set_object(texture)
    return value
