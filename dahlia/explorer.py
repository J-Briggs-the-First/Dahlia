"""The Explorer (E): a panel that slides out from the left to find pictures.

Places (Starred, Home, Pictures, your bookmarks and drives) at the top, then
back / forward / up with the path as breadcrumbs, a filter box, and the folder
itself: its folders first, then its pictures, as a list with thumbnails or as
tiles. One click on a folder goes into it; one click on a picture shows it,
and moving through the list with the arrow keys shows each picture in turn.
The row that is highlighted is the picture on screen, so the Explorer follows
along when you step through with ← →.

Folders are read and thumbnails made on background threads (thumbnails come
from GNOME's shared cache when Files has made them, like the folder grid's),
so a big or slow folder never holds up the window."""

import os
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Graphene  # noqa: E402
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, GObject, Gtk, Pango  # noqa: E402

from . import menus  # noqa: E402
from .grid import make_thumbnail  # noqa: E402
from .info import FORMAT_NAMES, _size  # noqa: E402
from .loader import is_image_name, natural_key  # noqa: E402

MIN_WIDTH, MAX_WIDTH = 240, 600
SORTS = (("name", "Name"), ("newest", "Newest first"), ("oldest", "Oldest first"))
CACHE = 800          # thumbnails kept in memory


class Entry(GObject.Object):
    """One row: a folder or a picture."""
    __gtype_name__ = "DahliaExplorerEntry"

    def __init__(self, path, is_dir, mtime=0.0, size=0):
        super().__init__()
        self.path = path
        self.name = os.path.basename(path) or path
        self.is_dir = is_dir
        self.mtime = mtime
        self.size = size


def scan(folder, hidden=False, order="name"):
    """The folders and pictures in FOLDER, as Entry arguments: folders by name,
    then pictures in ORDER (name | newest | oldest), as the viewer steps through
    them. Raises OSError if the folder can't be read."""
    dirs, images = [], []
    with os.scandir(folder) as it:
        for e in it:
            if not hidden and e.name.startswith("."):
                continue
            try:
                if e.is_dir():
                    dirs.append((e.path, True, 0.0, 0))
                elif e.is_file() and is_image_name(e.name):
                    st = e.stat()
                    images.append((e.path, False, st.st_mtime, st.st_size))
            except OSError:
                continue
    dirs.sort(key=lambda d: natural_key(os.path.basename(d[0])))
    images.sort(key=lambda i: natural_key(os.path.basename(i[0])))
    if order in ("newest", "oldest"):
        images.sort(key=lambda i: i[2], reverse=(order == "newest"))
    return dirs + images


def folder_summary(folder, hidden=False):
    """(pictures, folders, first picture or None) inside FOLDER."""
    images = dirs = 0
    first = None
    try:
        with os.scandir(folder) as it:
            names = []
            for e in it:
                if not hidden and e.name.startswith("."):
                    continue
                try:
                    if e.is_dir():
                        dirs += 1
                    elif is_image_name(e.name) and e.is_file():
                        images += 1
                        names.append(e.name)
                except OSError:
                    continue
        if names:
            first = os.path.join(folder, min(names, key=natural_key))
    except OSError:
        return None
    return images, dirs, first


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def summary_text(images, dirs):
    if not images and not dirs:
        return "Empty"
    parts = []
    if images:
        parts.append(_plural(images, "picture"))
    if dirs:
        parts.append(_plural(dirs, "folder"))
    return " · ".join(parts)


def places(home=None):
    """(icon, label, path) for the Places list: Home and its usual picture
    folders, your Files bookmarks, then mounted drives."""
    home = home or GLib.get_home_dir()
    found, seen = [], set()

    def add(icon, label, path):
        if path and os.path.isdir(path) and path not in seen:
            seen.add(path)
            found.append((icon, label, path))

    add("user-home-symbolic", "Home", home)
    for kind, icon in ((GLib.UserDirectory.DIRECTORY_PICTURES, "folder-pictures-symbolic"),
                       (GLib.UserDirectory.DIRECTORY_DESKTOP, "user-desktop-symbolic"),
                       (GLib.UserDirectory.DIRECTORY_DOWNLOAD, "folder-download-symbolic")):
        path = GLib.get_user_special_dir(kind)
        if path and path != home:
            add(icon, os.path.basename(path), path)
    try:
        with open(os.path.join(GLib.get_user_config_dir(), "gtk-3.0", "bookmarks")) as fh:
            for line in fh:
                uri, _, label = line.strip().partition(" ")
                if not uri.startswith("file://"):
                    continue
                try:
                    path = GLib.filename_from_uri(uri)[0]
                except GLib.Error:
                    continue
                add("folder-symbolic", label or os.path.basename(path), path)
    except OSError:
        pass
    if os.environ.get("DAHLIA_TEST_PLACES") != "home":       # screenshots: no real drives
        for mount in Gio.VolumeMonitor.get().get_mounts():
            root = mount.get_root().get_path() if mount.get_root() else None
            if root and not mount.is_shadowed():
                add("drive-harddisk-symbolic", mount.get_name(), root)
    return found


def crumbs(folder, home=None):
    """The breadcrumbs for FOLDER: (label, path) from Home (or /) down."""
    home = (home or GLib.get_home_dir()).rstrip("/")
    folder = os.path.normpath(folder)
    if folder == home or folder.startswith(home + "/"):
        out = [("Home", home)]
        rest = folder[len(home):].strip("/")
        base = home
    else:
        out = [("/", "/")]
        rest = folder.strip("/")
        base = "/"
    for part in rest.split("/") if rest else []:
        base = os.path.join(base, part)
        out.append((part, base))
    return out


class _FixedWidth(Gtk.BoxLayout):
    """A vertical box layout exactly WIDTH wide, whatever the children would
    like (tiles and chips ask for room for every column they could have).
    It has to be the layout manager: GTK never asks a box that has one for
    its own size."""
    __gtype_name__ = "DahliaFixedWidth"

    def __init__(self, width):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.width = width

    def do_measure(self, widget, orientation, for_size):
        if orientation == Gtk.Orientation.HORIZONTAL:
            return self.width, self.width, -1, -1
        return Gtk.BoxLayout.do_measure(self, widget, orientation, self.width)


class _Column(Gtk.Box):
    """The panel's contents, as wide as it has been dragged."""
    __gtype_name__ = "DahliaExplorerColumn"

    def __init__(self, width):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.width = width
        self._layout = _FixedWidth(width)
        self.set_layout_manager(self._layout)

    def set_width(self, width):
        self.width = self._layout.width = width
        self._layout.layout_changed()


class Explorer(Gtk.Revealer):
    """The panel. The window listens to its signals; it never opens anything
    itself."""
    __gtype_name__ = "DahliaExplorer"
    __gsignals__ = {
        "image-activated": (GObject.SignalFlags.RUN_FIRST, None, (str,)),   # show this picture
        "view-folder": (GObject.SignalFlags.RUN_FIRST, None, (str,)),       # all of a folder's
        "show-starred": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "close": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ()),   # folder, rows or highlight
    }

    def __init__(self, settings, pins=None, categories=None):
        super().__init__(transition_type=Gtk.RevealerTransitionType.SLIDE_RIGHT,
                         transition_duration=200, halign=Gtk.Align.START,
                         hexpand=False)       # set, so the title's hexpand doesn't spread up
        self.settings = settings
        self.pins = pins
        self.categories = categories
        self.folder = None
        self.current = None              # the picture the viewer shows
        self.error = None
        self._back, self._forward = [], []
        self._generation = 0
        self._syncing = False
        self._open_source = 0
        self._rescan_source = 0
        self._monitor = None
        self._rows = set()               # bound row widgets, to update in place
        self._thumbs = OrderedDict()     # path -> (mtime, texture or None, (w, h) or None)
        self._pending = set()
        self._summaries = {}             # folder -> (mtime, (pictures, folders, first))
        self._pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="dahlia-explorer")
        self._build()
        self._install_actions()

    # ============================================================== layout

    def _build(self):
        frame = Gtk.Box()
        frame.add_css_class("explorer")
        self.content = _Column(self.settings["explorer_width"])
        frame.append(self.content)
        # the right edge: drag it to make the panel wider or narrower
        grip = Gtk.Box(width_request=7, cursor=Gdk.Cursor.new_from_name("col-resize"))
        grip.add_css_class("explorer-grip")
        grip.set_tooltip_text("Drag to resize")
        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._on_grip_begin)
        drag.connect("drag-update", self._on_grip_update)
        drag.connect("drag-end", self._on_grip_end)
        grip.add_controller(drag)
        frame.append(grip)
        self.set_child(frame)

        c = self.content
        c.append(self._build_header())
        c.append(self._build_places())
        c.append(self._build_nav())

        self.search = Gtk.SearchEntry(placeholder_text="Filter this folder",
                                      margin_start=12, margin_end=12, margin_bottom=8)
        self.search.add_css_class("explorer-search")
        self.search.connect("search-changed", self._on_search_changed)
        self.search.connect("activate", self._on_search_activate)
        self.search.connect("stop-search", lambda *_: self.escape())
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_search_key)
        self.search.add_controller(keys)
        c.append(self.search)

        # the folder: one model, shown as a list or as tiles
        self.store = Gio.ListStore(item_type=Entry)
        self.filter = Gtk.CustomFilter.new(self._match)
        self.filtered = Gtk.FilterListModel(model=self.store, filter=self.filter)
        self.selection = Gtk.SingleSelection(model=self.filtered, autoselect=False,
                                             can_unselect=True)
        self.selection.connect("notify::selected", self._on_selected)

        lf = Gtk.SignalListItemFactory()
        lf.connect("setup", self._setup_row)
        lf.connect("bind", self._bind)
        lf.connect("unbind", self._unbind)
        self.list = Gtk.ListView(model=self.selection, factory=lf)
        self.list.add_css_class("explorer-list")
        self.list.connect("activate", lambda _v, pos: self._activate(pos))

        tf = Gtk.SignalListItemFactory()
        tf.connect("setup", self._setup_tile)
        tf.connect("bind", self._bind)
        tf.connect("unbind", self._unbind)
        self.tiles = Gtk.GridView(model=self.selection, factory=tf, min_columns=2,
                                  max_columns=4)
        self.tiles.add_css_class("explorer-tiles")
        self.tiles.connect("activate", lambda _v, pos: self._activate(pos))

        self.views = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,
                               transition_duration=120, vexpand=True)
        for name, view in (("list", self.list), ("tiles", self.tiles)):
            scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=view)
            self.views.add_named(scroller, name)
        self.empty = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER,
                               valign=Gtk.Align.START, margin_top=40, margin_start=24,
                               margin_end=24)
        self.empty.add_css_class("explorer-empty")
        self.views.add_named(self.empty, "empty")
        c.append(self.views)
        # typing anywhere in the panel filters it
        self.search.set_key_capture_widget(self.content)

        nav_keys = Gtk.EventControllerKey()
        nav_keys.connect("key-pressed", self._on_view_key)
        self.content.add_controller(nav_keys)

        c.append(self._build_footer())
        self._set_view(self.settings["explorer_view"])

    def _flat(self, icon, tip, cb, css=None):
        b = Gtk.Button(icon_name=icon, tooltip_text=tip, valign=Gtk.Align.CENTER)
        b.add_css_class("flat")
        if css:
            b.add_css_class(css)
        b.connect("clicked", lambda *_: cb())
        return b

    def _build_header(self):
        head = Gtk.Box(spacing=6, margin_start=14, margin_end=8, margin_top=10, margin_bottom=6)
        head.add_css_class("explorer-header")
        icon = Gtk.Image(icon_name="folder-pictures-symbolic", pixel_size=16)
        icon.add_css_class("explorer-title-icon")
        title = Gtk.Label(label="Explorer", xalign=0, hexpand=True)
        title.add_css_class("explorer-title")
        head.append(icon)
        head.append(title)

        # list or tiles
        switch = Gtk.Box(valign=Gtk.Align.CENTER)
        switch.add_css_class("linked")
        switch.add_css_class("explorer-switch")
        self.list_button = Gtk.ToggleButton(icon_name="view-list-symbolic",
                                            tooltip_text="List")
        self.tiles_button = Gtk.ToggleButton(icon_name="view-grid-symbolic",
                                             tooltip_text="Tiles", group=self.list_button)
        self.list_button.connect("toggled", lambda b: b.get_active() and self._choose_view("list"))
        self.tiles_button.connect("toggled", lambda b: b.get_active() and self._choose_view("tiles"))
        switch.append(self.list_button)
        switch.append(self.tiles_button)
        head.append(switch)

        menu = Gio.Menu()
        first = Gio.Menu()
        first.append("_View These Pictures", "explorer.view-folder")
        first.append("Show _Hidden Files", "explorer.hidden")
        menu.append_section(None, first)
        second = Gio.Menu()
        second.append("Open in _Files", "explorer.show-in-files")
        second.append("_Copy Folder Path", "explorer.copy-path")
        menu.append_section(None, second)
        more = Gtk.MenuButton(icon_name="view-more-symbolic", menu_model=menu,
                              tooltip_text="More", valign=Gtk.Align.CENTER)
        more.add_css_class("flat")
        head.append(more)
        head.append(self._flat("window-close-symbolic", "Close the Explorer (E)",
                               lambda: self.emit("close")))
        return head

    def _build_places(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.add_css_class("explorer-places")
        toggle = Gtk.Button(margin_start=8, margin_end=8)
        toggle.add_css_class("flat")
        toggle.add_css_class("explorer-section")
        row = Gtk.Box(spacing=6)
        row.append(Gtk.Label(label="PLACES", xalign=0, hexpand=True))
        self.places_arrow = Gtk.Image(pixel_size=12)
        row.append(self.places_arrow)
        toggle.set_child(row)
        toggle.connect("clicked", lambda *_: self._set_places_open(not self.places_revealer
                                                                   .get_reveal_child()))
        box.append(toggle)
        self.places_box = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE,
                                      homogeneous=True, min_children_per_line=2,
                                      max_children_per_line=3, column_spacing=4,
                                      row_spacing=4, margin_start=12, margin_end=12,
                                      margin_bottom=8)
        self.places_box.add_css_class("explorer-place-grid")
        self.places_revealer = Gtk.Revealer(child=self.places_box,
                                            transition_type=Gtk.RevealerTransitionType.SLIDE_DOWN,
                                            transition_duration=160)
        box.append(self.places_revealer)
        self._place_buttons = []
        self._fill_places()
        self._set_places_open(self.settings["explorer_places"], save=False)
        return box

    def _fill_places(self):
        while (child := self.places_box.get_first_child()) is not None:
            self.places_box.remove(child)
        self._place_buttons = []
        entries = [("starred-symbolic", "Starred", None)] + places()
        for icon, label, path in entries:
            b = Gtk.Button(tooltip_text=path or "Your starred pictures")
            b.add_css_class("explorer-place")
            inner = Gtk.Box(spacing=7)
            img = Gtk.Image(icon_name=icon, pixel_size=14)
            inner.append(img)
            name = Gtk.Label(label=label, xalign=0, ellipsize=Pango.EllipsizeMode.END)
            inner.append(name)
            b.set_child(inner)
            if path is None:
                b.add_css_class("starred")
                b.connect("clicked", lambda *_: self.emit("show-starred"))
            else:
                b.connect("clicked", lambda _b, p=path: self.go(p))
            b.dahlia_path = path
            self.places_box.append(b)
            self._place_buttons.append(b)

    def _set_places_open(self, on, save=True):
        self.places_revealer.set_reveal_child(on)
        self.places_arrow.set_from_icon_name("pan-down-symbolic" if on else "pan-end-symbolic")
        if save:
            self.settings["explorer_places"] = on

    def _build_nav(self):
        nav = Gtk.Box(spacing=2, margin_start=8, margin_end=8, margin_bottom=8)
        nav.add_css_class("explorer-nav")
        self.back_button = self._flat("go-previous-symbolic", "Back (Alt+←)", self.back)
        self.forward_button = self._flat("go-next-symbolic", "Forward (Alt+→)", self.forward)
        self.up_button = self._flat("go-up-symbolic", "Enclosing folder (Backspace)", self.up)
        for b in (self.back_button, self.forward_button, self.up_button):
            nav.append(b)
        self.crumb_box = Gtk.Box(spacing=0)
        self.crumb_box.add_css_class("explorer-crumbs")
        self.crumb_scroller = Gtk.ScrolledWindow(
            child=self.crumb_box, hexpand=True, vscrollbar_policy=Gtk.PolicyType.NEVER,
            hscrollbar_policy=Gtk.PolicyType.EXTERNAL, margin_start=4)
        nav.append(self.crumb_scroller)
        return nav

    def _build_footer(self):
        foot = Gtk.Box(spacing=8, margin_start=14, margin_end=10, margin_top=6, margin_bottom=8)
        foot.add_css_class("explorer-footer")
        self.count_label = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        self.count_label.add_css_class("explorer-count")
        foot.append(self.count_label)
        sort = Gtk.Image(icon_name="view-sort-descending-symbolic", pixel_size=14)
        sort.add_css_class("explorer-sort-icon")
        foot.append(sort)
        self.sort = Gtk.DropDown.new_from_strings([label for _k, label in SORTS])
        self.sort.set_tooltip_text("Order of the pictures (the viewer steps through them "
                                   "in this order too)")
        self.sort.add_css_class("flat")
        self.sort.add_css_class("explorer-sort")
        self._sync_sort()
        self.sort.connect("notify::selected", self._on_sort_chosen)
        foot.append(self.sort)
        self.view_all = Gtk.Button(icon_name="media-playback-start-symbolic",
                                   tooltip_text="View the pictures in this folder")
        self.view_all.add_css_class("explorer-view-all")
        self.view_all.connect("clicked", lambda *_: self._view_folder())
        foot.append(self.view_all)
        return foot

    def _install_actions(self):
        group = Gio.SimpleActionGroup()

        def simple(name, fn, param=None):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new(param) if param else None)
            action.connect("activate", lambda _a, p: fn(p.get_string()) if param else fn())
            group.add_action(action)
            return action
        self._view_action = simple("view-folder", self._view_folder)
        simple("show-in-files", lambda: self.folder and self._show_in_files(self.folder, True))
        simple("copy-path", lambda: self.folder and self._copy(self.folder))
        simple("open", self._open_path, "s")
        simple("view", lambda p: self.emit("view-folder", p), "s")
        simple("reveal", lambda p: self._show_in_files(p, os.path.isdir(p)), "s")
        simple("copy", self._copy, "s")
        hidden = Gio.SimpleAction.new_stateful(
            "hidden", None, GLib.Variant.new_boolean(self.settings["explorer_hidden"]))
        hidden.connect("activate", self._on_hidden)
        group.add_action(hidden)
        self.insert_action_group("explorer", group)

    # =========================================================== the view

    def _setup_row(self, _factory, item):
        row = Gtk.Box(spacing=11)
        row.add_css_class("explorer-row")
        holder = Gtk.Overlay(width_request=40, height_request=40, valign=Gtk.Align.CENTER)
        holder.add_css_class("explorer-thumb")
        holder.set_overflow(Gtk.Overflow.HIDDEN)
        row.picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
        holder.set_child(row.picture)
        row.icon = Gtk.Image(pixel_size=20, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        row.icon.add_css_class("explorer-folder-icon")
        holder.add_overlay(row.icon)
        row.append(holder)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, hexpand=True,
                       valign=Gtk.Align.CENTER)
        row.name = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE)
        row.name.add_css_class("explorer-name")
        row.sub = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        row.sub.add_css_class("explorer-sub")
        text.append(row.name)
        text.append(row.sub)
        row.append(text)
        row.star = Gtk.Image(icon_name="starred-symbolic", pixel_size=12,
                             tooltip_text="Starred")
        row.star.add_css_class("explorer-star")
        row.append(row.star)
        row.chevron = Gtk.Image(icon_name="go-next-symbolic", pixel_size=12)
        row.chevron.add_css_class("explorer-chevron")
        row.append(row.chevron)
        row.tile = False
        self._add_gestures(row, item)
        item.set_child(row)

    def _setup_tile(self, _factory, item):
        tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, width_request=128,
                       hexpand=True)
        tile.add_css_class("explorer-tile")
        holder = Gtk.Overlay(height_request=92)
        holder.add_css_class("explorer-tile-thumb")
        holder.set_overflow(Gtk.Overflow.HIDDEN)
        tile.picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
        holder.set_child(tile.picture)
        tile.icon = Gtk.Image(pixel_size=34, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        tile.icon.add_css_class("explorer-folder-icon")
        holder.add_overlay(tile.icon)
        tile.badge = Gtk.Image(icon_name="folder-symbolic", pixel_size=12,
                               halign=Gtk.Align.START, valign=Gtk.Align.END)
        tile.badge.add_css_class("explorer-badge")
        holder.add_overlay(tile.badge)
        tile.star = Gtk.Image(icon_name="starred-symbolic", pixel_size=12,
                              halign=Gtk.Align.END, valign=Gtk.Align.START)
        tile.star.add_css_class("explorer-star")
        tile.star.add_css_class("on-tile")
        holder.add_overlay(tile.star)
        tile.append(holder)
        tile.name = Gtk.Label(ellipsize=Pango.EllipsizeMode.MIDDLE, max_width_chars=60)
        tile.name.add_css_class("explorer-name")
        tile.append(tile.name)
        tile.sub = Gtk.Label(ellipsize=Pango.EllipsizeMode.END, max_width_chars=60)
        tile.sub.add_css_class("explorer-sub")
        tile.append(tile.sub)
        tile.chevron = None
        tile.tile = True
        self._add_gestures(tile, item)
        item.set_child(tile)

    def _add_gestures(self, widget, item):
        # one click opens (not single_click_activate, which selects on hover)
        click = Gtk.GestureClick(button=Gdk.BUTTON_PRIMARY)
        click.connect("released", lambda _g, n, _x, _y, it=item:
                      n == 1 and self._activate(it.get_position()))
        widget.add_controller(click)
        menu = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        menu.connect("pressed", lambda g, _n, x, y, w=widget: (
            g.set_state(Gtk.EventSequenceState.CLAIMED), self._row_menu(w, x, y)))
        widget.add_controller(menu)

    def _bind(self, _factory, item):
        w = item.get_child()
        entry = item.get_item()
        w.entry = entry
        self._rows.add(w)
        w.name.set_label(entry.name)
        w.set_tooltip_text(entry.path if entry.is_dir else self._tooltip(entry))
        if entry.is_dir:
            w.add_css_class("folder")
        else:
            w.remove_css_class("folder")
        self._fill(w)

    def _unbind(self, _factory, item):
        w = item.get_child()
        self._rows.discard(w)
        w.entry = None

    def _fill(self, w):
        """Thumbnail, icon and subtitle of a bound row or tile, from what is known."""
        entry = w.entry
        if entry is None:
            return
        texture = None
        if entry.is_dir:
            known = self._summaries.get(entry.path)
            if known is None:
                self._request_summary(entry.path)
            info = known[1] if known else None
            w.sub.set_label(summary_text(info[0], info[1]) if info else "Folder")
            if w.tile and info and info[2]:
                texture = self._thumb(info[2])
            w.icon.set_from_icon_name("folder-symbolic")
            w.icon.set_visible(texture is None)
            if w.tile:
                w.badge.set_visible(texture is not None)
            else:
                w.chevron.set_visible(True)
            w.star.set_visible(False)
        else:
            texture = self._thumb(entry.path)
            dims = self._thumbs.get(entry.path, (0, None, None))[2]
            parts = []
            if dims:
                parts.append(f"{dims[0]} × {dims[1]}")
            parts.append(_size(entry.size))
            if not w.tile and not dims:
                ext = os.path.splitext(entry.name)[1].lower().lstrip(".")
                parts.append(FORMAT_NAMES.get(ext, ext.upper()))
            w.sub.set_label(" · ".join(parts[:1] if w.tile else parts))
            w.icon.set_from_icon_name("image-x-generic-symbolic")
            w.icon.set_visible(texture is None)
            if w.tile:
                w.badge.set_visible(False)
            else:
                w.chevron.set_visible(False)
            w.star.set_visible(self.pins is not None and entry.path in self.pins)
        w.picture.set_paintable(texture)

    def _tooltip(self, entry):
        when = datetime.fromtimestamp(entry.mtime).strftime("%-d %B %Y, %H:%M")
        return f"{entry.name}\n{_size(entry.size)} · modified {when}"

    def _thumb(self, path):
        """The thumbnail of PATH if it's ready; otherwise ask for it."""
        known = self._thumbs.get(path)
        try:
            mtime = os.stat(path).st_mtime
        except OSError:
            return None
        if known is not None and known[0] == mtime:
            self._thumbs.move_to_end(path)
            return known[1]
        if path not in self._pending:
            self._pending.add(path)
            future = self._pool.submit(self._make_thumb, path)
            future.add_done_callback(
                lambda f, p=path, m=mtime: GLib.idle_add(self._thumb_done, p, m, f))
        return None

    @staticmethod
    def _make_thumb(path):
        dims = None
        try:
            _fmt, w, h = GdkPixbuf.Pixbuf.get_file_info(path)
            if _fmt is not None and w > 0 and h > 0:
                dims = (w, h)
        except (GLib.Error, TypeError):
            pass
        return make_thumbnail(path), dims

    def _thumb_done(self, path, mtime, future):
        self._pending.discard(path)
        try:
            pb, dims = future.result()
        except Exception:  # noqa: BLE001  an unreadable file just keeps its icon
            pb, dims = None, None
        if pb is not None and dims is None:
            # GNOME's cached thumbnails note the picture's own size
            w, h = pb.get_option("tEXt::Thumb::Image::Width"), pb.get_option("tEXt::Thumb::Image::Height")
            if w and h and w.isdigit() and h.isdigit():
                dims = (int(w), int(h))
            elif max(pb.get_width(), pb.get_height()) < 256:     # small: not scaled down
                dims = (pb.get_width(), pb.get_height())
        texture = Gdk.Texture.new_for_pixbuf(pb) if pb is not None else None
        self._thumbs[path] = (mtime, texture, dims)
        while len(self._thumbs) > CACHE:
            self._thumbs.popitem(last=False)
        self._refresh_rows(path)
        return False

    def _request_summary(self, folder):
        self._summaries[folder] = (None, None)          # asked for
        hidden = self.settings["explorer_hidden"]
        future = self._pool.submit(folder_summary, folder, hidden)
        future.add_done_callback(
            lambda f, p=folder: GLib.idle_add(self._summary_done, p, f))

    def _summary_done(self, folder, future):
        try:
            info = future.result()
        except Exception:  # noqa: BLE001
            info = None
        self._summaries[folder] = (0, info)
        self._refresh_rows(folder)
        return False

    def _refresh_rows(self, path):
        for w in list(self._rows):
            e = w.entry
            if e is None:
                continue
            if e.path == path:
                self._fill(w)
            elif e.is_dir and w.tile:
                known = self._summaries.get(e.path)
                if known and known[1] and known[1][2] == path:
                    self._fill(w)                         # its cover picture is ready

    def refresh_stars(self):
        for w in list(self._rows):
            if w.entry is not None and not w.entry.is_dir:
                w.star.set_visible(self.pins is not None and w.entry.path in self.pins)

    def _match(self, entry):
        text = self.search.get_text().strip().casefold() if hasattr(self, "search") else ""
        return not text or text in entry.name.casefold()

    def _choose_view(self, name):
        self.settings["explorer_view"] = name
        self._set_view(name)

    def _set_view(self, name):
        name = name if name in ("list", "tiles") else "list"
        (self.tiles_button if name == "tiles" else self.list_button).set_active(True)
        self._update_empty(name)
        self._scroll_to_selected()

    @property
    def view(self):
        return self.tiles if self.settings["explorer_view"] == "tiles" else self.list

    def _update_empty(self, view=None):
        view = view or self.settings["explorer_view"]
        n = self.filtered.get_n_items()
        if self.error:
            self.empty.set_label(self.error)
        elif not n and self.search.get_text().strip():
            self.empty.set_label(f"Nothing called “{self.search.get_text().strip()}” here")
        elif not n:
            self.empty.set_label("No folders or pictures here")
        self.views.set_visible_child_name(view if n else "empty")

    # ========================================================= navigation

    def go(self, folder, record=True, select=None):
        """Show FOLDER (remembering where we were, for Back)."""
        folder = os.path.normpath(folder)
        if record and self.folder and folder != self.folder:
            self._back.append(self.folder)
            self._forward.clear()
        previous = self.folder
        self.folder = folder
        if folder != previous and self.search.get_text():
            self.search.set_text("")
        self._watch(folder)
        self._update_nav()
        if select is None and previous and os.path.dirname(previous) == folder:
            select = previous                    # up: land on the folder we came from
        self._load(select=select, refocus=self.focus_inside())

    def back(self):
        if self._back:
            self._forward.append(self.folder)
            self.go(self._back.pop(), record=False)

    def forward(self):
        if self._forward:
            self._back.append(self.folder)
            self.go(self._forward.pop(), record=False)

    def up(self):
        if self.folder and self.folder != "/":
            self.go(os.path.dirname(self.folder))

    def _update_nav(self):
        self.back_button.set_sensitive(bool(self._back))
        self.forward_button.set_sensitive(bool(self._forward))
        self.up_button.set_sensitive(bool(self.folder) and self.folder != "/")
        while (child := self.crumb_box.get_first_child()) is not None:
            self.crumb_box.remove(child)
        if not self.folder:
            return
        parts = crumbs(self.folder)
        for i, (label, path) in enumerate(parts):
            if i:
                sep = Gtk.Image(icon_name="pan-end-symbolic", pixel_size=10)
                sep.add_css_class("explorer-crumb-sep")
                self.crumb_box.append(sep)
            b = Gtk.Button(tooltip_text=path)
            b.add_css_class("flat")
            b.add_css_class("explorer-crumb")
            if label == "Home":
                b.set_child(Gtk.Image(icon_name="user-home-symbolic", pixel_size=14))
            else:
                b.set_child(Gtk.Label(label=label, ellipsize=Pango.EllipsizeMode.MIDDLE,
                                      max_width_chars=18))
            if i == len(parts) - 1:
                b.add_css_class("current")
            b.connect("clicked", lambda _b, p=path: self.go(p))
            self.crumb_box.append(b)
        # keep the deepest part in view
        GLib.idle_add(self._crumbs_to_end)
        for b in self._place_buttons:
            if b.dahlia_path == self.folder:
                b.add_css_class("current")
            else:
                b.remove_css_class("current")

    def _crumbs_to_end(self):
        adj = self.crumb_scroller.get_hadjustment()
        adj.set_value(adj.get_upper())
        return False

    def _load(self, select=None, refocus=False):
        self._generation += 1
        gen = self._generation
        folder = self.folder
        hidden, order = self.settings["explorer_hidden"], self.settings["order"]
        future = self._pool.submit(scan, folder, hidden, order)
        future.add_done_callback(
            lambda f: GLib.idle_add(self._loaded, gen, folder, f, select, refocus))

    def _loaded(self, gen, folder, future, select, refocus=False):
        if gen != self._generation:
            return False                          # we've moved on
        keep = select or self.selected_path() or self.current
        try:
            rows = future.result()
            self.error = None
        except PermissionError:
            rows, self.error = [], "You don’t have permission to open this folder"
        except OSError:
            rows, self.error = [], "This folder can’t be read (it may have been moved)"
        self._syncing = True
        try:
            self.store.splice(0, self.store.get_n_items(), [Entry(*r) for r in rows])
            self.selection.set_selected(Gtk.INVALID_LIST_POSITION)
        finally:
            self._syncing = False
        self._update_count(rows)
        self._update_empty()
        self._view_action.set_enabled(any(not r[1] for r in rows))
        self.view_all.set_sensitive(any(not r[1] for r in rows))
        if keep:
            self.select_path(keep)
        if refocus or self.focus_inside():
            # the row that had the keyboard is gone with the old folder
            self.focus_view()
        self.emit("changed")
        return False

    def _update_count(self, rows=None):
        if rows is None:
            rows = [(e.path, e.is_dir) for e in self.store]
        dirs = sum(1 for r in rows if r[1])
        images = len(rows) - dirs
        self.count_label.set_label(summary_text(images, dirs) if rows else "")

    def reload(self, select=None):
        if self.folder:
            self._summaries.clear()
            self._load(select=select)

    def _watch(self, folder):
        if self._monitor is not None:
            self._monitor.cancel()
            self._monitor = None
        try:
            self._monitor = Gio.File.new_for_path(folder).monitor_directory(
                Gio.FileMonitorFlags.WATCH_MOVES, None)
            self._monitor.connect("changed", self._on_folder_changed)
        except GLib.Error:
            self._monitor = None

    def _on_folder_changed(self, *_):
        if not self._rescan_source:
            self._rescan_source = GLib.timeout_add(350, self._rescan)

    def _rescan(self):
        self._rescan_source = 0
        if self.folder:
            self._load()
        return False

    # ========================================================== selection

    def selected_entry(self):
        pos = self.selection.get_selected()
        if pos == Gtk.INVALID_LIST_POSITION:
            return None
        return self.filtered.get_item(pos)

    def selected_path(self):
        e = self.selected_entry()
        return e.path if e else None

    def select_path(self, path, scroll=True):
        """Highlight PATH's row (if it's in view) without opening anything."""
        for i in range(self.filtered.get_n_items()):
            if self.filtered.get_item(i).path == path:
                if self.selection.get_selected() != i:
                    self._syncing = True
                    try:
                        self.selection.set_selected(i)
                    finally:
                        self._syncing = False
                if scroll:
                    self._scroll_to_selected()
                return True
        return False

    def _scroll_to_selected(self):
        pos = self.selection.get_selected()
        if pos == Gtk.INVALID_LIST_POSITION or not self.get_reveal_child():
            return
        flags = Gtk.ListScrollFlags.FOCUS if self.focus_inside() else Gtk.ListScrollFlags.NONE

        def scroll():
            if pos < self.filtered.get_n_items():
                self.view.scroll_to(pos, flags, None)
            return False
        scroll()
        GLib.idle_add(scroll)        # again once laid out

    def _on_selected(self, *_):
        """Moving through the list with the keyboard shows each picture."""
        self.emit("changed")
        if self._syncing:
            return
        entry = self.selected_entry()
        if entry is None or entry.is_dir:
            return
        if self._open_source:
            GLib.source_remove(self._open_source)
        self._open_source = GLib.timeout_add(110, self._open_selected)

    def _open_selected(self):
        self._open_source = 0
        entry = self.selected_entry()
        if entry is not None and not entry.is_dir:
            self.emit("image-activated", entry.path)
        return False

    def _activate(self, pos):
        if pos is None or pos >= self.filtered.get_n_items():
            return
        entry = self.filtered.get_item(pos)
        if entry.is_dir:
            self.go(entry.path)
        else:
            self._syncing = True
            try:
                self.selection.set_selected(pos)
            finally:
                self._syncing = False
            self.emit("image-activated", entry.path)

    def _open_path(self, path):
        if os.path.isdir(path):
            self.go(path)
        else:
            self.emit("image-activated", path)

    def set_current(self, path):
        """The viewer now shows PATH: highlight it, and follow it to its folder
        if the Explorer was showing the folder of the picture before."""
        old = self.current
        self.current = path
        if not path or not self.get_reveal_child():
            return
        folder = os.path.dirname(path)
        if self.folder != folder and (self.folder is None or old is None
                                      or self.folder == os.path.dirname(old)):
            self.go(folder, select=path)
        elif self.folder == folder:
            self.select_path(path)

    def open_at(self, path):
        """The panel is opening: start where the viewer is."""
        self.current = path or self.current
        target = os.path.dirname(self.current) if self.current else None
        if target and target != self.folder:
            self.go(target, select=self.current)
        elif self.folder is None:
            self.go(GLib.get_home_dir())
        else:
            self.reload(select=self.current)

    # ============================================================== input

    def focus_inside(self):
        return self._focus_in(self)

    def _focus_in(self, widget):
        root = self.get_root()
        focus = root.get_focus() if root is not None else None
        while focus is not None:
            if focus is widget:
                return True
            focus = focus.get_parent()
        return False

    def focus_view(self):
        """Keyboard focus on the highlighted row (or the first)."""
        if self.views.get_visible_child_name() == "empty":
            self.search.grab_focus()
            return
        pos = self.selection.get_selected()
        if pos == Gtk.INVALID_LIST_POSITION:
            pos = 0
        if self.filtered.get_n_items():
            self.view.scroll_to(pos, Gtk.ListScrollFlags.FOCUS, None)
        self.view.grab_focus()

    def escape(self):
        """Esc: clear the filter first, then close the panel."""
        if self.search.get_text():
            self.search.set_text("")
            self.focus_view()
        else:
            self.emit("close")

    def _on_view_key(self, _ctrl, keyval, _code, state):
        name = Gdk.keyval_name(keyval)
        alt = state & Gdk.ModifierType.ALT_MASK
        if self._focus_in(self.search):
            return False                      # the filter box has the keys
        if name == "BackSpace" or (alt and name == "Up"):
            self.up()
            return True
        if alt and name == "Left":
            self.back()
            return True
        if alt and name == "Right":
            self.forward()
            return True
        if alt and name == "Down":
            entry = self.selected_entry()
            if entry is not None:
                self._activate(self.selection.get_selected())
            return True
        return False

    def _on_search_changed(self, *_):
        self.filter.changed(Gtk.FilterChange.DIFFERENT)
        self._update_empty()
        self.emit("changed")
        if self.search.get_text().strip() and self.filtered.get_n_items():
            self._syncing = True
            try:
                self.selection.set_selected(0)
            finally:
                self._syncing = False
            self._scroll_to_selected()
        elif self.current:
            self.select_path(self.current)

    def _on_search_activate(self, *_):
        pos = self.selection.get_selected()
        if pos == Gtk.INVALID_LIST_POSITION and self.filtered.get_n_items():
            pos = 0
        if pos != Gtk.INVALID_LIST_POSITION:
            self._activate(pos)

    def _on_search_key(self, _ctrl, keyval, _code, _state):
        if Gdk.keyval_name(keyval) in ("Down", "KP_Down"):
            self.focus_view()
            return True
        return False

    def _on_sort_chosen(self, *_):
        i = self.sort.get_selected()
        if 0 <= i < len(SORTS):
            self.settings["order"] = SORTS[i][0]        # the window reloads us

    def _sync_sort(self):
        keys = [k for k, _l in SORTS]
        order = self.settings["order"]
        if order in keys and self.sort.get_selected() != keys.index(order):
            self.sort.set_selected(keys.index(order))

    def on_setting_changed(self, key):
        if key == "order":
            self._sync_sort()
            self.reload()
        elif key == "explorer_hidden":
            self.reload()

    def _on_hidden(self, action, _param):
        on = not action.get_state().get_boolean()
        action.set_state(GLib.Variant.new_boolean(on))
        self.settings["explorer_hidden"] = on

    def _view_folder(self):
        if self.folder:
            self.emit("view-folder", self.folder)

    # ======================================================= row menu etc.

    def _row_menu(self, widget, x, y):
        entry = getattr(widget, "entry", None)
        if entry is None:
            return
        menu = Gio.Menu()
        top = Gio.Menu()

        def item(section, label, action):
            it = Gio.MenuItem.new(label, None)
            it.set_action_and_target_value(action, GLib.Variant.new_string(entry.path))
            section.append_item(it)
        if entry.is_dir:
            item(top, "_Open", "explorer.open")
            item(top, "_View Its Pictures", "explorer.view")
        else:
            item(top, "_Show", "explorer.open")
        menu.append_section(None, top)
        if entry.is_dir and self.categories is not None and self.categories.names():
            whole = Gio.Menu()
            whole.append_submenu("Ca_tegories", menus.folder_menu(self.categories, entry.path))
            menu.append_section(None, whole)
        more = Gio.Menu()
        item(more, "Show in _Files", "explorer.reveal")
        item(more, "Copy _Path", "explorer.copy")
        menu.append_section(None, more)
        pop = Gtk.PopoverMenu.new_from_model(menu)
        pop.set_parent(widget)
        pop.set_has_arrow(False)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        pop.set_pointing_to(rect)
        pop.connect("closed", lambda p: GLib.idle_add(p.unparent))
        pop.popup()

    def _show_in_files(self, path, is_dir):
        gfile = Gio.File.new_for_path(path)
        launcher = Gtk.FileLauncher.new(gfile)
        root = self.get_root()
        if is_dir:
            launcher.launch(root, None, None)
        else:
            launcher.open_containing_folder(root, None, None)

    def _copy(self, path):
        self.get_clipboard().set(path)

    # ============================================================== resize

    def _pointer_x(self, grip, x, y):
        """GRIP's point in the panel's coordinates, which stay put while the
        grip itself moves with the edge."""
        ok, point = grip.compute_point(self, Graphene.Point().init(x, y))
        return point.x if ok else x

    def _on_grip_begin(self, gesture, x, y):
        self._grip_start = self.content.width
        self._grip_from = self._pointer_x(gesture.get_widget(), x, y)

    def _on_grip_update(self, gesture, dx, dy):
        _ok, x, y = gesture.get_start_point()
        moved = self._pointer_x(gesture.get_widget(), x + dx, y + dy) - self._grip_from
        self.content.set_width(max(MIN_WIDTH, min(MAX_WIDTH, round(self._grip_start + moved))))

    def _on_grip_end(self, *_):
        self.settings["explorer_width"] = self.content.width

    # ============================================================== tests

    def state(self):
        rows = [self.filtered.get_item(i) for i in range(self.filtered.get_n_items())]
        return {
            "explorer_visible": self.get_reveal_child(),
            "explorer_folder": self.folder,
            "explorer_items": [("/" if e.is_dir else "") + e.name for e in rows][:200],
            "explorer_selected": self.selected_path(),
            "explorer_view": self.settings["explorer_view"],
            "explorer_width": self.content.width,
            "explorer_allocated": self.get_width(),
            "explorer_crumbs": [label for label, _p in crumbs(self.folder)] if self.folder else [],
            "explorer_focus": self.focus_inside(),
            "explorer_filter": self.search.get_text(),
        }

    def shutdown(self):
        if self._monitor is not None:
            self._monitor.cancel()
        for source in (self._open_source, self._rescan_source):
            if source:
                GLib.source_remove(source)
        self._open_source = self._rescan_source = 0
        self._pool.shutdown(wait=False, cancel_futures=True)
