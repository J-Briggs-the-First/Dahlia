"""User settings and the most-viewed recent images, saved as small JSON files.

Settings live in ~/.config/dahlia/settings.json and the recent list in
~/.local/state/dahlia/recent.json, so reinstalling never touches them.
"""

import json
import os
import time

import gi

gi.require_version("GLib", "2.0")
from gi.repository import GLib  # noqa: E402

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


class Settings:
    DEFAULTS = {
        "hide_after_seconds": 2,     # controls fade out after this much stillness
        "slideshow_seconds": 4,
        "loop": True,                # after the last image, go back to the first
        "confirm_trash": False,
        "remember_recent": True,
    }
    LIMITS = {"hide_after_seconds": (1, 10), "slideshow_seconds": (1, 60)}

    def __init__(self, path=None):
        self.path = path or os.path.join(CONFIG_DIR, "settings.json")
        self._values = dict(self.DEFAULTS)
        stored = _load(self.path)
        for key, default in self.DEFAULTS.items():
            value = stored.get(key)
            if type(value) is not type(default):   # missing or wrong type: keep default
                continue
            if key in self.LIMITS:
                lo, hi = self.LIMITS[key]
                value = max(lo, min(hi, value))
            self._values[key] = value
        self._listeners = []

    def __getitem__(self, key):
        return self._values[key]

    def __setitem__(self, key, value):
        if self._values.get(key) == value:
            return
        self._values[key] = value
        try:
            _save(self.path, self._values)
        except OSError:
            pass
        for fn in list(self._listeners):
            fn(key)

    def connect(self, fn):
        self._listeners.append(fn)


class RecentImages:
    """Images ranked by how often they've been viewed (ties: most recent first)."""

    KEEP = 300      # entries remembered
    SHOW = 10       # entries in the menu

    def __init__(self, path=None):
        self.path = path or os.path.join(STATE_DIR, "recent.json")
        raw = _load(self.path).get("images", {})
        self._items = {
            p: {"count": int(v.get("count", 0)), "last": float(v.get("last", 0))}
            for p, v in raw.items() if isinstance(v, dict)
        }
        self._listeners = []

    def __len__(self):
        return len(self._items)

    def record(self, path):
        item = self._items.setdefault(path, {"count": 0, "last": 0.0})
        item["count"] += 1
        item["last"] = time.time()
        if len(self._items) > self.KEEP:
            ranked = sorted(self._items, key=self._rank)
            for p in ranked[self.KEEP:]:
                del self._items[p]
        self._changed()

    def top(self, n=SHOW):
        """Most viewed first; files that no longer exist are skipped."""
        ranked = sorted(self._items, key=self._rank)
        return [(p, self._items[p]["count"]) for p in ranked if os.path.isfile(p)][:n]

    def clear(self):
        self._items.clear()
        self._changed()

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
