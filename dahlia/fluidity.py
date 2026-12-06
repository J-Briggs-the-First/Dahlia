"""Fluidity: the desktop in slow, seamless motion.

The desktop itself is drawn by Dahlia's GNOME Shell extension (see
gnome-extension/fluidity.js); this module is the app's side of it: the
models, the settings, and a live preview drawn with the same shaders.

A model is a small JSON file with the extension .fluidity:

    {
      "fluidity": 1,
      "name": "Midnight Water",
      "description": "…",
      "preset": "water",           which shader (data/fluidity/shaders/<preset>.glsl)
      "loop": 16,                  seconds for one seamless loop at normal speed
      "scale": 3.0,                size of the features
      "intensity": 1.0,            strength of the motion
      "seed": 0,                   varies the pattern
      "colors": ["#…", "#…", "#…", "#…"],
      "physics": {"wind": 0.3, …}, the preset's own physical settings
                                   (data/fluidity/presets.json lists them)
      "image": "picture.jpg"       for picture presets: a file next to the model,
    }                              or an absolute path

Models can only choose one of Dahlia's own shaders and set its numbers, so a
model file can't run code on the graphics card.
"""

import json
import os

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Gdk, Gio, GLib, Graphene, Gsk, Gtk  # noqa: E402

from . import DATA_DIR  # noqa: E402

FLUIDITY_DIR = os.path.join(DATA_DIR, "fluidity")
SHADER_DIR = os.path.join(FLUIDITY_DIR, "shaders")
BUILTIN_MODELS = os.path.join(FLUIDITY_DIR, "models")
USER_MODELS = os.path.join(GLib.get_user_data_dir(), "dahlia", "fluidity")
EXTENSION = ".fluidity"

PRESETS_FILE = os.path.join(FLUIDITY_DIR, "presets.json")


def preset_info():
    """Every preset: its name, the physical principle it follows, and its
    physics settings (id, label, min, max, default), from presets.json."""
    try:
        with open(PRESETS_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


# Presets that move a picture rather than draw one.
IMAGE_PRESETS = {k for k, v in preset_info().items() if v.get("image")}
WALLPAPER = "wallpaper"          # the model id for "animate my current wallpaper"
MOTIONS = [("swirl", "Swirl", "Currents slowly swirl the picture, like ink in water"),
           ("ripple", "Ripple", "Ripples cross it, as if seen through a pond"),
           ("sway", "Sway", "A soft breeze sways it, like leaves in the wind")]

# Settings ▸ Fluidity: render scale for each quality level
QUALITY = {"low": 0.35, "balanced": 0.5, "high": 0.75, "full": 1.0}

# (GTK allows 8 uniforms: the four numbers travel together as u_p)
UNIFORMS = """
uniform vec4 u_p;
uniform vec2 u_res;
uniform vec3 u_c0;
uniform vec3 u_c1;
uniform vec3 u_c2;
uniform vec3 u_c3;
uniform vec4 u_k0;
uniform vec4 u_k1;
#define u_phase u_p.x
#define u_scale u_p.y
#define u_intensity u_p.z
#define u_seed u_p.w
"""


class ModelError(Exception):
    pass


def presets():
    """Names of the presets Dahlia has: listed in presets.json, with a shader."""
    try:
        names = os.listdir(SHADER_DIR)
    except OSError:
        return set()
    shaders = {n[:-5] for n in names if n.endswith(".glsl") and n != "common.glsl"}
    return shaders & set(preset_info())


def physics_defaults(preset):
    return {p["id"]: float(p["default"]) for p in preset_info().get(preset, {}).get("params", [])}


def physics_values(preset, given):
    """The preset's physics settings: GIVEN where valid (clamped), else defaults."""
    values = physics_defaults(preset)
    for p in preset_info().get(preset, {}).get("params", []):
        v = (given or {}).get(p["id"])
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            values[p["id"]] = float(max(p["min"], min(p["max"], v)))
    return values


def physics_defines(preset):
    """#define P_<ID> u_k0.x … for the preset's settings, in slot order."""
    out = []
    for i, p in enumerate(preset_info().get(preset, {}).get("params", [])[:8]):
        out.append(f"#define P_{p['id'].upper()} u_k{i // 4}.{'xyzw'[i % 4]}")
    return "\n".join(out) + "\n"


def _colour(text):
    rgba = Gdk.RGBA()
    if not isinstance(text, str) or not rgba.parse(text):
        raise ModelError(f"“{text}” isn’t a colour (use #rrggbb)")
    return (rgba.red, rgba.green, rgba.blue)


def load_model(path):
    """A .fluidity file, checked and filled in. Raises ModelError."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as e:
        raise ModelError(f"Couldn’t read it: {e}") from e
    if not isinstance(data, dict) or data.get("fluidity") != 1:
        raise ModelError("It isn’t a Fluidity model (no \"fluidity\": 1).")
    preset = data.get("preset")
    if preset not in presets():
        raise ModelError(f"Unknown preset “{preset}”.")

    def number(key, default, lo, hi):
        value = data.get(key, default)
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ModelError(f"“{key}” should be a number.")
        return float(max(lo, min(hi, value)))

    colours = data.get("colors", ["#000000", "#333333", "#999999", "#ffffff"])
    if not isinstance(colours, list) or len(colours) != 4:
        raise ModelError("“colors” should list four colours.")
    model = {
        "id": os.path.splitext(os.path.basename(path))[0],
        "path": path,
        "name": str(data.get("name") or os.path.splitext(os.path.basename(path))[0]),
        "description": str(data.get("description", "")),
        "preset": preset,
        "loop": number("loop", 16, 4, 120),
        "scale": number("scale", 3, 0.2, 40),
        "intensity": number("intensity", 1, 0, 3),
        "seed": number("seed", 0, 0, 1000),
        "colors": [_colour(c) for c in colours],
        "physics": physics_values(preset, data.get("physics") if isinstance(
            data.get("physics"), dict) else {}),
        "image": None,
    }
    image = data.get("image")
    if preset in IMAGE_PRESETS:
        if image:
            image = os.path.expanduser(str(image))
            if not os.path.isabs(image):
                image = os.path.join(os.path.dirname(path), image)
            model["image"] = image
    return model


def model_files():
    """Every model, yours first (a model of yours replaces a built-in one with
    the same file name)."""
    seen, out = set(), []
    for folder in (USER_MODELS, BUILTIN_MODELS):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in names:
            if name.endswith(EXTENSION) and name not in seen:
                seen.add(name)
                out.append(os.path.join(folder, name))
    return out


def models():
    """(models, problems): the models that load, and (file, why) for the rest."""
    good, bad = [], []
    for path in model_files():
        try:
            good.append(load_model(path))
        except ModelError as e:
            bad.append((path, str(e)))
    return good, bad


def to_hex(rgb):
    return "#{:02x}{:02x}{:02x}".format(*(round(max(0.0, min(1.0, c)) * 255) for c in rgb))


def model_json(model):
    """A model as the dict saved in a .fluidity file."""
    data = {"fluidity": 1, "name": model["name"], "description": model.get("description", ""),
            "preset": model["preset"], "loop": round(model["loop"], 2),
            "scale": round(model["scale"], 3), "intensity": round(model["intensity"], 3),
            "seed": round(model["seed"], 3), "colors": [to_hex(c) for c in model["colors"]],
            "physics": {k: round(v, 3) for k, v in
                        physics_values(model["preset"], model.get("physics")).items()}}
    if model["preset"] in IMAGE_PRESETS and model.get("image"):
        data["image"] = model["image"]
    return data


def seam(model, renderer, size=(160, 90)):
    """How far the end of the loop is from its start (0 = seamless): the mean
    colour difference, in 0 … 255 levels, between phase 0 and the last frame."""
    a = render_frame(model, 0.0, *size, renderer=renderer)
    b = render_frame(model, 0.9999995, *size, renderer=renderer)
    da, db = (_texture_bytes(t) for t in (a, b))
    return sum(abs(x - y) for x, y in zip(da, db)) / max(1, len(da))


def _texture_bytes(texture):
    downloader = Gdk.TextureDownloader.new(texture)
    downloader.set_format(Gdk.MemoryFormat.R8G8B8)
    data, _stride = downloader.download_bytes()
    return data.get_data()


def find_model(model_id):
    for path in model_files():
        if os.path.splitext(os.path.basename(path))[0] == model_id:
            return load_model(path)
    raise ModelError(f"No model called “{model_id}”.")


def wallpaper_model(motion="swirl"):
    """The current wallpaper, moved by MOTION."""
    return {"id": WALLPAPER, "path": None, "name": "Your wallpaper",
            "description": dict((m, d) for m, _l, d in MOTIONS).get(motion, ""),
            "preset": motion if motion in IMAGE_PRESETS else "swirl", "loop": 20.0,
            "scale": 2.5, "intensity": 1.0, "seed": 0.0, "colors": [(0, 0, 0)] * 4,
            "physics": physics_defaults(motion if motion in IMAGE_PRESETS else "swirl"),
            "image": current_wallpaper()}


def current_wallpaper():
    """The desktop picture GNOME shows now (the dark one in dark mode)."""
    try:
        bg = Gio.Settings.new("org.gnome.desktop.background")
        dark = Gio.Settings.new("org.gnome.desktop.interface").get_string(
            "color-scheme") == "prefer-dark"
        uri = bg.get_string("picture-uri-dark" if dark else "picture-uri") or \
            bg.get_string("picture-uri")
        path = Gio.File.new_for_uri(uri).get_path() if uri else None
    except GLib.Error:
        return None
    return path if path and os.path.isfile(path) else None


def import_model(path):
    """Copy a .fluidity file (and its picture, if it has one beside it) into
    your models folder. Returns the model; raises ModelError."""
    model = load_model(path)
    os.makedirs(USER_MODELS, exist_ok=True)
    target = os.path.join(USER_MODELS, os.path.basename(path))
    if os.path.abspath(path) != os.path.abspath(target):
        with open(path, "rb") as src, open(target, "wb") as dst:
            dst.write(src.read())
        image = model.get("image")
        if image and os.path.isfile(image) and os.path.dirname(image) == os.path.dirname(path):
            with open(image, "rb") as src, \
                    open(os.path.join(USER_MODELS, os.path.basename(image)), "wb") as dst:
                dst.write(src.read())
    return load_model(target)


# ------------------------------------------------------------------ shaders

def shader_source(preset, gsk=True):
    """The full fragment program for PRESET, for GTK (GSK) previews."""
    with open(os.path.join(SHADER_DIR, "common.glsl"), encoding="utf-8") as fh:
        common = fh.read()
    with open(os.path.join(SHADER_DIR, preset + ".glsl"), encoding="utf-8") as fh:
        body = fh.read()
    # GTK counts the textures a shader takes from its sampler2D u_textureN
    # declarations (and binds the first to unit 0).
    image = ("uniform sampler2D u_texture1;\n"
             "vec4 fl_image(vec2 uv) { return GskTexture(u_texture1, vec2(uv.x, 1.0 - uv.y)); }\n"
             if preset in IMAGE_PRESETS else "")
    main = ("void mainImage(out vec4 fragColor, in vec2 fragCoord, in vec2 resolution, "
            "in vec2 uv) {\n    fragColor = fl_main(vec2(uv.x, 1.0 - uv.y));\n}\n")
    return UNIFORMS + physics_defines(preset) + image + common + "\n" + body + "\n" + main


_shaders = {}


def gsk_shader(preset):
    if preset not in _shaders:
        _shaders[preset] = Gsk.GLShader.new_from_bytes(
            GLib.Bytes.new(shader_source(preset).encode()))
    return _shaders[preset]


def shader_args(model, phase, width, height):
    shader = gsk_shader(model["preset"])
    b = Gsk.ShaderArgsBuilder.new(shader, None)

    def at(name):
        return shader.find_uniform_by_name(name)

    b.set_vec4(at("u_p"), Graphene.Vec4().init(phase % 1.0, model["scale"],
                                                model["intensity"], model["seed"]))
    b.set_vec2(at("u_res"), Graphene.Vec2().init(width, height))
    k = physics_slots(model)
    b.set_vec4(at("u_k0"), Graphene.Vec4().init(*k[:4]))
    b.set_vec4(at("u_k1"), Graphene.Vec4().init(*k[4:]))
    for i, (r, g, bl) in enumerate(model["colors"]):
        b.set_vec3(at(f"u_c{i}"), Graphene.Vec3().init(r, g, bl))
    return b.to_args()


def physics_slots(model):
    """The model's physics settings as the 8 shader slots (u_k0, u_k1)."""
    values = physics_values(model["preset"], model.get("physics"))
    slots = [values[p["id"]] for p in preset_info().get(model["preset"], {}).get("params", [])[:8]]
    return slots + [0.0] * (8 - len(slots))


_textures = {}


def image_texture(path):
    """The model's picture as a texture (cached; scaled down to a sensible size)."""
    if path in _textures:
        return _textures[path]
    from .loader import load_image
    texture = None
    if path and os.path.isfile(path):
        img = load_image(path)
        if img.pixbuf is not None:
            pb = img.pixbuf
            w, h = pb.get_width(), pb.get_height()
            scale = min(1.0, 2560 / max(w, h))
            if scale < 1.0:
                pb = pb.scale_simple(max(1, round(w * scale)), max(1, round(h * scale)), 2)
            texture = Gdk.Texture.new_for_pixbuf(pb)
    _textures[path] = texture
    return texture


def snapshot_model(snapshot, model, phase, width, height):
    """Draw MODEL at PHASE into SNAPSHOT (GL renderers only). False if it can't."""
    rect = Graphene.Rect().init(0, 0, width, height)
    shader = gsk_shader(model["preset"])
    snapshot.push_gl_shader(shader, rect, shader_args(model, phase, width, height))
    if shader.get_n_textures() >= 1:
        texture = image_texture(model.get("image"))
        if texture is None:
            snapshot.append_color(Gdk.RGBA(red=0.1, green=0.1, blue=0.12, alpha=1), rect)
        else:
            # cover the area, as the desktop does
            tw, th = texture.get_width(), texture.get_height()
            s = max(width / tw, height / th)
            dw, dh = tw * s, th * s
            snapshot.append_texture(texture, Graphene.Rect().init(
                (width - dw) / 2, (height - dh) / 2, dw, dh))
        snapshot.gl_shader_pop_texture()
    snapshot.pop()
    return True


def render_frame(model, phase, width, height, renderer=None):
    """One frame as a Gdk.Texture (for previews, tests and thumbnails)."""
    own = renderer is None
    if own:
        renderer = Gsk.GLRenderer.new()
        renderer.realize_for_display(Gdk.Display.get_default())
    try:
        snap = Gtk.Snapshot()
        snapshot_model(snap, model, phase, width, height)
        node = snap.to_node()
        return renderer.render_texture(node, Graphene.Rect().init(0, 0, width, height))
    finally:
        if own:
            renderer.unrealize()


class FluidityPreview(Gtk.Widget):
    """A live preview of a model, drawn with the desktop's own shader. It runs
    only while it is on screen, at a modest frame rate.

    GTK 4.14's default renderer can't run custom shaders, so each frame is
    drawn by a private OpenGL renderer into a texture, which is then shown.
    The preview renders at half size: it is soft-edged motion anyway."""

    __gtype_name__ = "DahliaFluidityPreview"
    SCALE = 0.5

    def __init__(self, fps=30):
        super().__init__(hexpand=True, vexpand=False)
        self.set_size_request(320, 180)
        self.add_css_class("fluidity-preview")
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self.model = None
        self.speed = 1.0
        self.fps = fps
        self._last = 0
        self._tick = 0
        self._renderer = None
        self._frame = None
        self.error = None
        self.paused = False
        self.fixed_phase = 0.0
        self.connect("map", lambda *_: self._run(True))
        self.connect("unmap", lambda *_: self._run(False))

    def set_model(self, model, speed=1.0):
        self.model = model
        self.speed = speed
        self.error = None
        self._render()

    def _run(self, on):
        if on and not self._tick:
            self._tick = self.add_tick_callback(self._on_tick)
        elif not on and self._tick:
            self.remove_tick_callback(self._tick)
            self._tick = 0
        if not on and self._renderer is not None:
            self._renderer.unrealize()
            self._renderer = None

    def _on_tick(self, _widget, clock):
        if self.paused:
            return GLib.SOURCE_CONTINUE
        now = clock.get_frame_time()
        if now - self._last >= 1e6 / max(1, self.fps):
            self._last = now
            self._render()
        return GLib.SOURCE_CONTINUE

    def set_paused(self, paused):
        if paused and not self.paused:
            self.fixed_phase = self.phase()
        self.paused = paused
        self._render()

    def set_phase(self, phase):
        """Show one moment of the loop (and stop playing)."""
        self.paused = True
        self.fixed_phase = phase % 1.0
        self._render()

    def phase(self):
        if self.model is None:
            return 0.0
        if self.paused:
            return self.fixed_phase
        seconds = GLib.get_monotonic_time() / 1e6
        return (seconds * self.speed / self.model["loop"]) % 1.0

    def _render(self):
        w, h = self.get_width(), self.get_height()
        if self.model is None or w < 2 or h < 2 or self.error:
            self.queue_draw()
            return
        try:
            if self._renderer is None:
                self._renderer = Gsk.GLRenderer.new()
                self._renderer.realize_for_display(self.get_display())
            self._frame = render_frame(self.model, self.phase(), max(2, round(w * self.SCALE)),
                                       max(2, round(h * self.SCALE)), self._renderer)
        except GLib.Error as e:
            self.error = f"The preview needs OpenGL ({e.message}); the desktop can still move."
            self._frame = None
        self.queue_draw()

    def do_snapshot(self, snapshot):
        w, h = self.get_width(), self.get_height()
        rect = Graphene.Rect().init(0, 0, w, h)
        if self._frame is None:
            snapshot.append_color(Gdk.RGBA(red=0.06, green=0.06, blue=0.08, alpha=1), rect)
            return
        snapshot.append_scaled_texture(self._frame, Gsk.ScalingFilter.LINEAR, rect)
