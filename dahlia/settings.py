"""User settings, the most-viewed recent images and pinned images, as small JSON files.

Settings live in ~/.config/dahlia/settings.json and the recent list in
~/.local/state/dahlia/recent.json, so reinstalling never touches them.
"""

import json
import os
import time

import gi

gi.require_version("GLib", "2.0")
from gi.repository import GLib  # noqa: E402

from .loader import is_image_name, list_images  # noqa: E402

CONFIG_DIR = os.path.join(GLib.get_user_config_dir(), "dahlia")
STATE_DIR = os.path.join(
    os.environ.get("XDG_STATE_HOME") or os.path.join(GLib.get_home_dir(), ".local", "state"),
    "dahlia",
)


def _load(path):
    try:
        with open(path) as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(data, fh, indent=1)
    os.replace(tmp, path)


class OpenImages:
    """Which images Dahlia has open right now, for the top-bar menu. Each running
    Dahlia keeps its own file, ~/.local/state/dahlia/open/<pid>.json =
    {"pid", "active", "open": [paths], "time"}, so several copies (Settings ›
    multiple windows) don't overwrite each other. The pid lets the menu ignore
    a file whose Dahlia has quit or crashed; "time" says which one was used last."""

    def __init__(self, folder=None):
        self.folder = folder or os.path.join(STATE_DIR, "open")
        self.path = os.path.join(self.folder, f"{os.getpid()}.json")
        self._last = None
        self._tidied = False

    def publish(self, active, paths):
        data = {"pid": os.getpid(), "active": active, "open": sorted(set(paths))}
        if data == self._last:
            return
        self._last = dict(data)
        data["time"] = time.time()
        try:
            _save(self.path, data)
        except OSError:
            pass
        if not self._tidied:
            self._tidied = True
            self._tidy()

    def _tidy(self):
        """Remove files left by a Dahlia that crashed, and the single open.json
        an earlier version used."""
        try:
            os.remove(os.path.join(os.path.dirname(self.folder), "open.json"))
        except OSError:
            pass
        try:
            names = os.listdir(self.folder)
        except OSError:
            return
        for name in names:
            pid = name[:-5] if name.endswith(".json") else ""
            if pid.isdigit() and not os.path.exists(f"/proc/{pid}"):
                try:
                    os.remove(os.path.join(self.folder, name))
                except OSError:
                    pass

    def clear(self):
        """On quit: remove our file."""
        try:
            os.remove(self.path)
        except OSError:
            pass


class Settings:
    DEFAULTS = {
        "hide_after_seconds": 2,     # controls fade out after this much stillness
        "slideshow_seconds": 4,
        "loop": True,                # after the last image, go back to the first
        "confirm_trash": False,
        "remember_recent": True,
        "multiple_windows": False,   # opening an image from Files / the terminal gets a new window
        "order": "name",             # name | newest | oldest
        "phone_folder": "",          # where Send Starred to Phone last went (a URI)
        "recent_limit": 50,          # how many viewed images Most viewed remembers
        "info_overlay": False,       # I: camera settings, size and file over the picture
        "app_icon": "white-gold",    # the icon's colours (dahlia/icons.py)
        "shortcuts": {},             # keys you changed: {action: [keys]} (dahlia/shortcuts.py)
        # the Explorer (E), the panel on the left: as you left it
        "explorer_open": False,
        "explorer_width": 320,
        "explorer_view": "list",              # list | tiles
        "explorer_places": True,              # the Places section is open
        "explorer_hidden": False,             # show hidden files and folders
        # Fluidity (drawn by the top-bar extension, which reads this file too)
        "fluidity_enabled": False,
        "fluidity_model": "midnight-water",   # a model's file name, or "wallpaper"
        "fluidity_motion": "swirl",           # how "wallpaper" moves: swirl | ripple | sway
        "fluidity_speed": 1.0,
        "fluidity_fps": 30,
        "fluidity_detail": "standard",        # standard | light
        "fluidity_pause_battery": True,
        "fluidity_revision": 0,               # bumped by the Studio: reload the scene
    }
    CHOICES = {"order": ("name", "newest", "oldest"), "recent_limit": (10, 25, 50, 100, 200),
               "explorer_view": ("list", "tiles"),
               "app_icon": ("white-gold", "white-copper", "purple-gold", "gold-plum", "black-amber"),
               "fluidity_motion": ("swirl", "ripple", "sway"),
               "fluidity_speed": (0.5, 0.75, 1.0, 1.5, 2.0),
               "fluidity_fps": (15, 24, 30, 60), "fluidity_detail": ("standard", "light")}
    LIMITS = {"hide_after_seconds": (1, 10), "slideshow_seconds": (1, 60),
              "explorer_width": (240, 600)}

    def __init__(self, path=None):
        self.path = path or os.path.join(CONFIG_DIR, "settings.json")
        self._values = self._read()
        self._listeners = []
        self._monitor = None

    def _read(self):
        values = dict(self.DEFAULTS)
        stored = _load(self.path)
        for key, default in self.DEFAULTS.items():
            value = stored.get(key)
            if isinstance(default, float) and type(value) is int:
                value = float(value)
            if type(value) is not type(default):   # missing or wrong type: keep default
                continue
            if key in self.LIMITS:
                lo, hi = self.LIMITS[key]
                value = max(lo, min(hi, value))
            if key in self.CHOICES and value not in self.CHOICES[key]:
                continue
            values[key] = value
        return values

    def watch(self):
        """Follow changes made outside Dahlia (the top bar's Fluidity switch)."""
        from gi.repository import Gio
        try:
            self._monitor = Gio.File.new_for_path(self.path).monitor_file(
                Gio.FileMonitorFlags.NONE, None)
        except GLib.Error:
            return
        self._monitor.connect("changed", self._on_file_changed)

    def _on_file_changed(self, _monitor, _file, _other, _event):
        fresh = self._read()
        changed = [k for k in fresh if fresh[k] != self._values.get(k)]
        if not changed:
            return
        self._values = fresh
        for key in changed:
            for fn in list(self._listeners):
                fn(key)

    def __getitem__(self, key):
        return self._values[key]

    def __setitem__(self, key, value):
        if self._values.get(key) == value:
            return
        self._values[key] = value
        try:
            # keep keys this version doesn't know (written by a newer Dahlia, say)
            _save(self.path, {**_load(self.path), **self._values})
        except OSError:
            pass
        for fn in list(self._listeners):
            fn(key)

    def connect(self, fn):
        self._listeners.append(fn)

    def disconnect(self, fn):
        if fn in self._listeners:
            self._listeners.remove(fn)


class RecentImages:
    """Images ranked by how often they've been viewed (ties: most recent first)."""

    KEEP = 50       # entries remembered (Settings ▸ Pinned & Recent changes it)
    SHOW = 10       # entries in the menu

    def __init__(self, path=None):
        self.path = path or os.path.join(STATE_DIR, "recent.json")
        raw = _load(self.path).get("images", {})
        self._items = {
            p: {"count": int(v.get("count", 0)), "last": float(v.get("last", 0))}
            for p, v in raw.items() if isinstance(v, dict)
        }
        self._listeners = []
        self.limit = self.KEEP

    def __len__(self):
        return len(self._items)

    def set_limit(self, limit):
        """Remember at most LIMIT images: the least viewed go first."""
        self.limit = limit
        if self._trim():
            self._changed()

    def _trim(self):
        if len(self._items) <= self.limit:
            return False
        ranked = sorted(self._items, key=self._rank)
        for p in ranked[self.limit:]:
            del self._items[p]
        return True

    def record(self, path):
        item = self._items.setdefault(path, {"count": 0, "last": 0.0})
        item["count"] += 1
        item["last"] = time.time()
        self._trim()
        self._changed()

    def top(self, n=SHOW):
        """Most viewed first; files that no longer exist are skipped."""
        ranked = sorted(self._items, key=self._rank)
        return [(p, self._items[p]["count"]) for p in ranked if os.path.isfile(p)][:n]

    def clear(self):
        self._items.clear()
        self._changed()

    def rename(self, old, new):
        """A file was renamed: keep its view count."""
        if old in self._items:
            self._items[new] = self._items.pop(old)
            self._changed()

    def forget(self, path):
        """Drop PATH from the list altogether."""
        if self._items.pop(path, None) is not None:
            self._changed()

    def count(self, path):
        return self._items.get(path, {}).get("count", 0)

    def last(self, path):
        """When PATH was last viewed (0 if it isn't remembered)."""
        return self._items.get(path, {}).get("last", 0.0)

    def connect(self, fn):
        self._listeners.append(fn)

    def disconnect(self, fn):
        if fn in self._listeners:
            self._listeners.remove(fn)

    def _rank(self, path):
        item = self._items[path]
        return (-item["count"], -item["last"])

    def _changed(self):
        try:
            _save(self.path, {"images": self._items})
        except OSError:
            pass
        for fn in list(self._listeners):
            fn()


class PinnedImages:
    """Images starred as Important. Shared with the top-bar extension through
    ~/.local/state/dahlia/pins.json (newest pin first). Each may also have a
    title of your own and be kept on the Curated menu whatever its views."""

    def __init__(self, path=None):
        self.path = path or os.path.join(STATE_DIR, "pins.json")
        raw = _load(self.path).get("images", {})
        self._items = {p: float(v.get("pinned_at", 0)) for p, v in raw.items()
                       if isinstance(v, dict)}
        self._meta = {}
        for p, v in raw.items():
            if not isinstance(v, dict):
                continue
            meta = {}
            if isinstance(v.get("title"), str) and v["title"].strip():
                meta["title"] = v["title"].strip()
            if v.get("keep") is True:
                meta["keep"] = True
            if meta:
                self._meta[p] = meta
        self._listeners = []

    def __len__(self):
        return len(self._items)

    def __contains__(self, path):
        return path in self._items

    def set(self, path, pinned):
        if pinned == (path in self._items):
            return
        if pinned:
            self._items[path] = time.time()
        else:
            del self._items[path]
            self._meta.pop(path, None)
        self._changed()

    def add(self, paths):
        """Star every one of PATHS at once (one save, one change)."""
        now = time.time()
        new = [p for p in paths if p not in self._items]
        for i, p in enumerate(new):
            self._items[p] = now - i * 1e-3        # keeps the order they came in
        if new:
            self._changed()
        return len(new)

    def restore(self, path, pinned_at, title=None, keep=False):
        """Star PATH again exactly as it was (Undo after Remove)."""
        self._items[path] = pinned_at
        self._meta.pop(path, None)
        self._set_meta(path, title, keep)
        self._changed()

    def title(self, path):
        """The title you gave PATH, or None."""
        return self._meta.get(path, {}).get("title")

    def keep(self, path):
        """True when PATH stays on the Curated menu whatever its views."""
        return self._meta.get(path, {}).get("keep", False)

    def pinned_at(self, path):
        return self._items.get(path, 0.0)

    def edit(self, path, title=None, keep=False):
        """Give PATH a title (None or blank: its file name) and keep it on the
        menu or not."""
        if path not in self._items:
            return
        self._meta.pop(path, None)
        self._set_meta(path, title, keep)
        self._changed()

    def _set_meta(self, path, title, keep):
        meta = {}
        if title and title.strip():
            meta["title"] = title.strip()
        if keep:
            meta["keep"] = True
        if meta:
            self._meta[path] = meta

    def toggle(self, path):
        self.set(path, path not in self._items)
        return path in self._items

    def rename(self, old, new):
        """A file was renamed: it stays starred."""
        if old in self._items:
            self._items[new] = self._items.pop(old)
            if old in self._meta:
                self._meta[new] = self._meta.pop(old)
            self._changed()

    def list(self):
        """Newest pin first; files that no longer exist are skipped."""
        ranked = sorted(self._items, key=lambda p: -self._items[p])
        return [p for p in ranked if os.path.isfile(p)]

    def connect(self, fn):
        self._listeners.append(fn)

    def disconnect(self, fn):
        if fn in self._listeners:
            self._listeners.remove(fn)

    def _changed(self):
        try:
            _save(self.path, {"images": {p: dict(self._meta.get(p, {}), pinned_at=t)
                                         for p, t in self._items.items()}})
        except OSError:
            pass
        for fn in list(self._listeners):
            fn()


class Categories:
    """Your own groups of pictures: Memes, Family, and so on. A picture can be
    in several. Kept in ~/.local/state/dahlia/categories.json as
    {"categories": [{"name", "phone", "folders", "left_out"}],
    "images": {path: {name: added_at}}}, in the order you list them.
    "phone": False keeps a category off the phone when you Send Starred to
    Phone. "folders" are linked: whatever pictures are directly in them belong
    to the category, except those you took out again ("left_out")."""

    STARTERS = ("Family", "Memes", "Sexy")     # a first list, yours to change
    RESERVED = ("starred",)                    # (the phone's Dahlia Starred album)

    def __init__(self, path=None):
        self.path = path or os.path.join(STATE_DIR, "categories.json")
        data = _load(self.path)
        self._cats = []            # [{"name", "phone"}]
        for c in data.get("categories", []) if os.path.exists(self.path) else \
                [{"name": n} for n in self.STARTERS]:
            if isinstance(c, dict) and isinstance(c.get("name"), str) \
                    and self.valid(c["name"], [x["name"] for x in self._cats]) is None:
                self._cats.append({
                    "name": c["name"].strip(), "phone": c.get("phone") is not False,
                    **{k: [x for x in c.get(k, []) if isinstance(x, str)]
                       for k in ("folders", "left_out")}})
        names = {c["name"] for c in self._cats}
        self._images = {}          # path -> {name: added_at}
        for p, v in data.get("images", {}).items():
            if isinstance(v, dict):
                kept = {n: float(t) for n, t in v.items()
                        if n in names and isinstance(t, (int, float))}
                if kept:
                    self._images[p] = kept
        self._listeners = []

    # ---------------------------------------------------------- the list

    def names(self):
        return [c["name"] for c in self._cats]

    def __len__(self):
        return len(self._cats)

    @classmethod
    def valid(cls, name, existing, besides=None):
        """None when NAME can be a new category, else why not."""
        name = (name or "").strip()
        if not name:
            return "Give it a name"
        if len(name) > 40:
            return "That's too long (40 letters at most)"
        if "/" in name or "\\" in name:
            return "A name can't have / in it"
        if name.casefold() in cls.RESERVED:
            return f"“{name}” is kept for your stars"
        taken = {n.casefold() for n in existing if n != besides}
        if name.casefold() in taken:
            return f"There's already a category called {name}"
        return None

    def add_category(self, name):
        """Add NAME to the end of the list; returns why not, or None."""
        why = self.valid(name, self.names())
        if why is None:
            self._cats.append({"name": name.strip(), "phone": True,
                               "folders": [], "left_out": []})
            self._changed()
        return why

    def rename_category(self, old, new):
        why = self.valid(new, self.names(), besides=old)
        if why is not None or old == new.strip():
            return why
        new = new.strip()
        for c in self._cats:
            if c["name"] == old:
                c["name"] = new
        for cats in self._images.values():
            if old in cats:
                cats[new] = cats.pop(old)
        self._changed()
        return None

    def remove_category(self, name):
        """Take the category away (the pictures themselves stay)."""
        self._cats = [c for c in self._cats if c["name"] != name]
        for p in list(self._images):
            self._images[p].pop(name, None)
            if not self._images[p]:
                del self._images[p]
        self._changed()

    def move_category(self, name, step):
        """Move NAME up (-1) or down (+1) the list."""
        i = self.names().index(name)
        j = max(0, min(len(self._cats) - 1, i + step))
        if i != j:
            self._cats.insert(j, self._cats.pop(i))
            self._changed()

    def on_phone(self, name):
        return any(c["name"] == name and c["phone"] for c in self._cats)

    def set_on_phone(self, name, on):
        for c in self._cats:
            if c["name"] == name and c["phone"] != bool(on):
                c["phone"] = bool(on)
                self._changed()

    # ---------------------------------------------------------- pictures

    def _cat(self, name):
        return next((c for c in self._cats if c["name"] == name), None)

    def of(self, path):
        """The categories PATH is in, in list order."""
        return [n for n in self.names() if self.has(path, n)]

    def _from_folder(self, path, cat):
        """Whether a folder linked to CAT holds PATH."""
        base = os.path.basename(path)
        return (os.path.dirname(path) in cat["folders"] and not base.startswith(".")
                and is_image_name(base))

    def has(self, path, name):
        if name in self._images.get(path, {}):
            return True
        cat = self._cat(name)
        return (cat is not None and path not in cat["left_out"]
                and self._from_folder(path, cat))

    def _put(self, path, name, on):
        """set() without saving."""
        cat = self._cat(name)
        if on:
            if path in cat["left_out"]:
                cat["left_out"].remove(path)
            if not self._from_folder(path, cat):
                self._images.setdefault(path, {})[name] = time.time()
        else:
            self._drop(path, name)
            if self._from_folder(path, cat) and path not in cat["left_out"]:
                cat["left_out"].append(path)

    def _drop(self, path, name):
        """Forget that PATH was put in NAME by itself."""
        cats = self._images.get(path, {})
        cats.pop(name, None)
        if not cats:
            self._images.pop(path, None)

    def set(self, path, name, on):
        if name not in self.names() or on == self.has(path, name):
            return
        self._put(path, name, on)
        self._changed()

    def toggle(self, path, name):
        self.set(path, name, not self.has(path, name))
        return self.has(path, name)

    def added_at(self, path, name):
        """When PATH was put in NAME; for a linked folder's, the file's date."""
        when = self._images.get(path, {}).get(name)
        if when is not None:
            return when
        try:
            return os.path.getmtime(path) if self.has(path, name) else 0.0
        except OSError:
            return 0.0

    def images(self, name):
        """The pictures in NAME, newest first; missing files skipped."""
        cat = self._cat(name)
        if cat is None:
            return []
        inside = {p for p, cats in self._images.items() if name in cats}
        for folder in cat["folders"]:
            inside.update(p for p in list_images(folder) if p not in cat["left_out"])
        inside = [p for p in inside if os.path.isfile(p)]
        return sorted(inside, key=lambda p: (-self.added_at(p, name), p))

    def count(self, name):
        return len(self.images(name))

    def rename(self, old, new):
        """A file was renamed: it stays in (and out of) its categories."""
        out = [c for c in self._cats if old in c["left_out"]]
        for c in out:
            c["left_out"][c["left_out"].index(old)] = new
        if old in self._images:
            self._images[new] = self._images.pop(old)
        elif not out:
            return
        self._changed()

    # ----------------------------------------------------------- folders

    def add_folder(self, folder, name):
        """Put the pictures that are in FOLDER now in NAME, one by one (later
        ones don't follow). Returns a function that undoes it, and how many."""
        if name not in self.names():
            return (lambda: None), 0
        new = [p for p in list_images(folder) if not self.has(p, name)]
        was_out = [p for p in new if p in self._cat(name)["left_out"]]
        linked = folder in self._cat(name)["folders"]
        # by themselves too, so they stay if a linked folder is unlinked
        own = [p for p in list_images(folder) if name not in self._images.get(p, {})]
        for p in own:
            self._put(p, name, True)
            if linked:
                self._images.setdefault(p, {})[name] = time.time()
        if own:
            self._changed()

        def undo():
            if name not in self.names():
                return
            for p in own:
                self._drop(p, name)
            self._cat(name)["left_out"].extend(
                p for p in was_out if p not in self._cat(name)["left_out"])
            self._changed()

        return undo, len(new)

    def folders(self, name):
        cat = self._cat(name)
        return list(cat["folders"]) if cat else []

    def set_linked(self, folder, name, on):
        """Link FOLDER to NAME (all its pictures, now and later), or unlink it."""
        cat = self._cat(name)
        if cat is None or on == (folder in cat["folders"]):
            return
        if on:
            cat["folders"].append(folder)
        else:
            cat["folders"].remove(folder)
        cat["left_out"] = [p for p in cat["left_out"] if os.path.dirname(p) != folder]
        self._changed()

    # ------------------------------------------------- hiding (hidden.py)

    def memberships(self, path):
        """(what PATH was put in by itself {name: added_at}, what it was taken
        out of), to put it back the same way."""
        return (dict(self._images.get(path, {})),
                [c["name"] for c in self._cats if path in c["left_out"]])

    def forget(self, path):
        """Remove every mention of PATH."""
        found = self._images.pop(path, None) is not None
        for c in self._cats:
            if path in c["left_out"]:
                c["left_out"].remove(path)
                found = True
        if found:
            self._changed()

    # ---------------------------------------------------------- listeners

    def connect(self, fn):
        self._listeners.append(fn)

    def disconnect(self, fn):
        if fn in self._listeners:
            self._listeners.remove(fn)

    def _changed(self):
        try:
            _save(self.path, {"categories": self._cats, "images": self._images})
        except OSError:
            pass
        for fn in list(self._listeners):
            fn()
