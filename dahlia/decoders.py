"""Fallback decoders, for files GdkPixbuf can't read by itself.

GdkPixbuf (with the loaders Ubuntu ships) reads the everyday formats: PNG,
JPEG, GIF, WebP, SVG, TIFF, BMP, ICO, HEIC/AVIF, TGA and more. Everything
else comes through here, using what is already on an Ubuntu system:

  camera RAW (DNG, CR2, CR3, NEF, ARW, …)  the full-size preview the camera stores in the file
  Illustrator AI, PDF                        Poppler's pdftoppm (first page)
  EPS, PostScript (and old AI)               Ghostscript
  Photoshop PSD / PSB (any depth or mode)    psd.py
  GIMP XCF                                   xcf.py
  Krita, OpenRaster, Sketch, Figma, XD,
  Procreate, Affinity, Clip Studio, InDesign,
  Paint.NET                                  previews.py (the picture saved in the file)
  CorelDRAW, Visio, Publisher, EMF, PICT …   office.py (LibreOffice, when installed)
  QOI, DDS, JPEG 2000, PCX, SGI, Sun, XPM,
  FLI/FLC animation, APNG …                  Pillow
  JPEG XL, OpenEXR, Radiance HDR, AVIF …     ffmpeg

Each decoder returns (pixbuf_or_animation, description) or raises DecodeError.
"""

import os
import shutil
import struct
import subprocess
import tempfile

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib  # noqa: E402

try:
    from PIL import Image, ImageOps
    Image.init()
except Exception:  # pragma: no cover - Pillow is optional
    Image = None

from . import office  # noqa: E402

if Image is not None:
    from . import previews, psd, xcf  # noqa: E402
else:  # pragma: no cover
    previews = psd = xcf = None

FFMPEG = shutil.which("ffmpeg")
PDFTOPPM = shutil.which("pdftoppm")
GHOSTSCRIPT = shutil.which("gs")

RAW_EXTENSIONS = {
    "dng", "cr2", "cr3", "crw", "nef", "nrw", "arw", "srf", "sr2", "orf", "rw2", "raf",
    "pef", "srw", "x3f", "3fr", "erf", "kdc", "mef", "mos", "mrw", "rwl", "iiq", "raw",
}
DOCUMENT_EXTENSIONS = {"ai", "pdf", "eps", "epsf", "epsi", "ps"}
# Opened when asked for, but not stepped through with ← →: in a folder they are documents.
NOT_IN_FOLDER_VIEW = {"pdf", "ps", "pub", "pmd", "p65", "odg", "fodg", "otg"}
FFMPEG_EXTENSIONS = {"jxl", "exr", "hdr", "avif", "pfm"}
# Pillow reads these too, but ffmpeg is much faster (DDS: 0.1 s instead of 1.5 s)
PREFER_FFMPEG = {"dds"}
# Pillow plugins that only identify a format (or aren't pictures)
_PIL_SKIP = {"BUFR", "GRIB", "HDF5", "MPEG", "IPTC", "EPS", "PDF"}

TIMEOUT = 40   # seconds for an external renderer


class DecodeError(Exception):
    pass


def pillow_extensions():
    if Image is None:
        return set()
    return {ext.lstrip(".").lower() for ext, fmt in Image.registered_extensions().items()
            if fmt in Image.OPEN and fmt not in _PIL_SKIP}


def extra_extensions():
    """Extensions these decoders add to what GdkPixbuf reads."""
    exts = set(RAW_EXTENSIONS) | pillow_extensions()
    if Image is not None:
        exts |= psd.EXTENSIONS | xcf.EXTENSIONS | previews.EXTENSIONS
    if PDFTOPPM:
        exts |= office.EXTENSIONS
    if PDFTOPPM or GHOSTSCRIPT:
        exts |= {"ai", "pdf"} if PDFTOPPM else {"ai"}
    if GHOSTSCRIPT:
        exts |= {"eps", "epsf", "epsi", "ps"}
    if FFMPEG:
        exts |= FFMPEG_EXTENSIONS
    return exts


def file_ext(path):
    """The extension that says what PATH is: "psd", or "xcf.gz" for a
    compressed GIMP file."""
    low = os.path.basename(path).lower()
    for double in ("xcf.gz", "xcf.bz2", "xcf.xz"):
        if low.endswith("." + double):
            return double
    return os.path.splitext(low)[1].lstrip(".")


def own_decoder(path, edge):
    """For formats read by Dahlia's own readers (or LibreOffice): (name,
    decode, scalable), where decode() gives (pixbuf, description). None for
    everything else."""
    ext = file_ext(path)
    if Image is not None and ext in psd.EXTENSIONS:
        return "Dahlia's Photoshop reader", lambda: _own(psd.read, psd.PSDError, path), False
    if Image is not None and ext in xcf.EXTENSIONS:
        return "Dahlia's GIMP reader", lambda: _own(xcf.read, xcf.XCFError, path), False
    if Image is not None and ext in previews.EXTENSIONS:
        return ("the picture saved in the file",
                lambda: _own(lambda p: previews.read(p, ext), previews.PreviewError, path), False)
    if ext in office.FORMATS:
        return "LibreOffice", lambda: decode_office(path, edge), True
    return None


def _own(read, error, path):
    try:
        im, desc = read(path)
    except (error, OSError, ValueError, EOFError) as e:
        raise DecodeError(str(e) or "Couldn't read this file.") from e
    except MemoryError as e:
        raise DecodeError("This image is too large to show.") from e
    if im.mode == "RGBA" and im.getextrema()[3] == (255, 255):
        im = im.convert("RGB")                       # fully opaque: half the memory
    return _pil_to_pixbuf(im), desc


# ------------------------------------------------------------------ helpers

def pixbuf_from_bytes(data, kind=None):
    loader = GdkPixbuf.PixbufLoader.new_with_type(kind) if kind else GdkPixbuf.PixbufLoader()
    try:
        loader.write(data)
        loader.close()
    except GLib.Error as e:
        raise DecodeError(e.message) from e
    pb = loader.get_pixbuf()
    if pb is None:
        raise DecodeError("no image data")
    return pb


def _pil_to_pixbuf(im):
    if im.mode not in ("RGB", "RGBA"):
        if im.mode in ("I;16", "I;16B", "I;16L", "I"):      # 16/32-bit grey: scale to 8-bit
            im = im.point(lambda v: v / 256).convert("L")
        im = im.convert("RGBA" if "A" in im.getbands() or im.mode == "P" else "RGB")
    alpha = im.mode == "RGBA"
    w, h = im.size
    data = GLib.Bytes.new(im.tobytes())
    return GdkPixbuf.Pixbuf.new_from_bytes(data, GdkPixbuf.Colorspace.RGB, alpha, 8, w, h,
                                           w * (4 if alpha else 3))


def _orient(pb, orientation):
    """Apply an EXIF/TIFF orientation (1–8) to a pixbuf."""
    if orientation in (2, 4, 5, 7):
        pb = pb.flip(True)
    rotate = {3: GdkPixbuf.PixbufRotation.UPSIDEDOWN, 4: GdkPixbuf.PixbufRotation.UPSIDEDOWN,
              5: GdkPixbuf.PixbufRotation.COUNTERCLOCKWISE, 6: GdkPixbuf.PixbufRotation.CLOCKWISE,
              7: GdkPixbuf.PixbufRotation.CLOCKWISE, 8: GdkPixbuf.PixbufRotation.COUNTERCLOCKWISE}
    if orientation in rotate:
        pb = pb.rotate_simple(rotate[orientation])
    return pb


# --------------------------------------------------------------- camera RAW

def _jpeg_end(data, start):
    """End of the JPEG starting at START (just past its EOI), its size and
    whether it is an ordinary (not lossless) JPEG; None if it isn't one."""
    i, n = start + 2, len(data)
    size, ordinary = (0, 0), False
    while i + 4 <= n:
        if data[i] != 0xFF:
            return None
        marker = data[i + 1]
        if marker == 0xFF:            # padding
            i += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2) and i + 9 <= n:
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            size, ordinary = (w, h), True
        elif marker == 0xC3:          # lossless JPEG: that is the raw sensor data
            ordinary = False
        if marker == 0xDA:            # start of scan: the image data runs to EOI
            end = data.find(b"\xff\xd9", i + 2 + length)
            return (end + 2, size, ordinary) if end > 0 else None
        i += 2 + length
    return None


def _tiff_orientation(data):
    """Orientation tag (0x0112) from the first IFD of a TIFF-based RAW."""
    try:
        order = {b"II": "<", b"MM": ">"}[data[:2]]
        (ifd,) = struct.unpack(order + "I", data[4:8])
        (count,) = struct.unpack(order + "H", data[ifd:ifd + 2])
        for k in range(count):
            e = ifd + 2 + 12 * k
            tag, typ = struct.unpack(order + "HH", data[e:e + 4])
            if tag == 0x0112:
                return struct.unpack(order + "H", data[e + 8:e + 10])[0]
    except (KeyError, struct.error, IndexError):
        pass
    return 1


def decode_raw(path):
    """A camera RAW file, shown by its largest built-in JPEG preview (cameras
    store a full-size one so they can show the photo on their own screen)."""
    with open(path, "rb") as fh:
        data = fh.read()
    best, pos = None, 0
    while True:
        start = data.find(b"\xff\xd8\xff", pos)
        if start < 0:
            break
        found = _jpeg_end(data, start)
        if found is None:
            pos = start + 3
            continue
        end, (w, h), ordinary = found
        if ordinary and w * h > (best[2] if best else 0):
            best = (start, end, w * h)
        pos = end
    if best is None:
        raise DecodeError("This RAW file has no built-in preview to show.")
    pb = pixbuf_from_bytes(data[best[0]:best[1]], "jpeg")
    pb = _orient(pb, _tiff_orientation(data))
    return pb, "Camera RAW — showing the camera's built-in preview"


# ------------------------------------------------- Illustrator, PDF, EPS, PS

def _eps_size(path):
    try:
        with open(path, "rb") as fh:
            head = fh.read(65536).decode("latin-1")
        for line in head.splitlines():
            if line.startswith("%%BoundingBox:") and "atend" not in line:
                x0, y0, x1, y1 = (float(v) for v in line.split(":", 1)[1].split()[:4])
                return x1 - x0, y1 - y0
    except (OSError, ValueError):
        pass
    return None


def _first_page(pdf, edge, out):
    """Page 1 of a PDF, its long side EDGE pixels, via Poppler."""
    cmd = [PDFTOPPM, "-png", "-f", "1", "-l", "1", "-singlefile",
           "-scale-to", str(edge), "-aa", "yes", "-aaVector", "yes", pdf, out]
    done = subprocess.run(cmd, capture_output=True, timeout=TIMEOUT)
    if done.returncode != 0 or not os.path.exists(out + ".png"):
        raise DecodeError(done.stderr.decode(errors="replace").strip()[:200]
                          or "Couldn't render this file.")
    return GdkPixbuf.Pixbuf.new_from_file(out + ".png")


def decode_office(path, edge):
    """CorelDRAW, Visio, EMF … through LibreOffice, then Poppler."""
    if not PDFTOPPM:
        raise DecodeError("Showing this file needs Poppler (sudo apt install poppler-utils).")
    try:
        pdf = office.to_pdf(path)
    except office.OfficeError as e:
        raise DecodeError(str(e)) from e
    with tempfile.TemporaryDirectory(prefix="dahlia-") as tmp:
        pb = _first_page(pdf, edge, os.path.join(tmp, "page"))
    return pb, f"{office.describe(file_ext(path))} — drawn by LibreOffice"


def decode_document(path, edge):
    """First page of an Illustrator / PDF file, or an EPS / PostScript file,
    rendered so its long side is about EDGE pixels."""
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    with tempfile.TemporaryDirectory(prefix="dahlia-") as tmp:
        out = os.path.join(tmp, "page")
        if ext in ("ai", "pdf") and PDFTOPPM:
            try:
                pb = _first_page(path, edge, out)
                kind = "Adobe Illustrator" if ext == "ai" else "PDF"
                return pb, f"{kind} — first page"
            except DecodeError:
                if ext == "pdf" or not GHOSTSCRIPT:
                    raise
        if not GHOSTSCRIPT:
            raise DecodeError("Showing this file needs Ghostscript (sudo apt install ghostscript).")
        size = _eps_size(path)
        dpi = 150 if not size else max(72, min(600, round(edge * 72 / max(size))))
        cmd = [GHOSTSCRIPT, "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=pngalpha",
               "-dTextAlphaBits=4", "-dGraphicsAlphaBits=4", f"-r{dpi}",
               "-dFirstPage=1", "-dLastPage=1", f"-sOutputFile={out}.png"]
        if ext in ("eps", "epsf", "epsi"):
            cmd.append("-dEPSCrop")
        done = subprocess.run(cmd + [path], capture_output=True, timeout=TIMEOUT)
        if done.returncode != 0 or not os.path.exists(out + ".png"):
            raise DecodeError(done.stderr.decode(errors="replace").strip()[:200]
                              or "Couldn't render this file.")
        pb = GdkPixbuf.Pixbuf.new_from_file(out + ".png")
        names = {"ai": "Adobe Illustrator (PostScript)", "ps": "PostScript"}
        return pb, names.get(ext, "Encapsulated PostScript (EPS)")


# ------------------------------------------------------------------- Pillow

def is_apng(path):
    """An animated PNG (has an acTL chunk before its image data)."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(1 << 16)
    except OSError:
        return False
    actl, idat = head.find(b"acTL"), head.find(b"IDAT")
    return actl != -1 and (idat == -1 or actl < idat)


def decode_pillow(path, animate=True):
    if Image is None:
        raise DecodeError("Pillow is not installed (sudo apt install python3-pil).")
    try:
        with Image.open(path) as im:
            desc = im.format_description or im.format or "Image"
            frames = getattr(im, "n_frames", 1)
            if animate and frames > 1 and im.format in ("PNG", "FLI", "WEBP", "GIF", "DCX"):
                return _pillow_animation(im), f"{desc} — animated"
            if frames > 1 and im.format != "PSD":    # (PSD's "frames" are its layers)
                im.seek(0)
            try:
                im = ImageOps.exif_transpose(im)
            except Exception:
                pass
            return _pil_to_pixbuf(im), desc
    except DecodeError:
        raise
    except Exception as e:
        raise DecodeError(str(e) or "Pillow couldn't read this file.") from e


def _pillow_animation(im, max_frames=600):
    durations, frames = [], []
    for i in range(min(im.n_frames, max_frames)):
        im.seek(i)
        durations.append(im.info.get("duration") or 100)
        frames.append(_pil_to_pixbuf(im.convert("RGBA")))
    avg = max(20, sum(durations) / len(durations))
    w, h = frames[0].get_width(), frames[0].get_height()
    anim = GdkPixbuf.PixbufSimpleAnim.new(w, h, 1000.0 / avg)
    anim.set_loop(True)
    for f in frames:
        if f.get_width() != w or f.get_height() != h:
            f = f.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR)
        anim.add_frame(f)
    return anim


# ------------------------------------------------------------------- ffmpeg

def decode_ffmpeg(path):
    if not FFMPEG:
        raise DecodeError("Showing this file needs ffmpeg (sudo apt install ffmpeg).")
    ext = os.path.splitext(path)[1].lower()
    pre = ["-apply_trc", "iec61966_2_1"] if ext == ".exr" else []   # linear light → screen
    cmd = [FFMPEG, "-v", "error", "-nostdin", *pre, "-i", path, "-frames:v", "1",
           "-f", "image2pipe", "-vcodec", "png", "-"]
    done = subprocess.run(cmd, capture_output=True, timeout=TIMEOUT)
    if done.returncode != 0 or not done.stdout:
        raise DecodeError(done.stderr.decode(errors="replace").strip()[:200]
                          or "ffmpeg couldn't read this file.")
    names = {".jxl": "JPEG XL", ".exr": "OpenEXR (high dynamic range)",
             ".psd": "Adobe Photoshop", ".dds": "DirectDraw Surface",
             ".hdr": "Radiance HDR", ".avif": "AVIF", ".pfm": "Portable FloatMap"}
    return pixbuf_from_bytes(done.stdout, "png"), names.get(ext, "Image (via ffmpeg)")
