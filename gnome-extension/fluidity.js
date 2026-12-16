// Fluidity: the desktop background in slow, seamless motion.
//
// Each monitor gets one actor in GNOME's background layer, above the normal
// wallpaper and below every window, drawn by a GPU fragment shader (the same
// shaders Dahlia's Settings preview uses). Nothing is computed on the CPU per
// frame: each tick only updates a few numbers and asks for a redraw.
//
// To stay light it runs at a capped frame rate, and stops drawing whenever
// nobody can see it: a maximised or fullscreen window covers the monitor (on
// X11, any monitor, since X11 repaints them all together), the
// overview is open, the screen is locked, animations are turned off in GNOME,
// or (if you ask) the computer is on battery.

import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import GObject from 'gi://GObject';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

let IMAGE_PRESETS = new Set(['swirl', 'ripple', 'sway']);   // (refined from presets.json)
const WALLPAPER = 'wallpaper';
const FPS_CHOICES = [15, 24, 30, 60];
const LOW_DETAIL = {light: true};        // Detail ▸ Light: fewer noise octaves
const CHECK_MS = 1000;                   // how often a paused Fluidity looks again

const UNIFORMS = `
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
`;

function readText(path) {
    try {
        const [ok, bytes] = GLib.file_get_contents(path);
        return ok ? new TextDecoder().decode(bytes) : null;
    } catch {
        return null;
    }
}

function colour(text) {
    const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(String(text).trim());
    return m ? [1, 2, 3].map(i => parseInt(m[i], 16) / 255) : [0, 0, 0];
}

function clamp(v, lo, hi, fallback) {
    return typeof v === 'number' && Number.isFinite(v) ? Math.min(hi, Math.max(lo, v)) : fallback;
}

// One registered effect class per shader: Shell.GLSLEffect builds its GPU
// program once per class. Kept for the life of the shell (a GType can't be
// registered twice), keyed by the shader text.
const effectClasses = new Map();

function effectClass(declarations, code) {
    const key = declarations + code;
    if (effectClasses.has(key))
        return effectClasses.get(key);
    const klass = GObject.registerClass({
        GTypeName: `DahliaFluidityEffect${effectClasses.size}_${GLib.get_monotonic_time()}`,
    }, class extends Shell.GLSLEffect {
        vfunc_build_pipeline() {
            this.add_glsl_snippet(Shell.SnippetHook.FRAGMENT, declarations, code, true);
        }

        setValues(values) {
            if (!this._loc) {
                this._loc = {};
                for (const name of ['u_p', 'u_res', 'u_c0', 'u_c1', 'u_c2', 'u_c3', 'u_k0', 'u_k1'])
                    this._loc[name] = this.get_uniform_location(name);
            }
            for (const [name, v] of Object.entries(values))
                this.set_uniform_float(this._loc[name], v.length, v);
        }
    });
    effectClasses.set(key, klass);
    return klass;
}

export class Fluidity {
    constructor(extensionPath, readSettings) {
        this._path = extensionPath;
        this._readSettings = readSettings;
        this._views = [];
        this._timer = 0;
        this._signals = [];
        this._onBattery = false;
        this.error = null;
    }

    enable() {
        this._settingsFile = Gio.File.new_for_path(
            GLib.build_filenamev([GLib.get_user_config_dir(), 'dahlia', 'settings.json']));
        this._monitor = this._settingsFile.monitor_file(Gio.FileMonitorFlags.NONE, null);
        this._monitor.connect('changed', () => this._applySoon());
        this._background = new Gio.Settings({schema_id: 'org.gnome.desktop.background'});
        this._interface = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._connect(this._background, 'changed', () => this._applySoon());
        this._connect(this._interface, 'changed::color-scheme', () => this._applySoon());
        this._connect(Main.layoutManager, 'monitors-changed', () => this._applySoon());
        this._watchBattery();
        this._apply();
    }

    disable() {
        this._stop();
        if (this._applyId)
            GLib.source_remove(this._applyId);
        this._applyId = 0;
        this._monitor?.cancel();
        this._monitor = null;
        for (const [obj, id] of this._signals)
            obj.disconnect(id);
        this._signals = [];
        this._upower = null;
        this._background = null;
        this._interface = null;
    }

    get running() {
        return this._views.length > 0;
    }

    _connect(obj, signal, fn) {
        this._signals.push([obj, obj.connect(signal, fn)]);
    }

    _watchBattery() {
        Gio.DBusProxy.new_for_bus(Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, null,
            'org.freedesktop.UPower', '/org/freedesktop/UPower', 'org.freedesktop.UPower',
            null, (_src, res) => {
                try {
                    this._upower = Gio.DBusProxy.new_for_bus_finish(res);
                } catch {
                    return;                      // no UPower: treat as mains power
                }
                const read = () => {
                    const v = this._upower?.get_cached_property('OnBattery');
                    this._onBattery = v ? v.unpack() : false;
                };
                read();
                this._connect(this._upower, 'g-properties-changed', read);
            });
    }

    _applySoon() {
        if (this._applyId)
            GLib.source_remove(this._applyId);
        this._applyId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 250, () => {
            this._applyId = 0;
            this._apply();
            return GLib.SOURCE_REMOVE;
        });
    }

    // ------------------------------------------------------------ settings

    _settings() {
        const s = this._readSettings();
        return {
            enabled: s.fluidity_enabled === true,
            model: typeof s.fluidity_model === 'string' ? s.fluidity_model : 'midnight-water',
            motion: IMAGE_PRESETS.has(s.fluidity_motion) ? s.fluidity_motion : 'swirl',
            speed: clamp(s.fluidity_speed, 0.25, 3, 1),
            fps: FPS_CHOICES.includes(s.fluidity_fps) ? s.fluidity_fps : 30,
            quality: s.fluidity_detail === 'light' ? 'light' : 'standard',
            pauseOnBattery: s.fluidity_pause_battery !== false,
        };
    }

    // presets.json: each preset's physics settings, in shader-slot order
    _presets() {
        if (!this._presetInfo) {
            try {
                this._presetInfo = JSON.parse(readText(
                    GLib.build_filenamev([this._path, 'fluidity', 'presets.json'])) ?? '{}');
            } catch {
                this._presetInfo = {};
            }
            IMAGE_PRESETS = new Set(Object.entries(this._presetInfo)
                .filter(([, v]) => v.image).map(([k]) => k));
        }
        return this._presetInfo;
    }

    _physics(preset, given) {
        const params = (this._presets()[preset]?.params ?? []).slice(0, 8);
        const slots = params.map(p => clamp((given ?? {})[p.id], p.min, p.max, p.default));
        while (slots.length < 8)
            slots.push(0);
        return slots;
    }

    _modelFile(id) {
        for (const dir of [GLib.build_filenamev([GLib.get_user_data_dir(), 'dahlia', 'fluidity']),
            GLib.build_filenamev([this._path, 'fluidity', 'models'])]) {
            const file = GLib.build_filenamev([dir, `${id}.fluidity`]);
            if (GLib.file_test(file, GLib.FileTest.IS_REGULAR))
                return file;
        }
        return null;
    }

    _wallpaper() {
        const dark = this._interface.get_string('color-scheme') === 'prefer-dark';
        const uri = (dark && this._background.get_string('picture-uri-dark')) ||
            this._background.get_string('picture-uri');
        const path = uri ? Gio.File.new_for_uri(uri).get_path() : null;
        return path && GLib.file_test(path, GLib.FileTest.IS_REGULAR) ? path : null;
    }

    _loadModel(s) {
        this._presets();
        if (s.model === WALLPAPER) {
            return {preset: s.motion, loop: 20, scale: 2.5, intensity: 1, seed: 0,
                colors: [[0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 0]], image: this._wallpaper(),
                physics: this._physics(s.motion, {})};
        }
        const file = this._modelFile(s.model);
        if (!file)
            throw new Error(`no model called "${s.model}"`);
        const data = JSON.parse(readText(file) ?? '{}');
        if (data.fluidity !== 1)
            throw new Error(`${file} isn't a Fluidity model`);
        // only Dahlia's own shaders: a model can't bring its own code
        if (!/^[a-z]+$/.test(data.preset ?? '') ||
            !GLib.file_test(this._shaderFile(data.preset), GLib.FileTest.IS_REGULAR))
            throw new Error(`unknown preset "${data.preset}"`);
        let image = null;
        if (IMAGE_PRESETS.has(data.preset) && data.image) {
            image = String(data.image).replace(/^~(?=\/)/, GLib.get_home_dir());
            if (!GLib.path_is_absolute(image))
                image = GLib.build_filenamev([GLib.path_get_dirname(file), image]);
        }
        const colors = Array.isArray(data.colors) && data.colors.length === 4
            ? data.colors.map(colour) : [[0, 0, 0], [0.2, 0.2, 0.2], [0.6, 0.6, 0.6], [1, 1, 1]];
        return {
            preset: data.preset,
            loop: clamp(data.loop, 4, 120, 16),
            scale: clamp(data.scale, 0.2, 40, 3),
            intensity: clamp(data.intensity, 0, 3, 1),
            seed: clamp(data.seed, 0, 1000, 0),
            colors,
            image,
            physics: this._physics(data.preset, data.physics),
        };
    }

    _shaderFile(preset) {
        return GLib.build_filenamev([this._path, 'fluidity', 'shaders', `${preset}.glsl`]);
    }

    _effect(model, quality) {
        const common = readText(this._shaderFile('common')) ?? '';
        const body = readText(this._shaderFile(model.preset)) ?? '';
        let decl = UNIFORMS;
        (this._presets()[model.preset]?.params ?? []).slice(0, 8).forEach((p, i) => {
            decl += `#define P_${p.id.toUpperCase()} u_k${Math.floor(i / 4)}.${'xyzw'[i % 4]}\n`;
        });
        if (LOW_DETAIL[quality])
            decl += '#define FL_LOW_DETAIL 1\n';
        if (IMAGE_PRESETS.has(model.preset))
            decl += 'vec4 fl_image(vec2 uv) { return texture2D(cogl_sampler0, uv); }\n';
        decl += `${common}\n${body}\n`;
        const code = 'cogl_color_out = fl_main(cogl_tex_coord_in[0].xy);\n';
        const Klass = effectClass(decl, code);
        return new Klass();
    }

    // ------------------------------------------------------------- drawing

    _apply() {
        this._stop();
        this.error = null;
        const s = this._settings();
        if (!s.enabled)
            return;
        let model;
        try {
            model = this._loadModel(s);
        } catch (e) {
            this.error = e.message;
            console.warn(`Dahlia Fluidity: ${e.message}`);
            return;
        }
        this._model = model;
        this._s = s;
        const group = Main.layoutManager._backgroundGroup;
        for (const monitor of Main.layoutManager.monitors) {
            const style = model.image
                ? `background-image: url("file://${model.image}"); background-size: cover; ` +
                  'background-position: center;'
                : 'background-color: black;';
            const actor = new St.Widget({
                reactive: false, x: monitor.x, y: monitor.y,
                width: monitor.width, height: monitor.height, style,
            });
            const effect = this._effect(model, s.quality);
            actor.add_effect(effect);
            group.add_child(actor);
            this._views.push({actor, effect, monitor});
        }
        this._start = GLib.get_monotonic_time();
        this._paused = false;
        this._tick();
    }

    _stop() {
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = 0;
        for (const v of this._views)
            v.actor.destroy();
        this._views = [];
    }

    // How a monitor is covered: 'fullscreen' (a video or a game, say),
    // 'maximised', or null when some of the desktop shows.
    _covered(index) {
        const ws = global.workspace_manager.get_active_workspace();
        let how = null;
        for (const actor of global.get_window_actors()) {
            const w = actor.meta_window;
            if (!w || w.minimized || w.get_monitor() !== index || !w.located_on_workspace(ws))
                continue;
            if (w.get_window_type() !== Meta.WindowType.NORMAL)
                continue;
            if (w.is_fullscreen())
                return 'fullscreen';
            if (w.get_maximized() === Meta.MaximizeFlags.BOTH)
                how = 'maximised';
        }
        return how;
    }

    _hidden() {
        return Main.sessionMode.isLocked || Main.overview.visible ||
            !this._interface.get_boolean('enable-animations') ||
            (this._s.pauseOnBattery && this._onBattery);
    }

    _tick() {
        this._timer = 0;
        if (!this._views.length)
            return GLib.SOURCE_REMOVE;
        const hidden = this._hidden();
        let drawing = 0;
        const m = this._model;
        const seconds = (GLib.get_monotonic_time() - this._start) / 1e6;
        const phase = ((seconds * this._s.speed) / m.loop) % 1;
        // On X11 GNOME draws every monitor as one stage, so a redraw for one
        // monitor repaints them all. While something plays fullscreen on any
        // monitor (a video or a game), pause everywhere to keep the GPU quiet;
        // a maximised window only pauses its own monitor.
        const x11 = !Meta.is_wayland_compositor();
        const covered = this._views.map(v => this._covered(v.monitor.index));
        const anyFullscreen = x11 && covered.includes('fullscreen');
        this._views.forEach((v, i) => {
            const still = hidden || anyFullscreen || covered[i] !== null;
            // every view draws its first frame, even when it starts paused:
            // a shader that never had its settings draws black
            if (still && v.drawn)
                return;
            v.effect.setValues({
                u_p: [phase, m.scale, m.intensity, m.seed],
                u_res: [v.monitor.width, v.monitor.height],
                u_c0: m.colors[0], u_c1: m.colors[1], u_c2: m.colors[2], u_c3: m.colors[3],
                u_k0: m.physics.slice(0, 4), u_k1: m.physics.slice(4, 8),
            });
            v.effect.queue_repaint();
            v.drawn = true;
            if (!still)
                drawing++;
        });
        this.drawing = drawing;
        const wait = drawing ? Math.round(1000 / this._s.fps) : CHECK_MS;
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT_IDLE, wait, () => this._tick());
        return GLib.SOURCE_REMOVE;
    }
}
