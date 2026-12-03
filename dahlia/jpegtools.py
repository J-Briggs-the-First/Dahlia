"""Lossless JPEG rotation: turn and flip a photo by changing its EXIF
Orientation tag, without decoding and re-encoding the picture itself.

Every viewer, browser and photo app reads the tag, so the photo shows the new
way round while the compressed image data stays byte-for-byte the same."""

import os
import struct

# EXIF orientation -> the 2x2 matrix that turns the stored image into the
# shown one (x right, y down). 6 = turn 90° clockwise, 8 = 90° anticlockwise.
_MATS = {
    1: ((1, 0), (0, 1)), 2: ((-1, 0), (0, 1)), 3: ((-1, 0), (0, -1)), 4: ((1, 0), (0, -1)),
    5: ((0, 1), (1, 0)), 6: ((0, -1), (1, 0)), 7: ((0, -1), (-1, 0)), 8: ((0, 1), (-1, 0)),
}
_FROM_MAT = {m: o for o, m in _MATS.items()}
_OPS = {"cw": _MATS[6], "ccw": _MATS[8], "h": _MATS[2], "v": _MATS[4]}


class JpegError(Exception):
    pass


def _mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(2)) for j in range(2))
                 for i in range(2))


def compose(orientation, ops):
    """The orientation after applying OPS ('cw', 'ccw', 'h', 'v', in order) to
    an image currently shown with ORIENTATION."""
    m = _MATS.get(orientation, _MATS[1])
    for op in ops:
        m = _mul(_OPS[op], m)
    return _FROM_MAT[m]


def _segments(data):
    """(marker, start, end) for each segment before the image data."""
    if data[:2] != b"\xff\xd8":
        raise JpegError("not a JPEG file")
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            raise JpegError("damaged JPEG file")
        marker = data[i + 1]
        if marker == 0xFF:
            i += 1
            continue
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        yield marker, i, i + 2 + length
        if marker == 0xDA:            # start of scan: image data follows
            return
        i += 2 + length


def _exif_segment(data):
    for marker, start, end in _segments(data):
        if marker == 0xE1 and data[start + 4:start + 10] == b"Exif\x00\x00":
            return start, end
    return None


def _orientation_offset(data, seg):
    """Byte offset of the Orientation value inside the file, or None."""
    tiff = seg[0] + 10
    order = {b"II": "<", b"MM": ">"}.get(bytes(data[tiff:tiff + 2]))
    if order is None:
        return None, None
    (ifd,) = struct.unpack(order + "I", data[tiff + 4:tiff + 8])
    base = tiff + ifd
    (count,) = struct.unpack(order + "H", data[base:base + 2])
    for k in range(count):
        e = base + 2 + 12 * k
        tag, typ = struct.unpack(order + "HH", data[e:e + 4])
        if tag == 0x0112 and typ == 3:
            return e + 8, order
    return None, order


def read_orientation(path):
    with open(path, "rb") as fh:
        data = fh.read()
    seg = _exif_segment(data)
    if seg is None:
        return 1
    off, order = _orientation_offset(data, seg)
    if off is None:
        return 1
    value = struct.unpack(order + "H", data[off:off + 2])[0]
    return value if value in _MATS else 1


def set_orientation(path, orientation):
    """Write ORIENTATION into PATH's EXIF without touching the image data."""
    with open(path, "rb") as fh:
        data = bytearray(fh.read())
    seg = _exif_segment(data)
    if seg is None:
        # No EXIF at all: add a minimal one holding just the orientation.
        tiff = b"MM\x00\x2a" + struct.pack(">I", 8) + struct.pack(">H", 1)
        tiff += struct.pack(">HHI", 0x0112, 3, 1) + struct.pack(">HH", orientation, 0)
        tiff += struct.pack(">I", 0)
        payload = b"Exif\x00\x00" + tiff
        segment = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
        # after a JFIF APP0 if there is one, otherwise straight after SOI
        at = 2
        for marker, start, end in _segments(bytes(data)):
            if marker == 0xE0 and start == 2:
                at = end
            break
        data[at:at] = segment
    else:
        off, order = _orientation_offset(data, seg)
        if off is not None:
            data[off:off + 2] = struct.pack(order + "H", orientation)
        else:
            # EXIF without an Orientation tag: let Pillow rewrite the EXIF block
            # (the picture data is still copied across untouched).
            try:
                from PIL import Image
                with Image.open(bytes_io(bytes(data))) as im:
                    exif = im.getexif()
                exif[0x0112] = orientation
                payload = exif.tobytes()
                if not payload.startswith(b"Exif\x00\x00"):     # older Pillow
                    payload = b"Exif\x00\x00" + payload
            except Exception as e:  # noqa: BLE001
                raise JpegError(f"couldn't update the EXIF data: {e}") from e
            start, end = seg
            data[start:end] = b"\xff\xe1" + struct.pack(">H", len(payload) + 2) + payload
    tmp = path + ".dahlia-tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def bytes_io(data):
    import io
    return io.BytesIO(data)


def image_data(path):
    """The compressed picture (from the start of scan to the end), for tests."""
    with open(path, "rb") as fh:
        data = fh.read()
    for marker, start, _end in _segments(data):
        if marker == 0xDA:
            return data[start:]
    raise JpegError("no image data")
