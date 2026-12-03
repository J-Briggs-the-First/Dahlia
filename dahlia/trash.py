"""Undo for Move to Trash: put a file back from the Trash.

Follows the freedesktop.org Trash specification (what GNOME Files uses): a
trashed file sits in <trash>/files/NAME next to <trash>/info/NAME.trashinfo,
which records its original path. The trash is ~/.local/share/Trash for files
in your home, or .Trash-UID / .Trash/UID at the top of other drives."""

import os
import shutil
from urllib.parse import unquote

from gi.repository import GLib


def _trash_dirs(path):
    """Trash folders that may hold PATH, with the base its Path= lines are
    relative to (None: absolute paths)."""
    dirs = [(os.path.join(GLib.get_user_data_dir(), "Trash"), None)]
    top = os.path.dirname(os.path.abspath(path))
    while not os.path.ismount(top) and top != "/":
        top = os.path.dirname(top)
    uid = str(os.getuid())
    dirs.append((os.path.join(top, f".Trash-{uid}"), top))
    dirs.append((os.path.join(top, ".Trash", uid), top))
    return dirs


def _read_info(info_path):
    original, date = None, ""
    try:
        with open(info_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith("Path="):
                    original = unquote(line[5:].strip())
                elif line.startswith("DeletionDate="):
                    date = line[13:].strip()
    except OSError:
        return None, ""
    return original, date


def restore(path):
    """Move the most recently trashed copy of PATH back. Returns True if it did."""
    path = os.path.abspath(path)
    if os.path.lexists(path):
        return False                      # something new is there now: leave both alone
    best = None
    for trash, base in _trash_dirs(path):
        info_dir = os.path.join(trash, "info")
        try:
            names = os.listdir(info_dir)
        except OSError:
            continue
        for name in names:
            if not name.endswith(".trashinfo"):
                continue
            original, date = _read_info(os.path.join(info_dir, name))
            if original is None:
                continue
            if base is not None and not os.path.isabs(original):
                original = os.path.join(base, original)
            if os.path.abspath(original) == path and (best is None or date > best[0]):
                best = (date, trash, name[:-len(".trashinfo")])
    if best is None:
        return False
    _date, trash, name = best
    src = os.path.join(trash, "files", name)
    if not os.path.lexists(src):
        return False
    shutil.move(src, path)
    try:
        os.remove(os.path.join(trash, "info", name + ".trashinfo"))
    except OSError:
        pass
    return True
