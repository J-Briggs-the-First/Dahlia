"""The folder grid (G): every image in the folder as a thumbnail.

Thumbnails come from GNOME's shared thumbnail cache when Files has already made
them (~/.cache/thumbnails), otherwise they are decoded on background threads,
using the same decoders as the viewer, so PSD, RAW, AI and the rest show too."""

import hashlib
import os
from concurrent.futures import ThreadPoolExecutor

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Gdk, GdkPixbuf, GLib, GObject, Graphene, Gtk, Pango  # noqa: E402

from . import decoders  # noqa: E402
from .loader import PIXBUF_EXTENSIONS, load_image  # noqa: E402

THUMB = 256


def _cached_thumbnail(path):
    """GNOME's thumbnail for PATH, if one exists and is up to date."""
    try:
        uri = GLib.filename_to_uri(path, None)
        mtime = int(os.stat(path).st_mtime)
    except (GLib.Error, OSError):
        return None
    name = hashlib.md5(uri.encode()).hexdigest() + ".png"
    base = os.path.join(GLib.get_user_cache_dir(), "thumbnails")
    for size in ("large", "x-large", "xx-large"):
        thumb = os.path.join(base, size, name)
        if os.path.exists(thumb):
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file(thumb)
            except GLib.Error:
                continue
            if pb.get_option("tEXt::Thumb::MTime") == str(mtime):
                return pb
    return None


def make_thumbnail(path):
    pb = _cached_thumbnail(path)
    if pb is not None:
        return pb
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    direct = (ext in PIXBUF_EXTENSIONS and ext not in decoders.RAW_EXTENSIONS
              and ext not in decoders.DOCUMENT_EXTENSIONS)
    if direct:
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, THUMB, THUMB, True)
            return pb.apply_embedded_orientation() or pb
        except GLib.Error:
            pass
    img = load_image(path, svg_edge=THUMB * 2)
    if img.pixbuf is None:
        return None
    pb = img.pixbuf
    w, h = pb.get_width(), pb.get_height()
    scale = min(THUMB / w, THUMB / h, 1.0)
    if scale < 1.0:
        pb = pb.scale_simple(max(1, round(w * scale)), max(1, round(h * scale)),
                             GdkPixbuf.InterpType.BILINEAR)
    return pb


class FolderGrid(Gtk.ScrolledWindow):
    __gtype_name__ = "DahliaFolderGrid"
    __gsignals__ = {
        # an image was chosen: its index in the list
        "chosen": (GObject.SignalFlags.RUN_FIRST, None, (int,)),
    }

    def __init__(self):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, hexpand=True)
        self.add_css_class("folder-grid")
        self._pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="dahlia-thumb")
        self._textures = {}         # path -> Gdk.Texture (or None if it can't be read)
        self._pending = set()
        self._generation = 0

        self.store = Gtk.StringList()
        self.selection = Gtk.SingleSelection(model=self.store, autoselect=True)
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._setup)
        factory.connect("bind", self._bind)
        # Not single_click_activate: in that mode GTK also selects whatever the
        # pointer rests on, fighting the keyboard. A click on a cell opens it instead.
        self.view = Gtk.GridView(model=self.selection, factory=factory, min_columns=2,
                                 max_columns=14, enable_rubberband=False)
        self.view.connect("activate", lambda _v, pos: self.emit("chosen", pos))
        self.set_child(self.view)

    def set_files(self, files, current):
        self._generation += 1
        self.store.splice(0, self.store.get_n_items(), list(files))
        if 0 <= current < len(files):
            self.selection.set_selected(current)

    def focus_current(self):
        """Keyboard focus and scroll to the selected image: now, and again once
        the grid has been laid out (before that GTK may not place it)."""
        index = self.selection.get_selected()
        if index == Gtk.INVALID_LIST_POSITION:
            return
        self._scroll_to(index)
        GLib.idle_add(self._scroll_to, index)

    def _scroll_to(self, index):
        if index < self.store.get_n_items():
            self.view.scroll_to(index, Gtk.ListScrollFlags.FOCUS | Gtk.ListScrollFlags.SELECT, None)
        return False

    def selected_index(self):
        return self.selection.get_selected()

    # Keys are handled here rather than by GtkGridView, whose keyboard focus can
    # sit on a different thumbnail than the highlighted one.
    def columns(self):
        """How many thumbnails fit in a row, measured from the laid-out grid."""
        rows = {}
        child = self.view.get_first_child()
        while child is not None:
            if child.get_mapped():
                ok, pt = child.compute_point(self.view, Graphene.Point().init(0, 0))
                if ok:
                    rows.setdefault(round(pt.y), set()).add(round(pt.x))
            child = child.get_next_sibling()
        return max((len(xs) for xs in rows.values()), default=1)

    def handle_key(self, name):
        n = self.store.get_n_items()
        current = self.selection.get_selected()
        if n == 0 or current == Gtk.INVALID_LIST_POSITION:
            return False
        if name in ("Return", "KP_Enter", "space"):
            self.emit("chosen", current)
            return True
        cols = self.columns()
        step = {"Right": 1, "Left": -1, "Down": cols, "Up": -cols,
                "Page_Down": cols * 3, "Page_Up": -cols * 3,
                "Home": -n, "End": n}.get(name.replace("KP_", ""))
        if step is None:
            return False
        new = max(0, min(n - 1, current + step))
        self.selection.set_selected(new)
        self.view.scroll_to(new, Gtk.ListScrollFlags.NONE, None)
        return True

    # ------------------------------------------------------------- cells

    def _setup(self, _factory, item):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=8,
                      margin_bottom=8, margin_start=8, margin_end=8)
        picture = Gtk.Picture(content_fit=Gtk.ContentFit.CONTAIN, can_shrink=True)
        picture.set_size_request(180, 135)
        picture.add_css_class("thumb")
        label = Gtk.Label(ellipsize=Pango.EllipsizeMode.MIDDLE, max_width_chars=22)
        label.add_css_class("thumb-label")
        box.append(picture)
        box.append(label)
        click = Gtk.GestureClick(button=Gdk.BUTTON_PRIMARY)
        click.connect("released", lambda _g, n, _x, _y, it=item:
                      n == 1 and self.emit("chosen", it.get_position()))
        box.add_controller(click)
        item.set_child(box)

    def _bind(self, _factory, item):
        box = item.get_child()
        picture, label = box.get_first_child(), box.get_last_child()
        path = item.get_item().get_string()
        label.set_label(os.path.basename(path))
        picture.dahlia_path = path
        texture = self._textures.get(path)
        picture.set_paintable(texture)
        if texture is None and path not in self._textures and path not in self._pending:
            self._pending.add(path)
            gen = self._generation
            future = self._pool.submit(make_thumbnail, path)
            future.add_done_callback(
                lambda f, p=path, pic=picture, g=gen: GLib.idle_add(self._done, p, pic, f, g))

    def _done(self, path, picture, future, _gen):
        self._pending.discard(path)
        try:
            pb = future.result()
        except Exception:  # noqa: BLE001
            pb = None
        texture = Gdk.Texture.new_for_pixbuf(pb) if pb is not None else None
        self._textures[path] = texture
        if getattr(picture, "dahlia_path", None) == path:
            picture.set_paintable(texture)
        return False

    def forget(self, path):
        self._textures.pop(path, None)

    def shutdown(self):
        self._pool.shutdown(wait=False, cancel_futures=True)
