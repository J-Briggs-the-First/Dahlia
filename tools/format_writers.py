"""Writers for test files in formats Pillow can't save: Photoshop (PSD/PSB in
every depth and mode, with layers, with or without the merged image), GIMP
XCF, Krita and OpenRaster. devkit uses them for `formats` and `test`.

They follow the published file specifications. They are for testing the
readers, so they write plain, valid files rather than everything an app would.
"""

import io
import struct
import zipfile

from PIL import Image, ImageChops, ImageCms

PSD_MODES = {"L": 1, "RGB": 3, "CMYK": 4, "LAB": 9}
CMYK_PROFILE = "/usr/share/color/icc/colord/FOGRA39L_coated.icc"


# ---------------------------------------------------------------- Photoshop

def _packbits_rows(raw, row_bytes, rows):
    """PackBits, literal runs only (valid, if not small): (counts, data)."""
    counts, out = [], bytearray()
    for r in range(rows):
        row = raw[r * row_bytes:(r + 1) * row_bytes]
        enc = bytearray()
        for i in range(0, len(row), 128):
            chunk = row[i:i + 128]
            enc.append(len(chunk) - 1)
            enc += chunk
        counts.append(len(enc))
        out += enc
    return counts, bytes(out)


def _deepen(plane8, depth):
    """8-bit samples → the file's depth (32-bit is linear-light float)."""
    if depth == 8:
        return plane8
    if depth == 16:
        out = bytearray(len(plane8) * 2)
        out[0::2] = plane8
        out[1::2] = plane8
        return bytes(out)
    lut = [struct.pack(">f", (v / 255) ** 2.2) for v in range(256)]
    return b"".join(lut[v] for v in plane8)


def _psd_planes(im, mode):
    """The image as 8-bit planes in the file's colour mode."""
    if mode == "RGB":
        return [b.tobytes() for b in im.convert("RGB").split()]
    if mode == "L":
        return [im.convert("L").tobytes()]
    if mode == "CMYK":                         # Photoshop stores ink inverted
        cmyk = ImageCms.profileToProfile(im.convert("RGB"), ImageCms.createProfile("sRGB"),
                                         CMYK_PROFILE, outputMode="CMYK",
                                         renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC)
        return [ImageChops.invert(b).tobytes() for b in cmyk.split()]
    if mode == "LAB":
        t = ImageCms.buildTransform(ImageCms.createProfile("sRGB"),
                                    ImageCms.createProfile("LAB"), "RGB", "LAB")
        lab = ImageCms.applyTransform(im.convert("RGB"), t)
        L, a, b = lab.split()
        return [L.tobytes()] + [c.point(lambda v: v ^ 0x80).tobytes() for c in (a, b)]
    raise ValueError(mode)


def write_psd(im, path, *, version=1, depth=8, mode="RGB", rle=True, alpha=False,
              layers=None, real_merged=True, layers_in_block=False, thumbnail=False):
    """A Photoshop file. LAYERS: dicts with im (RGBA), x, y, opacity, visible."""
    psb = version == 2
    w, h = im.size
    planes = [_deepen(p, depth) for p in _psd_planes(im, mode)]
    if alpha:
        planes.append(_deepen(im.convert("RGBA").getchannel("A").tobytes(), depth))
    length = (lambda n: struct.pack(">Q", n)) if psb else (lambda n: struct.pack(">I", n))
    out = io.BytesIO()
    out.write(b"8BPS" + struct.pack(">H6xHIIHH", version, len(planes), h, w, depth,
                                     PSD_MODES[mode]))
    out.write(struct.pack(">I", 0))            # colour mode data

    res = io.BytesIO()
    version_info = struct.pack(">I?", 1, real_merged) + b"\0" * 12
    res.write(b"8BIM" + struct.pack(">HHI", 1057, 0, len(version_info)) + version_info
              + b"\0" * (len(version_info) % 2))
    if mode == "CMYK":                         # embed the profile, as Photoshop does
        with open(CMYK_PROFILE, "rb") as fh:
            icc = fh.read()
        res.write(b"8BIM" + struct.pack(">HHI", 1039, 0, len(icc)) + icc
                  + b"\0" * (len(icc) % 2))
    if thumbnail:
        small = im.convert("RGB").copy()
        small.thumbnail((160, 160))
        jpeg = io.BytesIO()
        small.save(jpeg, "JPEG")
        body = struct.pack(">6I2H", 1, small.width, small.height, small.width * 3,
                           small.width * small.height * 3, len(jpeg.getvalue()), 24, 1)
        body += jpeg.getvalue()
        res.write(b"8BIM" + struct.pack(">HHI", 1036, 0, len(body)) + body
                  + (b"\0" if len(body) % 2 else b""))
    out.write(struct.pack(">I", len(res.getvalue())) + res.getvalue())

    info = b""
    if layers:
        recs, data = io.BytesIO(), io.BytesIO()
        for n, layer in enumerate(layers):
            lim = layer["im"].convert("RGBA")
            x, y = layer.get("x", 0), layer.get("y", 0)
            chans = [(-1, lim.getchannel("A").tobytes())]
            chans += list(enumerate(_psd_planes(lim, mode)))
            recs.write(struct.pack(">4i", y, x, y + lim.height, x + lim.width))
            recs.write(struct.pack(">H", len(chans)))
            for cid, plane in chans:
                plane = _deepen(plane, depth)
                recs.write(struct.pack(">h", cid) + length(2 + len(plane)))
                data.write(struct.pack(">H", 0) + plane)
            flags = 0 if layer.get("visible", True) else 0x02
            recs.write(b"8BIMnorm" + struct.pack(">BBBB", layer.get("opacity", 255), 0, flags, 0))
            name = f"Layer {n}".encode()
            pascal = bytes([len(name)]) + name
            pascal += b"\0" * (-len(pascal) % 4)
            extra = struct.pack(">II", 0, 0) + pascal
            recs.write(struct.pack(">I", len(extra)) + extra)
        info = struct.pack(">h", -len(layers) if alpha else len(layers)) + recs.getvalue() \
            + data.getvalue()
        info += b"\0" * (len(info) % 2)
    section = io.BytesIO()
    if layers and layers_in_block:             # how 16/32-bit Photoshop files keep them
        section.write(length(0) + struct.pack(">I", 0))
        key = {8: b"Layr", 16: b"Lr16", 32: b"Lr32"}[depth]
        pad = b"\0" * (-len(info) % 4)
        section.write(b"8BIM" + key + length(len(info) + len(pad)) + info + pad)
    else:
        section.write(length(len(info)) + info + struct.pack(">I", 0))
    out.write(length(len(section.getvalue())) + section.getvalue())

    if not real_merged:                        # Photoshop then stores a blank (white) image
        planes = [b"\xff" * len(p) for p in planes]
    row_bytes = w * depth // 8
    if rle and depth == 8:
        counts, body = [], bytearray()
        for p in planes:
            c, d = _packbits_rows(p, row_bytes, h)
            counts += c
            body += d
        out.write(struct.pack(">H", 1))
        out.write(struct.pack(f">{len(counts)}{'I' if psb else 'H'}", *counts) + body)
    else:
        out.write(struct.pack(">H", 0) + b"".join(planes))
    with open(path, "wb") as fh:
        fh.write(out.getvalue())


# ------------------------------------------------------------------- GIMP

def _xcf_rle(raw, bpp):
    """XCF tile RLE, literal runs only: each byte of the pixel a separate plane."""
    out = bytearray()
    for k in range(bpp):
        plane = raw[k::bpp]
        for i in range(0, len(plane), 127):
            chunk = plane[i:i + 127]
            out.append(256 - len(chunk))
            out += chunk
    return bytes(out)


def write_xcf(size, layers, path, rle=True):
    """An 8-bit RGB GIMP file (the GIMP 2.6 layout). LAYERS, top first:
    dicts with im (RGBA), x, y, opacity (0–255), visible."""
    w, h = size
    buf = bytearray(b"gimp xcf v003\0")
    buf += struct.pack(">III", w, h, 0)
    buf += struct.pack(">IIB", 17, 1, 1 if rle else 0) + struct.pack(">II", 0, 0)
    table = len(buf)
    buf += b"\0" * 4 * (len(layers) + 1) + struct.pack(">I", 0)   # layers, then channels

    for n, layer in enumerate(layers):
        im = layer["im"].convert("RGBA")
        lw, lh = im.size
        struct.pack_into(">I", buf, table + 4 * n, len(buf))
        name = f"Layer {n}".encode() + b"\0"
        buf += struct.pack(">III", lw, lh, 1) + struct.pack(">I", len(name)) + name
        buf += struct.pack(">III", 6, 4, layer.get("opacity", 255))
        buf += struct.pack(">III", 8, 4, 1 if layer.get("visible", True) else 0)
        buf += struct.pack(">IIii", 15, 8, layer.get("x", 0), layer.get("y", 0))
        buf += struct.pack(">II", 0, 0)
        hier_ptr = len(buf)
        buf += struct.pack(">II", 0, 0)                            # hierarchy, mask
        struct.pack_into(">I", buf, hier_ptr, len(buf))
        buf += struct.pack(">III", lw, lh, 4)
        level_ptr = len(buf)
        buf += struct.pack(">II", 0, 0)
        struct.pack_into(">I", buf, level_ptr, len(buf))
        cols, rows = -(-lw // 64), -(-lh // 64)
        buf += struct.pack(">II", lw, lh)
        tiles_at = len(buf)
        buf += b"\0" * 4 * (cols * rows + 1)
        for t in range(cols * rows):
            tx, ty = t % cols, t // cols
            tile = im.crop((tx * 64, ty * 64, min(lw, tx * 64 + 64), min(lh, ty * 64 + 64)))
            raw = tile.tobytes()
            struct.pack_into(">I", buf, tiles_at + 4 * t, len(buf))
            buf += _xcf_rle(raw, 4) if rle else raw
    with open(path, "wb") as fh:
        fh.write(bytes(buf))


# --------------------------------------------------------- Krita, OpenRaster

def _png(im):
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def write_kra(im, path):
    """A Krita file as Krita writes its outside: mimetype, the merged image
    and a small preview (the layers themselves are left out)."""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/x-krita", compress_type=zipfile.ZIP_STORED)
        z.writestr("maindoc.xml", f'<?xml version="1.0"?><DOC><IMAGE width="{im.width}" '
                                  f'height="{im.height}"/></DOC>')
        z.writestr("mergedimage.png", _png(im))
        small = im.copy()
        small.thumbnail((256, 256))
        z.writestr("preview.png", _png(small))


def write_ora(size, layers, path):
    """An OpenRaster file with layers and a thumbnail but no merged image, so
    a viewer has to combine the layers. LAYERS, top first: dicts with im, x,
    y, opacity (0–1), visible."""
    w, h = size
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "image/openraster", compress_type=zipfile.ZIP_STORED)
        items = []
        for n, layer in enumerate(layers):
            src = f"data/layer{n}.png"
            z.writestr(src, _png(layer["im"].convert("RGBA")))
            vis = "visible" if layer.get("visible", True) else "hidden"
            items.append(f'<layer src="{src}" x="{layer.get("x", 0)}" y="{layer.get("y", 0)}" '
                         f'opacity="{layer.get("opacity", 1)}" visibility="{vis}"/>')
        z.writestr("stack.xml", f'<?xml version="1.0"?><image w="{w}" h="{h}"><stack>'
                                + "".join(items) + "</stack></image>")
        thumb = Image.new("RGB", (64, 40), (128, 128, 128))
        z.writestr("Thumbnails/thumbnail.png", _png(thumb))
