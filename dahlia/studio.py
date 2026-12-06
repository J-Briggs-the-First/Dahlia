"""Dahlia Fluidity Studio: make and edit Fluidity scenes (.fluidity files).

Left: every scene (Dahlia's and yours). Middle: a live preview, with play /
pause, a scrubber across one loop, and a check that the loop is seamless.
Right: everything a scene is made of: the motion and the physical principle
it follows, its physics, timing, look and colours, and its picture. A picture
or an animated GIF can be used as inspiration: its colours become the
palette, its motion suggests the physics, and its length the loop.
"""

import os
import random
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gsk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gsk, Gtk, Pango  # noqa: E402

from . import APP_NAME, fluidity, inspiration  # noqa: E402

COLOUR_ROLES = ["Darkest / background", "Base", "Light", "Highlight / accent"]
EXPORT_FPS = 20


def new_model(preset="water"):
    info = fluidity.preset_info().get(preset, {})
    return {"id": None, "path": None, "name": "New scene",
            "description": "", "preset": preset, "loop": 16.0,
            "scale": 2.0, "intensity": 1.0, "seed": float(random.randint(0, 999)),
            "colors": [(0.02, 0.03, 0.05), (0.1, 0.25, 0.35), (0.6, 0.85, 0.95), (0.95, 0.6, 0.3)],
            "physics": fluidity.physics_defaults(preset), "image": None}


class StudioWindow(Gtk.ApplicationWindow):
    def __init__(self, app, settings, path=None, inspire=None):
        super().__init__(application=app, title=f"{APP_NAME} Fluidity Studio",
                         default_width=1380, default_height=860)
        self.add_css_class("fluidity-studio")
        from . import APP_ID
        self.set_icon_name(f"{APP_ID}.Studio")             # the red dahlia
        self.settings = settings
        self.model = new_model()
        self.dirty = False
        self._loading = False
        self._renderer = None
        self._check_source = 0
        self._build()
        self._fill_scenes()
        if path:
            self.open_file(path)
        else:
            self._show_model()
        if inspire:
            GLib.idle_add(lambda: self.inspire(inspire) and False)
        self.connect("close-request", self._on_close)

    # ================================================================= layout

    def _build(self):
        header = Gtk.HeaderBar()
        self.title = Gtk.Label(label="Fluidity Studio")
        self.title.add_css_class("title")
        header.set_title_widget(self.title)
        for icon, tip, fn in (("document-new-symbolic", "New scene", self.on_new),
                              ("document-open-symbolic", "Open a .fluidity file", self.on_open),
                              ("document-save-symbolic", "Save (Ctrl+S)", self.on_save)):
            b = Gtk.Button(icon_name=icon, tooltip_text=tip)
            b.connect("clicked", lambda *_a, fn=fn: fn())
            header.pack_start(b)
        menu = Gio.Menu()
        menu.append("Save As…", "win.save-as")
        menu.append("Export Loop as Animated WebP…", "win.export")
        menu.append("Show My Scenes Folder", "win.folder")
        header.pack_end(Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu))
        use = Gtk.Button(label="Use on Desktop")
        use.add_css_class("suggested-action")
        use.connect("clicked", lambda *_: self.on_use())
        header.pack_end(use)
        self.set_titlebar(header)
        for name, fn in (("save-as", self.on_save_as), ("export", self.on_export),
                         ("folder", self.on_folder), ("save", self.on_save)):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", lambda *_a, fn=fn: fn())
            self.add_action(action)
        self.get_application().set_accels_for_action("win.save", ["<Ctrl>s"])

        # scenes
        self.scenes = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE)
        self.scenes.add_css_class("navigation-sidebar")
        self.scenes.connect("row-activated", self._on_scene_activated)
        left = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, width_request=230)
        left.set_child(self.scenes)

        # preview and transport
        self.preview = fluidity.FluidityPreview(fps=30)
        self.preview.SCALE = 0.75
        self.preview.set_vexpand(True)
        self.preview.set_size_request(480, 270)
        self.play = Gtk.Button(icon_name="media-playback-pause-symbolic", tooltip_text="Pause")
        self.play.connect("clicked", self._on_play)
        self.scrub = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 1, 0.001)
        self.scrub.set_draw_value(False)
        self.scrub.set_hexpand(True)
        self.scrub.connect("value-changed", self._on_scrub)
        self.seam_label = Gtk.Label(xalign=1)
        self.seam_label.add_css_class("dim-label")
        transport = Gtk.Box(spacing=10, margin_top=8)
        transport.append(self.play)
        transport.append(Gtk.Label(label="Loop"))
        transport.append(self.scrub)
        transport.append(self.seam_label)
        self.principle = Gtk.Label(xalign=0, wrap=True, margin_top=10)
        self.principle.add_css_class("principle")
        centre = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_top=12, margin_bottom=12,
                         margin_start=12, margin_end=12)
        frame = Gtk.AspectFrame(ratio=16 / 9, obey_child=False, vexpand=True)
        frame.set_child(self.preview)
        centre.append(frame)
        centre.append(transport)
        centre.append(self.principle)

        # inspector
        self.inspector = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                                 margin_top=12, margin_bottom=18, margin_start=16, margin_end=16)
        right = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, width_request=360)
        right.set_child(self.inspector)
        self._build_inspector()

        paned = Gtk.Paned(start_child=left, shrink_start_child=False, resize_start_child=False,
                          position=240)
        inner = Gtk.Paned(start_child=centre, end_child=right, shrink_end_child=False,
                          resize_end_child=False)
        paned.set_end_child(inner)
        self.set_child(paned)

    def _heading(self, text):
        label = Gtk.Label(label=text, xalign=0, margin_top=14)
        label.add_css_class("heading")
        self.inspector.append(label)

    def _field(self, label, widget, note=None):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        row = Gtk.Box(spacing=10)
        name = Gtk.Label(label=label, xalign=0, hexpand=True)
        row.append(name)
        row.append(widget)
        box.append(row)
        if note:
            n = Gtk.Label(label=note, xalign=0, wrap=True)
            n.add_css_class("dim-label")
            n.add_css_class("caption")
            box.append(n)
        self.inspector.append(box)
        return box

    def _slider(self, lo, hi, step, on_change, digits=2):
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
        scale.set_digits(digits)
        scale.set_draw_value(True)
        scale.set_value_pos(Gtk.PositionType.RIGHT)
        scale.set_size_request(190, -1)
        scale.connect("value-changed", lambda s: self._loading or on_change(s.get_value()))
        return scale

    def _build_inspector(self):
        self._heading("Scene")
        self.name_entry = Gtk.Entry(placeholder_text="Name")
        self.name_entry.connect("changed", lambda e: self._set("name", e.get_text()))
        self.desc_entry = Gtk.Entry(placeholder_text="What it shows")
        self.desc_entry.connect("changed", lambda e: self._set("description", e.get_text()))
        self.inspector.append(self.name_entry)
        self.inspector.append(self.desc_entry)

        self._heading("Inspiration")
        inspire = Gtk.Button(label="From a Picture or GIF…")
        inspire.connect("clicked", lambda *_: self.on_inspire())
        self.inspire_note = Gtk.Label(
            label="Its colours become the palette; an animation’s motion and length suggest "
                  "the physics and the loop.", xalign=0, wrap=True)
        self.inspire_note.add_css_class("dim-label")
        self.inspire_note.add_css_class("caption")
        self.inspector.append(inspire)
        self.inspector.append(self.inspire_note)

        self._heading("Motion")
        self._preset_ids = sorted(fluidity.presets(),
                                  key=lambda k: fluidity.preset_info()[k]["name"])
        self.preset_drop = Gtk.DropDown.new_from_strings(
            [fluidity.preset_info()[k]["name"] for k in self._preset_ids])
        self.preset_drop.connect("notify::selected", self._on_preset)
        self._field("Kind of motion", self.preset_drop)
        self.picture_button = Gtk.Button(label="Choose…")
        self.picture_button.connect("clicked", lambda *_: self.on_picture())
        self.picture_box = self._field("Picture", self.picture_button)
        self.picture_label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE)
        self.picture_label.add_css_class("dim-label")
        self.picture_box.append(self.picture_label)

        self._heading("Physics")
        self.physics_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.inspector.append(self.physics_box)
        reset = Gtk.Button(label="Reset Physics", halign=Gtk.Align.START)
        reset.connect("clicked", lambda *_: self._reset_physics())
        self.inspector.append(reset)

        self._heading("Time")
        self.loop_spin = Gtk.SpinButton.new_with_range(4, 120, 1)
        self.loop_spin.connect("value-changed", lambda s: self._set("loop", s.get_value()))
        self._field("Loop length (seconds)", self.loop_spin,
                    "One full cycle; it then repeats without a seam.")

        self._heading("Look")
        self.scale_slider = self._slider(0.3, 12, 0.1, lambda v: self._set("scale", v), 1)
        self._field("Scale", self.scale_slider, "Higher: more, smaller features.")
        self.intensity_slider = self._slider(0, 3, 0.05, lambda v: self._set("intensity", v))
        self._field("Intensity", self.intensity_slider)
        seed_box = Gtk.Box(spacing=6)
        self.seed_spin = Gtk.SpinButton.new_with_range(0, 1000, 1)
        self.seed_spin.connect("value-changed", lambda s: self._set("seed", s.get_value()))
        shuffle = Gtk.Button(icon_name="media-playlist-shuffle-symbolic",
                             tooltip_text="A different version of the same scene")
        shuffle.connect("clicked", lambda *_: self.seed_spin.set_value(random.randint(0, 1000)))
        seed_box.append(self.seed_spin)
        seed_box.append(shuffle)
        self._field("Variation", seed_box, "Changes the pattern, not its character.")

        self._heading("Colours")
        self.colour_buttons = []
        for i, role in enumerate(COLOUR_ROLES):
            button = Gtk.ColorDialogButton(dialog=Gtk.ColorDialog(with_alpha=False))
            button.connect("notify::rgba", lambda b, _p, i=i: self._on_colour(i, b))
            self._field(role, button)
            self.colour_buttons.append(button)

    # ============================================================== scenes

    def _fill_scenes(self):
        while (row := self.scenes.get_first_child()) is not None:
            self.scenes.remove(row)
        models, problems = fluidity.models()
        for m in models:
            mine = m["path"].startswith(fluidity.USER_MODELS)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, margin_top=6,
                          margin_bottom=6, margin_start=8, margin_end=8)
            box.append(Gtk.Label(label=m["name"], xalign=0, ellipsize=Pango.EllipsizeMode.END))
            sub = Gtk.Label(label="Yours" if mine else fluidity.preset_info()[m["preset"]]["name"],
                            xalign=0)
            sub.add_css_class("dim-label")
            sub.add_css_class("caption")
            box.append(sub)
            row = Gtk.ListBoxRow(child=box)
            row.path = m["path"]
            self.scenes.append(row)
        for path, why in problems:
            label = Gtk.Label(label=f"{os.path.basename(path)}: {why}", xalign=0, wrap=True)
            label.add_css_class("error")
            self.scenes.append(Gtk.ListBoxRow(child=label, activatable=False, selectable=False))

    def _on_scene_activated(self, _box, row):
        path = getattr(row, "path", None)
        if path:
            self._maybe_discard(lambda: self.open_file(path))

    def _maybe_discard(self, then):
        if not self.dirty:
            then()
            return
        dialog = Gtk.AlertDialog(message="Discard your changes to this scene?",
                                 buttons=["Cancel", "Discard"], cancel_button=0, default_button=1)

        def done(d, res):
            try:
                if d.choose_finish(res) == 1:
                    then()
            except GLib.Error:
                pass

        dialog.choose(self, None, done)

    # ================================================================ model

    def open_file(self, path):
        try:
            model = fluidity.load_model(path)
        except fluidity.ModelError as e:
            Gtk.AlertDialog(message="That scene can’t be opened", detail=str(e)).show(self)
            return
        if not path.startswith(fluidity.USER_MODELS):
            model["path"] = None                 # a built-in scene: edits are saved as yours
        self.model = model
        self.dirty = False
        self._show_model()

    def _show_model(self):
        m = self.model
        self._loading = True
        self.name_entry.set_text(m["name"])
        self.desc_entry.set_text(m.get("description", ""))
        if m["preset"] in self._preset_ids:
            self.preset_drop.set_selected(self._preset_ids.index(m["preset"]))
        self.loop_spin.set_value(m["loop"])
        self.scale_slider.set_value(m["scale"])
        self.intensity_slider.set_value(m["intensity"])
        self.seed_spin.set_value(m["seed"])
        for button, (r, g, b) in zip(self.colour_buttons, m["colors"]):
            button.set_rgba(Gdk.RGBA(red=r, green=g, blue=b, alpha=1))
        self._loading = False
        self._build_physics()
        self._changed(dirty=False)

    def _build_physics(self):
        while (child := self.physics_box.get_first_child()) is not None:
            self.physics_box.remove(child)
        preset = self.model["preset"]
        values = fluidity.physics_values(preset, self.model.get("physics"))
        self.model["physics"] = values
        self._loading = True
        for p in fluidity.preset_info().get(preset, {}).get("params", []):
            digits = 0 if p.get("step", 0.05) >= 1 else 2
            slider = self._slider(p["min"], p["max"], p.get("step", 0.05),
                                  lambda v, pid=p["id"]: self._set_physics(pid, v), digits)
            slider.set_value(values[p["id"]])
            row = Gtk.Box(spacing=10)
            row.append(Gtk.Label(label=p["label"], xalign=0, hexpand=True))
            row.append(slider)
            self.physics_box.append(row)
        self._loading = False
        image = preset in fluidity.IMAGE_PRESETS
        self.picture_box.set_visible(image)
        self.picture_label.set_label(os.path.basename(self.model.get("image") or "") or
                                     "No picture yet: your current wallpaper is used")

    def _set(self, key, value):
        if self._loading or self.model.get(key) == value:
            return
        self.model[key] = value
        self._changed()

    def _set_physics(self, pid, value):
        self.model.setdefault("physics", {})[pid] = value
        self._changed()

    def _reset_physics(self):
        self.model["physics"] = fluidity.physics_defaults(self.model["preset"])
        self._build_physics()
        self._changed()

    def _on_preset(self, drop, _param):
        if self._loading:
            return
        preset = self._preset_ids[drop.get_selected()]
        if preset == self.model["preset"]:
            return
        self.model["preset"] = preset
        self.model["physics"] = fluidity.physics_defaults(preset)
        self._build_physics()
        self._changed()

    def _on_colour(self, i, button):
        if self._loading:
            return
        c = button.get_rgba()
        colours = list(self.model["colors"])
        colours[i] = (c.red, c.green, c.blue)
        self.model["colors"] = colours
        self._changed()

    def _changed(self, dirty=True):
        self.dirty = self.dirty or dirty
        m = self.model
        preview = dict(m)
        if m["preset"] in fluidity.IMAGE_PRESETS and not m.get("image"):
            preview["image"] = fluidity.current_wallpaper()
        self.preview.set_model(preview)
        info = fluidity.preset_info().get(m["preset"], {})
        self.principle.set_label(f"{info.get('name', '')}: {info.get('principle', '')}")
        where = "yours" if m.get("path") else ("new" if m.get("id") is None else "a copy")
        self.title.set_label(f"{'● ' if self.dirty else ''}{m['name']} — Fluidity Studio ({where})")
        if self._check_source:
            GLib.source_remove(self._check_source)
        self._check_source = GLib.timeout_add(400, self._check_loop)

    def _check_loop(self):
        self._check_source = 0
        model = dict(self.model)
        if model["preset"] in fluidity.IMAGE_PRESETS and not model.get("image"):
            model["image"] = fluidity.current_wallpaper()
        try:
            if self._renderer is None:
                self._renderer = Gsk.GLRenderer.new()
                self._renderer.realize_for_display(self.get_display())
            gap = fluidity.seam(model, self._renderer)
        except GLib.Error:
            self.seam_label.set_label("")
            return False
        self.seam_label.set_label("Seamless loop ✓" if gap < 0.5 else f"Seam: {gap:.1f} levels")
        return False

    # ============================================================ transport

    def _on_play(self, *_):
        playing = not self.preview.paused
        self.preview.set_paused(playing)
        self.play.set_icon_name("media-playback-start-symbolic" if playing
                                else "media-playback-pause-symbolic")
        self.play.set_tooltip_text("Play" if playing else "Pause")
        if playing:
            self._loading = True
            self.scrub.set_value(self.preview.fixed_phase)
            self._loading = False

    def _on_scrub(self, scale):
        if self._loading:
            return
        self.preview.set_phase(scale.get_value())
        self.play.set_icon_name("media-playback-start-symbolic")

    # ============================================================== files

    def on_new(self):
        self._maybe_discard(lambda: (setattr(self, "model", new_model()),
                                     setattr(self, "dirty", False), self._show_model()))

    def on_open(self):
        filters = Gio.ListStore.new(Gtk.FileFilter)
        f = Gtk.FileFilter(name="Fluidity scenes")
        f.add_pattern("*.fluidity")
        filters.append(f)
        dialog = Gtk.FileDialog(title="Open a Fluidity Scene", filters=filters)

        def done(d, res):
            try:
                g = d.open_finish(res)
            except GLib.Error:
                return
            if g and g.get_path():
                self._maybe_discard(lambda: self.open_file(g.get_path()))

        dialog.open(self, None, done)

    def _file_name(self):
        stem = "".join(c if c.isalnum() or c in "-_ " else "-" for c in self.model["name"])
        return (stem.strip().replace(" ", "-").lower() or "scene") + fluidity.EXTENSION

    def on_save(self):
        if self.model.get("path"):
            self._write(self.model["path"])
        else:
            os.makedirs(fluidity.USER_MODELS, exist_ok=True)
            target = os.path.join(fluidity.USER_MODELS, self._file_name())
            if os.path.exists(target):
                self.on_save_as()
            else:
                self._write(target)

    def on_save_as(self):
        os.makedirs(fluidity.USER_MODELS, exist_ok=True)
        dialog = Gtk.FileDialog(title="Save Scene As", initial_name=self._file_name(),
                                initial_folder=Gio.File.new_for_path(fluidity.USER_MODELS))

        def done(d, res):
            try:
                g = d.save_finish(res)
            except GLib.Error:
                return
            if g and g.get_path():
                path = g.get_path()
                if not path.endswith(fluidity.EXTENSION):
                    path += fluidity.EXTENSION
                self._write(path)

        dialog.save(self, None, done)

    def _write(self, path):
        import json
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(fluidity.model_json(self.model), fh, indent=2, ensure_ascii=False)
                fh.write("\n")
        except OSError as e:
            Gtk.AlertDialog(message="Couldn’t save the scene", detail=str(e)).show(self)
            return False
        self.model["path"] = path
        self.model["id"] = os.path.splitext(os.path.basename(path))[0]
        self.dirty = False
        self._fill_scenes()
        self._changed(dirty=False)
        return True

    def on_folder(self):
        os.makedirs(fluidity.USER_MODELS, exist_ok=True)
        Gtk.FileLauncher.new(Gio.File.new_for_path(fluidity.USER_MODELS)).launch(self, None, None)

    def on_use(self):
        """Save into your scenes (if needed) and put it on the desktop."""
        if self.dirty or not self.model.get("path") or \
                not self.model["path"].startswith(fluidity.USER_MODELS):
            os.makedirs(fluidity.USER_MODELS, exist_ok=True)
            target = self.model.get("path") if (self.model.get("path") or "").startswith(
                fluidity.USER_MODELS) else os.path.join(fluidity.USER_MODELS, self._file_name())
            if not self._write(target):
                return
        self.settings["fluidity_model"] = self.model["id"]
        self.settings["fluidity_enabled"] = True
        self.settings["fluidity_revision"] = int(GLib.get_real_time() / 1e6)   # reload it

    def on_picture(self):
        dialog = Gtk.FileDialog(title="Choose a Picture to Move")

        def done(d, res):
            try:
                g = d.open_finish(res)
            except GLib.Error:
                return
            if g and g.get_path():
                self.model["image"] = g.get_path()
                fluidity._textures.pop(g.get_path(), None)
                self._build_physics()
                self._changed()

        dialog.open(self, None, done)

    # ========================================================= inspiration

    def on_inspire(self):
        filters = Gio.ListStore.new(Gtk.FileFilter)
        f = Gtk.FileFilter(name="Pictures and animations")
        f.add_mime_type("image/*")
        filters.append(f)
        dialog = Gtk.FileDialog(title="Take Inspiration from a Picture or GIF", filters=filters)

        def done(d, res):
            try:
                g = d.open_finish(res)
            except GLib.Error:
                return
            if g and g.get_path():
                self.inspire(g.get_path())

        dialog.open(self, None, done)

    def inspire(self, path):
        """Analyse PATH (in the background) and shape the scene after it."""
        self.inspire_note.set_label("Looking at it…")

        def work():
            try:
                result = inspiration.analyse(path)
            except Exception as e:  # noqa: BLE001 - any unreadable picture
                result = {"error": str(e)}
            GLib.idle_add(lambda: self._apply_inspiration(path, result) and False)

        threading.Thread(target=work, daemon=True).start()

    def _apply_inspiration(self, path, result):
        if "error" in result:
            self.inspire_note.set_label(f"Couldn’t read it: {result['error']}")
            return
        m = self.model
        preset = result["preset"]
        m["preset"] = preset
        m["physics"] = fluidity.physics_values(preset, result["physics"])
        m["colors"] = [fluidity._colour(c) for c in result["colors"]]
        if result.get("loop"):
            m["loop"] = round(result["loop"], 1)
        if preset in fluidity.IMAGE_PRESETS:
            m["image"] = path
        if m["name"] == "New scene":
            m["name"] = os.path.splitext(os.path.basename(path))[0].replace("_", " ")[:40]
        if not m.get("description"):
            m["description"] = (f"{fluidity.preset_info()[preset]['name']}, inspired by "
                                f"{os.path.basename(path)}")
        move = result.get("motion")
        how = ""
        if move:
            how = (f" It moves {abs(move['dx']):.2f} across and {abs(move['dy']):.2f} "
                   f"{'down' if move['dy'] >= 0 else 'up'} (picture widths a second) over "
                   f"{move['seconds']:.1f} s.")
        self.inspire_note.set_label(
            f"Colours taken from the picture. Suggested motion: "
            f"{fluidity.preset_info()[preset]['name']}, because {result['why']}.{how}")
        self.dirty = True
        self._show_model()
        self.dirty = True
        self._changed()

    # =============================================================== export

    def on_export(self):
        dialog = Gtk.FileDialog(title="Export Loop", initial_name=self._file_name()[:-9] + ".webp")

        def done(d, res):
            try:
                g = d.save_finish(res)
            except GLib.Error:
                return
            if g and g.get_path():
                self._export(g.get_path())

        dialog.save(self, None, done)

    def _export(self, path, size=(854, 480)):
        """Render one loop, frame by frame on the graphics card, then encode
        an animated WebP in the background."""
        from PIL import Image
        model = dict(self.model)
        if model["preset"] in fluidity.IMAGE_PRESETS and not model.get("image"):
            model["image"] = fluidity.current_wallpaper()
        count = max(2, min(400, round(model["loop"] * EXPORT_FPS)))
        frames = []
        progress = Gtk.ProgressBar(show_text=True, margin_top=12, margin_bottom=12,
                                   margin_start=12, margin_end=12)
        win = Gtk.Window(transient_for=self, modal=True, title="Exporting…", default_width=380,
                         child=progress, deletable=False)
        win.present()
        if self._renderer is None:
            self._renderer = Gsk.GLRenderer.new()
            self._renderer.realize_for_display(self.get_display())

        def step():
            i = len(frames)
            if i < count:
                tex = fluidity.render_frame(model, i / count, *size, renderer=self._renderer)
                data = fluidity._texture_bytes(tex)
                frames.append(Image.frombytes("RGB", size, data))
                progress.set_fraction(i / count * 0.8)
                progress.set_text(f"Frame {i + 1} of {count}")
                return True
            progress.set_text("Saving…")
            threading.Thread(target=save, daemon=True).start()
            return False

        def save():
            error = None
            try:
                frames[0].save(path, save_all=True, append_images=frames[1:], loop=0,
                               duration=round(1000 / EXPORT_FPS), quality=82, method=4)
            except Exception as e:  # noqa: BLE001
                error = str(e)
            GLib.idle_add(lambda: finished(error) and False)

        def finished(error):
            win.destroy()
            self.last_export = (path, error)
            if error:
                Gtk.AlertDialog(message="Couldn’t export the loop", detail=error).show(self)

        GLib.idle_add(step)

    # ================================================================ close

    def _on_close(self, *_):
        if self.dirty and not getattr(self, "_closing", False):
            def close():
                self._closing = True
                self.close()
            self._maybe_discard(close)
            return True
        if self._renderer is not None:
            self._renderer.unrealize()
            self._renderer = None
        return False
