"""Adobe Photoshop documents: PSD, and PSB (Photoshop's "large document" format).

Every colour mode (RGB, CMYK, greyscale, Lab, indexed, bitmap, duotone,
multichannel) at 1, 8, 16 and 32 bits per channel. Colours are converted to
the screen with the profile embedded in the file (CMYK without one uses a
standard press profile).

What is shown:
  1. the merged image Photoshop stores with the file, if it is a real one;
  2. otherwise (saved with "Maximize PSD Compatibility" off) the layers,
     combined here: visibility, groups, opacity, layer masks, clipping masks
     and the common blend modes (adjustment layers and effects are skipped);
  3. otherwise the small preview Photoshop keeps in the file.

Pixels are unpacked by Pillow (in C), so large files stay quick.
"""

import io
import os
import struct
import zlib
from itertools import accumulate

from PIL import Image, ImageChops, ImageCms, ImageMath

EXTENSIONS = {"psd", "psb", "pdd"}

MODE_NAMES = {0: "bitmap", 1: "greyscale", 2: "indexed colour", 3: "RGB", 4: "CMYK",
              7: "multichannel", 8: "duotone", 9: "Lab"}

# A press profile for CMYK files that don't carry their own (colord ships these).
CMYK_PROFILES = ("/usr/share/color/icc/colord/FOGRA39L_coated.icc",
                 "/usr/share/color/icc/colord/SWOP_TR005_coated_5.icc")

# Tagged blocks whose length is 8 bytes in a PSB.
_LONG_KEYS = {b"LMsk", b"Lr16", b"Lr32", b"Layr", b"Mt16", b"Mt32", b"Mtrn", b"Alph",
              b"FMsk", b"lnk2", b"FEid", b"FXid", b"PxSD"}

_BLEND = {
    b"mul ": ImageChops.multiply, b"scrn": ImageChops.screen, b"dark": ImageChops.darker,
    b"lite": ImageChops.lighter, b"diff": ImageChops.difference, b"lddg": ImageChops.add,
    b"lbrn": ImageChops.subtract, b"over": ImageChops.overlay, b"sLit": ImageChops.soft_light,
    b"hLit": ImageChops.hard_light,
}


class PSDError(Exception):
    pass


class _Reader:
    def __init__(self, data, psb):
        self.data, self.pos, self.psb = data, 0, psb

    def take(self, n):
        if self.pos + n > len(self.data):
            raise PSDError("The file is cut short.")
        chunk = self.data[self.pos:self.pos + n]
        self.pos += n
        return chunk

    def u8(self):
        return self.take(1)[0]

    def u16(self):
        return struct.unpack(">H", self.take(2))[0]

    def i16(self):
        return struct.unpack(">h", self.take(2))[0]

    def u32(self):
        return struct.unpack(">I", self.take(4))[0]

    def i32(self):
        return struct.unpack(">i", self.take(4))[0]

    def length(self):
        """A section length: 4 bytes in a PSD, 8 in a PSB."""
        return struct.unpack(">Q", self.take(8))[0] if self.psb else self.u32()


# ------------------------------------------------------------------ pixels

def _unpack(data, compression, row_bytes, rows, psb, counts_included=True):
    """Raw bytes of ROWS rows of ROW_BYTES each, from one compressed block."""
    if compression == 0:
        return data[:row_bytes * rows]
    if compression == 1:                       # PackBits, after a table of row lengths
        skip = rows * (4 if psb else 2) if counts_included else 0
        try:
            im = Image.frombytes("L", (row_bytes, rows), data[skip:], "packbits", "L")
        except ValueError as e:
            raise PSDError("Damaged image data.") from e
        return im.tobytes()
    if compression in (2, 3):                  # zip, zip with prediction
        try:
            return zlib.decompress(data)
        except zlib.error as e:
            raise PSDError("Damaged image data.") from e
    raise PSDError(f"Unknown compression ({compression}).")


def _unpredict(raw, width, rows, depth):
    """Undo the 'zip with prediction' delta coding (each row against its left)."""
    out = bytearray()
    if depth == 8:
        for r in range(rows):
            row = raw[r * width:(r + 1) * width]
            out += bytes(accumulate(row, lambda a, b: (a + b) & 0xFF))
    elif depth == 16:
        for r in range(rows):
            row = struct.unpack(f">{width}H", raw[r * width * 2:(r + 1) * width * 2])
            out += struct.pack(f">{width}H", *accumulate(row, lambda a, b: (a + b) & 0xFFFF))
    elif depth == 32:                          # bytes delta-coded, then split into 4 planes
        n = width * 4
        for r in range(rows):
            row = bytes(accumulate(raw[r * n:(r + 1) * n], lambda a, b: (a + b) & 0xFF))
            planes = [row[k * width:(k + 1) * width] for k in range(4)]
            out += bytes(b for px in zip(*planes) for b in px)
    else:
        return raw
    return bytes(out)


def _to_l(raw, width, height, depth):
    """One channel as an 8-bit Pillow image."""
    if depth == 8:
        return Image.frombytes("L", (width, height), raw)
    if depth == 16:
        return Image.frombytes("L", (width, height), raw[0::2])     # the high bytes
    if depth == 32:                            # linear light floats → screen gamma
        f = Image.frombytes("F", (width, height), raw, "raw", "F;32BF")
        f = ImageMath.eval("min(max(a, 0.0), 1.0) ** 0.4545", a=f)
        return f.point(lambda v: v * 255).convert("L")
    if depth == 1:                             # 1 = black
        return Image.frombytes("1", (width, height), raw, "raw", "1;I").convert("L")
    raise PSDError(f"Unsupported bit depth ({depth}).")


def _crop_to(placed, size):
    """(image, (x, y)) cut down to the part inside a SIZE canvas, or None."""
    im, (x, y) = placed
    left, top = max(0, -x), max(0, -y)
    right, bottom = min(im.width, size[0] - x), min(im.height, size[1] - y)
    if right <= left or bottom <= top:
        return None
    if (left, top, right, bottom) != (0, 0, im.width, im.height):
        im = im.crop((left, top, right, bottom))
    return im, (x + left, y + top)


def _row_bytes(width, depth):
    return (width + 7) // 8 if depth == 1 else width * depth // 8


# ------------------------------------------------------------------ colour

def _profile(icc):
    if icc:
        try:
            return ImageCms.ImageCmsProfile(io.BytesIO(icc))
        except Exception:  # noqa: BLE001 - a broken profile: fall back below
            return None
    return None


def _to_rgb(planes, mode, icc, palette):
    """Colour channels (8-bit L images) → an RGB image."""
    if mode in (0, 1, 7, 8) or (mode in (3, 4, 9) and len(planes) < 3):
        return planes[0].convert("RGB")
    if mode == 2:
        im = planes[0].copy()
        im.putpalette(palette or bytes(range(256)) * 3)
        return im.convert("RGB")
    if mode == 3:
        im = Image.merge("RGB", planes[:3])
        src = _profile(icc)
        if src is not None:
            try:
                im = ImageCms.profileToProfile(im, src, ImageCms.createProfile("sRGB"))
            except Exception:  # noqa: BLE001
                pass
        return im
    if mode == 4:
        cmyk = Image.merge("CMYK", [ImageChops.invert(p) for p in (planes + planes[-1:])[:4]])
        src = _profile(icc)
        if src is None:
            for path in CMYK_PROFILES:
                if os.path.exists(path):
                    src = ImageCms.getOpenProfile(path)
                    break
        if src is not None:
            try:
                return ImageCms.profileToProfile(cmyk, src, ImageCms.createProfile("sRGB"),
                                                 renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
                                                 outputMode="RGB")
            except Exception:  # noqa: BLE001
                pass
        return cmyk.convert("RGB")
    if mode == 9:                              # a and b: Photoshop offsets by 128, Pillow signs
        flip = [p if i == 0 else p.point(lambda v: v ^ 0x80) for i, p in enumerate(planes[:3])]
        lab = Image.merge("LAB", flip)
        t = ImageCms.buildTransform(ImageCms.createProfile("LAB"),
                                    ImageCms.createProfile("sRGB"), "LAB", "RGB")
        return ImageCms.applyTransform(lab, t)
    return planes[0].convert("RGB")


def _colour_channels(mode):
    return {0: 1, 1: 1, 2: 1, 3: 3, 4: 4, 7: 1, 8: 1, 9: 3}.get(mode, 1)


# ------------------------------------------------------------------ the file

class _Document:
    def __init__(self, data):
        r = _Reader(data, False)
        if r.take(4) != b"8BPS":
            raise PSDError("Not a Photoshop file.")
        version = r.u16()
        if version not in (1, 2):
            raise PSDError(f"Unknown Photoshop file version ({version}).")
        r.psb = version == 2
        r.take(6)
        self.channels, self.height, self.width = r.u16(), r.u32(), r.u32()
        self.depth, self.mode = r.u16(), r.u16()
        self.psb, self.r = r.psb, r
        if not (self.width and self.height):
            raise PSDError("The image has no size.")

        colour = r.take(r.u32())
        self.palette = None
        if self.mode == 2 and len(colour) >= 768:   # R, G, B planes → interleaved
            self.palette = bytes(b for rgb in zip(colour[:256], colour[256:512],
                                                  colour[512:768]) for b in rgb)
        self.icc, self.thumbnail, self.real_merged = None, None, True
        self._resources(r.take(r.u32()))
        self.layers, self.merged_alpha = [], False
        size = r.length()
        end = r.pos + size
        try:
            self._layer_section(end)
        except (PSDError, struct.error):
            self.layers = []                        # the merged image may still be fine
        r.pos = end
        self.image_data = r.pos

    def _resources(self, block):
        r = _Reader(block, False)
        while r.pos + 12 <= len(block):
            if r.take(4) not in (b"8BIM", b"MeSa", b"AgHg", b"PHUT", b"DCSR"):
                break
            rid = r.u16()
            name_len = r.u8()
            r.take(name_len + (1 - name_len % 2))   # Pascal string, padded to even
            size = r.u32()
            body = r.take(size)
            r.pos += size % 2                       # padded to even (some writers forget)
            if rid == 1039:
                self.icc = body
            elif rid == 1057 and len(body) >= 5:
                self.real_merged = bool(body[4])
            elif rid in (1036, 1033) and len(body) > 28:
                self.thumbnail = (rid, body[28:])

    # ----- layers

    def _layer_section(self, end):
        r = self.r
        info_len = r.length()
        info_end = r.pos + info_len
        if info_len:
            self._layer_info(info_end)
        r.pos = info_end
        if r.pos + 4 <= end:
            size = r.u32()                          # global layer mask
            r.pos += size
        # 16- and 32-bit documents keep their layers in a tagged block instead.
        while not self.layers and r.pos + 12 <= end:
            if r.take(4) not in (b"8BIM", b"8B64"):
                break
            key = r.take(4)
            size = r.length() if (self.psb and key in _LONG_KEYS) else r.u32()
            start = r.pos
            if key in (b"Lr16", b"Lr32", b"Layr") and size:
                self._layer_info(start + size)
            r.pos = start + size + (-size % 4)

    def _layer_info(self, end):
        r = self.r
        count = r.i16()
        self.merged_alpha = count < 0
        layers = []
        for _ in range(abs(count)):
            top, left, bottom, right = r.i32(), r.i32(), r.i32(), r.i32()
            chans = [(r.i16(), r.length()) for _ in range(r.u16())]
            if r.take(4) != b"8BIM":
                raise PSDError("Damaged layer.")
            blend = r.take(4)
            opacity, clipping, flags = r.u8(), r.u8(), r.u8()
            r.take(1)
            size = r.u32()
            extra_end = r.pos + size
            mask = None
            mask_len = r.u32()
            if mask_len >= 18:
                mt, ml, mb, mr = r.i32(), r.i32(), r.i32(), r.i32()
                default, mflags = r.u8(), r.u8()
                mask = (mt, ml, mb, mr, default, mflags)
                r.take(mask_len - 18)
            else:
                r.take(mask_len)
            r.take(r.u32())                          # blending ranges
            name_len = r.u8()
            r.take(name_len + (-(name_len + 1) % 4))
            section = 0
            while r.pos + 12 <= extra_end:
                if r.take(4) not in (b"8BIM", b"8B64"):
                    break
                key = r.take(4)
                size = r.length() if (self.psb and key in _LONG_KEYS) else r.u32()
                body = r.take(size)
                if key in (b"lsct", b"lsdk") and len(body) >= 4:
                    section = struct.unpack(">I", body[:4])[0]
                    if len(body) >= 12 and body[4:8] == b"8BIM":
                        blend = body[8:12]
            r.pos = extra_end
            layers.append({"rect": (top, left, bottom, right), "channels": chans,
                           "blend": blend, "opacity": opacity, "clipping": clipping,
                           "visible": not flags & 0x02, "section": section, "mask": mask})
        for layer in layers:                         # then each layer's pixels, in order
            data = {}
            for cid, length in layer["channels"]:
                data[cid] = (r.pos, length)
                r.pos += length
            layer["data"] = data
        self.layers = layers

    def _layer_channel(self, pos, length, width, height):
        r = _Reader(self.r.data, self.psb)
        r.pos = pos
        compression = r.u16()
        block = r.take(length - 2)
        rb = _row_bytes(width, self.depth)
        raw = _unpack(block, compression, rb, height, self.psb)
        if compression == 3:
            raw = _unpredict(raw, width, height, self.depth)
        return _to_l(raw, width, height, self.depth)

    def _layer_image(self, layer):
        """A layer as (RGBA image, (x, y)), or None if it has no pixels."""
        top, left, bottom, right = layer["rect"]
        w, h = right - left, bottom - top
        if w <= 0 or h <= 0:
            return None
        n = _colour_channels(self.mode)
        planes = []
        for cid in range(n):
            if cid not in layer["data"]:
                return None
            planes.append(self._layer_channel(*layer["data"][cid], w, h))
        rgb = _to_rgb(planes, self.mode, self.icc, self.palette)
        alpha = (self._layer_channel(*layer["data"][-1], w, h) if -1 in layer["data"]
                 else Image.new("L", (w, h), 255))
        mask = layer["mask"]
        if mask and -2 in layer["data"] and not mask[5] & 0x02:      # enabled layer mask
            mt, ml, mb, mr, default, _ = mask
            mw, mh = mr - ml, mb - mt
            if mw > 0 and mh > 0:
                m = self._layer_channel(*layer["data"][-2], mw, mh)
                full = Image.new("L", (w, h), default)
                full.paste(m, (ml - left, mt - top))
                alpha = ImageChops.multiply(alpha, full)
        if layer["opacity"] < 255:
            k = layer["opacity"] / 255
            alpha = alpha.point(lambda v: round(v * k))
        rgb.putalpha(alpha)
        return rgb, (left, top)

    def composite(self):
        """The visible layers combined, bottom to top."""
        # Hidden groups hide everything inside them. Layers run bottom to top;
        # a group opens at its end marker (section 3) and closes at its folder
        # record (section 1 or 2), which carries the group's visibility.
        hidden_by_group = [False] * len(self.layers)
        stack = []                                   # visibility of the groups we are in
        for i in range(len(self.layers) - 1, -1, -1):
            section = self.layers[i]["section"]
            if section in (1, 2):
                stack.append(self.layers[i]["visible"])
            elif section == 3:
                if stack:
                    stack.pop()
                continue
            hidden_by_group[i] = not all(stack)
        canvas = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        base = None                     # alpha of the layer clipping masks clip to (canvas-sized)
        drawn = 0
        for i, layer in enumerate(self.layers):
            if layer["section"] in (1, 2, 3):
                continue
            if not layer["visible"] or hidden_by_group[i]:
                if not layer["clipping"]:
                    base = None         # what clips to a hidden layer is hidden too
                continue
            if layer["clipping"] and base is None:
                continue
            got = self._layer_image(layer)
            placed = _crop_to(got, canvas.size) if got is not None else None
            if placed is None:
                if not layer["clipping"]:
                    base = None
                continue
            im, (x, y) = placed
            box = (x, y, x + im.width, y + im.height)
            if layer["clipping"]:
                im.putalpha(ImageChops.multiply(im.getchannel("A"), base.crop(box)))
            else:
                base = Image.new("L", canvas.size, 0)
                base.paste(im.getchannel("A"), (x, y))
            blend = _BLEND.get(layer["blend"])
            if blend is not None:
                mixed = blend(canvas.crop(box).convert("RGB"), im.convert("RGB"))
                mixed.putalpha(im.getchannel("A"))
                im = mixed
            canvas.alpha_composite(im, (x, y))
            drawn += 1
        return canvas if drawn else None

    # ----- the merged image

    def merged(self):
        r = _Reader(self.r.data, self.psb)
        r.pos = self.image_data
        compression = r.u16()
        rb = _row_bytes(self.width, self.depth)
        rows = self.height * self.channels
        if compression == 1:
            counts = r.take(rows * (4 if self.psb else 2))
            fmt = f">{rows}{'I' if self.psb else 'H'}"
            total = sum(struct.unpack(fmt, counts))
            raw = _unpack(r.take(total), 1, rb, rows, self.psb, counts_included=False)
        else:
            raw = _unpack(self.r.data[r.pos:], compression, rb, rows, self.psb)
            if compression == 3:
                raw = _unpredict(raw, self.width, rows, self.depth)
        plane = rb * self.height
        n = _colour_channels(self.mode)
        if len(raw) < plane * min(n, self.channels):
            raise PSDError("The file is cut short.")
        planes = [_to_l(raw[k * plane:(k + 1) * plane], self.width, self.height, self.depth)
                  for k in range(min(n, self.channels))]
        im = _to_rgb(planes, self.mode, self.icc, self.palette)
        if self.merged_alpha and self.channels > n and len(raw) >= plane * (n + 1):
            im.putalpha(_to_l(raw[n * plane:(n + 1) * plane], self.width, self.height,
                              self.depth))
        return im

    def preview(self):
        if not self.thumbnail:
            return None
        rid, jpeg = self.thumbnail
        try:
            im = Image.open(io.BytesIO(jpeg))
            im.load()
        except Exception:  # noqa: BLE001
            return None
        if rid == 1033:                              # Photoshop 4 stored it as BGR
            b, g, r = im.convert("RGB").split()
            im = Image.merge("RGB", (r, g, b))
        return im


def read(path):
    """(Pillow image, description) for a PSD / PSB file."""
    with open(path, "rb") as fh:
        data = fh.read()
    doc = _Document(data)
    kind = "Photoshop large document (PSB)" if doc.psb else "Adobe Photoshop"
    detail = f"{MODE_NAMES.get(doc.mode, 'unknown mode')}, {doc.depth}-bit"
    problems = []
    if doc.real_merged:
        try:
            return doc.merged(), f"{kind} — {detail}"
        except (PSDError, ValueError, struct.error) as e:
            problems.append(str(e))
    if doc.layers:
        try:
            im = doc.composite()
            if im is not None:
                return im, f"{kind} — {detail}, combined from its layers"
        except (PSDError, ValueError, struct.error) as e:
            problems.append(str(e))
    im = doc.preview()
    if im is not None:
        return im, f"{kind} — showing the small preview stored in the file"
    if not doc.real_merged:                      # last try: the merged data after all
        try:
            return doc.merged(), f"{kind} — {detail}"
        except (PSDError, ValueError, struct.error) as e:
            problems.append(str(e))
    raise PSDError(problems[0] if problems else "This Photoshop file has no image to show.")
