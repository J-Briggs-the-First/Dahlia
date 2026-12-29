"""Properties, Settings (with keyboard shortcuts) and About windows."""

import os
import pwd
import stat
import sys
from datetime import datetime
from fractions import Fraction

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from . import (APP_ID, APP_NAME, DEFAULT_VIEWER_MIMES, EXTENSION_UUID, PACKAGE_DIR,  # noqa: E402
               REPO_URL, VERSION)
from . import icons  # noqa: E402
from . import shortcuts as SHORTCUTS  # noqa: E402
from .settings import Categories  # noqa: E402

LABEL = SHORTCUTS.LABELS.get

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


def _rational(v):
    try:
        return float(v)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _exif_rows(path):
    """Camera details from the file's EXIF, as (label, text) rows, plus
    (latitude, longitude) when the photo has a location (else None)."""
    if PILImage is None:
        return [], None
    try:
        with PILImage.open(path) as im:
            exif = im.getexif()
            if not exif:
                return [], None
            data = dict(exif)
            for ifd in (ExifTags.IFD.Exif,):
                try:
                    data.update(exif.get_ifd(ifd))
                except Exception:
                    pass
            try:
                gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
            except Exception:
                gps = {}
    except Exception:
        return [], None

    names = {v: k for k, v in ExifTags.TAGS.items()}

    def get(name):
        value = data.get(names.get(name))
        if isinstance(value, bytes):
            value = value.decode("utf-8", "replace").strip("\0 ")
        return value

    def text(name):
        v = get(name)
        return str(v).strip() if v not in (None, "") else None

    rows = []
    make, model = text("Make") or "", text("Model") or ""
    if make or model:
        cam = model if model.lower().startswith(make.lower()) else f"{make} {model}".strip()
        rows.append(("Camera", cam))
    if text("LensModel"):
        rows.append(("Lens", text("LensModel")))
    taken = text("DateTimeOriginal") or text("DateTime")
    if taken:
        try:
            taken = datetime.strptime(taken, "%Y:%m:%d %H:%M:%S").strftime("%-d %B %Y, %H:%M")
        except ValueError:
            pass
        rows.append(("Taken", taken))
    exp = _rational(get("ExposureTime"))
    if exp:
        rows.append(("Exposure", f"1/{round(1 / exp)} s" if 0 < exp < 1 else f"{exp:g} s"))
    if _rational(get("FNumber")):
        rows.append(("Aperture", f"f/{_rational(get('FNumber')):.1f}"))
    iso = get("ISOSpeedRatings") or get("PhotographicSensitivity")
    if iso:
        rows.append(("ISO", str(iso[0] if isinstance(iso, tuple) else iso)))
    focal = _rational(get("FocalLength"))
    if focal:
        eq = get("FocalLengthIn35mmFilm")
        rows.append(("Focal length", f"{focal:g} mm" + (f" ({eq} mm full-frame equivalent)" if eq else "")))
    bias = _rational(get("ExposureBiasValue"))
    if bias:
        rows.append(("Exposure compensation", f"{bias:+.1f} EV"))
    flash = get("Flash")
    if isinstance(flash, int):
        rows.append(("Flash", "Fired" if flash & 1 else "Didn’t fire"))
    programs = {1: "Manual", 2: "Program", 3: "Aperture priority", 4: "Shutter priority",
                5: "Creative", 6: "Action", 7: "Portrait", 8: "Landscape"}
    if get("ExposureProgram") in programs:
        rows.append(("Mode", programs[get("ExposureProgram")]))
    metering = {1: "Average", 2: "Centre-weighted", 3: "Spot", 4: "Multi-spot", 5: "Pattern",
                6: "Partial"}
    if get("MeteringMode") in metering:
        rows.append(("Metering", metering[get("MeteringMode")]))
    if get("WhiteBalance") in (0, 1):
        rows.append(("White balance", "Auto" if get("WhiteBalance") == 0 else "Manual"))
    for label, tag in (("Description", "ImageDescription"), ("Artist", "Artist"),
                       ("Copyright", "Copyright"), ("Software", "Software")):
        if text(tag):
            rows.append((label, text(tag)))

    where = None
    try:
        def degrees(values, ref):
            d, m, sec = (float(x) for x in values)
            v = d + m / 60 + sec / 3600
            return -v if ref in ("S", "W") else v
        if gps.get(2) and gps.get(4):
            lat, lon = degrees(gps[2], gps.get(1, "N")), degrees(gps[4], gps.get(3, "E"))
            where = (lat, lon)
            place = f"{abs(lat):.5f}° {'S' if lat < 0 else 'N'}, {abs(lon):.5f}° {'W' if lon < 0 else 'E'}"
            if gps.get(6) is not None:
                place += f", altitude {float(gps[6]):.0f} m"
            rows.append(("Location", place))
    except (TypeError, ValueError, ZeroDivisionError):
        where = None
    return rows, where


def _pil_details(path):
    """What Pillow can say about the file beyond the pixels: resolution (dpi),
    colour profile, frame count and length, bit depth."""
    out = {}
    if PILImage is None:
        return out
    try:
        with PILImage.open(path) as im:
            dpi = im.info.get("dpi")
            if dpi and dpi[0] and float(dpi[0]) > 1:
                out["dpi"] = round(float(dpi[0]))
            icc = im.info.get("icc_profile")
            if icc:
                try:
                    from io import BytesIO

                    from PIL import ImageCms
                    desc = ImageCms.getProfileDescription(ImageCms.ImageCmsProfile(BytesIO(icc)))
                    out["profile"] = desc.strip()
                except Exception:
                    out["profile"] = "Embedded"
            out["mode"] = im.mode
            frames = getattr(im, "n_frames", 1)
            if frames > 1 and im.format in ("GIF", "PNG", "WEBP"):
                total = 0
                for i in range(min(frames, 2000)):
                    im.seek(i)
                    total += im.info.get("duration") or 0
                out["frames"] = (frames, total / 1000)
            exif = im.getexif()
            if exif and exif.get(0x0112, 1) not in (1, None):
                out["orientation"] = exif.get(0x0112)
    except Exception:
        pass
    return out


_RATIOS = {(1, 1): "square", (3, 2): "classic 35 mm photo", (4, 3): "most phone and compact cameras",
           (16, 9): "widescreen", (5, 4): "large format", (21, 9): "ultrawide",
           (9, 16): "phone portrait", (2, 3): "portrait photo", (3, 4): "portrait"}
_ORIENTATION = {2: "Mirrored", 3: "Upside down", 4: "Upside down, mirrored", 5: "Turned, mirrored",
                6: "Turned 90° right", 7: "Turned, mirrored", 8: "Turned 90° left"}
_MODES = {"1": "Black and white", "L": "Greyscale", "LA": "Greyscale with transparency",
          "P": "Palette (indexed colour)", "RGB": "RGB", "RGBA": "RGB with transparency",
          "CMYK": "CMYK", "I;16": "Greyscale, 16 bits", "I;16B": "Greyscale, 16 bits",
          "I": "32-bit integer", "F": "32-bit float", "LAB": "Lab", "YCbCr": "YCbCr"}


class Histogram(Gtk.DrawingArea):
    """Red, green and blue levels of the picture, with brightness behind them."""

    def __init__(self, pixbuf):
        super().__init__(content_height=110, hexpand=True)
        self.add_css_class("histogram")
        self.levels = self._levels(pixbuf)
        self.set_draw_func(self._draw)

    @staticmethod
    def _levels(pb):
        if PILImage is None or pb is None:
            return None
        w, h = pb.get_width(), pb.get_height()
        scale = min(1.0, 400 / max(w, h))
        small = pb.scale_simple(max(1, round(w * scale)), max(1, round(h * scale)), 1)
        mode = "RGBA" if small.get_has_alpha() else "RGB"
        im = PILImage.frombytes(mode, (small.get_width(), small.get_height()),
                                small.get_pixels(), "raw", mode, small.get_rowstride())
        rgb = im.convert("RGB")
        hist = rgb.histogram()
        return [rgb.convert("L").histogram()] + [hist[i * 256:(i + 1) * 256] for i in range(3)]

    def _draw(self, _area, cr, w, h):
        if not self.levels:
            return
        top = max(max(c[1:255]) for c in self.levels) or 1    # ignore clipped ends when scaling
        colours = [(1, 1, 1, 0.16), (0.95, 0.3, 0.3, 0.55), (0.35, 0.85, 0.4, 0.55),
                   (0.35, 0.55, 1.0, 0.55)]
        for counts, colour in zip(self.levels, colours):
            cr.set_source_rgba(*colour)
            cr.move_to(0, h)
            for i, c in enumerate(counts):
                cr.line_to(i / 255 * w, h - min(1.0, c / top) * h)
            cr.line_to(w, h)
            cr.close_path()
            cr.fill()


class PropertiesWindow(Gtk.Window):
    """A summary with a thumbnail, then tabs: Image (pixels, colour,
    histogram), Camera (when the photo has camera details) and File."""

    def __init__(self, parent, image, page="image", pixbuf=None, starred=False, views=0):
        super().__init__(
            transient_for=parent, modal=True, title="Properties",
            default_width=560, default_height=680,
        )
        self.add_css_class("dahlia-dialog")
        _close_on_escape(self)
        self.parent_window = parent
        path = image.path
        pb = pixbuf or image.pixbuf
        details = _pil_details(path)
        camera, where = _exif_rows(path)
        self.copy_rows = []
        try:
            st = os.stat(path)
        except OSError:
            st = None

        stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vexpand=True)
        header = Gtk.HeaderBar()
        header.set_title_widget(Gtk.StackSwitcher(stack=stack))
        copy_all = Gtk.Button(icon_name="edit-copy-symbolic", tooltip_text="Copy all details")
        copy_all.connect("clicked", self._copy_all)
        header.pack_start(copy_all)
        self.set_titlebar(header)

        # ---- summary: thumbnail, name, one line of the essentials
        summary = Gtk.Box(spacing=16, margin_top=16, margin_bottom=12, margin_start=20,
                          margin_end=20)
        if pb is not None:
            thumb = Gtk.Picture.new_for_paintable(Gdk.Texture.new_for_pixbuf(_thumb(pb, 112)))
            thumb.set_can_shrink(False)
            thumb.add_css_class("properties-thumb")
            thumb.set_valign(Gtk.Align.CENTER)
            summary.append(thumb)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER,
                        hexpand=True)
        name = Gtk.Label(label=os.path.basename(path), xalign=0, wrap=True, wrap_mode=2)
        name.add_css_class("title-3")
        texts.append(name)
        bits = [f"{image.width} × {image.height}"]
        if st is not None:
            bits.append(GLib.format_size(st.st_size))
        bits.append(image.format_description.split(" — ")[0] if image.format_description
                    else image.format_name.upper())
        line = Gtk.Label(label="  ·  ".join(bits), xalign=0, wrap=True)
        line.add_css_class("dim-label")
        texts.append(line)
        if starred:
            star = Gtk.Label(label="★ Starred", xalign=0)
            star.add_css_class("starred-note")
            texts.append(star)
        summary.append(texts)

        # ---- Image
        rows = [("Dimensions", f"{image.width} × {image.height} pixels"),
                ("Megapixels", f"{image.width * image.height / 1e6:.1f} MP")]
        if image.width and image.height:
            r = Fraction(image.width, image.height).limit_denominator(32)
            nick = _RATIOS.get((r.numerator, r.denominator))
            rows.append(("Aspect ratio", f"{r.numerator}:{r.denominator}"
                         + (f" ({nick})" if nick else "")))
            dpi = details.get("dpi")
            at = dpi or 300
            wi, hi = image.width / at, image.height / at
            rows.append(("Print size", f"{wi:.1f} × {hi:.1f} in  ({wi * 2.54:.1f} × "
                         f"{hi * 2.54:.1f} cm) at {at} dpi"
                         + ("" if dpi else ", good print quality")))
        rows.append(("Format", image.format_description or image.format_name.upper()))
        if image.mime_types:
            rows.append(("MIME type", image.mime_types[0]))
        if details.get("mode"):
            rows.append(("Colour", _MODES.get(details["mode"], details["mode"])))
        elif pb is not None:
            rows.append(("Colour", f"{pb.get_n_channels()} channels, "
                                    f"{pb.get_bits_per_sample()} bits each"))
        if details.get("profile"):
            rows.append(("Colour profile", details["profile"]))
        if pb is not None:
            rows.append(("Transparency", "Yes" if pb.get_has_alpha() else "No"))
        if details.get("frames"):
            count, secs = details["frames"]
            rows.append(("Animation", f"{count} frames, {secs:.1f} s per loop"))
        elif image.animation is not None:
            rows.append(("Animation", "Yes"))
        if details.get("orientation") in _ORIENTATION:
            rows.append(("Orientation", _ORIENTATION[details["orientation"]]
                         + " (as the camera saved it; shown upright)"))
        if image.scalable:
            rows.append(("Vector", "Yes, drawn sharp at any size"))
        if image.decoder and image.decoder != "GdkPixbuf":
            rows.append(("Read with", image.decoder))
        image_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        image_page.append(self._grid(rows))
        hist = Histogram(pb)
        if hist.levels:
            label = Gtk.Label(label="Levels", xalign=0, margin_start=22)
            label.add_css_class("heading")
            hist.set_margin_start(22)
            hist.set_margin_end(22)
            hist.set_margin_bottom(18)
            hist.set_margin_top(6)
            image_page.append(label)
            image_page.append(hist)
        stack.add_titled(self._scroll(image_page), "image", "Image")
        self.copy_rows += rows

        # ---- Camera
        if camera:
            cam_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            cam_page.append(self._grid(camera))
            if where:
                lat, lon = where
                url = f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=15/{lat:.6f}/{lon:.6f}"
                button = Gtk.Button(label="Show on a Map", halign=Gtk.Align.END,
                                    margin_end=22, margin_bottom=18)
                button.connect("clicked", lambda *_: Gtk.UriLauncher.new(url).launch(self, None, None))
                cam_page.append(button)
            stack.add_titled(self._scroll(cam_page), "camera", "Camera")
            self.copy_rows += [None] + camera

        # ---- File
        frows = [("Name", os.path.basename(path)), ("Folder", os.path.dirname(path))]
        ctype, _ = Gio.content_type_guess(path, None)
        if ctype:
            frows.append(("Type", Gio.content_type_get_description(ctype)))
        if st is not None:
            frows.append(("Size", f"{GLib.format_size(st.st_size)} ({st.st_size:,} bytes)"))
            try:
                info = Gio.File.new_for_path(path).query_info("time::created", 0, None)
                created = info.get_attribute_uint64("time::created")
                if created:
                    frows.append(("Created", _fmt_time(created)))
            except GLib.Error:
                pass
            frows.append(("Modified", _fmt_time(st.st_mtime)))
            frows.append(("Last opened", _fmt_time(st.st_atime)))
            try:
                owner = pwd.getpwuid(st.st_uid).pw_name
            except KeyError:
                owner = str(st.st_uid)
            frows.append(("Owner", owner))
            frows.append(("Permissions", stat.filemode(st.st_mode)
                          + ("" if os.access(path, os.W_OK) else "  (read-only for you)")))
        frows.append(("Starred", "Yes" if starred else "No"))
        if views:
            frows.append(("Viewed", f"{views} time{'s' if views != 1 else ''} in {APP_NAME}"))
        files_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        files_page.append(self._grid(frows))
        self.copy_rows += [None] + frows

        # SHA-256 on request: reading a big file takes a moment
        self.sum_label = Gtk.Label(label="", xalign=0, selectable=True, wrap=True, wrap_mode=2,
                                   margin_start=22, margin_end=22)
        self.sum_label.add_css_class("monospace")
        self.sum_label.add_css_class("caption")
        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END, margin_end=22, margin_bottom=18,
                          margin_top=6)
        checksum = Gtk.Button(label="SHA-256 Checksum")
        checksum.connect("clicked", lambda b: self._checksum(b, path))
        folder = Gtk.Button(label="Show in Folder")
        folder.connect("clicked", lambda *_: parent.activate_action("win.show-in-folder"))
        buttons.append(checksum)
        buttons.append(folder)
        files_page.append(self.sum_label)
        files_page.append(buttons)
        stack.add_titled(self._scroll(files_page), "file", "File")

        layout = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        layout.append(summary)
        layout.append(Gtk.Separator())
        layout.append(stack)
        stack.set_visible_child_name(page if stack.get_child_by_name(page) else "image")
        self.set_child(layout)
        # don't start with the first value selected
        self.connect("map", lambda *_: GLib.idle_add(lambda: self.set_focus(None) and False))

    def _checksum(self, button, path):
        button.set_sensitive(False)
        self.sum_label.set_label("Working it out…")

        def work():
            import hashlib
            h = hashlib.sha256()
            try:
                with open(path, "rb") as fh:
                    for block in iter(lambda: fh.read(1 << 20), b""):
                        h.update(block)
                result = h.hexdigest()
            except OSError as e:
                result = f"Couldn’t read the file: {e.strerror or e}"
            GLib.idle_add(lambda: self.sum_label.set_label(f"SHA-256  {result}") and False)

        import threading
        threading.Thread(target=work, daemon=True).start()

    def _copy_all(self, *_):
        name = self.get_title()
        lines = [name] if name else []
        for row in self.copy_rows:
            lines.append("" if row is None else f"{row[0]}: {row[1]}")
        text = "\n".join(lines).strip()
        self.get_clipboard().set_content(Gdk.ContentProvider.new_for_value(text))
        if hasattr(self.parent_window, "show_toast"):
            self.parent_window.show_toast("Details copied")

    @staticmethod
    def _scroll(child):
        scroller = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.set_child(child)
        return scroller

    @staticmethod
    def _grid(rows):
        grid = Gtk.Grid(column_spacing=18, row_spacing=10, margin_top=18,
                        margin_bottom=12, margin_start=22, margin_end=22)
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
        return grid


def _thumb(pb, edge):
    w, h = pb.get_width(), pb.get_height()
    scale = min(edge / w, edge / h, 1.0)
    return pb.scale_simple(max(1, round(w * scale)), max(1, round(h * scale)), 2)


class RenameWindow(Gtk.Window):
    """A small box to rename the image. RENAME(new_name) does the work and
    returns an error message, or None when it worked (the box then closes)."""

    def __init__(self, parent, path, rename):
        super().__init__(transient_for=parent, modal=True, title="Rename",
                         default_width=440, resizable=False)
        self.add_css_class("dahlia-dialog")
        _close_on_escape(self)
        self._rename = rename
        self._old = os.path.basename(path)
        self._old_ext = os.path.splitext(self._old)[1].lower()

        header = Gtk.HeaderBar(show_title_buttons=False)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.close())
        self.ok = Gtk.Button(label="Rename")
        self.ok.add_css_class("suggested-action")
        self.ok.connect("clicked", self._on_ok)
        header.pack_start(cancel)
        header.pack_end(self.ok)
        self.set_titlebar(header)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=18,
                      margin_bottom=18, margin_start=18, margin_end=18)
        self.entry = Gtk.Entry(text=self._old, activates_default=True)
        self.entry.connect("changed", self._on_changed)
        self.entry.connect("activate", self._on_ok)
        self.note = Gtk.Label(xalign=0, wrap=True)
        self.note.add_css_class("caption")
        box.append(self.entry)
        box.append(self.note)
        self.set_child(box)
        self.set_default_widget(self.ok)
        # the name selected without its extension, as Files does
        stem = len(os.path.splitext(self._old)[0])
        self.connect("map", lambda *_: GLib.idle_add(self._select, stem))
        self._on_changed(self.entry)

    def _select(self, stem):
        self.entry.grab_focus()
        self.entry.select_region(0, stem)
        return False

    def _on_changed(self, entry):
        name = entry.get_text().strip()
        problem = None
        if not name:
            problem = "Type a name."
        elif "/" in name or name in (".", ".."):
            problem = "A name can’t contain “/”."
        self.ok.set_sensitive(problem is None and name != self._old)
        self.note.remove_css_class("error")
        if problem:
            self.note.set_label(problem)
            self.note.add_css_class("error")
        elif os.path.splitext(name)[1].lower() != self._old_ext:
            self.note.set_label("Changing the extension doesn’t convert the picture. "
                                "Use Convert To in the right-click menu for that.")
        else:
            self.note.set_label("")

    def _on_ok(self, *_):
        if not self.ok.get_sensitive():
            return
        error = self._rename(self.entry.get_text().strip())
        if error:
            self.note.set_label(error)
            self.note.add_css_class("error")
        else:
            self.close()


class CategoryNameWindow(Gtk.Window):
    """A small box to name a category. DONE(name) does the work and returns
    why not (shown under the box), or None when it worked."""

    def __init__(self, parent, done, name="", title="New Category", ok_label="Add"):
        super().__init__(transient_for=parent, modal=True, title=title,
                         default_width=380, resizable=False)
        self.add_css_class("dahlia-dialog")
        _close_on_escape(self)
        self._done = done
        header = Gtk.HeaderBar(show_title_buttons=False)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.close())
        self.ok = Gtk.Button(label=ok_label)
        self.ok.add_css_class("suggested-action")
        self.ok.connect("clicked", self._on_ok)
        header.pack_start(cancel)
        header.pack_end(self.ok)
        self.set_titlebar(header)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=18,
                      margin_bottom=18, margin_start=18, margin_end=18)
        self.entry = Gtk.Entry(text=name, placeholder_text="Memes, Family, Holidays…",
                               activates_default=True)
        self.entry.connect("changed", lambda e: self.ok.set_sensitive(bool(e.get_text().strip())))
        self.entry.connect("activate", self._on_ok)
        self.note = Gtk.Label(xalign=0, wrap=True)
        self.note.add_css_class("caption")
        box.append(self.entry)
        box.append(self.note)
        self.set_child(box)
        self.set_default_widget(self.ok)
        self.ok.set_sensitive(bool(name.strip()))
        self.connect("map", lambda *_: GLib.idle_add(lambda: self.entry.grab_focus() and False))

    def _on_ok(self, *_):
        if not self.ok.get_sensitive():
            return
        why = self._done(self.entry.get_text())
        if why:
            self.note.set_label(why)
            self.note.add_css_class("error")
        else:
            self.close()


class PinWindow(Gtk.Window):
    """A plain PIN box. With CHOOSE it asks twice for a new PIN. DONE(pin)
    returns why not (shown under the box), or None when it worked."""

    def __init__(self, parent, done, choose=False):
        super().__init__(transient_for=parent, modal=True,
                         title="Choose a PIN" if choose else "Enter PIN",
                         default_width=300, resizable=False)
        self.add_css_class("dahlia-dialog")
        _close_on_escape(self)
        self._done, self._choose, self._first = done, choose, None
        header = Gtk.HeaderBar(show_title_buttons=False)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.close())
        self.ok = Gtk.Button(label="OK")
        self.ok.add_css_class("suggested-action")
        self.ok.connect("clicked", self._on_ok)
        header.pack_start(cancel)
        header.pack_end(self.ok)
        self.set_titlebar(header)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=18,
                      margin_bottom=18, margin_start=18, margin_end=18)
        self.entry = Gtk.PasswordEntry(activates_default=True)
        self.entry.set_property("placeholder-text", "4 or more digits" if choose else "PIN")
        self.entry.connect("changed", lambda *_: self._valid())
        self.entry.connect("activate", self._on_ok)
        self.note = Gtk.Label(xalign=0, wrap=True)
        self.note.add_css_class("caption")
        box.append(self.entry)
        box.append(self.note)
        self.set_child(box)
        self.set_default_widget(self.ok)
        self.ok.set_sensitive(False)
        self.connect("map", lambda *_: GLib.idle_add(lambda: self.entry.grab_focus() and False))

    def _valid(self):
        text = self.entry.get_text()
        ok = text.isdigit() and (len(text) >= 4 or not self._choose)
        self.ok.set_sensitive(ok)
        return ok

    def _say(self, text, error=True):
        self.note.set_label(text)
        (self.note.add_css_class if error else self.note.remove_css_class)("error")

    def _on_ok(self, *_):
        if not self._valid():
            return
        pin = self.entry.get_text()
        self.entry.set_text("")
        if self._choose and self._first is None:
            self._first = pin
            self.set_title("Once more")
            self._say("Type the same PIN again", error=False)
            return
        if self._choose and pin != self._first:
            self._first = None
            self.set_title("Choose a PIN")
            self._say("Those weren’t the same. Start again")
            return
        why = self._done(pin)
        if why:
            self._say(why)
        else:
            self.close()


# Keys that can't be changed: (keys, what they do). GTK accelerator syntax;
# "mouse:" entries are plain text.
FIXED_KEYS = [
    ("Mouse", [
        ("mouse:Wheel", "Zoom in and out at the pointer"),
        ("mouse:Drag", "Move around a zoomed image"),
        ("mouse:Double-click", "Fullscreen on / off"),
        ("mouse:Right-click", "The image’s menu"),
        ("mouse:Back / Forward", "Previous / next image"),
    ]),
    ("Always", [
        ("Escape", "Leave a slideshow or fullscreen; otherwise close the window"),
        ("F10", "The menus"),
    ]),
    ("In the Explorer", [
        ("Up Down", "Move through the folder; each picture shows as you go"),
        ("Return", "Open a folder, or show a picture"),
        ("BackSpace <Alt>Up", "The enclosing folder"),
        ("<Alt>Left <Alt>Right", "Back / forward"),
        ("mouse:Type", "Filter the folder by name"),
        ("Escape", "Clear the filter, then close the Explorer"),
    ]),
]


class KeyCapture(Gtk.Window):
    """Press the new key for a command. Esc cancels; a key another command
    has is only taken from it when you say so."""

    def __init__(self, parent, shortcuts, action, replacing=None):
        super().__init__(transient_for=parent, modal=True, title="Set Shortcut",
                         default_width=420, resizable=False)
        self.add_css_class("dahlia-settings")
        self.add_css_class("key-capture")
        self.shortcuts = shortcuts
        self.action = action
        self.replacing = replacing
        self.pending = None
        self.set_titlebar(Gtk.HeaderBar(show_title_buttons=False))

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin_top=22,
                      margin_bottom=20, margin_start=26, margin_end=26)
        title = Gtk.Label(xalign=0.5, wrap=True, justify=Gtk.Justification.CENTER)
        title.set_markup(f"Press the new key for <b>{GLib.markup_escape_text(LABEL(action))}</b>")
        box.append(title)
        self.preview = Gtk.ShortcutLabel(accelerator=replacing or "", halign=Gtk.Align.CENTER,
                                         disabled_text="…")
        self.preview.add_css_class("capture-preview")
        box.append(self.preview)
        self.note = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER,
                              label="Esc cancels")
        self.note.add_css_class("dim-label")
        box.append(self.note)
        buttons = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.close())
        self.take = Gtk.Button(label="Use It Here", visible=False)
        self.take.add_css_class("suggested-action")
        self.take.connect("clicked", lambda *_: self._apply(self.pending))
        buttons.append(cancel)
        buttons.append(self.take)
        box.append(buttons)
        self.set_child(box)

        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

    def _on_key(self, _ctrl, keyval, _code, state):
        name = Gdk.keyval_name(keyval)
        mods = state & Gtk.accelerator_get_default_mod_mask()
        if name == "Escape" and not mods:
            self.close()
            return True
        if name in ("Return", "KP_Enter") and not mods and self.pending:
            self._apply(self.pending)
            return True
        accel = SHORTCUTS.normalize(keyval, state)
        if accel is None:
            return True                   # a modifier on its own: wait for the key
        self.preview.set_accelerator(accel)
        reserved = SHORTCUTS.RESERVED.get(name) if not mods & SHORTCUTS.COMMAND_MODS else None
        if reserved:
            self._say(f"{SHORTCUTS.label(accel)} {reserved}. Try another key.", error=True)
            return True
        owner = self.shortcuts.owner(accel, besides=self.action)
        if owner:
            self.pending = accel
            self._say(f"{SHORTCUTS.label(accel)} is used for “{LABEL(owner)}”. "
                      "Use it here instead, or press another key.", error=True)
            self.take.set_visible(True)
            return True
        self._apply(accel)
        return True

    def _say(self, text, error=False):
        self.note.set_label(text)
        if error:
            self.note.add_css_class("warning")
        else:
            self.note.remove_css_class("warning")

    def _apply(self, accel):
        keys = self.shortcuts.get(self.action)
        if self.replacing in keys:
            keys[keys.index(self.replacing)] = accel
        elif accel not in keys:
            keys.append(accel)
        self.shortcuts.set(self.action, keys)
        self.close()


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
    supported = set(info.get_supported_types() or [])
    for mime in (m for m in DEFAULT_VIEWER_MIMES if m in supported):
        try:
            info.set_as_default_for_type(mime)
        except GLib.Error:
            pass
    return True


class SettingsWindow(Gtk.Window):
    """A few settings that matter, on short pages, plus every keyboard shortcut."""

    PAGES = [("viewing", "Viewing"), ("windows", "Windows & Files"),
             ("pinned", "Pinned & Recent"), ("categories", "Categories"), ("desktop", "Desktop"),
             ("fluidity", "Fluidity"), ("shortcuts", "Keyboard Shortcuts"), ("about", "About")]

    def __init__(self, parent, settings, recent, pins, page="viewing"):
        super().__init__(transient_for=parent, modal=True, title="Settings",
                         default_width=860, default_height=640)
        self.add_css_class("dahlia-settings")
        _close_on_escape(self)
        self.settings = settings
        self.recent = recent
        self.pins = pins
        self.shortcuts = getattr(parent, "shortcuts", None) or SHORTCUTS.Shortcuts(settings)
        self.categories = getattr(parent, "categories", None) or Categories()
        self.key_capture = None

        self.set_titlebar(Gtk.HeaderBar())
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, hexpand=True)
        builders = {"viewing": self._viewing_page, "windows": self._windows_page,
                    "pinned": self._pinned_page, "categories": self._categories_page,
                    "desktop": self._desktop_page,
                    "shortcuts": self._shortcuts_page, "about": self._about_page,
                    "fluidity": self._fluidity_page}
        for name, title in self.PAGES:
            self.stack.add_titled(builders[name](), name, title)
        sidebar = Gtk.StackSidebar(stack=self.stack)
        sidebar.set_size_request(190, -1)
        layout = Gtk.Box()
        layout.append(sidebar)
        layout.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        layout.append(self.stack)
        self.set_child(layout)
        self.show_page(page)

        recent.connect(self._update_recent)
        pins.connect(self._update_pins)
        self.categories.connect(self._fill_categories)
        settings.connect(self._on_setting)
        self.connect("close-request", self._on_close)
        self.connect("map", lambda *_: GLib.idle_add(lambda: self.set_focus(None) and False))

    def show_page(self, name):
        if name == "general":
            name = "viewing"
        self.stack.set_visible_child_name(name)

    def _on_close(self, *_):
        self.recent.disconnect(self._update_recent)
        self.pins.disconnect(self._update_pins)
        self.categories.disconnect(self._fill_categories)
        self.settings.disconnect(self._on_setting)
        self.shortcuts.disconnect(self._fill_shortcuts)
        return False

    # -------------------------------------------------------------- pages

    def _page(self, *widgets):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                       margin_top=12, margin_bottom=18, margin_start=24, margin_end=24)
        for w in widgets:
            page.append(w)
        scroller = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.set_child(page)
        return scroller

    def _viewing_page(self):
        tip = Gtk.Label(
            label="Move the mouse to show the menus and controls; they fade away when you stop. "
                  "Double-click the picture for fullscreen, ← → move through the folder, "
                  "and S pins the image as Important.",
            wrap=True, xalign=0, margin_top=8)
        tip.add_css_class("tip")
        return self._page(
            tip,
            self._heading("Viewing"),
            self._list(
                self._row("Hide the controls after", "Seconds without moving the mouse.",
                          self._spin("hide_after_seconds", "s")),
                self._row("Order images by", "How ← → move through a folder.",
                          self._dropdown("order", [("name", "Name"),
                                                   ("newest", "Newest first"),
                                                   ("oldest", "Oldest first")])),
                self._row("Loop around", "After the last image in a folder, carry on from the first.",
                          self._switch("loop")),
            ),
            self._heading("Slideshow"),
            self._list(
                self._row("Seconds per image", "F5 starts a slideshow; Esc stops it.",
                          self._spin("slideshow_seconds", "s")),
            ),
        )

    def _windows_page(self):
        return self._page(
            self._heading("Windows"),
            self._list(
                self._row("Open each image in its own window",
                          "On: every image you open from Files or the terminal gets a new "
                          "window, so you can have several open at once. "
                          "Off: one window is reused.",
                          self._switch("multiple_windows")),
                self._row("New window", "File ▸ New Window (Ctrl+N) always opens another "
                          "window on the current image, whichever way this is set.",
                          Gtk.ShortcutLabel(accelerator="<Ctrl>n")),
            ),
            self._heading("Files"),
            self._list(
                self._row("Ask before moving to the Trash",
                          "Delete moves an image to the Trash. You can restore it from the "
                          "Trash in Files.",
                          self._switch("confirm_trash")),
            ),
        )

    def _pinned_page(self):
        self.pins_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.recent_label = Gtk.Label(xalign=0)
        self.recent_label.add_css_class("dim-label")
        self.clear_button = Gtk.Button(label="Clear")
        self.clear_button.connect("clicked", lambda *_: self.recent.clear())
        send = Gtk.Button(label="Send to Phone…", valign=Gtk.Align.CENTER)
        send.connect("clicked", lambda *_: Gio.Application.get_default().send_to_phone(self))
        self.phone_status = Gtk.Label(xalign=0, wrap=True)
        self.phone_status.add_css_class("dim-label")
        self.phone_status.add_css_class("caption")
        self.phone_status_row = self._row_widget(self.phone_status, Gtk.Box())
        self.phone_status_row.set_visible(False)
        page = self._page(
            self._heading("Pinned as Important"),
            self.pins_box,
            self._heading("On your phone"),
            self._list(
                self._row("Send starred images and categories to your phone",
                          "Copies your stars into a folder named Dahlia Starred, and each "
                          "category into its own (Dahlia Memes…): pick your phone if it's "
                          "plugged in by USB, or a folder you sync or copy to it. Dahlia on the "
                          "phone stars and files them for you. Send again to bring it up to "
                          "date; what you've unstarred or taken out goes. Categories ▸ the "
                          "phone switch keeps one off the phone.",
                          send),
                self.phone_status_row,
            ),
            self._heading("Recent images"),
            self._list(
                self._row("Remember the images I view",
                          "Shown under File ▸ Open Recent and in the top bar, most viewed "
                          "first. Kept only on this computer.",
                          self._switch("remember_recent")),
                self._row("How many to remember",
                          "Most viewed keeps this many images; the least viewed are dropped "
                          "first. The menus show the top of the list.",
                          self._dropdown("recent_limit", [(n, f"{n} images")
                                                          for n in (10, 25, 50, 100, 200)])),
                self._row_widget(self.recent_label, self.clear_button),
            ),
        )
        self._update_pins()
        self._update_recent()
        return page

    def _desktop_page(self):
        self.topbar_label = Gtk.Label(xalign=0, wrap=True)
        self.topbar_label.add_css_class("dim-label")
        self.topbar_label.add_css_class("caption")
        self.topbar_switch = Gtk.Switch()
        self.topbar_switch.connect("notify::active", self._on_topbar_toggled)
        topbar_texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2,
                               valign=Gtk.Align.CENTER)
        topbar_texts.append(Gtk.Label(label=f"Show {APP_NAME} in the top bar", xalign=0))
        topbar_texts.append(self.topbar_label)

        self.default_label = Gtk.Label(xalign=0, wrap=True, hexpand=True)
        self.default_button = Gtk.Button(label=f"Make {APP_NAME} the default")
        self.default_button.connect("clicked", self._on_make_default)

        where = os.path.join(GLib.get_user_config_dir(), "dahlia").replace(GLib.get_home_dir(), "~", 1)
        foot = Gtk.Label(label=f"Settings are saved straight away, in {where}.", xalign=0,
                         margin_top=12)
        foot.add_css_class("dim-label")
        foot.add_css_class("caption")
        page = self._page(
            self._heading("Top bar"),
            self._list(self._row_widget(topbar_texts, self.topbar_switch)),
            self._heading("Default app"),
            self._list(self._row_widget(self.default_label, self.default_button)),
            self._heading("App icon"),
            self._icon_picker(),
            foot,
        )
        self._update_topbar()
        self._update_default()
        return page

    def _icon_picker(self):
        """The icon's colours, as a row of dahlias: the one you click is the
        icon in the menus, the dash and the window list, straight away."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.add_css_class("icon-picker")
        row = Gtk.Box(spacing=10, homogeneous=True)
        self.icon_buttons = {}
        group = None
        for style, (name, *_tables) in icons.STYLES.items():
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                            margin_top=8, margin_bottom=8)
            picture = Gtk.Image(pixel_size=72)
            picture.set_from_paintable(Gdk.Texture.new_for_pixbuf(icons.pixbuf(style, 144)))
            inner.append(picture)
            label = Gtk.Label(label=name, wrap=True, justify=Gtk.Justification.CENTER,
                              max_width_chars=12)
            label.add_css_class("caption")
            inner.append(label)
            button = Gtk.ToggleButton(child=inner, tooltip_text=name, group=group)
            button.add_css_class("flat")
            button.add_css_class("icon-choice")
            group = group or button
            button.set_active(self.settings["app_icon"] == style)
            button.connect("toggled", self._on_icon_chosen, style)
            self.icon_buttons[style] = button
            row.append(button)
        box.append(row)
        note = Gtk.Label(label="White with a gold centre suits a dark desktop. The icon changes "
                               "in the menus, the dash and the window list at once; "
                               "reinstalling keeps your choice.",
                         xalign=0, wrap=True)
        note.add_css_class("dim-label")
        note.add_css_class("caption")
        box.append(note)
        return box

    def _on_icon_chosen(self, button, style):
        if not button.get_active() or self.settings["app_icon"] == style:
            return
        self.settings["app_icon"] = style
        try:
            icons.apply(style)
        except Exception as e:  # noqa: BLE001  the choice is saved; say why it didn't show
            print(f"dahlia: couldn't install the icon: {e}", file=sys.stderr)

    # ------------------------------------------------------------ helpers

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

    def _dropdown(self, key, choices):
        values = [v for v, _label in choices]
        dropdown = Gtk.DropDown.new_from_strings([label for _v, label in choices])
        dropdown.set_selected(values.index(self.settings[key]))
        dropdown.connect("notify::selected",
                         lambda d, _p: self.settings.__setitem__(key, values[d.get_selected()]))
        return dropdown

    # ------------------------------------------------------------ updates

    # ---------------------------------------------------------- categories

    def _categories_page(self):
        tip = Gtk.Label(
            label="Sort your pictures into groups of your own. Ctrl+1 to Ctrl+9 put the picture "
                  "in (or take it out of) the first nine; every category is also under "
                  "Image ▸ Categories and in the right-click menu. Go ▸ Categories looks "
                  "through one. A picture can be in several.",
            wrap=True, xalign=0, margin_top=8)
        tip.add_css_class("tip")
        self.categories_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        add = Gtk.Button(label="New Category…", halign=Gtk.Align.START, margin_top=10)
        add.connect("clicked", lambda *_: CategoryNameWindow(
            self, self.categories.add_category).present())
        page = self._page(tip, self._heading("Your categories"), self.categories_box, add)
        self._fill_categories()
        return page

    def _fill_categories(self):
        box = self.categories_box
        while (child := box.get_first_child()) is not None:
            box.remove(child)
        names = self.categories.names()
        if not names:
            hint = Gtk.Label(label="No categories yet. Make one with New Category…",
                             xalign=0, wrap=True)
            hint.add_css_class("dim-label")
            box.append(self._list(self._row_widget(hint, Gtk.Box())))
            return
        box.append(self._list(*[self._category_row(n, name, len(names))
                                for n, name in enumerate(names, 1)]))

    def _category_row(self, n, name, total):
        cats = self.categories
        count = cats.count(name)
        key = SHORTCUTS.label(self.shortcuts.first(f"win.category-{n}")) if n <= 9 else ""
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        texts.append(Gtk.Label(label=name, xalign=0, ellipsize=Pango.EllipsizeMode.END))
        sub = Gtk.Label(label=f"{count} {'picture' if count == 1 else 'pictures'}"
                              + (f"  ·  {key}" if key else ""), xalign=0)
        sub.add_css_class("dim-label")
        sub.add_css_class("caption")
        texts.append(sub)
        home = GLib.get_home_dir()
        for folder in cats.folders(name):
            line = Gtk.Box(spacing=4)
            shown = "~" + folder[len(home):] if folder.startswith(home + os.sep) else folder
            line.append(Gtk.Image(icon_name="folder-symbolic"))
            label = Gtk.Label(label=shown, xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE,
                              max_width_chars=30, tooltip_text=folder)
            label.add_css_class("caption")
            line.append(label)
            unlink = Gtk.Button(icon_name="window-close-symbolic",
                                tooltip_text="Unlink this folder (the pictures stay)")
            unlink.add_css_class("flat")
            unlink.connect("clicked", lambda _b, f=folder: cats.set_linked(f, name, False))
            line.append(unlink)
            texts.append(line)

        controls = Gtk.Box(spacing=4, valign=Gtk.Align.CENTER)

        def button(icon, tip, fn, sensitive=True):
            b = Gtk.Button(icon_name=icon, tooltip_text=tip, sensitive=sensitive,
                           valign=Gtk.Align.CENTER)
            b.add_css_class("flat")
            b.connect("clicked", lambda *_: fn())
            controls.append(b)
            return b

        button("view-reveal-symbolic", "Look through them", lambda: self._show_category(name),
               count > 0)
        button("folder-new-symbolic", "Link a folder: its pictures, now and later",
               lambda: self._link_folder(name))
        button("go-up-symbolic", "Move up", lambda: cats.move_category(name, -1), n > 1)
        button("go-down-symbolic", "Move down", lambda: cats.move_category(name, 1), n < total)
        button("document-edit-symbolic", "Rename", lambda: CategoryNameWindow(
            self, lambda new: cats.rename_category(name, new), name=name,
            title="Rename Category", ok_label="Rename").present())
        phone_box = Gtk.Box(spacing=6, margin_start=8, valign=Gtk.Align.CENTER,
                            tooltip_text="Send this category to the phone too "
                                         "(Pinned & Recent ▸ Send to Phone)")
        phone_box.append(Gtk.Image(icon_name="phone-symbolic"))
        switch = Gtk.Switch(active=cats.on_phone(name), valign=Gtk.Align.CENTER)
        switch.connect("notify::active", lambda sw, _p: cats.set_on_phone(name, sw.get_active()))
        phone_box.append(switch)
        controls.append(phone_box)
        remove = button("user-trash-symbolic", "Remove the category (the pictures stay)",
                        lambda: self._remove_category(name, count))
        remove.set_margin_start(8)
        return self._row_widget(texts, controls)

    def _link_folder(self, name):
        dialog = Gtk.FileDialog(title=f"Link a folder to {name}")

        def chosen(d, res):
            try:
                folder = d.select_folder_finish(res).get_path()
            except GLib.Error:
                return                        # cancelled
            if folder:
                self.categories.set_linked(folder, name, True)

        dialog.select_folder(self, None, chosen)

    def _show_category(self, name):
        win = self.get_transient_for()
        if win is not None and hasattr(win, "show_category"):
            win.show_category(name)
            win.present()

    def _remove_category(self, name, count):
        if count == 0:
            self.categories.remove_category(name)
            return
        dialog = Gtk.AlertDialog(
            message=f"Remove the category {name}?",
            detail=f"The {count} {'picture' if count == 1 else 'pictures'} in it stay where "
                   "they are; only the category goes.",
            buttons=["Cancel", "Remove"], cancel_button=0, default_button=0)

        def answered(d, res):
            try:
                if d.choose_finish(res) == 1:
                    self.categories.remove_category(name)
            except GLib.Error:
                pass

        dialog.choose(self, None, answered)

    def set_phone_status(self, text):
        self.phone_status.set_label(text)
        self.phone_status_row.set_visible(bool(text))

    def _update_pins(self):
        box = self.pins_box
        while (child := box.get_first_child()) is not None:
            box.remove(child)
        pinned = self.pins.list()
        if not pinned:
            hint = Gtk.Label(label="Nothing pinned yet. Press S, or click the ☆ next to the "
                                   "file name, to pin an image as Important. Pinned images "
                                   "are listed under File ▸ Open Pinned and in the top bar.",
                             xalign=0, wrap=True)
            hint.add_css_class("dim-label")
            box.append(self._list(self._row_widget(hint, Gtk.Box())))
            return
        rows = []
        for path in pinned[:12]:
            texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            name = Gtk.Label(label=os.path.basename(path), xalign=0,
                             ellipsize=Pango.EllipsizeMode.MIDDLE)
            folder = Gtk.Label(label=os.path.dirname(path).replace(GLib.get_home_dir(), "~", 1),
                               xalign=0, ellipsize=Pango.EllipsizeMode.START)
            folder.add_css_class("dim-label")
            folder.add_css_class("caption")
            texts.append(name)
            texts.append(folder)
            unpin = Gtk.Button(icon_name="starred-symbolic", tooltip_text="Unpin")
            unpin.add_css_class("flat")
            unpin.add_css_class("pin-star")
            unpin.add_css_class("pinned")
            unpin.connect("clicked", lambda _b, p=path: self.pins.set(p, False))
            rows.append(self._row_widget(texts, unpin))
        if len(pinned) > 12:
            more = Gtk.Label(label=f"…and {len(pinned) - 12} more (File ▸ Open Pinned)", xalign=0)
            more.add_css_class("dim-label")
            rows.append(self._row_widget(more, Gtk.Box()))
        box.append(self._list(*rows))

    def _update_recent(self):
        n = len(self.recent)
        self.recent_label.set_label("No images remembered yet." if n == 0 else
                                    f"{n} image{'s' if n != 1 else ''} remembered.")
        self.clear_button.set_sensitive(n > 0)

    # top bar (the GNOME Shell extension that install.sh or the .deb adds)

    @staticmethod
    def _shell_settings():
        source = Gio.SettingsSchemaSource.get_default()
        if source is None or source.lookup("org.gnome.shell", True) is None:
            return None
        return Gio.Settings.new("org.gnome.shell")

    def _update_topbar(self):
        shell = self._shell_settings()
        # your own copy (install.sh) or the whole computer's (the .deb)
        installed = any(os.path.isdir(os.path.join(d, "gnome-shell", "extensions", EXTENSION_UUID))
                        for d in [GLib.get_user_data_dir(), *GLib.get_system_data_dirs()])
        self._topbar_updating = True
        if shell is None:
            self.topbar_label.set_label("Needs the GNOME desktop.")
            self.topbar_switch.set_sensitive(False)
        elif not installed:
            self.topbar_label.set_label("Install it with ./install.sh, then log out and back in once.")
            self.topbar_switch.set_sensitive(False)
        else:
            self.topbar_label.set_label("A dahlia next to Activities, with your pinned and "
                                        "most-viewed images one click away.")
            self.topbar_switch.set_sensitive(True)
            self.topbar_switch.set_active(EXTENSION_UUID in shell.get_strv("enabled-extensions"))
        self._topbar_updating = False

    def _on_topbar_toggled(self, switch, _param):
        if getattr(self, "_topbar_updating", False):
            return
        shell = self._shell_settings()
        if shell is None:
            return
        enabled = [u for u in shell.get_strv("enabled-extensions") if u != EXTENSION_UUID]
        if switch.get_active():
            enabled.append(EXTENSION_UUID)
        shell.set_strv("enabled-extensions", enabled)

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

    # ------------------------------------------------------------ fluidity

    def _fluidity_page(self):
        from . import fluidity
        self._fl = fluidity
        self.fl_preview = fluidity.FluidityPreview()
        self.fl_preview.set_size_request(-1, 300)
        self.fl_name = Gtk.Label(xalign=0, margin_top=10)
        self.fl_name.add_css_class("heading")
        self.fl_desc = Gtk.Label(xalign=0, wrap=True)
        self.fl_desc.add_css_class("dim-label")
        intro = Gtk.Label(
            label="Fluidity sets your desktop gently in motion: water, ink, smoke, rain, "
                  "the northern lights, flowing lines, or your own wallpaper swirling like "
                  "ink in water. Every scene loops seamlessly. It runs on the graphics "
                  "card, at the frame rate you choose, and pauses whenever windows cover "
                  "the desktop.",
            wrap=True, xalign=0, margin_top=8)
        intro.add_css_class("tip")

        self.fl_switch = Gtk.Switch()
        self.fl_switch.set_active(self.settings["fluidity_enabled"])
        self.fl_switch.connect("notify::active", lambda sw, _p: self.settings.__setitem__(
            "fluidity_enabled", sw.get_active()))
        self.fl_status = Gtk.Label(xalign=0, wrap=True)
        self.fl_status.add_css_class("dim-label")
        self.fl_status.add_css_class("caption")
        status = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        status.append(Gtk.Label(label="Animate the desktop", xalign=0))
        status.append(self.fl_status)

        self.fl_scenes = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.fl_scenes.add_css_class("boxed-list")
        self.fl_scenes.connect("row-selected", self._on_scene_selected)
        self.fl_motion_row = self._row("How your wallpaper moves", None,
                                       self._dropdown("fluidity_motion",
                                                      [(m, label) for m, label, _d in fluidity.MOTIONS]))
        import_button = Gtk.Button(label="Add a Model…")
        import_button.connect("clicked", self._on_import_model)
        folder_button = Gtk.Button(icon_name="folder-open-symbolic",
                                   tooltip_text="Open your models folder")
        folder_button.connect("clicked", self._on_models_folder)
        studio_button = Gtk.Button(label="Fluidity Studio…")
        studio_button.connect("clicked", lambda *_: self.get_transient_for().get_application()
                              .open_studio())
        buttons = Gtk.Box(spacing=6, halign=Gtk.Align.END, margin_top=6)
        buttons.append(folder_button)
        buttons.append(import_button)
        buttons.append(studio_button)

        page = self._page(
            self.fl_preview, self.fl_name, self.fl_desc, intro,
            self._list(self._row_widget(status, self.fl_switch)),
            self._heading("Scene"),
            self.fl_scenes,
            self._list(self.fl_motion_row),
            buttons,
            self._heading("Motion and power"),
            self._list(
                self._row("Speed", None, self._dropdown("fluidity_speed", [
                    (0.5, "Slower"), (0.75, "Slow"), (1.0, "Normal"), (1.5, "Fast"),
                    (2.0, "Faster")])),
                self._row("Frame rate", "Lower is gentler on the graphics card and battery; "
                          "slow scenes look smooth even at 15.",
                          self._dropdown("fluidity_fps", [(15, "15 fps"), (24, "24 fps"),
                                                          (30, "30 fps"), (60, "60 fps")])),
                self._row("Detail", "Light draws fewer layers of fine detail: about half "
                          "the work for the graphics card.",
                          self._dropdown("fluidity_detail", [("standard", "Standard"),
                                                             ("light", "Light")])),
                self._row("Pause on battery", "Stand still when the computer is not plugged in.",
                          self._switch("fluidity_pause_battery")),
            ),
        )
        self._fill_scenes()
        self._update_fluidity()
        return page

    def _fill_scenes(self):
        fl = self._fl
        while (row := self.fl_scenes.get_first_child()) is not None:
            self.fl_scenes.remove(row)
        models, problems = fl.models()
        self._fl_models = {m["id"]: m for m in models}
        entries = [(fl.WALLPAPER, "Your wallpaper",
                    "Your current desktop picture, set gently moving.")]
        entries += [(m["id"], m["name"], m["description"]) for m in models]
        selected = None
        for model_id, name, desc in entries:
            texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=8,
                            margin_bottom=8, margin_start=12, margin_end=12)
            texts.append(Gtk.Label(label=name, xalign=0))
            sub = Gtk.Label(label=desc, xalign=0, wrap=True)
            sub.add_css_class("dim-label")
            sub.add_css_class("caption")
            texts.append(sub)
            row = Gtk.ListBoxRow(child=texts)
            row.model_id = model_id
            self.fl_scenes.append(row)
            if model_id == self.settings["fluidity_model"]:
                selected = row
        for path, why in problems:
            label = Gtk.Label(label=f"{os.path.basename(path)}: {why}", xalign=0, wrap=True,
                              margin_top=6, margin_bottom=6, margin_start=12, margin_end=12)
            label.add_css_class("error")
            row = Gtk.ListBoxRow(child=label, selectable=False, activatable=False)
            row.model_id = None
            self.fl_scenes.append(row)
        self.fl_scenes.select_row(selected or self.fl_scenes.get_row_at_index(0))

    def _on_scene_selected(self, _box, row):
        if row is not None and getattr(row, "model_id", None):
            self.settings["fluidity_model"] = row.model_id
            self._update_fluidity()

    def _current_scene(self):
        fl = self._fl
        model_id = self.settings["fluidity_model"]
        if model_id == fl.WALLPAPER:
            return fl.wallpaper_model(self.settings["fluidity_motion"])
        return self._fl_models.get(model_id) or next(iter(self._fl_models.values()), None)

    def _update_fluidity(self):
        if not hasattr(self, "fl_preview"):
            return
        model = self._current_scene()
        self.fl_motion_row.set_visible(self.settings["fluidity_model"] == self._fl.WALLPAPER)
        if model is not None:
            self.fl_name.set_label(model["name"])
            self.fl_desc.set_label(model["description"])
            if model.get("preset") in self._fl.IMAGE_PRESETS and not model.get("image"):
                self.fl_desc.set_label("There’s no picture to move: set a desktop wallpaper "
                                       "first (right-click a picture ▸ Set as Wallpaper).")
            self.fl_preview.set_model(model, self.settings["fluidity_speed"])
        self.fl_preview.fps = self.settings["fluidity_fps"]
        if self.fl_switch.get_active() != self.settings["fluidity_enabled"]:
            self.fl_switch.set_active(self.settings["fluidity_enabled"])
        shell = self._shell_settings()
        on = shell is not None and EXTENSION_UUID in shell.get_strv("enabled-extensions")
        if not on:
            self.fl_status.set_label("Fluidity is drawn by the top-bar extension: turn it on "
                                     "in the Desktop page first (then log out and in once).")
        elif self.settings["fluidity_enabled"]:
            self.fl_status.set_label("On: your desktop is moving. Also in the top-bar menu.")
        else:
            self.fl_status.set_label("Off. You can also switch it from the top-bar menu.")

    def _on_setting(self, key):
        if key.startswith("fluidity_"):
            self._update_fluidity()

    def _on_import_model(self, *_):
        filters = Gio.ListStore.new(Gtk.FileFilter)
        models = Gtk.FileFilter(name="Fluidity models")
        models.add_pattern("*.fluidity")
        filters.append(models)
        dialog = Gtk.FileDialog(title="Add a Fluidity Model", filters=filters)

        def done(d, res):
            try:
                f = d.open_finish(res)
            except GLib.Error:
                return
            if f and f.get_path():
                self.add_model(f.get_path())

        dialog.open(self, None, done)

    def add_model(self, path):
        """Copy a .fluidity file into your models and select it."""
        try:
            model = self._fl.import_model(path)
        except self._fl.ModelError as e:
            Gtk.AlertDialog(message="That model can’t be used", detail=str(e)).show(self)
            return
        self.settings["fluidity_model"] = model["id"]
        self._fill_scenes()
        self._update_fluidity()

    def _on_models_folder(self, *_):
        os.makedirs(self._fl.USER_MODELS, exist_ok=True)
        Gtk.FileLauncher.new(Gio.File.new_for_path(self._fl.USER_MODELS)).launch(self, None, None)

    # --------------------------------------------------------------- about

    def _about_page(self):
        import platform
        import shutil

        top = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin_top=18,
                      halign=Gtk.Align.CENTER)
        top.append(Gtk.Image(icon_name=APP_ID, pixel_size=96))
        title = Gtk.Label(label=APP_NAME, margin_top=6)
        title.add_css_class("title-1")
        top.append(title)
        version = Gtk.Label(label=f"Version {VERSION}")
        version.add_css_class("dim-label")
        top.append(version)
        tag = Gtk.Label(label="A minimalist image viewer: the picture first, everything else "
                              "out of the way.", wrap=True, justify=Gtk.Justification.CENTER,
                        margin_top=8, max_width_chars=50)
        top.append(tag)
        links = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER, margin_top=10)
        for label, url in (("Website and guide", f"{REPO_URL}#readme"),
                           ("Source code", REPO_URL),
                           ("Report a problem", f"{REPO_URL}/issues")):
            links.append(Gtk.LinkButton(uri=url, label=label))
        top.append(links)

        # what it is built with, and what this machine has for the extra formats
        try:
            from PIL import __version__ as pillow
        except Exception:
            pillow = None
        os_name = ""
        try:
            with open("/etc/os-release") as fh:
                os_name = next((ln.split("=", 1)[1].strip().strip('"') for ln in fh
                                if ln.startswith("PRETTY_NAME=")), "")
        except OSError:
            pass
        session = os.environ.get("XDG_SESSION_TYPE", "")
        gtk = f"{Gtk.get_major_version()}.{Gtk.get_minor_version()}.{Gtk.get_micro_version()}"
        built = [
            ("Language", f"Python {platform.python_version()}"),
            ("Interface", f"GTK {gtk} with PyGObject {gi.__version__}"),
            ("Image decoding", "GdkPixbuf, plus Dahlia’s own readers for Photoshop, GIMP and "
                               "design-app files"),
            ("Pillow", pillow or "not installed (sudo apt install python3-pil)"),
            ("Top bar", "a GNOME Shell extension (GJS)"),
            ("System", ", ".join(x for x in (os_name, session.upper() if session else "") if x)
             or "unknown"),
        ]
        tools = [
            ("ffmpeg", "ffmpeg", "JPEG XL, OpenEXR, HDR", "ffmpeg"),
            ("Poppler", "pdftoppm", "Illustrator, PDF", "poppler-utils"),
            ("Ghostscript", "gs", "EPS, PostScript", "ghostscript"),
            ("LibreOffice", "soffice", "CorelDRAW, Visio, Publisher, EMF", "libreoffice-draw"),
        ]
        tool_rows = []
        for name, exe, what, pkg in tools:
            found = shutil.which(exe) is not None
            tool_rows.append((name, (f"Installed: opens {what}" if found
                                     else f"Not installed: needed for {what} "
                                          f"(sudo apt install {pkg})")))

        home = GLib.get_home_dir()

        def tilde(path):
            return path.replace(home, "~", 1)

        places = [
            ("Settings", os.path.join(GLib.get_user_config_dir(), "dahlia")),
            ("Stars and history", os.path.join(GLib.get_user_state_dir(), "dahlia")),
            ("The app itself", os.path.dirname(PACKAGE_DIR)),
        ]
        self._about_text = "\n".join(
            [f"{APP_NAME} {VERSION} ({APP_ID})"] + [f"{k}: {v}" for k, v in built + tool_rows])

        def info_list(rows):
            return self._list(*[self._row(k, None, Gtk.Label(label=v, xalign=1, wrap=True,
                                                               max_width_chars=44,
                                                               selectable=True))
                                for k, v in rows])

        def open_button(path):
            button = Gtk.Button(icon_name="folder-open-symbolic", tooltip_text="Open in Files")
            button.add_css_class("flat")
            button.connect("clicked", lambda *_: Gtk.FileLauncher.new(
                Gio.File.new_for_path(path)).launch(self, None, None))
            button.set_sensitive(os.path.isdir(path))
            return button

        copy = Gtk.Button(label="Copy Version Details", halign=Gtk.Align.END, margin_top=12)
        copy.connect("clicked", self._copy_about)
        return self._page(
            top,
            self._heading("Built with"),
            info_list(built),
            self._heading("Extra formats on this computer"),
            info_list(tool_rows),
            self._heading("Where things are"),
            self._list(*[self._row(k, tilde(v), open_button(v)) for k, v in places]),
            copy,
        )

    def _copy_about(self, button):
        self.get_clipboard().set_content(Gdk.ContentProvider.new_for_value(self._about_text))
        button.set_label("Copied")
        GLib.timeout_add(1500, lambda: button.set_label("Copy Version Details") and False)

    # ----------------------------------------------------------- shortcuts

    def _shortcuts_page(self):
        """Every command and its keys: click a key to change it, × to take it
        away, + to add another; ↺ puts a command's keys back as they were."""
        intro = Gtk.Label(wrap=True, xalign=0, label=(
            "Click a key to change it, or + to give a command another key. Keys with "
            "Ctrl or Alt work everywhere in the window; plain keys work while you're "
            "looking at a picture."))
        intro.add_css_class("dim-label")
        self.shortcut_search = Gtk.SearchEntry(placeholder_text="Find a command or key",
                                               hexpand=True)
        self.shortcut_search.connect("search-changed", lambda *_: self._filter_shortcuts())
        self.reset_all = Gtk.Button(label="Reset All…")
        self.reset_all.connect("clicked", self._on_reset_all)
        tools = Gtk.Box(spacing=10, margin_top=6)
        tools.append(self.shortcut_search)
        tools.append(self.reset_all)

        self.shortcut_groups = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.shortcut_rows = []       # (row, heading, text to search)
        fixed = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for title, items in FIXED_KEYS:
            fixed.append(self._heading(title))
            fixed.append(self._list(*[self._fixed_key_row(keys, desc) for keys, desc in items]))
        fixed_title = Gtk.Label(label="Keys that stay the same", xalign=0, margin_top=26)
        fixed_title.add_css_class("title-4")

        page = self._page(intro, tools, self.shortcut_groups, fixed_title, fixed)
        page.add_css_class("shortcuts-page")
        self._fill_shortcuts()
        self.shortcuts.connect(self._fill_shortcuts)
        return page

    def _fill_shortcuts(self):
        box = self.shortcut_groups
        while (child := box.get_first_child()) is not None:
            box.remove(child)
        self.shortcut_rows = []
        for title, items in SHORTCUTS.COMMANDS:
            heading = self._heading(title)
            box.append(heading)
            listbox = self._list(*[self._command_row(action, label)
                                   for action, label, _keys in items])
            box.append(listbox)
            self.shortcut_rows.append((None, heading, listbox))
        self.reset_all.set_sensitive(bool(self.shortcuts.customized()))
        self._filter_shortcuts()

    def _command_row(self, action, label):
        keys = self.shortcuts.get(action)
        changed = not self.shortcuts.is_default(action)
        name = Gtk.Box(spacing=8, valign=Gtk.Align.CENTER)
        name.append(Gtk.Label(label=label, xalign=0))
        if changed:
            dot = Gtk.Label(label="changed")
            dot.add_css_class("changed-badge")
            name.append(dot)

        chips = Gtk.Box(spacing=6, halign=Gtk.Align.END)
        for key in keys:
            chips.append(self._key_chip(action, key))
        if not keys:
            none = Gtk.Label(label="No key")
            none.add_css_class("dim-label")
            chips.append(none)
        add = Gtk.Button(icon_name="list-add-symbolic", tooltip_text=f"Add a key for {label}")
        add.add_css_class("flat")
        add.add_css_class("key-add")
        add.connect("clicked", lambda *_: self._capture(action))
        chips.append(add)
        reset = Gtk.Button(icon_name="edit-undo-symbolic", tooltip_text="Back to the default keys",
                           opacity=1 if changed else 0, sensitive=changed)
        reset.add_css_class("flat")
        reset.connect("clicked", lambda *_: self.shortcuts.reset(action))
        chips.append(reset)

        row = self._row_widget(name, chips)
        row.search_text = " ".join([label, action] + [SHORTCUTS.label(k) for k in keys]).lower()
        row.action_name = action
        return row

    def _key_chip(self, action, key):
        """A key: click to change it, × to take it away."""
        chip = Gtk.Box()
        chip.add_css_class("key-chip")
        change = Gtk.Button(child=Gtk.ShortcutLabel(accelerator=key),
                            tooltip_text="Change this key")
        change.add_css_class("flat")
        change.connect("clicked", lambda *_: self._capture(action, key))
        chip.append(change)
        remove = Gtk.Button(icon_name="window-close-symbolic",
                            tooltip_text=f"Remove {SHORTCUTS.label(key)}")
        remove.add_css_class("flat")
        remove.add_css_class("key-remove")
        remove.connect("clicked", lambda *_: self.shortcuts.remove(action, key))
        chip.append(remove)
        return chip

    def _fixed_key_row(self, keys, desc):
        if keys.startswith("mouse:"):
            key_widget = Gtk.Label(label=keys[6:], xalign=0)
            key_widget.add_css_class("mouse-key")
        else:
            key_widget = Gtk.ShortcutLabel(accelerator=keys)
        return self._row_widget(Gtk.Label(label=desc, xalign=0, wrap=True), key_widget)

    def _filter_shortcuts(self):
        text = self.shortcut_search.get_text().strip().lower() if hasattr(
            self, "shortcut_search") else ""
        for _row, heading, listbox in self.shortcut_rows:
            shown = 0
            row = listbox.get_first_child()
            while row is not None:
                match = not text or text in getattr(row, "search_text", "")
                row.set_visible(match)
                shown += match
                row = row.get_next_sibling()
            heading.set_visible(shown > 0)
            listbox.set_visible(shown > 0)

    def _capture(self, action, replacing=None):
        win = KeyCapture(self, self.shortcuts, action, replacing)
        self.key_capture = win
        win.connect("close-request", lambda *_: setattr(self, "key_capture", None) or False)
        win.present()

    def _on_reset_all(self, button):
        dialog = Gtk.AlertDialog(message="Put every shortcut back?",
                                 detail="All the keys you changed go back to Dahlia's own.",
                                 buttons=["Cancel", "Reset All"], cancel_button=0,
                                 default_button=0)

        def done(d, res):
            try:
                if d.choose_finish(res) == 1:
                    self.shortcuts.reset()
            except GLib.Error:
                pass
        dialog.choose(self, None, done)
