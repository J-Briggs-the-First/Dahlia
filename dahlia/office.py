"""Drawings from other apps, rendered by LibreOffice (when it is installed).

LibreOffice reads many proprietary drawing and publishing formats that no
image library does: CorelDRAW, Visio, Publisher, FreeHand, PageMaker,
Windows EMF, Mac PICT and more. It converts the file to PDF (in the
background, with its own private settings, so a LibreOffice you have open is
not disturbed), and Poppler draws the first page at the size Dahlia needs.

Converting takes a second or two, so the PDF is kept in
~/.cache/dahlia/rendered and reused until the file changes.
"""

import fcntl
import hashlib
import os
import shutil
import subprocess
import tempfile
import threading

from gi.repository import GLib

SOFFICE = shutil.which("soffice") or shutil.which("libreoffice")

FORMATS = {
    "cdr": "CorelDRAW", "cdt": "CorelDRAW template", "cmx": "Corel Presentation Exchange",
    "vsd": "Microsoft Visio", "vsdx": "Microsoft Visio", "vsdm": "Microsoft Visio",
    "vdx": "Microsoft Visio XML", "vst": "Microsoft Visio template",
    "vstx": "Microsoft Visio template", "pub": "Microsoft Publisher",
    "emf": "Windows Enhanced Metafile (EMF)", "emz": "Windows Enhanced Metafile (EMF)",
    "wmz": "Windows Metafile (WMF)", "pct": "Mac PICT", "pict": "Mac PICT",
    "cgm": "Computer Graphics Metafile", "wpg": "WordPerfect Graphics", "svm": "StarView Metafile",
    "met": "OS/2 Metafile", "fh": "Adobe FreeHand", "fh11": "Adobe FreeHand",
    "pmd": "Adobe PageMaker", "p65": "Adobe PageMaker", "zmf": "Zoner Draw",
    "odg": "OpenDocument Drawing", "fodg": "OpenDocument Drawing", "otg": "OpenDocument Drawing template",
}
EXTENSIONS = set(FORMATS) if SOFFICE else set()

TIMEOUT = 90
KEEP = 300                       # converted files kept in the cache

_lock = threading.Lock()         # one conversion at a time in this process …
CACHE = os.path.join(GLib.get_user_cache_dir(), "dahlia")


class OfficeError(Exception):
    pass


def _cache_name(path):
    st = os.stat(path)
    key = f"{os.path.abspath(path)}\0{st.st_mtime_ns}\0{st.st_size}".encode()
    return os.path.join(CACHE, "rendered", hashlib.sha1(key).hexdigest() + ".pdf")


def _prune(folder):
    try:
        files = [os.path.join(folder, f) for f in os.listdir(folder) if f.endswith(".pdf")]
    except OSError:
        return
    if len(files) <= KEEP:
        return
    files.sort(key=lambda f: os.stat(f).st_atime)
    for f in files[:len(files) - KEEP]:
        try:
            os.remove(f)
        except OSError:
            pass


def to_pdf(path):
    """The file converted to PDF (from the cache when it hasn't changed)."""
    if not SOFFICE:
        raise OfficeError("Showing this file needs LibreOffice (sudo apt install libreoffice).")
    out = _cache_name(path)
    if os.path.exists(out):
        os.utime(out)
        return out
    os.makedirs(os.path.dirname(out), exist_ok=True)
    profile = os.path.join(CACHE, "libreoffice-profile")
    with _lock, open(os.path.join(CACHE, "libreoffice.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)          # … and across Dahlia windows
        if os.path.exists(out):
            return out
        with tempfile.TemporaryDirectory(prefix="dahlia-office-") as tmp:
            # A private copy with a plain name: LibreOffice names its output
            # after the input, and some names upset it.
            ext = os.path.splitext(path)[1].lower()
            src = os.path.join(tmp, "drawing" + ext)
            try:
                os.symlink(os.path.abspath(path), src)
            except OSError:
                shutil.copyfile(path, src)
            cmd = [SOFFICE, f"-env:UserInstallation={GLib.filename_to_uri(profile, None)}",
                   "--headless", "--invisible", "--norestore", "--nologo", "--nolockcheck",
                   "--convert-to", "pdf", "--outdir", tmp, src]
            try:
                done = subprocess.run(cmd, capture_output=True, timeout=TIMEOUT,
                                      stdin=subprocess.DEVNULL)
            except subprocess.TimeoutExpired as e:
                raise OfficeError("LibreOffice took too long to open this file.") from e
            made = os.path.join(tmp, "drawing.pdf")
            if not os.path.exists(made) or os.path.getsize(made) == 0:
                msg = done.stderr.decode(errors="replace").strip().splitlines()
                raise OfficeError("LibreOffice couldn't open this file."
                                  + (f"\n{msg[-1][:160]}" if msg else ""))
            shutil.move(made, out)
    _prune(os.path.dirname(out))
    return out


def describe(ext):
    return FORMATS.get(ext, "Drawing")
