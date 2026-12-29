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
from . import curated, jpegtools, trash  # noqa: E402
from .dialogs import PinWindow, PropertiesWindow, RenameWindow  # noqa: E402
from .explorer import Explorer  # noqa: E402
from .grid import FolderGrid  # noqa: E402
from .info import InfoPanel, image_info  # noqa: E402
from . import menus, shortcuts  # noqa: E402
from .menus import CONVERT_FORMATS  # noqa: E402
from .loader import ALL_EXTENSIONS, MIME_TYPES, WRITABLE_FORMATS, ImageLoader, list_images  # noqa: E402


HIDDEN = "Hidden"             # the name of the pictures kept out of sight


class DahliaWindow(Gtk.ApplicationWindow):
    def __init__(self, app, settings, recent, pins):
        super().__init__(application=app, title=APP_NAME)
        self.add_css_class("dahlia")
        self.settings = settings
        self.recent = recent
        self.pins = pins
        self.categories = app.categories
        self.hidden = app.hidden
        self._before_hidden = None      # what was shown before the hidden pictures
        self.shortcuts = app.shortcuts
        # submenus filled in as things change (the menu bar is rebuilt
        # around them when a shortcut changes)
        self.recent_menu = Gio.Menu()
        self.pinned_menu = Gio.Menu()
        self.curated_menu = Gio.Menu()
        self.convert_menu = Gio.Menu()
        self.categories_menu = Gio.Menu()      # tick the current image's categories
        self.categories_go_menu = Gio.Menu()   # open one to look through it
        self._category_actions = []
        self._tips = []            # (widget, text, action): tooltips that name a key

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
        self._build_ui()
        self._install_actions()
        self._undo_trash = None
        self._enable("undo", False)          # until something is moved to the Trash
        self.collection = None               # e.g. "Starred": a list of images, not a folder
        self._update_ui()
        self._refresh_recent_menu()
        self._refresh_pinned_menu()
        self._refresh_curated_menu()
        self._refresh_categories()
        self.categories.connect(self._on_categories_changed)
        recent.connect(self._refresh_recent_menu)
        recent.connect(self._refresh_curated_menu)      # views change what's most used
        pins.connect(self._on_pins_changed)
        settings.connect(self._on_setting_changed)
        self.shortcuts.connect(self._on_shortcuts_changed)
        self.connect("close-request", self._on_close_request)

        # Starts maximised; the maximise / restore button works as usual.
        self.connect("notify::fullscreened", self._on_fullscreen_changed)
        self.connect("notify::maximized", lambda *_: self._write_state())
        self.connect("notify::is-active", lambda *_: self.is_active() and self._publish_open())
        if settings["explorer_open"]:
            self.set_explorer(True)       # as you left it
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

    def _build_ui(self):
        # The real title bar is an empty, zero-height box (see style.css), so the
        # image runs edge to edge while the window keeps its resize edges.
        # The menu strip (menus, file name, window buttons) floats over the top
        # of the image and hides together with the bottom bar and the cursor.
        notitle = Gtk.Box()
        notitle.add_css_class("notitle")
        self.set_titlebar(notitle)
        header = Gtk.HeaderBar()
        header.set_decoration_layout(":minimize,maximize,close")
        self.menubar = Gtk.PopoverMenuBar.new_from_model(self._menubar_model())
        header.pack_start(self.menubar)
        self.title_label = Gtk.Label(ellipsize=Pango.EllipsizeMode.MIDDLE, max_width_chars=60)
        self.title_label.add_css_class("title")
        # the star: a quiet outline until the image is pinned as Important
        self.star = Gtk.Button(icon_name="non-starred-symbolic", action_name="win.pin",
                               focusable=False, focus_on_click=False)
        self.star.add_css_class("flat")
        self.star.add_css_class("pin-star")
        # where the image sits in the folder, and its size: quieter than the name
        self.info_label = Gtk.Label(use_markup=True, valign=Gtk.Align.CENTER)
        self.info_label.add_css_class("title-info")
        title_box = Gtk.Box(spacing=4, halign=Gtk.Align.CENTER)
        title_box.append(self.title_label)
        title_box.append(self.star)
        title_box.append(self.info_label)
        header.set_title_widget(title_box)
        # Fullscreen sits with the window's own buttons, where it belongs.
        self.fullscreen_button = Gtk.Button(icon_name="view-fullscreen-symbolic",
                                            action_name="win.fullscreen",
                                            focusable=False, focus_on_click=False)
        self._tip(self.fullscreen_button, "Fullscreen", "win.fullscreen")
        self.fullscreen_button.add_css_class("flat")
        self.fullscreen_button.add_css_class("titlebar-fullscreen")
        header.pack_end(self.fullscreen_button)
        self._track_hover(header)

        self.overlay = Gtk.Overlay()
        self.canvas = ImageCanvas()
        self.canvas.connect("view-changed", self._on_view_changed)
        self.canvas.connect("swipe", lambda _c, d: self.go(d))
        self.canvas.connect("double-click", lambda *_: self.on_fullscreen())
        self.overlay.set_child(self.canvas)

        # The folder grid (G) sits over the picture, under the bars and messages.
        self.grid = FolderGrid()
        self.grid.set_visible(False)
        self.grid.connect("chosen", self._on_grid_chosen)
        self.grid.selection.connect("notify::selected", lambda *_: self._write_state())
        self.overlay.add_overlay(self.grid)

        # The info overlay (I): the essentials over the picture, under the bars.
        self.info_panel = InfoPanel()
        self.overlay.add_overlay(self.info_panel)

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

        # Messages ("Saved", "Moved to Trash" with Undo …) at the top centre.
        self.toast_label = Gtk.Label()
        self.toast_button = Gtk.Button(visible=False, focusable=False)
        self.toast_button.add_css_class("flat")
        self.toast_button.add_css_class("toast-action")
        self.toast_button.connect("clicked", self._on_toast_action)
        self._toast_action = None
        toast_box = Gtk.Box(spacing=14)
        toast_box.add_css_class("toast")
        toast_box.append(self.toast_label)
        toast_box.append(self.toast_button)
        self.toast = Gtk.Revealer(
            transition_type=Gtk.RevealerTransitionType.CROSSFADE, transition_duration=180,
            valign=Gtk.Align.START, halign=Gtk.Align.CENTER, margin_top=64, can_target=False,
        )
        self.toast.set_child(toast_box)
        self.overlay.add_overlay(self.toast)

        # The Explorer (E) slides out from the left and the picture makes room.
        # While it's closed, a small tab on the left edge comes and goes with
        # the bars, to pull it out with the mouse.
        self.pull_tab = Gtk.Revealer(
            transition_type=Gtk.RevealerTransitionType.CROSSFADE, transition_duration=220,
            halign=Gtk.Align.START, valign=Gtk.Align.CENTER)
        tab = Gtk.Button(icon_name="pan-end-symbolic", action_name="win.explorer",
                         focusable=False, focus_on_click=False)
        self._tip(tab, "Explorer", "win.explorer")
        tab.add_css_class("explorer-pull")
        self.pull_tab.set_child(tab)
        self._track_hover(self.pull_tab)
        self.overlay.add_overlay(self.pull_tab)
        self.explorer = Explorer(self.settings, self.pins, self.categories)
        self.explorer.connect("image-activated", lambda _e, p: self.open_from_explorer(p))
        self.explorer.connect("view-folder", lambda _e, p: self.open_path(p))
        self.explorer.connect("show-starred", lambda *_: self.activate_action("win.show-starred"))
        self.explorer.connect("close", lambda *_: self.set_explorer(False))
        self.explorer.connect("notify::child-revealed", lambda *_: self._write_state())
        self.explorer.connect("changed", lambda *_: self._write_state())
        self.overlay.set_hexpand(True)
        body = Gtk.Box()
        body.append(self.explorer)
        body.append(self.overlay)
        self.set_child(body)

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

        # Right-click: the image's own menu (made fresh each time it opens).
        self.context_menu = None
        right = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        right.connect("pressed", lambda g, _n, x, y: (
            g.set_state(Gtk.EventSequenceState.CLAIMED), self.show_context_menu(x, y)))
        self.canvas.add_controller(right)

        # Drag and drop an image (or a folder) onto the window.
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("drop", self._on_drop)
        self.overlay.add_controller(drop)

    def _build_bar(self):
        def button(icon, action, tip):
            b = Gtk.Button(icon_name=icon, action_name=action,
                           focusable=False, focus_on_click=False)
            b.add_css_class("flat")
            self._tip(b, tip, action)
            return b

        def cluster(*widgets):
            box = Gtk.Box(spacing=2)
            box.add_css_class("cluster")
            for w in widgets:
                box.append(w)
            return box

        def dock(*clusters):
            """One floating capsule; hairlines between its clusters."""
            box = Gtk.Box(valign=Gtk.Align.CENTER)
            box.add_css_class("dock")
            for i, c in enumerate(clusters):
                if i:
                    sep = Gtk.Separator(orientation=Gtk.Orientation.VERTICAL)
                    sep.add_css_class("dock-sep")
                    box.append(sep)
                box.append(c)
            return box

        self.zoom_button = Gtk.Button(label="100%", action_name="win.zoom-toggle",
                                      tooltip_text="Toggle best fit / actual size",
                                      focusable=False, focus_on_click=False)
        self.zoom_button.add_css_class("flat")
        self.zoom_button.add_css_class("zoom-label")
        self.play_button = button("media-playback-start-symbolic", "win.slideshow", "Slideshow")
        self.play_button.add_css_class("play")

        center = dock(
            cluster(self.play_button),
            cluster(
                button("go-previous-symbolic", "win.prev", "Previous"),
                button("go-next-symbolic", "win.next", "Next"),
            ),
            cluster(
                button("zoom-out-symbolic", "win.zoom-out", "Zoom out"),
                self.zoom_button,
                button("zoom-in-symbolic", "win.zoom-in", "Zoom in"),
                button("zoom-fit-best-symbolic", "win.zoom-fit", "Best fit"),
            ),
            cluster(
                button("object-rotate-left-symbolic", "win.rotate-left", "Rotate left"),
                button("object-rotate-right-symbolic", "win.rotate-right", "Rotate right"),
            ),
            cluster(
                button("sidebar-show-symbolic", "win.explorer", "Explorer"),
                button("view-grid-symbolic", "win.grid", "All images in the folder"),
                button("document-properties-symbolic", "win.image-properties", "Properties"),
            ),
        )

        bar = Gtk.CenterBox()
        bar.add_css_class("dahlia-bar")
        bar.set_center_widget(center)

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

    def _on_top_pressed(self, gesture, *_):
        if not self.top_visible:
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self._activity()

    def _watch_menus(self, root=None):
        """Follow every popover under ROOT (default: the menu bar): menus keep
        the bars up, and their submenus close when the pointer leaves."""
        def walk(w):
            while w is not None:
                if isinstance(w, Gtk.Popover) and not getattr(w, "_dahlia_watched", False):
                    w._dahlia_watched = True
                    w.connect("notify::visible", self._on_menu_visible)
                walk(w.get_first_child())
                w = w.get_next_sibling()
        walk((root or self.menubar).get_first_child())

    def _on_menu_visible(self, popover, _param):
        self._write_state()
        if not popover.get_visible():
            return
        parent = popover.get_parent()
        while parent is not None and not isinstance(parent, Gtk.Popover):
            parent = parent.get_parent()
        if parent is not None:                # a submenu (File ▸ Open Recent …)
            self._autoclose_submenu(popover, parent)

    def _autoclose_submenu(self, sub, menu):
        """GTK leaves a submenu (File ▸ Open Recent …) open until another
        submenu is hovered. Close it once the pointer has been off both it and
        the item that opened it for a moment: long enough to move diagonally
        into the submenu. While a submenu is open it holds the pointer grab,
        so enter / leave events can't be trusted: ask where the pointer is."""
        seat = self.get_display().get_default_seat()
        pointer = seat.get_pointer() if seat is not None else None
        if pointer is None:
            return
        item = sub.get_parent()
        away = [0]

        def on_item_or_submenu():
            surface, x, y = pointer.get_surface_at_position()
            if surface is not None and surface == sub.get_surface():
                return True
            if surface is not None and surface == menu.get_surface():
                tx, ty = menu.get_surface_transform()
                ok, pt = menu.compute_point(item, Graphene.Point().init(x - tx, y - ty))
                return ok and item.contains(pt.x, pt.y)
            return False

        def tick():
            if not sub.get_visible():
                return False
            away[0] = 0 if on_item_or_submenu() else away[0] + 1
            if away[0] >= 2:                  # about a quarter of a second
                # Hidden, not popdown(): that would close the whole menu. This
                # is how GTK closes a submenu when it switches to another one.
                sub.set_visible(False)
                return False
            return True

        GLib.timeout_add(140, tick)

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
        return (walk(self.menubar.get_first_child())
                or (getattr(self, "context_menu", None) is not None
                    and self.context_menu.get_visible()))

    # ============================================================ menu bar

    def _menubar_model(self):
        return menus.build_menubar(self.shortcuts, {
            "RECENT": self.recent_menu, "PINNED": self.pinned_menu,
            "CURATED": self.curated_menu, "CONVERT": self.convert_menu,
            "CATEGORIES": self.categories_menu, "CATEGORIES_GO": self.categories_go_menu})

    def _tip_text(self, text, action):
        key = self.shortcuts.first(action)
        return f"{text} ({shortcuts.label(key)})" if key else text

    def _tip(self, widget, text, action):
        """A tooltip that names ACTION's key, kept up to date as keys change."""
        self._tips.append((widget, text, action))
        widget.set_tooltip_text(self._tip_text(text, action))

    def _on_shortcuts_changed(self):
        """Your keys changed (Settings ▸ Keyboard Shortcuts): the menus and
        tooltips show the new ones."""
        self.menubar.set_menu_model(self._menubar_model())
        for widget, text, action in self._tips:
            widget.set_tooltip_text(self._tip_text(text, action))
        self._update_star()

    # ===================================================== right-click menu

    def _context_model(self):
        """The right-click menu, built fresh so it fits the image shown."""
        path = self.current_path
        has = self.image is not None and not self.image.error
        return menus.context_menu(self.shortcuts, path,
                                  image_format=self.image.format_name if has else None,
                                  starred=path is not None and path in self.pins,
                                  recent=self.recent_menu, categories=self.categories_menu)

    def show_context_menu(self, x=None, y=None):
        """At the pointer (or, from the keyboard, the middle of the picture)."""
        if self.grid.get_visible():
            return
        if x is None:
            x, y = self.canvas.get_width() / 2, self.canvas.get_height() / 2
        if self.context_menu is not None:
            self.context_menu.unparent()
        # A new popover each time: one reused with a new model keeps the
        # height of its first contents, and scrolls instead of growing.
        menu = Gtk.PopoverMenu.new_from_model_full(self._context_model(),
                                                   Gtk.PopoverMenuFlags.NESTED)
        menu.set_has_arrow(False)
        menu.set_halign(Gtk.Align.START)
        menu.set_parent(self.canvas)
        menu.connect("notify::visible", self._on_menu_visible)
        self._watch_menus(menu)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        menu.set_pointing_to(rect)
        self.context_menu = menu
        menu.popup()
        self._activity()

    def on_fluidity_image(self):
        """Make this picture a Fluidity scene (it swirls slowly on the desktop)."""
        path = self.current_path
        if path is None:
            return
        from . import fluidity
        stem = os.path.splitext(os.path.basename(path))[0]
        os.makedirs(fluidity.USER_MODELS, exist_ok=True)
        model_id = "".join(c if c.isalnum() or c in "-_" else "-" for c in stem).strip("-") or "picture"
        target = os.path.join(fluidity.USER_MODELS, model_id + fluidity.EXTENSION)
        with open(target, "w", encoding="utf-8") as fh:
            json.dump({"fluidity": 1, "name": stem, "preset": "swirl", "image": path,
                       "description": "Your picture, swirling slowly like ink in water.",
                       "loop": 20, "scale": 2.5, "intensity": 1.0, "seed": 0,
                       "colors": ["#000000", "#000000", "#000000", "#000000"]}, fh, indent=2)
        self.settings["fluidity_model"] = model_id
        self.settings["fluidity_enabled"] = True
        app = self.get_application()
        if app is not None:
            app._settings("fluidity")

    # =============================================== rename and convert

    def on_rename(self):
        path = self.current_path
        if path is None:
            return
        RenameWindow(self, path, lambda name: self._rename(path, name)).present()

    def _rename(self, path, name):
        """Rename PATH to NAME in the same folder. Returns an error, or None."""
        new = os.path.join(os.path.dirname(path), name)
        if os.path.lexists(new):
            return f"There’s already a file called “{name}” here."
        try:
            os.rename(path, new)
        except OSError as e:
            return f"Couldn’t rename it: {e.strerror or e}"
        self.loader.invalidate(path)
        self.pins.rename(path, new)
        self.categories.rename(path, new)
        self.recent.rename(path, new)
        if path in self.files:
            self.files[self.files.index(path)] = new
        if self.image is not None and self.image.path == path:
            self.image.path = new
        self._want = new
        self._update_ui()
        self._write_state()
        self._publish_open()
        self.show_toast(f"Renamed to “{name}”", 1800)
        return None

    def on_convert(self, writer):
        """Save a copy in another format next to the original (as shown,
        turns included), then offer to open it."""
        pb, path = self.display_pixbuf, self.current_path
        if pb is None or path is None:
            return
        ext = next(e for w, _l, e in CONVERT_FORMATS if w == writer)
        label = next(lab for w, lab, _e in CONVERT_FORMATS if w == writer)
        folder, stem = os.path.dirname(path), os.path.splitext(os.path.basename(path))[0]
        target, n = os.path.join(folder, f"{stem}.{ext}"), 2
        while os.path.lexists(target):
            target = os.path.join(folder, f"{stem} ({n}).{ext}")
            n += 1
        try:
            self._save_pixbuf(pb, target)
        except (GLib.Error, ValueError, OSError) as e:
            self.show_toast(f"Couldn’t convert: {getattr(e, 'message', None) or e}", 3500)
            return
        note = " (first frame)" if self.image.animation is not None else ""
        self.show_toast(f"Saved a {label} copy{note}: “{os.path.basename(target)}”", 5000,
                        action=lambda: self.open_path(target), action_label="Open")

    # =========================================================== settings

    def _on_setting_changed(self, key):
        if key == "slideshow_seconds" and self._slideshow_source:
            self._restart_slideshow()
        elif key == "remember_recent":
            self._refresh_recent_menu()
        elif key == "order":
            self._rescan()
            self.lookup_action("sort").set_state(GLib.Variant.new_string(self.settings["order"]))
        elif key == "info_overlay":
            self._update_info_panel()
        if key in ("order", "explorer_hidden"):
            self.explorer.on_setting_changed(key)

    def _on_close_request(self, *_):
        if self.collection == HIDDEN:
            self.hidden.lock()
        self.get_application().media.window_closed(self)
        self.recent.disconnect(self._refresh_recent_menu)
        self.recent.disconnect(self._refresh_curated_menu)
        self.pins.disconnect(self._on_pins_changed)
        self.categories.disconnect(self._on_categories_changed)
        self.settings.disconnect(self._on_setting_changed)
        self.shortcuts.disconnect(self._on_shortcuts_changed)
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
        self.grid.shutdown()
        self.explorer.shutdown()
        return False

    # ============================================================ explorer

    def set_explorer(self, on, focus=False):
        """E: pull the Explorer out (or put it away). It opens where the
        picture on screen is, and is remembered for next time."""
        on = bool(on)
        action = self.lookup_action("explorer")
        if action is not None:
            action.set_state(GLib.Variant.new_boolean(on))
        was = self.explorer.get_reveal_child()
        self.explorer.set_reveal_child(on)
        if on and not was:
            self.explorer.open_at(self.current_path)
        if self.settings["explorer_open"] != on:
            self.settings["explorer_open"] = on
        self._update_pull_tab()
        if on and focus:
            if self.grid.get_visible():
                self.hide_grid()
            # (unless it was put away again before this runs: a quick double press)
            GLib.idle_add(lambda: self.explorer.get_reveal_child()
                          and self.explorer.focus_view() and False)
        elif not on and was:
            self.canvas.grab_focus()      # the keys are the picture's again
        self._write_state()

    def open_from_explorer(self, path):
        """A picture was chosen in the Explorer: show it (stepping within
        the folder when it's the one already open)."""
        if self.grid.get_visible():
            self.hide_grid()
        if path == self.current_path:
            return
        if self.collection is None and self.folder == os.path.dirname(path) and path in self.files:
            index = self.files.index(path)
            self._direction = 1 if index > self.index else -1
            self.go_to(index)
        else:
            self.open_path(path)

    def _update_pull_tab(self):
        self.pull_tab.set_reveal_child(self.bar.get_reveal_child()
                                       and not self.explorer.get_reveal_child())

    # ========================================================= folder grid

    def toggle_grid(self):
        if self.grid.get_visible():
            self.hide_grid()
        elif self.files:
            self.grid.set_files(self.files, self.index)
            self.grid.set_visible(True)
            self._update_info_panel()
            self.grid.view.grab_focus()
            self.grid.focus_current()
            self._write_state()

    def hide_grid(self):
        self.grid.set_visible(False)
        self._update_info_panel()
        self.canvas.grab_focus()
        self._write_state()

    def _on_grid_chosen(self, _grid, index):
        self.hide_grid()
        if index != self.index:
            self._direction = 1 if index > self.index else -1
            self.go_to(index)

    # ====================================================== pinned images

    def toggle_pin(self):
        path = self.current_path
        if path is None:
            return
        pinned = self.pins.toggle(path)
        self.show_toast("Pinned as Important" if pinned else "No longer pinned", 1200)

    def _on_pins_changed(self):
        self._refresh_pinned_menu()
        self._refresh_curated_menu()
        self._update_star()
        self._update_info_panel()
        self.explorer.refresh_stars()
        self._write_state()

    def _update_star(self):
        pinned = self.current_path is not None and self.current_path in self.pins
        self.star.set_icon_name("starred-symbolic" if pinned else "non-starred-symbolic")
        self.star.set_tooltip_text(self._tip_text(
            "Important: click to unpin" if pinned else "Pin as Important", "win.pin"))
        if pinned:
            self.star.add_css_class("pinned")
        else:
            self.star.remove_css_class("pinned")
        action = self.lookup_action("pin")
        if action is not None:
            action.set_state(GLib.Variant.new_boolean(pinned))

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
        menu.append_section("Starred", section)
        together = Gio.Menu()
        together.append("Show All Starred", "win.show-starred")
        together.append("Slideshow of Starred", "app.starred-slideshow")
        menu.append_section(None, together)

    # ============================================================ categories

    def _on_categories_changed(self):
        self._refresh_categories()
        self._update_info_panel()
        self._write_state()

    def _refresh_categories(self):
        """One ticked item per category (win.category-1, -2…, whose keys are
        Ctrl+1 to 9), and the Go ▸ Categories list to look through them."""
        names = self.categories.names()
        for name in self._category_actions[len(names):]:
            self.remove_action(name)
        del self._category_actions[len(names):]
        while len(self._category_actions) < len(names):
            n = len(self._category_actions) + 1
            action = Gio.SimpleAction.new_stateful(f"category-{n}", None,
                                                   GLib.Variant.new_boolean(False))
            action.connect("activate", lambda _a, _p, n=n: self.toggle_category(n - 1))
            self.add_action(action)
            self._category_actions.append(f"category-{n}")
        self._update_category_states()

        self._fill_categories_menu()

        go = self.categories_go_menu
        go.remove_all()
        section = Gio.Menu()
        for name in names:
            count = self.categories.count(name)
            item = Gio.MenuItem.new(f"{name.replace('_', '__')}  ({count})", None)
            item.set_action_and_target_value("win.show-category", GLib.Variant.new_string(name))
            section.append_item(item)
        if names:
            go.append_section(None, section)
        manage = Gio.Menu()
        manage.append("_Manage Categories…", "win.manage-categories")
        go.append_section(None, manage)

    def _menu_folder(self):
        """The folder of the picture shown, for the menu (none when hidden)."""
        path = self.current_path
        if path is None or self.hidden.contains(path):
            return None
        return os.path.dirname(path)

    def _fill_categories_menu(self):
        names = self.categories.names()
        menu = self.categories_menu
        menu.remove_all()
        ticks = Gio.Menu()
        for n, name in enumerate(names, 1):
            ticks.append_item(menus.item(name.replace("_", "__"), f"win.category-{n}",
                                         self.shortcuts))
        if names:
            menu.append_section(None, ticks)
        self._folder_in_menu = folder = self._menu_folder()
        if names and folder:
            whole = Gio.Menu()
            whole.append_submenu("This _Folder", menus.folder_menu(self.categories, folder))
            menu.append_section(None, whole)
        more = Gio.Menu()
        more.append("_New Category…", "win.new-category")
        more.append("_Manage Categories…", "win.manage-categories")
        menu.append_section(None, more)

    def add_folder_to_category(self, folder, name):
        if self.hidden.contains(os.path.join(folder, "x")):
            return
        undo, count = self.categories.add_folder(folder, name)
        if not count:
            self.show_toast(f"Nothing new to add to {name}", 1800)
            return
        self.show_toast(f"Added {count} {'picture' if count == 1 else 'pictures'} to {name}",
                        6000, action=undo)

    def toggle_folder_link(self, folder, name):
        if self.hidden.contains(os.path.join(folder, "x")):
            return
        on = folder not in self.categories.folders(name)
        self.categories.set_linked(folder, name, on)
        title = os.path.basename(folder) or folder
        self.show_toast(f"{title} linked to {name}" if on else f"{title} unlinked from {name}",
                        2200)

    def _update_category_states(self):
        path = self.current_path
        names = self.categories.names()
        for n, action_name in enumerate(self._category_actions):
            action = self.lookup_action(action_name)
            on = path is not None and n < len(names) and self.categories.has(path, names[n])
            action.set_state(GLib.Variant.new_boolean(on))
            action.set_enabled(path is not None and not self.hidden.contains(path))
        if getattr(self, "_folder_in_menu", None) != self._menu_folder():
            self._fill_categories_menu()

    def toggle_category(self, index):
        """Put the image shown in the INDEXth category, or take it out."""
        path = self.current_path
        names = self.categories.names()
        if path is None or not 0 <= index < len(names):
            return
        name = names[index]
        on = self.categories.toggle(path, name)
        self.show_toast(f"Added to {name}" if on else f"Taken out of {name}", 1400)

    def new_category(self):
        """Name a new category; the image shown goes straight into it."""
        from .dialogs import CategoryNameWindow
        path = self.current_path

        def made(name):
            why = self.categories.add_category(name)
            if why is None and path is not None:
                self.categories.set(path, name.strip(), True)
                self.show_toast(f"Added to {name.strip()}", 1400)
            return why

        CategoryNameWindow(self, made).present()

    def show_category(self, name):
        """Look through every image in category NAME, newest first."""
        self.open_collection(self.categories.images(name), name)

    # ====================================================== curated images

    def _refresh_curated_menu(self):
        """The Curated menu: your 12 most used starred images (and any you keep
        there), then More… and Manage Curated…, which show all of them. Choosing
        one steps through the curated images alone, never its folder."""
        menu = self.curated_menu
        menu.remove_all()
        items = curated.ranked(self.pins, self.recent)
        if not items:
            empty = Gio.Menu()
            empty.append("Nothing curated yet — press S or click ☆ to star an image",
                         "win.recent-none")
            menu.append_section(None, empty)
            manage = Gio.Menu()
            manage.append("_Manage Curated…", "win.manage-curated")
            menu.append_section(None, manage)
            return
        section = Gio.Menu()
        for path in items[:curated.MENU_LIMIT]:
            title = self.pins.title(path)
            item = Gio.MenuItem.new(title.replace("_", "__") if title else _menu_label(path), None)
            item.set_action_and_target_value("win.open-curated", GLib.Variant.new_string(path))
            section.append_item(item)
        more = len(items) - curated.MENU_LIMIT
        if more > 0:
            section.append(f"_More…  ({more} more)", "win.manage-curated")
        menu.append_section("Most used" if more > 0 else None, section)
        together = Gio.Menu()
        together.append("_View Curated", "win.show-curated")
        together.append("Curated as a _Grid", "win.curated-grid")
        together.append("Curated _Slideshow", "win.curated-slideshow")
        menu.append_section(None, together)
        manage = Gio.Menu()
        manage.append("_Manage Curated…", "win.manage-curated")
        menu.append_section(None, manage)

    def open_curated(self, path=None, grid=False, slideshow=False):
        """Show only the curated images, most used first, from PATH (or the first)."""
        if not self.open_collection(curated.ranked(self.pins, self.recent), "Curated",
                                    start=path):
            return
        if grid and not self.grid.get_visible():
            self.toggle_grid()
        elif not grid and self.grid.get_visible():
            self.hide_grid()
        if slideshow:
            self.fullscreen()
            GLib.idle_add(lambda: self.start_slideshow() and False)

    def manage_curated(self):
        """The Curated window: every curated image, to open, add, edit or remove."""
        win = curated.CuratedWindow(self, self.pins, self.recent)
        self.curated_window = win
        win.connect("close-request", self._on_curated_closed)
        win.connect("map", lambda *_: self._write_state())
        win.present()
        return win

    def _on_curated_closed(self, win):
        if getattr(self, "curated_window", None) is win:
            self.curated_window = None
        GLib.idle_add(lambda: self._write_state() and False)
        return False

    def _menu_accels(self):
        """{action: the key the menu bar shows beside it} (for the tests)."""
        found = {}
        string = GLib.VariantType.new("s")

        def walk(model):
            for i in range(model.get_n_items()):
                action = model.get_item_attribute_value(i, "action", string)
                accel = model.get_item_attribute_value(i, "accel", string)
                if action is not None and accel is not None:
                    found[action.get_string()] = accel.get_string()
                for link in (Gio.MENU_LINK_SECTION, Gio.MENU_LINK_SUBMENU):
                    sub = model.get_item_link(i, link)
                    if sub is not None:
                        walk(sub)
        model = self.menubar.get_menu_model()
        if model is not None:
            walk(model)
        return found

    def _curated_menu_items(self):
        """The Curated menu's entries, as their labels (for the tests)."""
        labels = []
        menu = self.curated_menu
        for i in range(menu.get_n_items()):
            section = menu.get_item_link(i, Gio.MENU_LINK_SECTION)
            for j in range(section.get_n_items() if section else 0):
                v = section.get_item_attribute_value(j, "label", GLib.VariantType.new("s"))
                if v is not None:
                    labels.append(v.get_string())
        return labels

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

    def _on_open_curated(self, _action, param):
        path = param.get_string()
        if os.path.isfile(path):
            self.open_curated(path)
        else:
            self.show_toast("That image has been moved or deleted", 2500)
            self._refresh_curated_menu()

    def _on_open_recent(self, _action, param):
        path = param.get_string()
        if os.path.isfile(path):
            self.open_or_focus(path)
        else:
            self.show_toast("That image has been moved or deleted", 2500)
            self._refresh_recent_menu()
            self._refresh_pinned_menu()
            self._refresh_curated_menu()

    # =============================================================== actions

    def _install_actions(self):
        simple = {
            "open": self.on_open, "save": self.on_save, "save-as": self.on_save_as,
            "print": self.on_print, "wallpaper": self.on_wallpaper,
            "show-in-folder": self.on_show_in_folder, "open-with": self.on_open_with,
            "trash": self.on_trash, "undo": self.on_undo, "close": lambda: self.close(),
            "show-starred": lambda: self.open_collection(self.pins.list(), "Starred"),
            "show-curated": self.open_curated,
            "curated-grid": lambda: self.open_curated(grid=True),
            "curated-slideshow": lambda: self.open_curated(slideshow=True),
            "manage-curated": self.manage_curated,
            "new-category": self.new_category,
            "manage-categories": lambda: self.get_application()._settings("categories"),
            "grid": self.toggle_grid,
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
            "rename": self.on_rename, "context-menu": self.show_context_menu,
            "toggle-star": self.toggle_pin,
            "reveal": lambda: self.set_explorer(True, focus=True),
            "fluidity-image": self.on_fluidity_image,
            "fluidity-studio": lambda: self.get_application().open_studio(inspire=self.current_path),
            "tuck": self.hide_current, "tucked": self.show_hidden,      # (unlisted)
        }
        for name, fn in simple.items():
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda _a, _p, fn=fn: fn())
            self.add_action(action)

        info = Gio.SimpleAction.new_stateful(
            "info", None, GLib.Variant.new_boolean(self.settings["info_overlay"]))
        info.connect("activate", lambda *_: self.toggle_info())
        self.add_action(info)
        explorer = Gio.SimpleAction.new_stateful("explorer", None, GLib.Variant.new_boolean(False))
        explorer.connect("activate", lambda a, _p: self.set_explorer(
            not a.get_state().get_boolean(), focus=True))
        self.add_action(explorer)
        pin = Gio.SimpleAction.new_stateful("pin", None, GLib.Variant.new_boolean(False))
        pin.connect("activate", lambda *_: self.toggle_pin())
        self.add_action(pin)
        open_recent = Gio.SimpleAction.new("open-path", GLib.VariantType.new("s"))
        open_recent.connect("activate", self._on_open_recent)
        self.add_action(open_recent)
        show_category = Gio.SimpleAction.new("show-category", GLib.VariantType.new("s"))
        show_category.connect("activate", lambda _a, p: self.show_category(p.get_string()))
        self.add_action(show_category)
        for name, fn in (("folder-add", self.add_folder_to_category),
                         ("folder-link", self.toggle_folder_link)):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new("(ss)"))
            action.connect("activate", lambda _a, p, fn=fn: fn(*p.unpack()))
            self.add_action(action)
        open_curated = Gio.SimpleAction.new("open-curated", GLib.VariantType.new("s"))
        open_curated.connect("activate", self._on_open_curated)
        self.add_action(open_curated)
        clear_recent = Gio.SimpleAction.new("clear-recent", None)
        clear_recent.connect("activate", lambda *_: self.recent.clear())
        self.add_action(clear_recent)
        sort = Gio.SimpleAction.new_stateful("sort", GLib.VariantType.new("s"),
                                             GLib.Variant.new_string(self.settings["order"]))
        sort.connect("change-state", lambda _a, v: self.settings.__setitem__("order", v.get_string()))
        self.add_action(sort)
        convert = Gio.SimpleAction.new("convert", GLib.VariantType.new("s"))
        convert.connect("activate", lambda _a, p: self.on_convert(p.get_string()))
        self.add_action(convert)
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
        for name in ("save-as", "print", "wallpaper", "copy", "image-properties", "convert",
                     "zoom-in", "zoom-out", "zoom-fit", "zoom-100", "zoom-toggle"):
            self._enable(name, has)
        for name in ("rotate-left", "rotate-right", "flip-h", "flip-v"):
            self._enable(name, static)
        self._enable("save", has and self.edited is not None)
        current = self.current_path
        for name in ("show-in-folder", "open-with", "trash", "copy-path", "file-properties",
                     "pin", "rename", "toggle-star", "fluidity-image", "fluidity-studio",
                     "reveal"):
            self._enable(name, current is not None)
        if self.hidden.contains(current):
            # nothing that would leave a trace elsewhere (or show where it is)
            for name in ("show-in-folder", "open-with", "copy-path", "pin", "rename",
                         "toggle-star", "fluidity-image", "fluidity-studio", "reveal",
                         "wallpaper", "convert"):
                self._enable(name, False)
        fmt = self.image.format_name if has else None
        if fmt != getattr(self, "_convert_format", 0):
            self._convert_format = fmt
            menus.convert_menu(self.convert_menu, fmt)
        self._update_star()
        self._update_category_states()

        if current:
            name = os.path.basename(current)
            shown = f"{self.collection}  ·  {name}" if self.collection else name
            self.title_label.set_label(("● " if self.edited is not None else "") + shown)
            self.set_title(f"{name} — {APP_NAME}")
        else:
            self.title_label.set_label(APP_NAME)
            self.set_title(APP_NAME)
        self._update_info()
        self._update_info_panel()

    # ========================================================= info overlay

    def toggle_info(self):
        """I: show or hide the info overlay (remembered between sessions)."""
        self.settings["info_overlay"] = not self.settings["info_overlay"]
        self._update_info_panel()
        self._write_state()

    def _update_info_panel(self):
        on = bool(self.settings["info_overlay"])
        action = self.lookup_action("info")
        if action is not None:
            action.set_state(GLib.Variant.new_boolean(on))
        path = self.current_path
        show = on and path is not None and not self.grid.get_visible()
        if show:
            w = h = 0
            image = self.image
            if image is not None and image.path == path and not image.error:
                pb = self.edited
                w, h = (pb.get_width(), pb.get_height()) if pb else (image.width, image.height)
            position = (self.index + 1, len(self.files)) if len(self.files) > 1 else None
            info = image_info(path, w, h, position, self.recent.count(path), path in self.pins)
            info["categories"] = " · ".join(self.categories.of(path)) or None
            self.info_panel.show_info(info)
        self.info_panel.set_reveal_child(show)

    def _update_info(self):
        parts = []
        if self.files and self.index >= 0:
            parts.append(f"{self.index + 1} / {len(self.files)}"
                         + (f" {self.collection.lower()}" if self.collection else ""))
        if self.image is not None and not self.image.error:
            pb = self.edited
            w, h = (pb.get_width(), pb.get_height()) if pb else (self.image.width, self.image.height)
            parts.append(f"{w} × {h}")
        dot = '<span alpha="35%">  ·  </span>'
        self.info_label.set_label(dot.join(GLib.markup_escape_text(p) for p in parts))
        self.info_label.set_visible(bool(parts))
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
        if path.lower().endswith(".fluidity"):        # a Fluidity model, not a picture
            app = self.get_application()
            if app is not None:
                app.open_fluidity_model(path)
            if not self.files:
                self.canvas.show_message("Open an image with Ctrl+O, or drop one here")
            return
        self._leave_hidden(restore=False)
        self.collection = None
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

    def open_collection(self, paths, name, start=None):
        """Step through PATHS (from any folders) as one set, e.g. your starred
        images, from START (or the first)."""
        paths = [p for p in paths if os.path.isfile(p)]
        if not paths:
            self.show_toast(f"No {name.lower()} images yet", 2000)
            return False
        if name != HIDDEN:
            self._leave_hidden(restore=False)
        self._watch_folder(None)
        self.collection = name
        self.files = paths
        self.go_to(paths.index(start) if start in paths else 0)
        return True

    def open_or_focus(self, path):
        """Open PATH here, unless a window already shows it: then bring that
        window to the front instead of opening it twice."""
        app = self.get_application()
        other = app.window_showing(path) if app is not None else None
        if other is not None:
            other.present()
            if other is not self:
                other.show_toast("Already open in this window", 1500)
            return other
        self.open_path(path)
        return self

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
        self.explorer.set_current(None if self.hidden.contains(path) else path)
        if not self._by_slideshow:
            self.show_controls()          # the bars come up for the usual time
        self.loader.load(path, self._on_loaded)

    def _on_loaded(self, image):
        if image.path != self._want:
            return                        # user already moved on; it stays cached
        self.image = image
        self.edited = None
        by_slideshow, self._by_slideshow = self._by_slideshow, False
        if (not image.error and self.settings["remember_recent"] and not by_slideshow
                and not self.hidden.contains(image.path)):
            self.recent.record(image.path)
        if image.error:
            self.canvas.show_message(f"Can’t show “{os.path.basename(image.path)}”\n{image.error}")
        elif image.animation is not None:
            self.canvas.set_animation(image.animation)
        else:
            self.canvas.set_pixbuf(image.pixbuf)
        self._update_ui()
        self._write_state()
        self._publish_open()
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
            self._monitor = None
        if folder is None:
            return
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
        if self.grid.get_visible():
            self.grid.set_files(files, files.index(current) if current in files else 0)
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
        name = Gdk.keyval_name(keyval)
        command = state & shortcuts.COMMAND_MODS
        # your keys (Settings ▸ Keyboard Shortcuts); Ctrl/Alt/Super ones are
        # the application's accelerators and never come through here
        action = None if command else self.shortcuts.lookup(keyval, state)
        if name in ("F10", "Alt_L", "Alt_R") and action is None:
            self._activity()              # bring the menus back for the keyboard
            return False
        if self.explorer.focus_inside():
            # the Explorer has the keyboard: arrows, Enter and typing are its own;
            # a function key that opens it (F9) also puts it away
            if name == "Escape":
                self.explorer.escape()
                return True
            if action == "win.explorer" and Gdk.KEY_F1 <= keyval <= Gdk.KEY_F35:
                self.set_explorer(False)
                return True
            return False
        if self.grid.get_visible():
            # arrows, Enter, Home/End… move through the grid; G and Esc close it
            if command:
                return False
            if name == "Escape" or action == "win.grid":
                self.hide_grid()
                return True
            return self.grid.handle_key(name)
        if command:
            return False                  # Ctrl/Alt combos: the accelerators
        if name == "Escape":
            if self._slideshow_source:
                self.activate_action("win.slideshow")
                return True
            if self.is_fullscreen():
                self.unfullscreen()
                return True
            if self.collection == HIDDEN:
                self._leave_hidden()      # back to what was there before, locked
                return True
            self.close()                  # this window only; others stay open
            return True
        if action is None:
            return False
        if action in ("win.next", "win.prev", "win.first", "win.last") and self._slideshow_source:
            self._restart_slideshow()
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
            self.open_or_focus(files[0].get_path())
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
        """The mouse moved: bars and cursor come back."""
        self.show_controls()
        self.canvas.set_cursor_hidden(False)

    def show_controls(self):
        """Bars up for the usual time (the cursor stays as it is)."""
        if not self.bar.get_reveal_child():
            self.bar.set_reveal_child(True)
            self._set_top_visible(True)
            self._update_pull_tab()
            self._write_state()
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
        self._update_pull_tab()
        self.canvas.set_cursor_hidden(True)
        self._write_state()
        return False

    def show_toast(self, text, ms=1500, action=None, action_label="Undo"):
        """A short message; with ACTION it carries a button (e.g. Undo)."""
        self.toast_label.set_label(text)
        self._toast_action = action
        self.toast_button.set_label(action_label)
        self.toast_button.set_visible(action is not None)
        self.toast.set_can_target(action is not None)
        self.toast.set_reveal_child(True)
        if self._toast_source:
            GLib.source_remove(self._toast_source)

        def hide():
            self._toast_source = 0
            self._toast_action = None
            self.toast.set_reveal_child(False)
            self.toast.set_can_target(False)
            return False

        self._toast_source = GLib.timeout_add(ms, hide)

    def _on_toast_action(self, *_):
        action, self._toast_action = self._toast_action, None
        if action is not None:
            action()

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
        self.get_application().media.slideshow_changed(self, on)
        self._write_state()

    def start_slideshow(self):
        action = self.lookup_action("slideshow")
        if action.get_enabled() and not action.get_state().get_boolean():
            action.change_state(GLib.Variant.new_boolean(True))

    def stop_slideshow(self):
        action = self.lookup_action("slideshow")
        if action.get_state().get_boolean():
            action.change_state(GLib.Variant.new_boolean(False))

    @property
    def slideshow_running(self):
        return bool(self._slideshow_source)

    def slideshow_step(self, step):
        """Next or previous from the media keys; the wait starts again."""
        self.activate_action("win.next" if step > 0 else "win.prev")
        if self._slideshow_source:
            self._restart_slideshow()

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
        if self.edited is None:
            self.edits = []                  # turns and flips since the file was loaded
        self.edits.append(kind)
        self.edited = pb
        self.canvas.set_pixbuf(pb)
        self._update_ui()

    def show_properties(self, page):
        if self.image is None:
            return
        path = self.image.path
        PropertiesWindow(self, self.image, page, self.display_pixbuf,
                         starred=path in self.pins, views=self.recent.count(path)).present()

    # ============================================================= file ops

    def _image_filters(self):
        store = Gio.ListStore.new(Gtk.FileFilter)
        images = Gtk.FileFilter(name="Images")
        for mime in MIME_TYPES:
            images.add_mime_type(mime)
        for ext in sorted(ALL_EXTENSIONS):
            images.add_suffix(ext)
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
                self.open_or_focus(f.get_path())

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
        if self.image.format_name == "jpeg" and getattr(self, "edits", None):
            # A JPEG only turned or flipped: change its orientation tag rather
            # than re-encode the photo, so nothing is lost.
            try:
                new = jpegtools.compose(jpegtools.read_orientation(path), self.edits)
                jpegtools.set_orientation(path, new)
            except (jpegtools.JpegError, OSError) as e:
                self.show_toast(f"Couldn’t save: {e}", 3500)
                return
            self.show_toast("Saved — losslessly, the photo itself wasn’t re-encoded", 2200)
            self.edited = None
            self.edits = []
            self.loader.invalidate(path)
            self.go_to(self.index)           # reload: shown the new way round from the file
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
        if self.hidden.contains(path):
            self._delete_hidden(path)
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
        self._undo_trash = path
        self._enable("undo", True)
        self.show_toast(f"Moved “{os.path.basename(path)}” to Trash", 6000, action=self.on_undo)
        if self.files:
            self.go_to(min(idx, len(self.files) - 1))
        else:
            self.index = -1
            self.image = None
            self.edited = None
            self.canvas.show_message("No images left in this folder")
            self._update_ui()

    def on_undo(self):
        """Ctrl+Z, or Undo in the message: bring back the last image moved to the Trash."""
        path = getattr(self, "_undo_trash", None)
        if not path:
            return
        self._undo_trash = None
        self._enable("undo", False)
        try:
            ok = trash.restore(path)
        except OSError as e:
            self.show_toast(f"Couldn’t restore it: {e.strerror or e}. It’s still in the Trash.", 4000)
            return
        if not ok:
            self.show_toast("Couldn’t restore it. It’s still in the Trash.", 3500)
            return
        self.open_path(path)
        self.show_toast(f"Restored “{os.path.basename(path)}”", 1800)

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

    # ======================================================= out of sight
    # Ctrl+Alt+H moves the picture shown out of sight; Ctrl+Shift+Alt+H asks
    # for the PIN and shows those pictures (Ctrl+Alt+H there puts one back,
    # Delete deletes it for good, Esc leaves and locks). See hidden.py.

    def hide_current(self):
        path = self.current_path
        if path is None:
            return
        if self.hidden.contains(path):
            if self.collection == HIDDEN and self.hidden.unlocked:
                self._put_back(path)
            return
        if self.hidden.has_pin():
            self._hide(path)
            return

        def chosen(pin):
            self.hidden.set_pin(pin)
            self.hidden.lock()
            self._hide(path)

        PinWindow(self, lambda pin: chosen(pin), choose=True).present()

    def _hide(self, path):
        before = (list(self.files), self.index)
        try:
            dest = self.hidden.hide(path, self.pins, self.categories, self.recent)
        except (GLib.Error, OSError) as e:
            self.show_toast(f"Couldn’t move it: {getattr(e, 'message', None) or e}", 3500)
            return
        try:
            Gtk.RecentManager.get_default().remove_item(Gio.File.new_for_path(path).get_uri())
        except GLib.Error:
            pass                          # (it wasn't in the desktop's recent files)
        app = self.get_application()
        for win in (app.windows if app is not None else [self]):
            win._file_gone(path)
        self.show_toast("Done", 4000, action=lambda: self._undo_hide(dest, path, before))

    def _undo_hide(self, dest, path, before):
        try:
            back = self.hidden.restore(dest, self.pins, self.categories)
        except (GLib.Error, OSError):
            return
        files, index = before
        self.files = [back if p == path else p for p in files]
        self.go_to(index)

    def _file_gone(self, path):
        """PATH left (moved out of sight): show the next one instead."""
        if path not in self.files:
            return
        self.loader.invalidate(path)
        current = self.current_path
        idx = self.files.index(path)
        self.files.remove(path)
        if current != path:
            self.index = self.files.index(current) if current in self.files else -1
            self._update_ui()
        elif self.files:
            self.go_to(min(idx, len(self.files) - 1))
        else:
            self.index = -1
            self.image = None
            self.edited = None
            self.canvas.show_message("No images in this folder")
            self._update_ui()
        if self.grid.get_visible():
            self.grid.set_files(self.files, max(self.index, 0))

    def show_hidden(self):
        if self.collection == HIDDEN:
            self._leave_hidden()
            return
        if not self.hidden.has_pin():
            return                        # nothing to show (and nothing said)
        if self.hidden.unlocked:
            self._open_hidden()
            return

        def check(pin):
            wait = self.hidden.wait()
            if wait:
                return f"Try again in {wait} s"
            if not self.hidden.unlock(pin):
                return "That’s not it"
            self._open_hidden()
            return None

        PinWindow(self, check).present()

    def _open_hidden(self):
        paths = self.hidden.list()
        if not paths:
            self.hidden.lock()
            self.show_toast("Nothing here", 1500)
            return
        if self.collection != HIDDEN:
            self._before_hidden = (self.folder, list(self.files), self.current_path,
                                   self.collection)
        self.open_collection(paths, HIDDEN)

    def _leave_hidden(self, restore=True):
        """Lock, and (RESTORE) show what was there before."""
        if self.collection != HIDDEN:
            return
        self.hidden.lock()
        before, self._before_hidden = self._before_hidden, None
        self.collection = None
        if not restore:
            return
        folder, files, current, collection = before or (None, [], None, None)
        if folder:
            self.open_path(current if current and os.path.isfile(current) else folder)
        elif collection and self.open_collection(files, collection, start=current):
            pass
        else:
            self.files, self.index, self.image, self.edited = [], -1, None, None
            self.canvas.show_message("Open an image with Ctrl+O, or drop one here")
            self._update_ui()

    def _put_back(self, path):
        try:
            back = self.hidden.restore(path, self.pins, self.categories)
        except (GLib.Error, OSError) as e:
            self.show_toast(f"Couldn’t put it back: {getattr(e, 'message', None) or e}", 3500)
            return
        self._file_gone(path)
        self.show_toast(f"Put back in {os.path.basename(os.path.dirname(back))}", 2500)
        if not self.files:
            self._leave_hidden()

    def _delete_hidden(self, path):
        dialog = Gtk.AlertDialog(
            message=f"Delete “{os.path.basename(path)}” for good?",
            detail="It won’t go to the Trash, so it can’t be brought back.",
            buttons=["Cancel", "Delete"], cancel_button=0, default_button=0, modal=True)

        def done(d, res):
            try:
                if d.choose_finish(res) != 1 or path != self.current_path:
                    return
                self.hidden.delete(path)
            except (GLib.Error, OSError):
                return
            self._file_gone(path)
            self.show_toast("Deleted", 1500)
            if not self.files:
                self._leave_hidden()

        dialog.choose(self, None, done)

    # ========================================================= dev helpers

    def _publish_open(self):
        app = self.get_application()
        if app is not None and hasattr(app, "publish_open"):
            app.publish_open()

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
            "menus_open": len(self.open_popovers()),
            "menus_open": len(self.open_popovers()),
            "fullscreen": self.is_fullscreen(),
            "fullscreen_toggles": self._fullscreen_toggles,
            "maximized": self.is_maximized(),
            "recent": [p for p, _ in self.recent.top()],
            "settings_open": getattr(self.get_application(), "settings_window", None) is not None,
            "pinned": self.current_path is not None and self.current_path in self.pins,
            "pins": self.pins.list(),
            "categories": self.categories.of(self.current_path) if self.current_path else [],
            "category_names": self.categories.names(),
            "info_visible": self.info_panel.get_reveal_child(),
            "info_lines": self.info_panel.lines() if self.info_panel.get_reveal_child() else [],
            "curated_menu": self._curated_menu_items(),
            "menu_accels": self._menu_accels(),
            "curated_open": getattr(self, "curated_window", None) is not None,
            "curated_cards": (self.curated_window.card_paths()
                              if getattr(self, "curated_window", None) else []),
            "windows": len(getattr(self.get_application(), "windows", [])),
            "order": self.settings["order"],
            "edited": self.edited is not None,
            "slideshow": bool(self._slideshow_source),
            "cursor_hidden": self.canvas.cursor_hidden,
            "undo_available": bool(getattr(self, "_undo_trash", None)),
            "collection": self.collection,
            "grid_visible": self.grid.get_visible(),
            "grid_selected": self.grid.selected_index() if self.grid.get_visible() else -1,
            "pull_tab": self.pull_tab.get_reveal_child(),
            **self.explorer.state(),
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
        if self.context_menu is not None and self.context_menu.get_visible():
            found.append(self.context_menu)
            walk(self.context_menu.get_first_child())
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
