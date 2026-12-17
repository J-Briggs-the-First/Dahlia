"""The info overlay (I): the essentials of the image on screen, over the
picture, without opening Properties.

image_info() gathers them (camera settings from the photo's EXIF, through the
same reader as Properties); InfoPanel shows them: the name, the exposure as a
row of chips, then camera and lens, when it was taken, its size, the file,
and where it was taken."""

import os

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Pango  # noqa: E402

from .dialogs import _exif_rows  # noqa: E402

_cache = {}                   # (path, mtime, size) -> EXIF rows: read once per file


def _exif(path):
    try:
        st = os.stat(path)
    except OSError:
        return {}
    key = (path, st.st_mtime_ns, st.st_size)
    if key not in _cache:
        if len(_cache) > 256:
            _cache.clear()
        try:
            rows, _where = _exif_rows(path)
        except Exception:  # noqa: BLE001  a damaged file just has no details
            rows = []
        _cache[key] = dict(rows)
    return _cache[key]


def _size(n):
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n} bytes" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024
    return ""


FORMAT_NAMES = {"jpg": "JPEG", "jpeg": "JPEG", "jpe": "JPEG", "tif": "TIFF", "tiff": "TIFF",
                "svgz": "SVG", "xcf": "GIMP", "kra": "Krita", "ora": "OpenRaster",
                "psd": "Photoshop", "psb": "Photoshop"}


def image_info(path, width=0, height=0, position=None, views=0, starred=False):
    """What the overlay shows for PATH, as a dict of plain strings (or None):
    name, exposure (a list), camera, taken, size, file, location."""
    exif = _exif(path)
    exposure = [exif[k] for k in ("Exposure", "Aperture", "ISO") if exif.get(k)]
    if exif.get("ISO"):
        exposure[-1] = f"ISO {exif['ISO']}"
    if exif.get("Focal length"):
        exposure.append(exif["Focal length"].split(" (")[0])     # without the 35 mm note
    if exif.get("Exposure compensation"):
        exposure.append(exif["Exposure compensation"].replace("-", "−"))   # a true minus
    camera = " · ".join(v for v in (exif.get("Camera"), exif.get("Lens")) if v) or None
    size = None
    if width and height:
        mp = width * height / 1e6
        size = f"{width} × {height}" + (f" · {mp:.1f} MP" if mp >= 0.1 else "")
    parts = []
    try:
        parts.append(_size(os.path.getsize(path)))
    except OSError:
        pass
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    if ext:
        parts.append(FORMAT_NAMES.get(ext, ext.upper()))
    if position:
        parts.append(f"{position[0]} of {position[1]}")
    if views:
        parts.append(f"{views} view{'s' if views != 1 else ''}")
    return {
        "name": os.path.basename(path),
        "starred": starred,
        "exposure": exposure,
        "camera": camera,
        "taken": exif.get("Taken"),
        "size": size,
        "file": " · ".join(parts) or None,
        "location": exif.get("Location"),
    }


class InfoPanel(Gtk.Revealer):
    """The overlay itself: a small panel of smoked glass at the top left. It
    never takes clicks, so dragging and zooming go straight through it."""

    ROWS = (("camera", "camera-photo-symbolic"), ("taken", "x-office-calendar-symbolic"),
            ("size", "image-x-generic-symbolic"), ("file", "text-x-generic-symbolic"),
            ("location", "mark-location-symbolic"), ("categories", "dahlia-tag-symbolic"))

    def __init__(self):
        super().__init__(transition_type=Gtk.RevealerTransitionType.CROSSFADE,
                         transition_duration=180, halign=Gtk.Align.START,
                         valign=Gtk.Align.START, margin_start=20, margin_top=58,
                         can_target=False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=7)
        box.add_css_class("info-panel")
        head = Gtk.Box(spacing=8)
        self.name = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE,
                              max_width_chars=34)
        self.name.add_css_class("info-name")
        self.star = Gtk.Image(icon_name="starred-symbolic", tooltip_text="Curated")
        self.star.add_css_class("info-star")
        head.append(self.name)
        head.append(self.star)
        box.append(head)
        self.chips = Gtk.Box(spacing=5, margin_bottom=2)
        box.append(self.chips)
        self.rows = {}
        for key, icon in self.ROWS:
            row = Gtk.Box(spacing=9)
            row.append(Gtk.Image(icon_name=icon, pixel_size=14, valign=Gtk.Align.START,
                                 margin_top=1))
            text = Gtk.Label(xalign=0, wrap=True, max_width_chars=40)
            text.add_css_class("info-text")
            row.append(text)
            row.add_css_class("info-row")
            box.append(row)
            self.rows[key] = (row, text)
        self.set_child(box)
        self.info = None

    def show_info(self, info):
        """Fill the panel from image_info() (None: an empty panel)."""
        self.info = info
        info = info or {}
        self.name.set_label(info.get("name") or "")
        self.star.set_visible(bool(info.get("starred")))
        child = self.chips.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.chips.remove(child)
            child = nxt
        for value in info.get("exposure") or []:
            chip = Gtk.Label(label=value)
            chip.add_css_class("info-chip")
            self.chips.append(chip)
        self.chips.set_visible(bool(info.get("exposure")))
        for key, (row, text) in self.rows.items():
            value = info.get(key)
            row.set_visible(bool(value))
            text.set_label(value or "")

    def lines(self):
        """The panel's text, line by line (for the tests)."""
        info = self.info or {}
        out = [info.get("name") or ""]
        if info.get("exposure"):
            out.append("  ".join(info["exposure"]))
        out += [info[k] for k, _icon in self.ROWS if info.get(k)]
        return out
