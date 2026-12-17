"""Every keyboard shortcut, in one place, and the ones you've changed.

A command is an action (win.next, app.quit …) with a label, a group and its
default keys. Settings ▸ Keyboard Shortcuts edits them; only the commands you
change are stored, in settings.json as "shortcuts": {action: [keys]}, so a
newer Dahlia's new defaults still reach you.

Keys are GTK accelerator strings ("Right", "<Shift>r", "<Ctrl>o"). Keys with
Ctrl, Alt or Super become the application's accelerators and work everywhere
in the window. Plain keys (and Shift+key) are handled by the viewer itself, so
typing in a text box (the Explorer's filter, Rename …) never sets them off.
"""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk  # noqa: E402

# (group, [(action, label, default keys)])
COMMANDS = [
    ("Moving around", [
        ("win.next", "Next image", ["Right", "Page_Down", "space"]),
        ("win.prev", "Previous image", ["Left", "Page_Up", "BackSpace"]),
        ("win.first", "First image", ["Home"]),
        ("win.last", "Last image", ["End"]),
    ]),
    ("Viewing", [
        ("win.zoom-in", "Zoom in", ["plus", "equal", "<Ctrl>plus", "<Ctrl>equal"]),
        ("win.zoom-out", "Zoom out", ["minus", "underscore", "<Ctrl>minus"]),
        ("win.zoom-fit", "Best fit", ["f", "0"]),
        ("win.zoom-100", "Actual size", ["1", "<Ctrl>0"]),
        ("win.fullscreen", "Fullscreen on / off", ["F11"]),
        ("win.slideshow", "Slideshow", ["F5"]),
        ("win.grid", "All images in the folder (grid)", ["g"]),
        ("win.explorer", "The Explorer, on the left", ["e", "F9"]),
        ("win.info", "Info overlay", ["i"]),
    ]),
    ("Image", [
        ("win.pin", "Star as Important", ["s"]),
        ("win.rotate-right", "Rotate right", ["r"]),
        ("win.rotate-left", "Rotate left", ["<Shift>r"]),
        ("win.flip-h", "Flip horizontally", ["h"]),
        ("win.flip-v", "Flip vertically", ["v"]),
        ("win.rename", "Rename", ["F2"]),
        ("win.context-menu", "The image's menu", ["Menu", "<Shift>F10"]),
        ("win.image-properties", "Image properties", ["<Ctrl>i"]),
        ("win.file-properties", "File properties", ["<Alt>Return"]),
        ("win.wallpaper", "Set as wallpaper", ["<Ctrl>F8"]),
        ("win.trash", "Move to Trash", ["Delete"]),
    ]),
    ("File", [
        ("win.open", "Open", ["<Ctrl>o"]),
        ("app.new-window", "New window", ["<Ctrl>n"]),
        ("win.save", "Save", ["<Ctrl>s"]),
        ("win.save-as", "Export as", ["<Ctrl><Shift>s"]),
        ("win.print", "Print", ["<Ctrl>p"]),
        ("win.copy", "Copy image", ["<Ctrl>c"]),
        ("win.copy-path", "Copy file path", ["<Ctrl><Shift>c"]),
        ("win.open-with", "Open with another app", []),
        ("win.show-in-folder", "Show in Files", []),
        ("win.undo", "Undo Move to Trash", ["<Ctrl>z"]),
        ("win.close", "Close window", ["<Ctrl>w"]),
        ("app.quit", "Quit", ["<Ctrl>q"]),
    ]),
    ("Collections", [
        ("win.show-starred", "Show all starred", []),
        ("app.starred-slideshow", "Slideshow of starred", []),
        ("app.send-to-phone", "Send starred to phone", []),
        ("win.show-curated", "View curated", []),
        ("win.manage-curated", "Manage curated", []),
    ]),
    ("Categories", [
        *[(f"win.category-{n}", f"Category {n} (in or out)", [f"<Ctrl>{n}"]) for n in range(1, 10)],
        ("win.new-category", "New category", []),
        ("win.manage-categories", "Manage categories", []),
    ]),
    ("Dahlia", [
        ("app.settings", "Settings", ["<Ctrl>comma"]),
        ("app.shortcuts", "Keyboard shortcuts", ["F1", "question"]),
        ("app.studio", "Fluidity Studio", []),
    ]),
]

DEFAULTS = {action: list(keys) for _g, items in COMMANDS for action, _l, keys in items}
LABELS = {action: label for _g, items in COMMANDS for action, label, _k in items}

# Keys that always do the same thing and can't be given to a command.
RESERVED = {"Escape": "leaves a slideshow or fullscreen, or closes the window",
            "Tab": "moves the focus", "ISO_Left_Tab": "moves the focus",
            "F10": "opens the menus", "Return": "opens the selection",
            "KP_Enter": "opens the selection"}

# The keypad follows the main keys.
KEYPAD = {"KP_Right": "Right", "KP_Left": "Left", "KP_Up": "Up", "KP_Down": "Down",
          "KP_Page_Down": "Page_Down", "KP_Page_Up": "Page_Up", "KP_Home": "Home",
          "KP_End": "End", "KP_Add": "plus", "KP_Subtract": "minus", "KP_Delete": "Delete",
          "KP_Insert": "Insert", "KP_Multiply": "asterisk", "KP_Divide": "slash",
          **{f"KP_{n}": str(n) for n in range(10)}}

COMMAND_MODS = (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.ALT_MASK
                | Gdk.ModifierType.SUPER_MASK)


def normalize(keyval, mods):
    """The canonical accelerator string for a key press, or None for a bare
    modifier. Letters are stored lower case with <Shift> when shifted;
    other keys as the key that came out (+, ?), without Shift."""
    mods = int(mods) & int(Gtk.accelerator_get_default_mod_mask())
    shift = int(Gdk.ModifierType.SHIFT_MASK)
    name = Gdk.keyval_name(keyval)
    if name is None or name.startswith(("Shift_", "Control_", "Alt_", "Super_", "Meta_",
                                         "Hyper_", "ISO_Level", "Caps_Lock", "Num_Lock")):
        return None
    name = KEYPAD.get(name, name)
    keyval = Gdk.keyval_from_name(name)
    lower, upper = Gdk.keyval_convert_case(keyval)
    if lower != upper:                       # a letter
        if keyval == upper:
            mods |= shift
        keyval = lower
    elif Gdk.keyval_to_unicode(keyval) and (not mods & int(COMMAND_MODS)
                                            or name in ("plus", "question", "underscore")):
        # Shift is already in the key itself (+, ?, _ …); it's kept only where
        # it is the point (Shift+F10, Shift+Right)
        mods &= ~shift
    return Gtk.accelerator_name(keyval, Gdk.ModifierType(mods))


def canonical(accel):
    """ACCEL (as typed in the defaults, or stored) in the form normalize() gives."""
    ok, keyval, mods = Gtk.accelerator_parse(accel)
    if not ok or not keyval:
        return None
    return normalize(keyval, mods)


def is_command(accel):
    """Ctrl, Alt or Super: an application accelerator rather than a viewer key."""
    ok, _keyval, mods = Gtk.accelerator_parse(accel)
    return bool(ok and mods & COMMAND_MODS)


def label(accel):
    """How a key reads to people: Ctrl+Shift+S, Page Down, +."""
    ok, keyval, mods = Gtk.accelerator_parse(accel)
    return Gtk.accelerator_get_label(keyval, mods) if ok else accel


class Shortcuts:
    """The keys in force: the defaults, with your changes from SETTINGS."""

    def __init__(self, settings):
        self.settings = settings
        self._listeners = []
        self._build()
        settings.connect(self._on_setting)

    def _on_setting(self, key):
        if key == "shortcuts":
            self._build()
            for fn in list(self._listeners):
                fn()

    def _overrides(self):
        stored = self.settings["shortcuts"]
        return {a: k for a, k in stored.items()
                if a in DEFAULTS and isinstance(k, list) and all(isinstance(x, str) for x in k)}

    def _build(self):
        self.keys = {}
        overrides = self._overrides()
        for action, defaults in DEFAULTS.items():
            keys = [canonical(k) for k in overrides.get(action, defaults)]
            self.keys[action] = list(dict.fromkeys(k for k in keys if k))
        # a later command never steals a key an earlier one has
        self.viewer_keys = {}
        for action, keys in self.keys.items():
            for key in keys:
                if not is_command(key):
                    self.viewer_keys.setdefault(key, action)

    # ------------------------------------------------------------ reading

    def get(self, action):
        return list(self.keys.get(action, []))

    def first(self, action):
        keys = self.keys.get(action)
        return keys[0] if keys else None

    def accels(self, action):
        """The Ctrl/Alt/Super keys of ACTION, for Gtk.Application accelerators."""
        return [k for k in self.keys.get(action, []) if is_command(k)]

    def lookup(self, keyval, mods):
        """The action a plain key press (no Ctrl/Alt/Super) is bound to."""
        key = normalize(keyval, mods)
        return self.viewer_keys.get(key) if key else None

    def owner(self, accel, besides=None):
        """The action that already has ACCEL, if any (other than BESIDES)."""
        for action, keys in self.keys.items():
            if action != besides and accel in keys:
                return action
        return None

    def is_default(self, action):
        return self.keys.get(action) == [canonical(k) for k in DEFAULTS[action]]

    def customized(self):
        return [a for a in DEFAULTS if not self.is_default(a)]

    # ------------------------------------------------------------ changing

    def set(self, action, keys):
        """Give ACTION exactly KEYS (taking each from whichever command had it)."""
        keys = list(dict.fromkeys(k for k in (canonical(x) for x in keys) if k))
        stored = dict(self._overrides())
        for other, other_keys in self.keys.items():
            if other != action and any(k in other_keys for k in keys):
                stored[other] = [k for k in other_keys if k not in keys]
        stored[action] = keys
        self._store(stored)

    def add(self, action, accel):
        self.set(action, self.get(action) + [accel])

    def remove(self, action, accel):
        self.set(action, [k for k in self.get(action) if k != accel])

    def reset(self, action=None):
        """Back to the default keys: ACTION's, or every command's."""
        if action is None:
            self._store({})
            return
        self.set(action, DEFAULTS[action])      # (taking them back from others)

    def _store(self, stored):
        # forget entries that now match the defaults
        clean = {a: k for a, k in stored.items()
                 if [canonical(x) for x in k] != [canonical(x) for x in DEFAULTS[a]]}
        self.settings["shortcuts"] = clean

    def connect(self, fn):
        self._listeners.append(fn)

    def disconnect(self, fn):
        if fn in self._listeners:
            self._listeners.remove(fn)


def apply_accels(app, shortcuts):
    """Hand the Ctrl/Alt/Super keys to the application."""
    for action in DEFAULTS:
        app.set_accels_for_action(action, shortcuts.accels(action))
