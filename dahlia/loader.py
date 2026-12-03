"""Folder scanning and background image loading with a small cache.

Images are decoded on worker threads so the window never freezes, and the
neighbours of the current image are decoded ahead of time so Left / Right
feels instant.
"""

import os
import re
import subprocess
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib  # noqa: E402

from . import APP_NAME  # noqa: E402
from . import decoders  # noqa: E402
from .decoders import DecodeError  # noqa: E402

PIXBUF_EXTENSIONS = {ext.lower() for fmt in GdkPixbuf.Pixbuf.get_formats()
                     if not fmt.is_disabled() for ext in fmt.get_extensions()}
# Everything Dahlia can open (the Open dialog lists these) …
ALL_EXTENSIONS = PIXBUF_EXTENSIONS | decoders.extra_extensions()
# … and what ← → step through in a folder (PDFs there are documents, not pictures).
SUPPORTED_EXTENSIONS = tuple(sorted(ALL_EXTENSIONS - decoders.NOT_IN_FOLDER_VIEW,
                                    key=len, reverse=True))
WRITABLE_FORMATS = {
    fmt.get_name(): [e.lower() for e in fmt.get_extensions()]
    for fmt in GdkPixbuf.Pixbuf.get_formats()
    if fmt.is_writable()
}
MIME_TYPES = sorted(
    {m for fmt in GdkPixbuf.Pixbuf.get_formats() for m in fmt.get_mime_types()}
)


def is_image_name(name):
    lower = name.lower()
    return any(lower.endswith("." + ext) for ext in SUPPORTED_EXTENSIONS)


def natural_key(name):
    """Sort 'img2' before 'img10', ignoring case."""
    return [int(t) if t.isdigit() else t.casefold() for t in re.split(r"(\d+)", name)]


def list_images(folder, order="name"):
    """Images in FOLDER: by name (img2 before img10), or by date modified
    ("newest" / "oldest")."""
    try:
        with os.scandir(folder) as it:
            entries = [
                e for e in it
                if not e.name.startswith(".") and is_image_name(e.name) and e.is_file()
            ]
    except OSError:
        return []
    entries.sort(key=lambda e: natural_key(e.name))
    if order in ("newest", "oldest"):
        def mtime(e):
            try:
                return e.stat().st_mtime
            except OSError:
                return 0
        entries.sort(key=mtime, reverse=(order == "newest"))   # stable: ties keep name order
    return [os.path.join(folder, e.name) for e in entries]


@dataclass
class LoadedImage:
    path: str
    pixbuf: GdkPixbuf.Pixbuf = None          # still image, or first frame
    animation: GdkPixbuf.PixbufAnimation = None
    width: int = 0                           # natural size of the file
    height: int = 0
    format_name: str = ""
    format_description: str = ""
    mime_types: list = field(default_factory=list)
    scalable: bool = False
    decoder: str = "GdkPixbuf"               # what read it (shown in Properties)
    error: str = ""

    @property
    def nbytes(self):
        if self.pixbuf is None:
            return 0
        return self.pixbuf.get_rowstride() * self.pixbuf.get_height()


def load_image(path, svg_edge=4096):
    """Decode one file, trying GdkPixbuf and then the fallback decoders in
    decoders.py. Never raises: failures come back in .error."""
    img = LoadedImage(path=path)
    ext = decoders.file_ext(path)
    first_error = None
    try:
        own = decoders.own_decoder(path, svg_edge)
        if own is not None:
            name, decode, scalable = own
            try:
                return _fill(img, *decode(), decoder=name, scalable=scalable)
            except DecodeError as e:
                first_error = str(e)      # e.g. an odd PSD: Pillow / ffmpeg may still cope
        if ext in decoders.RAW_EXTENSIONS:
            try:
                return _fill(img, *decoders.decode_raw(path), decoder="built-in preview")
            except DecodeError as e:
                first_error = str(e)      # e.g. a DNG with no preview: try the rest
        if ext in decoders.DOCUMENT_EXTENSIONS:
            tool = ("pdftoppm (Poppler)" if ext in ("ai", "pdf") and decoders.PDFTOPPM
                    else "Ghostscript")
            return _fill(img, *decoders.decode_document(path, svg_edge), decoder=tool,
                         scalable=True)

        try:
            if _load_with_pixbuf(img, path, svg_edge):
                if img.format_name == "png" and decoders.Image and decoders.is_apng(path):
                    try:
                        return _fill(img, *decoders.decode_pillow(path), decoder="Pillow")
                    except DecodeError:
                        pass              # show the first frame, as GdkPixbuf did
                return img
        except GLib.Error as e:
            first_error = first_error or e.message

        order = [("Pillow", decoders.decode_pillow), ("ffmpeg", decoders.decode_ffmpeg)]
        if ext in decoders.PREFER_FFMPEG:
            order.reverse()
        for name, decode in order:
            if name == "Pillow" and decoders.Image is None:
                continue
            if name == "ffmpeg" and not decoders.FFMPEG:
                continue
            try:
                return _fill(img, *decode(path), decoder=name)
            except DecodeError as e:
                first_error = first_error or str(e)
        img.error = (f"{APP_NAME} can't read this file.\n{first_error}" if first_error
                     else f"This file is not an image {APP_NAME} can read.")
    except (OSError, subprocess.TimeoutExpired) as e:
        img.error = getattr(e, "strerror", None) or str(e)
    except Exception as e:  # pragma: no cover - defensive
        img.error = str(e)
    return img


def _load_with_pixbuf(img, path, svg_edge):
    """GdkPixbuf's own loaders. False if none of them knows the file."""
    fmt, w, h = GdkPixbuf.Pixbuf.get_file_info(path)
    if fmt is None:
        return False
    img.format_name = fmt.get_name()
    img.format_description = fmt.get_description()
    img.mime_types = list(fmt.get_mime_types())
    img.scalable = fmt.is_scalable()
    img.width, img.height = w, h

    if img.format_name in ("gif", "webp", "ani"):
        anim = GdkPixbuf.PixbufAnimation.new_from_file(path)
        if not anim.is_static_image():
            img.animation = anim
            img.pixbuf = anim.get_static_image()
            img.width, img.height = anim.get_width(), anim.get_height()
            return True

    if img.scalable and w > 0 and h > 0:
        # Render vector images large enough to stay sharp when zoomed in.
        scale = max(1.0, svg_edge / max(w, h))
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, round(w * scale), round(h * scale), True)
    else:
        pb = GdkPixbuf.Pixbuf.new_from_file(path)
        pb = pb.apply_embedded_orientation() or pb
        img.width, img.height = pb.get_width(), pb.get_height()
    img.pixbuf = pb
    return True


def _fill(img, result, description, decoder, scalable=False):
    if isinstance(result, GdkPixbuf.PixbufAnimation) and not result.is_static_image():
        img.animation = result
        img.pixbuf = result.get_static_image()
    else:
        img.animation = None
        img.pixbuf = result if isinstance(result, GdkPixbuf.Pixbuf) else result.get_static_image()
    img.width, img.height = img.pixbuf.get_width(), img.pixbuf.get_height()
    img.format_name = decoders.file_ext(img.path)
    img.format_description = description
    img.scalable = scalable
    img.decoder = decoder
    img.error = ""
    return img


class ImageLoader:
    """Loads images off the main thread; results are delivered on the main loop."""

    MAX_ITEMS = 8
    MAX_BYTES = 768 * 1024 * 1024

    def __init__(self):
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="dahlia-load")
        self._cache = OrderedDict()   # path -> LoadedImage
        self._pending = {}            # path -> [callbacks]
        self.svg_edge = 4096

    def cached(self, path):
        img = self._cache.get(path)
        if img is not None:
            self._cache.move_to_end(path)
        return img

    def load(self, path, callback=None):
        img = self.cached(path)
        if img is not None:
            if callback:
                callback(img)
            return
        if path in self._pending:
            if callback:
                self._pending[path].append(callback)
            return
        self._pending[path] = [callback] if callback else []
        future = self._pool.submit(load_image, path, self.svg_edge)
        future.add_done_callback(
            lambda f: GLib.idle_add(self._deliver, path, f, priority=GLib.PRIORITY_HIGH_IDLE)
        )

    def preload(self, paths):
        for p in paths:
            if p not in self._cache and p not in self._pending:
                self.load(p)

    def invalidate(self, path=None):
        if path is None:
            self._cache.clear()
        else:
            self._cache.pop(path, None)

    def _deliver(self, path, future, *_):
        callbacks = self._pending.pop(path, [])
        img = future.result()
        if not img.error:
            self._cache[path] = img
            self._trim()
        for cb in callbacks:
            cb(img)
        return False

    def _trim(self):
        total = sum(i.nbytes for i in self._cache.values())
        while self._cache and (len(self._cache) > self.MAX_ITEMS or total > self.MAX_BYTES):
            if len(self._cache) == 1:
                break
            _, old = self._cache.popitem(last=False)
            total -= old.nbytes

    def shutdown(self):
        self._pool.shutdown(wait=False, cancel_futures=True)
