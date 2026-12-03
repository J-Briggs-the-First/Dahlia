"""GIMP's own format, XCF (also .xcf.gz, .xcf.bz2, .xcf.xz).

An XCF file has no flattened copy of the picture, only its layers, so they
are combined here: visibility, groups, opacity, offsets and layer masks.
Every GIMP version is understood, from the old 8-bit files to GIMP 2.10/3's
16/32-bit integer, half-float, float and double precision, linear or not.
Layer modes other than Normal are drawn as Normal.
"""

import array
import bz2
import gzip
import lzma
import struct
import sys
import zlib

from PIL import Image, ImageChops, ImageMath

from .psd import _crop_to

EXTENSIONS = {"xcf", "xcf.gz", "xcfgz", "xcf.bz2", "xcfbz2", "xcf.xz"}

# property ids
PROP_END, PROP_COLORMAP, PROP_OPACITY, PROP_VISIBLE = 0, 1, 6, 8
PROP_APPLY_MASK, PROP_OFFSETS, PROP_COMPRESSION = 11, 15, 17
PROP_GROUP_ITEM, PROP_ITEM_PATH, PROP_FLOAT_OPACITY = 29, 30, 33

TILE = 64


class XCFError(Exception):
    pass


def _open_bytes(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:2] == b"\x1f\x8b":
        return gzip.decompress(data)
    if data[:3] == b"BZh":
        return bz2.decompress(data)
    if data[:6] == b"\xfd7zXZ\x00":
        return lzma.decompress(data)
    return data


def _precision(version, code):
    """(component kind, bytes per component, linear?) for an XCF precision code."""
    if version < 4:
        return "int", 1, False
    if version < 7:                                # GIMP 2.9 development files
        return {0: ("int", 1, False), 1: ("int", 2, False), 2: ("int", 4, True),
                3: ("half", 2, True), 4: ("float", 4, True)}.get(code, ("int", 1, False))
    kind = {1: ("int", 1), 2: ("int", 2), 3: ("int", 4), 5: ("half", 2), 6: ("float", 4),
            7: ("double", 8)}.get(code // 100)
    if kind is None:
        raise XCFError(f"Unknown precision ({code}).")
    return kind[0], kind[1], code % 100 == 0


class _XCF:
    def __init__(self, data):
        if not data.startswith(b"gimp xcf "):
            raise XCFError("Not a GIMP file.")
        tag = data[9:13]
        self.version = 0 if tag == b"file" else int(tag[1:]) if tag[:1] == b"v" else 0
        self.data = data
        self.pos = 14
        self.width, self.height, self.base = self.u32(), self.u32(), self.u32()
        code = self.u32() if self.version >= 4 else 150
        self.kind, self.size, self.linear = _precision(self.version, code)
        self.compression, self.colormap = 0, None
        for ptype, body in self.properties():
            if ptype == PROP_COMPRESSION and body:
                self.compression = body[0]
            elif ptype == PROP_COLORMAP and len(body) >= 4:
                n = struct.unpack(">I", body[:4])[0]
                self.colormap = body[4:4 + 3 * n]
        self.layer_offsets = self.pointers()

    # ----- reading

    def u32(self):
        if self.pos + 4 > len(self.data):
            raise XCFError("The file is cut short.")
        (v,) = struct.unpack_from(">I", self.data, self.pos)
        self.pos += 4
        return v

    def pointer(self):
        if self.version >= 11:
            if self.pos + 8 > len(self.data):
                raise XCFError("The file is cut short.")
            (v,) = struct.unpack_from(">Q", self.data, self.pos)
            self.pos += 8
            return v
        return self.u32()

    def pointers(self):
        out = []
        while True:
            p = self.pointer()
            if p == 0:
                return out
            out.append(p)

    def string(self):
        n = self.u32()
        s = self.data[self.pos:self.pos + n]
        self.pos += n
        return s.rstrip(b"\0").decode("utf-8", "replace")

    def properties(self):
        while True:
            ptype, length = self.u32(), self.u32()
            if ptype == PROP_END:
                return
            body = self.data[self.pos:self.pos + length]
            self.pos += length
            yield ptype, body

    # ----- layers

    def layer(self, offset):
        self.pos = offset
        w, h, ltype = self.u32(), self.u32(), self.u32()
        self.string()
        info = {"w": w, "h": h, "type": ltype, "opacity": 1.0, "visible": True, "x": 0,
                "y": 0, "apply_mask": False, "group": False, "path": None}
        for ptype, body in self.properties():
            if ptype == PROP_OPACITY and len(body) >= 4:
                info["opacity"] = struct.unpack(">I", body[:4])[0] / 255
            elif ptype == PROP_FLOAT_OPACITY and len(body) >= 4:
                info["opacity"] = struct.unpack(">f", body[:4])[0]
            elif ptype == PROP_VISIBLE and len(body) >= 4:
                info["visible"] = bool(struct.unpack(">I", body[:4])[0])
            elif ptype == PROP_OFFSETS and len(body) >= 8:
                info["x"], info["y"] = struct.unpack(">ii", body[:8])
            elif ptype == PROP_APPLY_MASK and len(body) >= 4:
                info["apply_mask"] = bool(struct.unpack(">I", body[:4])[0])
            elif ptype == PROP_GROUP_ITEM:
                info["group"] = True
            elif ptype == PROP_ITEM_PATH:
                info["path"] = tuple(struct.unpack(f">{len(body) // 4}I", body))
        info["hierarchy"] = self.pointer()
        info["mask"] = self.pointer()
        return info

    def mask(self, offset):
        """A layer mask (a channel): an 8-bit L image."""
        self.pos = offset
        w, h = self.u32(), self.u32()
        self.string()
        for _ in self.properties():
            pass
        return self.pixels(self.pointer(), w, h, channels=1)

    def pixels(self, offset, w, h, channels):
        """Read a hierarchy: interleaved 8-bit bytes, CHANNELS per pixel."""
        self.pos = offset
        hw, hh, bpp = self.u32(), self.u32(), self.u32()
        if (hw, hh) != (w, h) or bpp != channels * self.size:
            raise XCFError("Unexpected pixel layout.")
        level = self.pointer()
        self.pos = level
        lw, lh = self.u32(), self.u32()
        tiles = self.pointers()
        cols, rows = -(-lw // TILE), -(-lh // TILE)
        if len(tiles) < cols * rows:
            raise XCFError("The file is cut short.")
        out = bytearray(w * h * channels)
        stride = w * channels
        for t in range(cols * rows):
            tx, ty = t % cols, t // cols
            tw, th = min(TILE, w - tx * TILE), min(TILE, h - ty * TILE)
            end = tiles[t + 1] if t + 1 < len(tiles) else len(self.data)
            raw = self.tile(tiles[t], end, tw * th, bpp)
            px = self.to_8bit(raw, tw * th, channels)
            row = tw * channels
            for y in range(th):
                o = (ty * TILE + y) * stride + tx * TILE * channels
                out[o:o + row] = px[y * row:(y + 1) * row]
        return bytes(out)

    def tile(self, start, end, npix, bpp):
        data = self.data
        if self.compression == 0:
            return data[start:start + npix * bpp]
        if self.compression == 2:
            try:
                return zlib.decompress(data[start:end])
            except zlib.error as e:
                raise XCFError("Damaged image data.") from e
        if self.compression != 1:
            raise XCFError(f"Unsupported compression ({self.compression}).")
        # RLE: each byte of the pixel is a separate plane, run-length coded.
        out = bytearray(npix * bpp)
        p = start
        for plane in range(bpp):
            buf = bytearray()
            while len(buf) < npix:
                if p >= len(data):
                    raise XCFError("The file is cut short.")
                n = data[p]
                p += 1
                if n >= 128:                        # literal run
                    n = 256 - n
                    if n == 128:
                        n = (data[p] << 8) | data[p + 1]
                        p += 2
                    buf += data[p:p + n]
                    p += n
                else:                               # repeated byte
                    n += 1
                    if n == 128:
                        n = (data[p] << 8) | data[p + 1]
                        p += 2
                    buf += bytes((data[p],)) * n
                    p += 1
            out[plane::bpp] = buf[:npix]
        return bytes(out)

    def to_8bit(self, raw, npix, channels):
        """Big-endian components of any precision → 8-bit, sRGB-encoded colour."""
        n = npix * channels
        if self.kind == "int" and self.size == 1 and not self.linear:
            return raw[:n]
        if self.kind == "int":
            hi = raw[0::self.size][:n]
            if not self.linear:
                return hi
            f = Image.frombytes("L", (n, 1), hi).convert("F").point(lambda v: v / 255)
        elif self.kind == "half":
            vals = struct.unpack(f">{n}e", raw[:n * 2])
            f = Image.frombytes("F", (n, 1), array.array("f", vals).tobytes())
        elif self.kind == "float":
            f = Image.frombytes("F", (n, 1), raw[:n * 4], "raw", "F;32BF")
        else:
            f = Image.frombytes("F", (n, 1), raw[:n * 8], "raw", "F;64BF")
        f = ImageMath.eval("min(max(a, 0.0), 1.0)", a=f)
        plain = f.point(lambda v: v * 255).convert("L").tobytes()
        if not self.linear:
            return plain
        out = bytearray(ImageMath.eval("a ** 0.4545", a=f).point(lambda v: v * 255)
                        .convert("L").tobytes())
        if channels in (2, 4):                      # alpha is not colour: keep it as is
            out[channels - 1::channels] = plain[channels - 1::channels]
        return bytes(out)

    # ----- combining

    def layer_image(self, info):
        ltype = info["type"]
        channels = {0: 3, 1: 4, 2: 1, 3: 2, 4: 1, 5: 2}.get(ltype)
        if channels is None:
            raise XCFError(f"Unknown layer type ({ltype}).")
        w, h = info["w"], info["h"]
        px = self.pixels(info["hierarchy"], w, h, channels)
        if ltype in (0, 1):
            im = Image.frombytes("RGBA" if ltype == 1 else "RGB", (w, h), px).convert("RGBA")
        elif ltype in (2, 3):
            im = Image.frombytes("LA" if ltype == 3 else "L", (w, h), px).convert("RGBA")
        else:
            if self.kind != "int" or self.size != 1:
                raise XCFError("Unexpected indexed layer.")
            idx = Image.frombytes("L", (w, h), bytes(px[0::channels]))
            idx.putpalette((self.colormap or b"") + bytes(768))
            im = idx.convert("RGBA")
            if ltype == 5:
                im.putalpha(Image.frombytes("L", (w, h), bytes(px[1::2])))
        return im


def read(path):
    """(Pillow image, description) for a GIMP XCF file."""
    doc = _XCF(_open_bytes(path))
    if not doc.width or not doc.height:
        raise XCFError("The image has no size.")
    layers = []
    for offset in doc.layer_offsets:
        layers.append(doc.layer(offset))
    # Files without item paths (GIMP 2.6 and older) have no groups: number them.
    for i, info in enumerate(layers):
        if info["path"] is None:
            info["path"] = (i,)
    groups = {info["path"]: info for info in layers if info["group"]}

    def shown(info):
        """Visible, and so is every group it sits in; and the combined opacity."""
        opacity, path = info["opacity"], info["path"]
        if not info["visible"]:
            return False, 0
        for depth in range(1, len(path)):
            g = groups.get(path[:depth])
            if g is not None:
                if not g["visible"]:
                    return False, 0
                opacity *= g["opacity"]
        return True, opacity

    canvas = Image.new("RGBA", (doc.width, doc.height), (0, 0, 0, 0))
    drawn, problems = 0, []
    for info in reversed(layers):                  # the list runs top to bottom
        if info["group"] or info["w"] == 0 or info["h"] == 0:
            continue
        visible, opacity = shown(info)
        if not visible or opacity <= 0:
            continue
        try:
            im = doc.layer_image(info)
            alpha = im.getchannel("A")
            if info["apply_mask"] and info["mask"]:
                mask = Image.frombytes("L", im.size, doc.mask(info["mask"]))
                alpha = ImageChops.multiply(alpha, mask)
            if opacity < 1:
                alpha = alpha.point(lambda v, k=opacity: round(v * k))
            im.putalpha(alpha)
        except (XCFError, ValueError, struct.error, IndexError) as e:
            problems.append(str(e))
            continue
        placed = _crop_to((im, (info["x"], info["y"])), canvas.size)
        if placed is not None:
            canvas.alpha_composite(placed[0], placed[1])
            drawn += 1
    if not drawn and problems:
        raise XCFError(problems[0])
    bits = {"int": 8 * doc.size, "half": 16, "float": 32, "double": 64}[doc.kind]
    kinds = {"int": "integer", "half": "half float", "float": "float", "double": "double"}
    detail = f"{bits}-bit {kinds[doc.kind]}" + (", linear" if doc.linear else "")
    count = sum(1 for info in layers if not info["group"])
    return canvas, f"GIMP image (XCF) — {detail}, {count} layer{'s' if count != 1 else ''}"


if __name__ == "__main__":  # pragma: no cover - quick manual check
    im, desc = read(sys.argv[1])
    print(desc, im.size)
    im.save(sys.argv[2])
