"""Curated: your starred images, ranked by how much you use them.

The Curated menu lists only the first MENU_LIMIT of the ranking; the Curated
window (Curated ▸ Manage Curated…) shows every one of them as a card, in two
sections, "On the menu" and "More", and is where you add, edit and remove
them.

The ranking: images you keep on the menu come first (newest pin first), then
the rest, most viewed first (then most recently viewed, then newest pin)."""

import os
from concurrent.futures import ThreadPoolExecutor

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Graphene", "1.0")
gi.require_version("Gsk", "4.0")
from gi.repository import Gdk, Gio, GLib, Graphene, Gsk, Gtk, Pango  # noqa: E402

from .grid import make_thumbnail  # noqa: E402

MENU_LIMIT = 12          # starred images on the Curated menu itself

SORTS = [("used", "Most used"), ("starred", "Recently starred"), ("name", "Name")]


def ranked(pins, recent):
    """Every starred image that still exists, most used first."""
    def rank(p):
        return (not pins.keep(p), -recent.count(p), -recent.last(p), -pins.pinned_at(p))
    return sorted(pins.list(), key=rank)


def on_menu(pins, recent):
    return ranked(pins, recent)[:MENU_LIMIT]


def label(pins, path):
    """The name shown for PATH: your title for it, or its file name."""
    return pins.title(path) or os.path.basename(path)


def card_label(pins, path):
    """On a card: your title, or the file name without its extension."""
    return pins.title(path) or os.path.splitext(os.path.basename(path))[0]


def _views(n):
    return "Not viewed yet" if n == 0 else f"{n} view{'s' if n != 1 else ''}"


class Thumb(Gtk.Widget):
    """A thumbnail that fills its card, cropped to fit (like a photo in a
    frame). Unlike Gtk.Picture it asks for the card's size, not the picture's,
    so the cards stay small and more fit on a row."""

    __gtype_name__ = "DahliaCuratedThumb"

    def __init__(self, width, height):
        super().__init__()
        self._size = (width, height)
        self.texture = None
        self.set_overflow(Gtk.Overflow.HIDDEN)

    def set_texture(self, texture):
        self.texture = texture
        self.queue_draw()

    def do_measure(self, orientation, _for_size):
        n = self._size[0] if orientation == Gtk.Orientation.HORIZONTAL else self._size[1]
        return n, n, -1, -1

    def do_snapshot(self, snapshot):
        if self.texture is None:
            return
        w, h = self.get_width(), self.get_height()
        tw, th = self.texture.get_width(), self.texture.get_height()
        scale = max(w / tw, h / th)
        dw, dh = tw * scale, th * scale
        snapshot.append_scaled_texture(
            self.texture, Gsk.ScalingFilter.TRILINEAR,
            Graphene.Rect().init((w - dw) / 2, (h - dh) / 2, dw, dh))


def _close_on_escape(window, callback=None):
    ctrl = Gtk.EventControllerKey()

    def key(_c, keyval, _code, _state):
        if keyval == Gdk.KEY_Escape:
            if callback is None or not callback():
                window.close()
            return True
        return False
    ctrl.connect("key-pressed", key)
    # before the search box, which would otherwise keep Esc to itself
    ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    window.add_controller(ctrl)


class EditWindow(Gtk.Window):
    """Edit one curated image: its title, and whether it stays on the menu."""

    def __init__(self, parent, pins, path):
        super().__init__(transient_for=parent, modal=True, title="Edit Curated Image",
                         default_width=460, resizable=False)
        self.add_css_class("dahlia-dialog")
        self.add_css_class("curated-edit")
        _close_on_escape(self)
        self.pins, self.path = pins, path

        header = Gtk.HeaderBar(show_title_buttons=False)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.close())
        save = Gtk.Button(label="Save")
        save.add_css_class("suggested-action")
        save.connect("clicked", self._save)
        header.pack_start(cancel)
        header.pack_end(save)
        self.set_titlebar(header)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=18,
                      margin_bottom=20, margin_start=20, margin_end=20)
        top = Gtk.Box(spacing=14)
        frame = Gtk.Box(valign=Gtk.Align.CENTER)
        frame.add_css_class("curated-edit-thumb")
        frame.set_overflow(Gtk.Overflow.HIDDEN)
        self.picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True)
        self.picture.set_size_request(96, 72)
        frame.append(self.picture)
        top.append(frame)
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER,
                        hexpand=True)
        name = Gtk.Label(label=os.path.basename(path), xalign=0,
                         ellipsize=Pango.EllipsizeMode.MIDDLE)
        name.add_css_class("heading")
        where = Gtk.Label(label=os.path.dirname(path), xalign=0,
                          ellipsize=Pango.EllipsizeMode.START)
        where.add_css_class("dim-label")
        where.add_css_class("caption")
        names.append(name)
        names.append(where)
        top.append(names)
        box.append(top)

        title_label = Gtk.Label(label="Title", xalign=0)
        title_label.add_css_class("heading")
        self.entry = Gtk.Entry(text=pins.title(path) or "",
                               placeholder_text=os.path.splitext(os.path.basename(path))[0],
                               activates_default=True)
        self.entry.connect("activate", self._save)
        hint = Gtk.Label(label="Shown on the Curated menu and in this window. Leave it empty to "
                               "use the file name.", xalign=0, wrap=True)
        hint.add_css_class("dim-label")
        hint.add_css_class("caption")
        box.append(title_label)
        box.append(self.entry)
        box.append(hint)

        keep_row = Gtk.Box(spacing=12)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True)
        keep_title = Gtk.Label(label="Always on the Curated menu", xalign=0)
        keep_title.add_css_class("heading")
        keep_hint = Gtk.Label(label="Otherwise the menu shows your 12 most viewed.", xalign=0,
                              wrap=True)
        keep_hint.add_css_class("dim-label")
        keep_hint.add_css_class("caption")
        texts.append(keep_title)
        texts.append(keep_hint)
        self.keep = Gtk.Switch(active=pins.keep(path), valign=Gtk.Align.CENTER)
        keep_row.append(texts)
        keep_row.append(self.keep)
        box.append(keep_row)
        self.set_child(box)
        self.set_default_widget(save)
        self.connect("map", lambda *_: self.entry.grab_focus())

    def set_texture(self, texture):
        self.picture.set_paintable(texture)

    def _save(self, *_):
        self.pins.edit(self.path, self.entry.get_text(), self.keep.get_active())
        self.close()


class CuratedWindow(Gtk.Window):
    """Every curated image as a card: those on the menu, then the rest. Add
    images, edit their titles, keep them on the menu, remove them (with Undo),
    open one, or play them all as a slideshow."""

    _textures = {}           # thumbnails, kept for the life of the app

    def __init__(self, parent, pins, recent):
        super().__init__(transient_for=parent, modal=True, title="Curated",
                         default_width=960, default_height=720)
        self.add_css_class("dahlia-dialog")
        self.add_css_class("curated")
        self.parent_window = parent
        self.pins, self.recent = pins, recent
        self._pool = ThreadPoolExecutor(max_workers=3)
        self._pending = set()
        self._pictures = {}          # path -> pictures showing it
        self._undo = None
        self._undo_id = 0
        self.sort = "used"
        _close_on_escape(self, self._escape)

        # ---- header: Add, the title and count, Slideshow
        header = Gtk.HeaderBar()
        add = Gtk.Button(tooltip_text="Add images to Curated (Ctrl+O)")
        add.set_child(self._icon_label("list-add-symbolic", "Add"))
        add.add_css_class("suggested-action")
        add.connect("clicked", self._on_add)
        header.pack_start(add)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER)
        title = Gtk.Label(label="Curated")
        title.add_css_class("title")
        self.subtitle = Gtk.Label()
        self.subtitle.add_css_class("subtitle")
        titles.append(title)
        titles.append(self.subtitle)
        header.set_title_widget(titles)
        self.slideshow = Gtk.Button(tooltip_text="Play every curated image, in this order")
        self.slideshow.set_child(self._icon_label("media-playback-start-symbolic", "Slideshow"))
        self.slideshow.connect("clicked", self._on_slideshow)
        header.pack_end(self.slideshow)
        self.set_titlebar(header)

        # ---- toolbar: search and sort
        tools = Gtk.Box(spacing=10, margin_top=12, margin_bottom=4, margin_start=20,
                        margin_end=20)
        self.search = Gtk.SearchEntry(placeholder_text="Search titles, names and folders",
                                      hexpand=True)
        self.search.connect("search-changed", lambda *_: self.refresh())
        tools.append(self.search)
        sort_label = Gtk.Label(label="Sort")
        sort_label.add_css_class("dim-label")
        tools.append(sort_label)
        self.sort_drop = Gtk.DropDown.new_from_strings([s[1] for s in SORTS])
        self.sort_drop.connect("notify::selected", self._on_sort)
        tools.append(self.sort_drop)

        # ---- the cards
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=8,
                            margin_bottom=24, margin_start=20, margin_end=20)
        scroller = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.set_child(self.body)
        self.scroller = scroller

        # ---- the undo bar, floating at the bottom
        self.toast_label = Gtk.Label(ellipsize=Pango.EllipsizeMode.MIDDLE, max_width_chars=48)
        self.undo_button = Gtk.Button(label="Undo")
        self.undo_button.add_css_class("flat")
        self.undo_button.connect("clicked", lambda *_: self._on_undo())
        toast = Gtk.Box(spacing=12)
        toast.add_css_class("curated-toast")
        toast.append(self.toast_label)
        toast.append(self.undo_button)
        self.toast = Gtk.Revealer(child=toast, halign=Gtk.Align.CENTER, valign=Gtk.Align.END,
                                  margin_bottom=20,
                                  transition_type=Gtk.RevealerTransitionType.SLIDE_UP)

        overlay = Gtk.Overlay(child=scroller)
        overlay.add_overlay(self.toast)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.append(tools)
        outer.append(overlay)
        self.set_child(outer)

        keys = Gtk.ShortcutController(scope=Gtk.ShortcutScope.MANAGED)
        for trigger, fn in (("<Control>f", lambda: self.search.grab_focus()),
                            ("<Control>o", lambda: self._on_add()),
                            ("<Control>z", lambda: self._on_undo())):
            keys.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string(trigger),
                                               Gtk.CallbackAction.new(
                                                   lambda *_a, f=fn: (f(), True)[1])))
        self.add_controller(keys)

        pins.connect(self.refresh)
        recent.connect(self.refresh)
        self.connect("close-request", self._on_close)
        self.refresh()

    # ------------------------------------------------------------ building

    @staticmethod
    def _icon_label(icon, text):
        box = Gtk.Box(spacing=6)
        box.append(Gtk.Image(icon_name=icon))
        box.append(Gtk.Label(label=text))
        return box

    def _escape(self):
        """Esc clears the search first; then it closes the window."""
        if self.search.get_text():
            self.search.set_text("")
            return True
        return False

    def _on_sort(self, drop, _pspec):
        self.sort = SORTS[drop.get_selected()][0]
        self.refresh()

    def _ordered(self):
        items = ranked(self.pins, self.recent)
        menu = set(items[:MENU_LIMIT])
        if self.sort == "starred":
            items = sorted(items, key=lambda p: -self.pins.pinned_at(p))
        elif self.sort == "name":
            items = sorted(items, key=lambda p: label(self.pins, p).casefold())
        query = self.search.get_text().strip().casefold()
        if query:
            items = [p for p in items if query in label(self.pins, p).casefold()
                     or query in p.casefold()]
        return items, menu

    def refresh(self):
        """Rebuild the cards from the pins (called on every change)."""
        if self.get_child() is None:
            return
        child = self.body.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.body.remove(child)
            child = nxt
        self._pictures = {}
        GLib.idle_add(self._report)
        everything = ranked(self.pins, self.recent)
        items, menu = self._ordered()
        n = len(everything)
        on = min(n, MENU_LIMIT)
        self.subtitle.set_label(
            "Nothing yet" if n == 0 else
            f"{n} image{'s' if n != 1 else ''} · {on} on the menu")
        self.slideshow.set_sensitive(n > 0)
        if n == 0:
            self.body.append(self._empty())
            return
        if not items:
            none = Gtk.Label(label="Nothing matches your search.", margin_top=60)
            none.add_css_class("dim-label")
            self.body.append(none)
            return
        first = [p for p in items if p in menu]
        rest = [p for p in items if p not in menu]
        self._section("On the Curated menu",
                      f"Your {MENU_LIMIT} most viewed, and any you keep there. Open the menu "
                      "with Alt+C." if n > MENU_LIMIT else
                      "All of them fit on the menu.", first)
        if rest:
            self._section("More", "The rest of your curated images. View one often, or keep "
                          "it on the menu, and it moves up.", rest)

    def card_paths(self):
        """The cards on show, section by section (for the tests): [[menu…], [more…]]."""
        sections = []
        child = self.body.get_first_child()
        while child is not None:
            if isinstance(child, Gtk.FlowBox):
                paths = []
                card = child.get_first_child()
                while card is not None:
                    paths.append(card.dahlia_path)
                    card = card.get_next_sibling()
                sections.append(paths)
            child = child.get_next_sibling()
        return sections

    def _empty(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10, margin_top=90,
                      halign=Gtk.Align.CENTER)
        box.add_css_class("curated-empty")
        icon = Gtk.Image(icon_name="starred-symbolic", pixel_size=72)
        icon.add_css_class("curated-empty-icon")
        title = Gtk.Label(label="Nothing curated yet")
        title.add_css_class("title-2")
        text = Gtk.Label(label="Add images here, or press S (or click ☆) while you view one.",
                         wrap=True, justify=Gtk.Justification.CENTER)
        text.add_css_class("dim-label")
        add = Gtk.Button(halign=Gtk.Align.CENTER, margin_top=8)
        add.set_child(self._icon_label("list-add-symbolic", "Add Images…"))
        add.add_css_class("suggested-action")
        add.add_css_class("pill")
        add.connect("clicked", self._on_add)
        for w in (icon, title, text, add):
            box.append(w)
        return box

    def _section(self, title, caption, paths):
        if not paths:
            return
        head = Gtk.Box(spacing=10, margin_top=14)
        t = Gtk.Label(label=title, xalign=0)
        t.add_css_class("curated-heading")
        count = Gtk.Label(label=str(len(paths)), valign=Gtk.Align.CENTER)
        count.add_css_class("curated-count")
        head.append(t)
        head.append(count)
        self.body.append(head)
        cap = Gtk.Label(label=caption, xalign=0, wrap=True)
        cap.add_css_class("dim-label")
        cap.add_css_class("caption")
        self.body.append(cap)
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.SINGLE, homogeneous=True,
                           min_children_per_line=2, max_children_per_line=8,
                           column_spacing=14, row_spacing=14, margin_top=10,
                           activate_on_single_click=False)
        flow.add_css_class("curated-flow")
        flow.connect("child-activated", lambda _f, child: self._open(child.dahlia_path))
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_card_key, flow)
        flow.add_controller(keys)
        for p in paths:
            flow.append(self._card(p))
        self.body.append(flow)

    def _card(self, path):
        child = Gtk.FlowBoxChild()
        child.dahlia_path = path
        child.add_css_class("curated-card")
        child.set_tooltip_text(path)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        frame = Gtk.Overlay()
        frame.add_css_class("curated-thumb")
        frame.set_overflow(Gtk.Overflow.HIDDEN)
        picture = Thumb(176, 124)
        frame.set_child(picture)
        if self.pins.keep(path):
            badge = Gtk.Image(icon_name="view-pin-symbolic", halign=Gtk.Align.START,
                              valign=Gtk.Align.START, tooltip_text="Always on the menu")
            badge.add_css_class("curated-badge")
            frame.add_overlay(badge)
        more = Gtk.MenuButton(icon_name="view-more-symbolic", halign=Gtk.Align.END,
                              valign=Gtk.Align.START, tooltip_text="More",
                              popover=self._card_menu(path))
        more.add_css_class("curated-more")
        more.add_css_class("circular")
        frame.add_overlay(more)
        card.append(frame)

        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1, margin_top=8,
                        margin_start=4, margin_end=4)
        name = Gtk.Label(label=card_label(self.pins, path), xalign=0,
                         ellipsize=Pango.EllipsizeMode.END, max_width_chars=22)
        name.add_css_class("curated-name")
        folder = os.path.basename(os.path.dirname(path)) or "/"
        meta = Gtk.Label(label=f"{_views(self.recent.count(path))} · {folder}", xalign=0,
                         ellipsize=Pango.EllipsizeMode.END, max_width_chars=26)
        meta.add_css_class("curated-meta")
        texts.append(name)
        texts.append(meta)
        card.append(texts)

        # a right-click anywhere on the card opens the same menu
        click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        click.connect("pressed", lambda *_a, b=more: b.popup())
        card.add_controller(click)
        child.set_child(card)
        self._thumbnail(path, picture)
        return child

    def _card_menu(self, path):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=4,
                      margin_bottom=4, margin_start=4, margin_end=4)
        pop = Gtk.Popover(child=box, has_arrow=False)
        pop.add_css_class("menu")
        keep = self.pins.keep(path)
        for text, fn in (("Open", lambda: self._open(path)),
                         ("Edit…", lambda: self._edit(path)),
                         ("Stop Keeping on the Menu" if keep else "Keep on the Menu",
                          lambda: self.pins.edit(path, self.pins.title(path), not keep)),
                         ("Show in Folder", lambda: self._show_in_folder(path)),
                         ("Remove from Curated", lambda: self._remove(path))):
            b = Gtk.Button(label=text)
            b.add_css_class("flat")
            b.get_child().set_xalign(0)
            if text == "Remove from Curated":
                b.add_css_class("destructive")
            b.connect("clicked", lambda _b, f=fn, p=pop: (p.popdown(), GLib.idle_add(
                lambda: (f(), False)[1])))
            box.append(b)
        return pop

    def _thumbnail(self, path, picture):
        self._pictures.setdefault(path, []).append(picture)
        texture = self._textures.get(path)
        if texture is not None:
            picture.set_texture(texture)
            return
        if path in self._pending:
            return
        self._pending.add(path)
        future = self._pool.submit(make_thumbnail, path)
        future.add_done_callback(lambda f, p=path: GLib.idle_add(self._thumb_done, p, f))

    def _thumb_done(self, path, future):
        self._pending.discard(path)
        try:
            pb = future.result()
        except Exception:  # noqa: BLE001
            pb = None
        if pb is None:
            return False
        texture = Gdk.Texture.new_for_pixbuf(pb)
        self._textures[path] = texture
        for pic in self._pictures.get(path, []):
            pic.set_texture(texture)
        return False

    # ------------------------------------------------------------- actions

    def _on_card_key(self, _ctrl, keyval, _code, _state, flow):
        selected = flow.get_selected_children()
        if not selected:
            return False
        path = selected[0].dahlia_path
        if keyval == Gdk.KEY_Delete:
            self._remove(path)
            return True
        if keyval == Gdk.KEY_F2:
            self._edit(path)
            return True
        return False

    def _open(self, path):
        self.close()
        self.parent_window.open_curated(path)

    def _on_slideshow(self, *_):
        self.close()
        self.parent_window.open_curated(slideshow=True)

    def _edit(self, path):
        win = EditWindow(self, self.pins, path)
        if path in self._textures:
            win.set_texture(self._textures[path])
        win.present()

    def _show_in_folder(self, path):
        Gtk.FileLauncher.new(Gio.File.new_for_path(path)).open_containing_folder(self, None, None)

    def _remove(self, path):
        self._undo = (path, self.pins.pinned_at(path), self.pins.title(path), self.pins.keep(path))
        name = card_label(self.pins, path)
        self.pins.set(path, False)
        self._toast(f"Removed “{name}” from Curated", undo=True)

    def _toast(self, text, undo=False):
        self.toast_label.set_label(text)
        self.undo_button.set_visible(undo)
        if not undo:
            self._undo = None
        self.toast.set_reveal_child(True)
        if self._undo_id:
            GLib.source_remove(self._undo_id)
        self._undo_id = GLib.timeout_add(6000 if undo else 3000, self._hide_toast)

    def _hide_toast(self):
        self._undo_id = 0
        self.toast.set_reveal_child(False)
        self._undo = None
        return False

    def _on_undo(self):
        if self._undo is None:
            return
        path, at, title, keep = self._undo
        self.pins.restore(path, at, title, keep)
        if self._undo_id:
            GLib.source_remove(self._undo_id)
        self._hide_toast()

    def _on_add(self, *_):
        dialog = Gtk.FileDialog(title="Add Images to Curated", modal=True,
                                filters=self.parent_window._image_filters())
        dialog.open_multiple(self, None, self._added)

    def _added(self, dialog, result):
        try:
            files = dialog.open_multiple_finish(result)
        except GLib.Error:
            return
        paths = [f.get_path() for f in files if f.get_path()]
        self.add(paths)

    def add(self, paths):
        """Star PATHS (the images among them) and say how many were new."""
        from .loader import is_image_name
        paths = [p for p in paths if os.path.isfile(p) and is_image_name(p)]
        n = self.pins.add(paths)
        self._toast("Those are already curated" if paths and not n else
                    f"Added {n} image{'s' if n != 1 else ''} to Curated")

    def _report(self):
        parent = self.parent_window
        if getattr(parent, "curated_window", None) is self:
            parent._write_state()
        return False

    def _on_close(self, *_):
        self.pins.disconnect(self.refresh)
        self.recent.disconnect(self.refresh)
        if self._undo_id:
            GLib.source_remove(self._undo_id)
            self._undo_id = 0
        self._pool.shutdown(wait=False, cancel_futures=True)
        return False
