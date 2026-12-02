"""Properties, Settings (with keyboard shortcuts) and About windows."""

import os
import pwd
import stat
from datetime import datetime
from fractions import Fraction

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from . import APP_ID, APP_NAME, VERSION  # noqa: E402

try:  # Pillow is optional; it only adds camera (EXIF) details.
    from PIL import ExifTags, Image as PILImage
except Exception:  # pragma: no cover
    PILImage = None


def _close_on_escape(window):
    ctrl = Gtk.ShortcutController()
    ctrl.add_shortcut(
        Gtk.Shortcut.new(
            Gtk.ShortcutTrigger.parse_string("Escape"), Gtk.NamedAction.new("window.close")
        )
    )
    window.add_controller(ctrl)


def _fmt_time(ts):
    return datetime.fromtimestamp(ts).strftime("%-d %B %Y, %H:%M")


def _exif_rows(path):
    if PILImage is None:
        return []
    try:
        with PILImage.open(path) as im:
            exif = im.getexif()
            if not exif:
                return []
            data = dict(exif)
            try:
                data.update(exif.get_ifd(ExifTags.IFD.Exif))
            except Exception:
                pass
    except Exception:
        return []

    names = {v: k for k, v in ExifTags.TAGS.items()}

    def get(name):
        return data.get(names.get(name))

    rows = []
    make, model = get("Make"), get("Model")
    if make or model:
        make = str(make or "").strip()
        model = str(model or "").strip()
        cam = model if model.lower().startswith(make.lower()) else f"{make} {model}".strip()
        rows.append(("Camera", cam))
    if get("LensModel"):
        rows.append(("Lens", str(get("LensModel")).strip()))
    taken = get("DateTimeOriginal") or get("DateTime")
    if taken:
        try:
            taken = datetime.strptime(str(taken), "%Y:%m:%d %H:%M:%S").strftime("%-d %B %Y, %H:%M")
        except ValueError:
            pass
        rows.append(("Taken", str(taken)))
    exp = get("ExposureTime")
    if exp:
        e = float(exp)
        rows.append(("Exposure", f"1/{round(1 / e)} s" if 0 < e < 1 else f"{e:g} s"))
    if get("FNumber"):
        rows.append(("Aperture", f"f/{float(get('FNumber')):.1f}"))
    iso = get("ISOSpeedRatings") or get("PhotographicSensitivity")
    if iso:
        rows.append(("ISO", str(iso)))
    if get("FocalLength"):
        rows.append(("Focal length", f"{float(get('FocalLength')):g} mm"))
    if get("Software"):
        rows.append(("Software", str(get("Software")).strip()))
    return rows


class PropertiesWindow(Gtk.Window):
    """Two tabs: Image (pixels, format, camera) and File (path, size, dates)."""

    def __init__(self, parent, image, page="image", pixbuf=None):
        super().__init__(
            transient_for=parent, modal=True, title="Properties",
            default_width=480, default_height=540,
        )
        self.add_css_class("dahlia-dialog")
        _close_on_escape(self)
        path = image.path

        stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        header = Gtk.HeaderBar()
        header.set_title_widget(Gtk.StackSwitcher(stack=stack))
        self.set_titlebar(header)

        # ---- Image tab
        pb = pixbuf or image.pixbuf
        rows = [
            ("Dimensions", f"{image.width} × {image.height} pixels"),
            ("Megapixels", f"{image.width * image.height / 1e6:.1f} MP"),
        ]
        if image.width and image.height:
            r = Fraction(image.width, image.height).limit_denominator(32)
            rows.append(("Aspect ratio", f"{r.numerator}:{r.denominator}"))
        rows.append(("Format", image.format_description or image.format_name.upper()))
        if image.mime_types:
            rows.append(("MIME type", image.mime_types[0]))
        if pb is not None:
            rows.append(("Transparency", "Yes" if pb.get_has_alpha() else "No"))
            rows.append(("Colour", f"{pb.get_n_channels()} channels, "
                                    f"{pb.get_bits_per_sample()} bits each"))
        if image.animation is not None:
            rows.append(("Animated", "Yes"))
        if image.scalable:
            rows.append(("Vector", "Yes — rendered to fit the screen"))
        camera = _exif_rows(path)
        if camera:
            rows.append(None)
            rows.extend(camera)
        stack.add_titled(self._grid(rows), "image", "Image")

        # ---- File tab
        frows = [("Name", os.path.basename(path)), ("Folder", os.path.dirname(path))]
        try:
            st = os.stat(path)
            frows.append(("Size", f"{GLib.format_size(st.st_size)} ({st.st_size:,} bytes)"))
            frows.append(("Modified", _fmt_time(st.st_mtime)))
            frows.append(("Accessed", _fmt_time(st.st_atime)))
            try:
                owner = pwd.getpwuid(st.st_uid).pw_name
            except KeyError:
                owner = str(st.st_uid)
            frows.append(("Owner", owner))
            frows.append(("Permissions", stat.filemode(st.st_mode)))
        except OSError as e:
            frows.append(("Error", e.strerror or str(e)))
        ctype, _ = Gio.content_type_guess(path, None)
        if ctype:
            frows.append(("Type", Gio.content_type_get_description(ctype)))
        files_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        files_page.append(self._grid(frows))
        open_btn = Gtk.Button(label="Show in Folder", halign=Gtk.Align.END,
                              margin_end=18, margin_bottom=18)
        open_btn.connect("clicked", lambda *_: parent.activate_action("win.show-in-folder"))
        files_page.append(open_btn)
        stack.add_titled(files_page, "file", "File")

        stack.set_visible_child_name(page)
        self.set_child(stack)
        # don't start with the first value selected
        self.connect("map", lambda *_: GLib.idle_add(lambda: self.set_focus(None) and False))

    @staticmethod
    def _grid(rows):
        grid = Gtk.Grid(column_spacing=18, row_spacing=10, margin_top=18,
                        margin_bottom=18, margin_start=22, margin_end=22)
        for i, row in enumerate(rows):
            if row is None:
                grid.attach(Gtk.Separator(margin_top=6, margin_bottom=6), 0, i, 2, 1)
                continue
            key, value = row
            k = Gtk.Label(label=key, xalign=1, valign=Gtk.Align.START)
            k.add_css_class("dim-label")
            v = Gtk.Label(label=value, xalign=0, selectable=True, wrap=True,
                          wrap_mode=2, hexpand=True, max_width_chars=40)
            grid.attach(k, 0, i, 1, 1)
            grid.attach(v, 1, i, 1, 1)
        scroller = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.set_child(grid)
        return scroller


# (keys, what it does). Keys use GTK accelerator syntax; "mouse:" entries are plain text.
SHORTCUT_GROUPS = [
    ("Moving around", [
        ("Right Page_Down space", "Next image"),
        ("Left Page_Up BackSpace", "Previous image"),
        ("mouse:Back / Forward buttons", "Previous / next image"),
        ("Home", "First image"),
        ("End", "Last image"),
    ]),
    ("Viewing", [
        ("mouse:Mouse wheel", "Zoom in and out at the pointer"),
        ("plus", "Zoom in"),
        ("minus", "Zoom out"),
        ("f 0", "Best fit"),
        ("1", "Actual size"),
        ("mouse:Drag", "Move around a zoomed image"),
        ("mouse:Double-click", "Fullscreen on / off"),
        ("F11", "Fullscreen on / off"),
        ("F5", "Slideshow"),
        ("Escape", "Leave fullscreen or slideshow"),
    ]),
    ("Image", [
        ("r", "Rotate right"),
        ("<Shift>r", "Rotate left"),
        ("h", "Flip horizontally"),
        ("v", "Flip vertically"),
        ("<Ctrl>i", "Image properties"),
        ("<Alt>Return", "File properties"),
    ]),
    ("File", [
        ("<Ctrl>o", "Open"),
        ("<Ctrl>s", "Save"),
        ("<Ctrl><Shift>s", "Export as"),
        ("<Ctrl>p", "Print"),
        ("<Ctrl>F8", "Set as wallpaper"),
        ("<Ctrl>c", "Copy image"),
        ("<Ctrl><Shift>c", "Copy file path"),
        ("Delete", "Move to Trash"),
        ("<Ctrl>comma", "Settings"),
        ("F1", "This list"),
        ("<Ctrl>q", "Quit"),
    ]),
]


def _desktop_id():
    return f"{APP_ID}.desktop"


def _desktop_info():
    """Our installed menu entry, or None when running from the source folder."""
    try:
        return Gio.DesktopAppInfo.new(_desktop_id())
    except TypeError:          # PyGObject raises when GIO returns NULL
        return None


def is_default_viewer():
    info = Gio.AppInfo.get_default_for_type("image/jpeg", False)
    return info is not None and info.get_id() == _desktop_id()


def make_default_viewer():
    """Make this app open images from Files. False if it isn't installed."""
    info = _desktop_info()
    if info is None:
        return False
    for mime in info.get_supported_types() or []:
        try:
            info.set_as_default_for_type(mime)
        except GLib.Error:
            pass
    return True


class SettingsWindow(Gtk.Window):
    """A few settings that matter, plus every keyboard shortcut."""

    def __init__(self, parent, settings, recent, page="general"):
        super().__init__(transient_for=parent, modal=True, title="Settings",
                         default_width=740, default_height=780)
        self.add_css_class("dahlia-settings")
        _close_on_escape(self)
        self.settings = settings
        self.recent = recent

        stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        header = Gtk.HeaderBar()
        header.set_title_widget(Gtk.StackSwitcher(stack=stack))
        self.set_titlebar(header)
        stack.add_titled(self._general_page(), "general", "Settings")
        stack.add_titled(self._shortcuts_page(), "shortcuts", "Keyboard Shortcuts")
        stack.set_visible_child_name(page)
        self.set_child(stack)
        recent.connect(self._update_recent)
        self.connect("close-request", lambda *_: recent.disconnect(self._update_recent) or False)
        self.connect("map", lambda *_: GLib.idle_add(lambda: self.set_focus(None) and False))

    # ------------------------------------------------------------- general

    def _general_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                       margin_top=18, margin_bottom=18, margin_start=24, margin_end=24)

        tip = Gtk.Label(
            label="Move the mouse to show the menus and controls; they fade away when you stop. "
                  "Double-click the picture for fullscreen, and use ← → to move through the folder.",
            wrap=True, xalign=0)
        tip.add_css_class("tip")
        page.append(tip)

        page.append(self._heading("Viewing"))
        page.append(self._list(
            self._row("Hide the controls after", "Seconds without moving the mouse.",
                      self._spin("hide_after_seconds", "s")),
            self._row("Slideshow speed", "Seconds each image is shown (F5 starts a slideshow).",
                      self._spin("slideshow_seconds", "s")),
            self._row("Loop around", "After the last image in a folder, carry on from the first.",
                      self._switch("loop")),
        ))

        page.append(self._heading("Files"))
        page.append(self._list(
            self._row("Ask before moving to the Trash",
                      "Delete moves an image to the Trash. You can restore it from the Trash in Files.",
                      self._switch("confirm_trash")),
        ))

        page.append(self._heading("Recent images"))
        self.recent_label = Gtk.Label(xalign=0)
        self.recent_label.add_css_class("dim-label")
        self.clear_button = Gtk.Button(label="Clear")
        self.clear_button.connect("clicked", lambda *_: self.recent.clear())
        page.append(self._list(
            self._row("Remember the images I view",
                      "Shown under File ▸ Open Recent, most viewed first. Kept only on this computer.",
                      self._switch("remember_recent")),
            self._row_widget(self.recent_label, self.clear_button),
        ))
        self._update_recent()

        page.append(self._heading("Default app"))
        self.default_label = Gtk.Label(xalign=0, wrap=True, hexpand=True)
        self.default_button = Gtk.Button(label=f"Make {APP_NAME} the default")
        self.default_button.connect("clicked", self._on_make_default)
        page.append(self._list(self._row_widget(self.default_label, self.default_button)))
        self._update_default()

        where = os.path.join(GLib.get_user_config_dir(), "dahlia").replace(GLib.get_home_dir(), "~", 1)
        foot = Gtk.Label(label=f"Changes are saved straight away, in {where}.", xalign=0,
                         margin_top=12)
        foot.add_css_class("dim-label")
        foot.add_css_class("caption")
        page.append(foot)

        scroller = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.set_child(page)
        return scroller

    @staticmethod
    def _heading(text):
        label = Gtk.Label(label=text, xalign=0, margin_top=14)
        label.add_css_class("heading")
        return label

    @staticmethod
    def _list(*rows):
        box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        box.add_css_class("boxed-list")
        for row in rows:
            box.append(row)
        return box

    @staticmethod
    def _row(title, subtitle, control):
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True,
                        valign=Gtk.Align.CENTER)
        texts.append(Gtk.Label(label=title, xalign=0, wrap=True))
        if subtitle:
            sub = Gtk.Label(label=subtitle, xalign=0, wrap=True)
            sub.add_css_class("dim-label")
            sub.add_css_class("caption")
            texts.append(sub)
        return SettingsWindow._row_widget(texts, control)

    @staticmethod
    def _row_widget(start, control):
        box = Gtk.Box(spacing=16, margin_top=10, margin_bottom=10, margin_start=14, margin_end=14)
        start.set_hexpand(True)
        box.append(start)
        control.set_valign(Gtk.Align.CENTER)
        box.append(control)
        return Gtk.ListBoxRow(activatable=False, child=box)

    def _spin(self, key, unit):
        lo, hi = self.settings.LIMITS[key]
        spin = Gtk.SpinButton.new_with_range(lo, hi, 1)
        spin.set_value(self.settings[key])
        spin.connect("value-changed", lambda s: self.settings.__setitem__(key, int(s.get_value())))
        box = Gtk.Box(spacing=6)
        box.append(spin)
        unit_label = Gtk.Label(label=unit)
        unit_label.add_css_class("dim-label")
        box.append(unit_label)
        return box

    def _switch(self, key):
        switch = Gtk.Switch(active=self.settings[key])
        switch.connect("notify::active", lambda s, _p: self.settings.__setitem__(key, s.get_active()))
        return switch

    def _update_recent(self):
        n = len(self.recent)
        self.recent_label.set_label("No images remembered yet." if n == 0 else
                                    f"{n} image{'s' if n != 1 else ''} remembered.")
        self.clear_button.set_sensitive(n > 0)

    def _update_default(self):
        if is_default_viewer():
            self.default_label.set_label(f"{APP_NAME} opens your images when you "
                                         "double-click them in Files.")
            self.default_button.set_visible(False)
        elif _desktop_info() is None:
            self.default_label.set_label(f"Install {APP_NAME} (./install.sh) to use it as "
                                         "your default image viewer.")
            self.default_button.set_visible(False)
        else:
            self.default_label.set_label("Another app opens your images when you "
                                         "double-click them in Files.")
            self.default_button.set_visible(True)

    def _on_make_default(self, *_):
        make_default_viewer()
        self._update_default()

    # ----------------------------------------------------------- shortcuts

    def _shortcuts_page(self):
        grid = Gtk.Grid(column_spacing=40, row_spacing=8, margin_top=18, margin_bottom=18,
                        margin_start=24, margin_end=24, column_homogeneous=True)
        # two columns (left: first two groups, right: the rest); one table per
        # column so the descriptions line up under each other
        columns = [Gtk.Grid(column_spacing=16, row_spacing=7) for _ in range(2)]
        rows = [0, 0]
        for i, (title, items) in enumerate(SHORTCUT_GROUPS):
            c = 0 if i < 2 else 1
            col = columns[c]
            heading = self._heading(title)
            if rows[c]:
                heading.set_margin_top(18)
            col.attach(heading, 0, rows[c], 2, 1)
            rows[c] += 1
            for keys, desc in items:
                if keys.startswith("mouse:"):
                    key_widget = Gtk.Label(label=keys[6:], xalign=0)
                    key_widget.add_css_class("mouse-key")
                else:
                    key_widget = Gtk.ShortcutLabel(accelerator=keys)
                key_widget.set_halign(Gtk.Align.START)
                key_widget.set_valign(Gtk.Align.CENTER)
                col.attach(key_widget, 0, rows[c], 1, 1)
                col.attach(Gtk.Label(label=desc, xalign=0, hexpand=True, wrap=True), 1, rows[c], 1, 1)
                rows[c] += 1
        grid.attach(columns[0], 0, 0, 1, 1)
        grid.attach(columns[1], 1, 0, 1, 1)
        scroller = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.set_child(grid)
        return scroller


def about_dialog(parent):
    return Gtk.AboutDialog(
        transient_for=parent,
        modal=True,
        program_name=APP_NAME,
        logo_icon_name=APP_ID,
        version=VERSION,
        comments="A minimalist image viewer.\nThe image first; everything else out of the way.",
        license_type=Gtk.License.MIT_X11,
        copyright=f"© 2026 {APP_NAME} contributors",
    )
