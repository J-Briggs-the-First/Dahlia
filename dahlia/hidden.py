"""Pictures kept out of sight. Ctrl+Alt+H moves the picture you are looking
at into a private folder (~/.local/state/dahlia/.store, readable by you
alone), so it leaves its folder, Files, other viewers, Starred, Recent and
your categories. Ctrl+Shift+Alt+H asks for your PIN and shows them; there
Ctrl+Alt+H puts one back where it came from, with its star and categories.

Nothing in the menus, Settings or the shortcuts list mentions it. The files
are moved, not encrypted: the PIN keeps Dahlia from showing them, not
someone who goes looking in that folder.

An index next to them, .index.json, remembers where each came from:
{"pin": {"salt", "hash"}, "files": {name: {"from", "at", "star", "title",
"keep", "categories"}}}."""

import hashlib
import json
import os
import secrets
import time

from gi.repository import Gio, GLib

from .settings import STATE_DIR

FOLDER = os.path.join(STATE_DIR, ".store")
INDEX = ".index.json"
ROUNDS = 200_000
PHONE_FOLDER = "store"         # Android/data/<app>/files/store on the phone


class Hidden:
    def __init__(self, folder=None):
        self.folder = os.path.abspath(folder or FOLDER)
        self.unlocked = False          # until the app quits or the view is left
        self._failures = []            # times of wrong PINs, to slow guessing
        data = {}
        try:
            with open(os.path.join(self.folder, INDEX)) as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            pass
        pin = data.get("pin") if isinstance(data, dict) else None
        self._pin = pin if isinstance(pin, dict) and "salt" in pin and "hash" in pin else None
        files = data.get("files", {}) if isinstance(data, dict) else {}
        self._files = {n: v for n, v in files.items()
                       if isinstance(n, str) and "/" not in n and isinstance(v, dict)}
        self._listeners = []

    # ---------------------------------------------------------------- PIN

    def has_pin(self):
        return self._pin is not None

    @staticmethod
    def _hash(pin, salt):
        return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), ROUNDS).hex()

    def set_pin(self, pin):
        salt = secrets.token_hex(16)
        self._pin = {"salt": salt, "hash": self._hash(pin, salt)}
        self.unlocked = True
        self._save()

    def wait(self):
        """Seconds to wait before another try (after five wrong ones)."""
        now = time.monotonic()
        self._failures = [t for t in self._failures if now - t < 60]
        if len(self._failures) < 5:
            return 0
        return max(0, int(30 - (now - self._failures[-1])) + 1)

    def unlock(self, pin):
        if self._pin is None or self.wait():
            return False
        ok = secrets.compare_digest(self._hash(pin, self._pin["salt"]), self._pin["hash"])
        if ok:
            self._failures.clear()
            self.unlocked = True
        else:
            self._failures.append(time.monotonic())
        return ok

    def lock(self):
        self.unlocked = False

    # ------------------------------------------------------------ pictures

    def contains(self, path):
        return bool(path) and os.path.abspath(path).startswith(self.folder + os.sep)

    def list(self):
        """The hidden pictures, the most recently hidden first."""
        names = sorted(self._files, key=lambda n: -float(self._files[n].get("at", 0)))
        paths = [os.path.join(self.folder, n) for n in names]
        return [p for p in paths if os.path.isfile(p)]

    def items(self):
        """[(path, hidden_at)] for Send to Phone."""
        return [(p, float(self._files[os.path.basename(p)].get("at", 0))) for p in self.list()]

    def __len__(self):
        return len(self.list())

    def origin(self, path):
        return self._files.get(os.path.basename(path), {}).get("from")

    def hide(self, path, pins=None, categories=None, recent=None):
        """Move PATH out of sight; it leaves your stars, categories and recent
        pictures (remembered, for when it is put back). Returns where it went."""
        path = os.path.abspath(path)
        os.makedirs(self.folder, mode=0o700, exist_ok=True)
        os.chmod(self.folder, 0o700)
        name = _free_name(self.folder, os.path.basename(path), set(self._files) | {INDEX})
        dest = os.path.join(self.folder, name)
        _move(path, dest)
        entry = {"from": path, "at": time.time()}
        if pins is not None and path in pins:
            entry["star"] = pins.pinned_at(path)
            if pins.title(path):
                entry["title"] = pins.title(path)
            if pins.keep(path):
                entry["keep"] = True
            pins.set(path, False)
        if categories is not None:
            cats, left_out = categories.memberships(path)
            if cats:
                entry["categories"] = cats
            if left_out:
                entry["left_out"] = left_out
            categories.forget(path)
        if recent is not None:
            recent.forget(path)
        forget_thumbnails(path)
        self._files[name] = entry
        self._save()
        return dest

    def restore(self, path, pins=None, categories=None):
        """Put PATH back where it came from (beside it, if that name is taken
        now), starred and filed as it was. Returns the path it has now."""
        name = os.path.basename(path)
        entry = self._files.get(name, {})
        origin = entry.get("from") or os.path.join(
            GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
            or GLib.get_home_dir(), name)
        folder = os.path.dirname(origin)
        os.makedirs(folder, exist_ok=True)
        dest = os.path.join(folder, _free_name(folder, os.path.basename(origin), set()))
        _move(path, dest)
        del self._files[name]
        self._save()
        if pins is not None and "star" in entry:
            pins.restore(dest, float(entry["star"]), entry.get("title"), entry.get("keep", False))
        if categories is not None:
            for n, t in entry.get("categories", {}).items():
                if n in categories.names():
                    categories.set(dest, n, True)
            for n in entry.get("left_out", []):
                categories.set(dest, n, False)
        return dest

    def delete(self, path):
        """Delete PATH for good (not to the Trash, where it would be seen)."""
        os.remove(path)
        self._files.pop(os.path.basename(path), None)
        self._save()

    # ----------------------------------------------------------- listeners

    def connect(self, fn):
        self._listeners.append(fn)

    def disconnect(self, fn):
        if fn in self._listeners:
            self._listeners.remove(fn)

    def _save(self):
        os.makedirs(self.folder, mode=0o700, exist_ok=True)
        path = os.path.join(self.folder, INDEX)
        tmp = path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump({"pin": self._pin, "files": self._files}, fh, indent=1)
        os.replace(tmp, path)
        for fn in list(self._listeners):
            fn()


def _free_name(folder, name, taken):
    stem, ext = os.path.splitext(name)
    candidate, n = name, 2
    while candidate in taken or os.path.lexists(os.path.join(folder, candidate)):
        candidate = f"{stem} ({n}){ext}"
        n += 1
    return candidate


def _move(src, dest):
    """Rename, or copy and delete across drives; the file keeps its dates."""
    Gio.File.new_for_path(src).move(Gio.File.new_for_path(dest),
                                    Gio.FileCopyFlags.ALL_METADATA, None, None, None)


def forget_thumbnails(path):
    """Delete the thumbnails Files and others made of PATH (they are named
    after its address), so the picture doesn't linger in ~/.cache."""
    uri = Gio.File.new_for_path(path).get_uri()
    png = hashlib.md5(uri.encode()).hexdigest() + ".png"
    base = os.path.join(GLib.get_user_cache_dir(), "thumbnails")
    folders = [os.path.join(base, s) for s in ("normal", "large", "x-large", "xx-large")]
    try:
        folders += [os.path.join(base, "fail", s) for s in os.listdir(os.path.join(base, "fail"))]
    except OSError:
        pass
    for folder in folders:
        try:
            os.remove(os.path.join(folder, png))
        except OSError:
            pass
