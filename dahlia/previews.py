"""Files from design and painting apps, shown by the picture the app saves
inside them.

Most creative apps store a flattened copy (or a preview) of the artwork in
their files so that file managers can show it. Where that is the full image
(Krita, OpenRaster) you see the artwork at full size; elsewhere you see the
app's preview, which can be smaller than the real artwork (Properties says
which).

  Zip-based     Krita .kra, OpenRaster .ora, Sketch, Figma .fig, Adobe XD,
                Procreate, Pixelmator Pro .pxd
  Embedded      Affinity Photo / Designer / Publisher, Clip Studio Paint .clip,
                Adobe InDesign .indd, Paint.NET .pdn
"""

import base64
import io
import re
import struct
import zipfile

from PIL import Image

ZIP_FORMATS = {
    "kra": "Krita", "krz": "Krita", "ora": "OpenRaster", "sketch": "Sketch",
    "fig": "Figma", "xd": "Adobe XD", "procreate": "Procreate", "pxd": "Pixelmator Pro",
}
EMBEDDED_FORMATS = {
    "afphoto": "Affinity Photo", "afdesign": "Affinity Designer",
    "afpub": "Affinity Publisher", "clip": "Clip Studio Paint",
    "indd": "Adobe InDesign", "indt": "Adobe InDesign template", "pdn": "Paint.NET",
}
EXTENSIONS = set(ZIP_FORMATS) | set(EMBEDDED_FORMATS)

_IMAGE_NAMES = (".png", ".jpg", ".jpeg", ".webp", ".bmp")


class PreviewError(Exception):
    pass


def _open(data):
    im = Image.open(io.BytesIO(data))
    im.load()
    return im


# ------------------------------------------------------------------ zips

def _zip_score(name):
    """How much an entry looks like the whole picture (higher is better)."""
    low = name.lower()
    if not low.endswith(_IMAGE_NAMES):
        return None
    base = low.rsplit("/", 1)[-1]
    if base.startswith("mergedimage"):
        return 4                                  # Krita, OpenRaster: the full image
    if "preview" in base:
        return 3
    if "quicklook" in low or "thumbnail" in base or "thumb" in base:
        return 2
    if "/" not in low:
        return 1
    return None                                   # textures, layers, assets: not the artwork


def _ora_layers(z):
    """An OpenRaster file without a merged image: combine its layer stack."""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(z.read("stack.xml"))
    w, h = int(root.get("w", 0)), int(root.get("h", 0))
    if not w or not h:
        raise PreviewError("The image has no size.")
    layers = []                                   # bottom to top

    def walk(stack, hidden):
        for item in reversed(list(stack)):        # stack.xml lists the top layer first
            invisible = hidden or item.get("visibility", "visible") == "hidden"
            if item.tag == "stack":
                walk(item, invisible)
            elif item.tag == "layer" and not invisible and item.get("src"):
                layers.append(item)

    stack = root.find("stack")
    walk(stack if stack is not None else root, False)
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for item in layers:
        layer = _open(z.read(item.get("src"))).convert("RGBA")
        opacity = float(item.get("opacity", 1))
        if opacity < 1:
            layer.putalpha(layer.getchannel("A").point(lambda v: round(v * opacity)))
        placed = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        placed.paste(layer, (int(float(item.get("x", 0))), int(float(item.get("y", 0)))))
        canvas = Image.alpha_composite(canvas, placed)
    return canvas


def read_zip(path, ext):
    app = ZIP_FORMATS[ext]
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        raise PreviewError(f"This {app} file isn't one Dahlia can open.") from e
    with z:
        scored = []
        for info in z.infolist():
            score = _zip_score(info.filename)
            if score is not None:
                scored.append((score, info.file_size, info.filename))
        scored.sort(reverse=True)
        if ext == "ora" and (not scored or scored[0][0] < 4):
            try:
                return _ora_layers(z), "OpenRaster — combined from its layers"
            except (KeyError, ValueError, OSError, PreviewError):
                pass
        for score, _size, name in scored:
            try:
                im = _open(z.read(name))
            except Exception:  # noqa: BLE001 - try the next candidate
                continue
            if score == 4:
                return im, f"{app} — the full image saved in the file"
            return im, f"{app} — showing the preview saved in the file"
    raise PreviewError(f"This {app} file has no picture saved in it to show.")


# ------------------------------------------------------- embedded pictures

def _png_end(data, start):
    """End of the PNG starting at START (just past IEND), or None."""
    p = start + 8
    while p + 12 <= len(data):
        (length,) = struct.unpack_from(">I", data, p)
        kind = data[p + 4:p + 8]
        p += 12 + length
        if kind == b"IEND":
            return p
        if length > len(data) or not kind.isalpha():
            return None
    return None


def _embedded_images(data):
    """Every PNG and JPEG stored as-is inside DATA, as raw bytes."""
    from .decoders import _jpeg_end
    found = []
    pos = 0
    while (start := data.find(b"\x89PNG\r\n\x1a\n", pos)) >= 0:
        end = _png_end(data, start)
        if end:
            found.append(data[start:end])
        pos = start + 8
    pos = 0
    while (start := data.find(b"\xff\xd8\xff", pos)) >= 0:
        got = _jpeg_end(data, start)
        if got:
            found.append(data[start:got[0]])
            pos = got[0]
        else:
            pos = start + 3
    return found


def _base64_images(data):
    """Pictures stored as base64 text: InDesign's XMP thumbnails, Paint.NET's thumb."""
    out = []
    for m in re.finditer(rb"<xmpGImg:image>([^<]+)</xmpGImg:image>", data):
        out.append(m.group(1).replace(b"&#xA;", b"").replace(b"&#xa;", b""))
    for m in re.finditer(rb'<thumb png="([^"]+)"', data[:1 << 20]):
        out.append(m.group(1))
    images = []
    for text in out:
        try:
            images.append(base64.b64decode(text, validate=False))
        except ValueError:
            continue
    return images


def read_embedded(path, ext):
    app = EMBEDDED_FORMATS[ext]
    with open(path, "rb") as fh:
        data = fh.read()
    best = None
    for raw in _base64_images(data) + _embedded_images(data):
        try:
            im = _open(raw)
        except Exception:  # noqa: BLE001 - not a picture after all
            continue
        if im.width < 16 or im.height < 16:
            continue
        if best is None or im.width * im.height > best.width * best.height:
            best = im
    if best is None:
        raise PreviewError(f"This {app} file has no picture saved in it to show.")
    return best, f"{app} — showing the preview saved in the file"


def read(path, ext):
    if ext in ZIP_FORMATS:
        return read_zip(path, ext)
    return read_embedded(path, ext)
