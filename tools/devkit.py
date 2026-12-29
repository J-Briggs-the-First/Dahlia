#!/usr/bin/env python3
"""Dahlia DevKit — small helpers for working on Dahlia.

  devkit.py doctor              check that this machine has everything Dahlia needs
  devkit.py icons               render the app icon (SVG) to PNG sizes in data/icons
  devkit.py gallery [DIR]       make a folder of tricky test images (formats, sizes, EXIF, GIF…)
  devkit.py run [IMAGE]         run Dahlia and restart it whenever a source file changes
  devkit.py shot IMAGE [OUT]    screenshot Dahlia showing IMAGE (off-screen, via Xvfb)
  devkit.py test                automated smoke test: real key presses in an off-screen display
  devkit.py rebrand …           new name, app ID, icon or icon colour in one step (see: rebrand --help)
  devkit.py screens IMAGE…      README screenshots: screens/1.jpg, 2.jpg … (1 shows the controls)
  devkit.py formats [DIR] [--from IMAGE]   one sample of every format Dahlia opens (PSD, AI, RAW, JXL…)
  devkit.py fluidity [MODEL]    run Fluidity in an off-screen GNOME Shell: frames, errors, CPU use
  devkit.py scenes [SCENE…]     render Fluidity scenes off-screen: loop seam, motion, contact sheets
  devkit.py topbar [--shot PNG] try the top-bar extension in a GNOME Shell window, without logging out
                                (--shot: off-screen, click the dahlia, save the open menu)
"""

import json
import math
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from dahlia import APP_ID, APP_NAME  # noqa: E402  (one place for the name and ID)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import format_writers  # noqa: E402  (PSD, XCF, Krita, OpenRaster test files)
ICON_SVG = os.path.join(ROOT, "data", f"{APP_ID}.svg")
LAUNCHER = os.path.join(ROOT, "bin", "dahlia")
DEFAULT_GALLERY = os.path.join(ROOT, "test-gallery")
HIDE_WAIT = 3.0  # longer than the app's 1.8 s auto-hide delay


def say(msg, ok=None):
    mark = {True: "\033[32m✔\033[0m", False: "\033[31m✘\033[0m", None: "•"}[ok]
    print(f" {mark} {msg}", flush=True)


# --------------------------------------------------------------------- doctor

def cmd_doctor(_args):
    good = True
    say(f"Python {sys.version.split()[0]}", sys.version_info >= (3, 10))
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf, Gtk
        v = (Gtk.get_major_version(), Gtk.get_minor_version(), Gtk.get_micro_version())
        ok = v >= (4, 10, 0)
        good &= ok
        say(f"GTK {'.'.join(map(str, v))} (needs 4.10+)", ok)
        fmts = sorted(f.get_name() for f in GdkPixbuf.Pixbuf.get_formats())
        say("Image formats: " + ", ".join(fmts), True)
        for need in ("png", "jpeg", "svg", "gif", "webp"):
            if need not in fmts:
                say(f"missing loader for {need}", False)
    except Exception as e:  # noqa: BLE001
        good = False
        say(f"PyGObject / GTK 4 not usable: {e}  →  sudo apt install python3-gi gir1.2-gtk-4.0", False)
    try:
        import PIL
        say(f"Pillow {PIL.__version__} (camera details in Properties)", True)
    except ImportError:
        say("Pillow not installed — optional (sudo apt install python3-pil)", None)
    for tool, why, pkg in (("ffmpeg", "JPEG XL, OpenEXR, HDR, DDS", "ffmpeg"),
                           ("pdftoppm", "Illustrator, PDF, CorelDRAW, Visio, EMF", "poppler-utils"),
                           ("gs", "EPS and PostScript", "ghostscript"),
                           ("soffice", "CorelDRAW, Visio, Publisher, EMF, PICT", "libreoffice-draw"),
                           ("Xvfb", "off-screen tests and screenshots", "xvfb"),
                           ("xdotool", "simulated key presses in tests", "xdotool")):
        found = shutil.which(tool)
        say(f"{tool}: {'found' if found else f'missing — needed for {why} (sudo apt install {pkg})'}",
            True if found else None)
    try:
        out = subprocess.run(["gsettings", "get", "org.gnome.desktop.background", "picture-uri"],
                             capture_output=True, text=True, timeout=5)
        say("GNOME wallpaper settings reachable", out.returncode == 0)
    except Exception:  # noqa: BLE001
        say("gsettings not available — 'Set as Wallpaper' will not work", None)
    return 0 if good else 1


# ---------------------------------------------------------------------- icons

ICON_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)


def cmd_icons(_args):
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf

    app_id = read_const("APP_ID")
    svg = os.path.join(ROOT, "data", f"{app_id}.svg")
    base = os.path.join(ROOT, "data", "icons", "hicolor")
    shutil.rmtree(base, ignore_errors=True)          # no stale icons after a rename
    scalable = os.path.join(base, "scalable", "apps")
    os.makedirs(scalable, exist_ok=True)
    shutil.copyfile(svg, os.path.join(scalable, f"{app_id}.svg"))
    for size in ICON_SIZES:
        out_dir = os.path.join(base, f"{size}x{size}", "apps")
        os.makedirs(out_dir, exist_ok=True)
        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(svg, size, size, True)
        pb.savev(os.path.join(out_dir, f"{app_id}.png"), "png", [], [])
    # the red dahlia: Fluidity Studio, and .fluidity files (PNG sizes only: the
    # SVG holds large embedded pictures, too heavy to install twice)
    red = os.path.join(ROOT, "data", f"{app_id}.Studio.svg")
    if os.path.exists(red):
        for size in ICON_SIZES:
            pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(red, size, size, True)
            pb.savev(os.path.join(base, f"{size}x{size}", "apps", f"{app_id}.Studio.png"),
                     "png", [], [])
            mime_dir = os.path.join(base, f"{size}x{size}", "mimetypes")
            os.makedirs(mime_dir, exist_ok=True)
            pb.savev(os.path.join(mime_dir, "application-x-dahlia-fluidity.png"), "png", [], [])
    # the monochrome dahlia (top bar); redraw it with tools/make_symbolic_icon.py
    symbolic = os.path.join(ROOT, "data", f"{app_id}-symbolic.svg")
    if os.path.exists(symbolic):
        os.makedirs(os.path.join(base, "symbolic", "apps"), exist_ok=True)
        shutil.copyfile(symbolic, os.path.join(base, "symbolic", "apps", f"{app_id}-symbolic.svg"))
    say(f"Rendered {len(ICON_SIZES)} PNG sizes + scalable and symbolic SVGs into data/icons/hicolor", True)
    return 0


def read_const(name):
    """Read APP_ID / APP_NAME from dahlia/__init__.py as it is on disk now."""
    import re
    with open(os.path.join(ROOT, "dahlia", "__init__.py")) as fh:
        m = re.search(rf'^{name} = "(.*)"$', fh.read(), re.M)
    return m.group(1)


# -------------------------------------------------------------------- gallery

def cmd_gallery(args):
    import cairo

    out = os.path.abspath(args[0]) if args else DEFAULT_GALLERY
    os.makedirs(out, exist_ok=True)

    def card(path, w, h, label, hue, fmt="png", alpha=False):
        fmt_cairo = cairo.FORMAT_ARGB32 if alpha else cairo.FORMAT_RGB24
        surf = cairo.ImageSurface(fmt_cairo, w, h)
        cr = cairo.Context(surf)
        if not alpha:
            grad = cairo.LinearGradient(0, 0, w, h)
            r, g, b = _hue(hue)
            grad.add_color_stop_rgb(0, r * 0.25, g * 0.25, b * 0.25)
            grad.add_color_stop_rgb(1, r, g, b)
            cr.set_source(grad)
            cr.paint()
            # a grid so zoom and pan are easy to judge
            cr.set_source_rgba(1, 1, 1, 0.12)
            step = max(8, min(w, h) // 12)
            for x in range(0, w, step):
                cr.rectangle(x, 0, 1, h)
            for y in range(0, h, step):
                cr.rectangle(0, y, w, 1)
            cr.fill()
        else:
            r, g, b = _hue(hue)
            cr.set_source_rgba(r, g, b, 0.85)
            cr.arc(w / 2, h / 2, min(w, h) * 0.42, 0, 2 * math.pi)
            cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        size = max(8, min(w, h) / 7)
        cr.set_font_size(size)
        lines = label.split("\n")
        for i, line in enumerate(lines):
            ext = cr.text_extents(line)
            cr.move_to((w - ext.width) / 2 - ext.x_bearing,
                       h / 2 + (i - (len(lines) - 1) / 2) * size * 1.25 + size / 3)
            cr.show_text(line)
        surf.flush()
        tmp = path if fmt == "png" else path + ".png"
        surf.write_to_png(tmp)
        if fmt != "png":
            from PIL import Image
            im = Image.open(tmp).convert("RGB")
            im.save(path, quality=90) if fmt in ("jpeg", "webp") else im.save(path)
            os.remove(tmp)

    made = []

    def add(name, *a, **kw):
        card(os.path.join(out, name), *a, **kw)
        made.append(name)

    add("01 landscape.png", 1920, 1080, "01\nlandscape 1920×1080", 0.58)
    add("02 portrait.jpg", 1080, 1620, "02\nportrait JPEG", 0.08, fmt="jpeg")
    add("03 tiny.png", 48, 32, "03", 0.33)
    add("04 huge 8000x5000.jpg", 8000, 5000, "04\nhuge 8000×5000\nzoom & pan me", 0.75, fmt="jpeg")
    add("05 transparent.png", 900, 900, "05\ntransparent", 0.13, alpha=True)
    add("06 photo.webp", 1600, 1067, "06\nWebP", 0.9, fmt="webp")
    add("07 scan.tiff", 1240, 1754, "07\nTIFF", 0.45, fmt="tiff")
    add("08 bitmap.bmp", 640, 480, "08\nBMP", 0.2, fmt="bmp")
    add("img2.png", 800, 600, "img2\n(natural sort)", 0.66)
    add("img10.png", 800, 600, "img10\n(after img2)", 0.7)
    add("ünïcødé ☘ name.png", 1000, 700, "unicode\nfile name", 0.28)

    # EXIF orientation 6: stored sideways, must be shown upright.
    try:
        from PIL import Image
        src = os.path.join(out, "09 exif rotated.jpg")
        card(src, 1200, 800, "09\nEXIF\nshould be upright", 0.5, fmt="jpeg")
        im = Image.open(src)
        im = im.transpose(Image.Transpose.ROTATE_90)  # store sideways…
        exif = Image.Exif()
        exif[0x0112] = 6                             # …and tell viewers to rotate back
        exif[0x010F] = "Dahlia"
        exif[0x0110] = "DevKit Camera"
        im.save(src, exif=exif, quality=90)
        made.append("09 exif rotated.jpg")

        frames = []
        for i in range(12):
            f = Image.new("RGB", (480, 320), (0, 0, 0))
            from PIL import ImageDraw
            d = ImageDraw.Draw(f)
            x = 40 + i * 33
            d.ellipse([x, 120, x + 80, 200], fill=(240, 175, 47))
            d.text((20, 20), f"10 animated GIF  frame {i + 1}/12", fill=(255, 255, 255))
            frames.append(f)
        frames[0].save(os.path.join(out, "10 animated.gif"), save_all=True,
                       append_images=frames[1:], duration=90, loop=0)
        made.append("10 animated.gif")
    except ImportError:
        say("Pillow missing: skipped EXIF and animated GIF samples", None)

    shutil.copyfile(ICON_SVG, os.path.join(out, "11 vector logo.svg"))
    made.append("11 vector logo.svg")
    with open(os.path.join(out, "12 broken.jpg"), "wb") as fh:
        fh.write(b"\xff\xd8\xff\xe0 this is not really a JPEG")
    made.append("12 broken.jpg")
    with open(os.path.join(out, "notes.txt"), "w") as fh:
        fh.write("Not an image: Dahlia must skip this file.\n")
    with open(os.path.join(out, ".hidden.png"), "wb") as fh:
        fh.write(b"")
    say(f"Made {len(made)} test images in {out}", True)
    return 0


def _hue(h):
    import colorsys
    return colorsys.hsv_to_rgb(h % 1.0, 0.7, 0.95)


# ------------------------------------------------------------------------ run

def cmd_run(args):
    """Run the app; restart it when any .py or .css file in dahlia/ changes."""
    watch = os.path.join(ROOT, "dahlia")

    def snapshot():
        return {
            os.path.join(d, f): os.path.getmtime(os.path.join(d, f))
            for d, _, fs in os.walk(watch) for f in fs if f.endswith((".py", ".css"))
        }

    env = dict(os.environ, DAHLIA_NON_UNIQUE="1")
    say("Hot reload on: edit any file in dahlia/ and the app restarts. Ctrl+C to stop.")
    while True:
        before = snapshot()
        proc = subprocess.Popen([sys.executable, LAUNCHER, *args], env=env)
        try:
            while proc.poll() is None:
                time.sleep(0.5)
                if snapshot() != before:
                    say("change detected — restarting")
                    proc.terminate()
                    proc.wait(5)
                    break
            else:
                say(f"Dahlia exited ({proc.returncode}); waiting for a change to restart…")
                while snapshot() == before:
                    time.sleep(0.5)
        except KeyboardInterrupt:
            proc.terminate()
            return 0


# ------------------------------------------------------ off-screen harness

_HEADLESS_IDS = __import__("itertools").count()


class Headless:
    """Dahlia inside a private Xvfb display and D-Bus session."""

    def __init__(self, image, size=(1600, 900), settings=None, wm=False, gl=False):
        """WM: run GNOME Shell as the window manager (as on an X11 desktop),
        for behaviour that needs one: focus, menus and submenus."""
        self.wm = wm and shutil.which("gnome-shell") and shutil.which("dbus-run-session")
        self.gl = gl                      # GTK's OpenGL renderer (Fluidity previews)
        self.shell = None
        self.tmp = tempfile.mkdtemp(prefix="dahlia-dev-")
        self.state_file = os.path.join(self.tmp, "state.json")
        self.shot_file = os.path.join(self.tmp, "shot.png")
        # private settings and recent list: tests never touch the real ones
        self.config_home = os.path.join(self.tmp, "config")
        self.state_home = os.path.join(self.tmp, "state")
        if settings:
            os.makedirs(os.path.join(self.config_home, "dahlia"))
            with open(os.path.join(self.config_home, "dahlia", "settings.json"), "w") as fh:
                json.dump(settings, fh)
        self.image = image
        self.size = size

    def __enter__(self):
        for tool in ("Xvfb", "xdotool"):
            if not shutil.which(tool):
                raise SystemExit(f"{tool} is required (run: devkit.py doctor)")
        self.display = f":{90 + os.getpid() % 100}"
        w, h = self.size
        self.xvfb = subprocess.Popen(["Xvfb", self.display, "-screen", "0", f"{w}x{h}x24",
                                      "-nolisten", "tcp"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.8)
        if self.wm:
            self._start_shell()
        self.env = dict(os.environ, DISPLAY=self.display, GDK_BACKEND="x11",
                        DAHLIA_APP_ID_SUFFIX=f".Test{os.getpid()}x{next(_HEADLESS_IDS)}",
                        DAHLIA_STATE_FILE=self.state_file,
                        DAHLIA_SCREENSHOT=self.shot_file, NO_AT_BRIDGE="1",
                        GSK_RENDERER="ngl" if self.gl else "cairo", GDK_DEBUG="no-portals",
                        GTK_A11Y="none",
                        XDG_CONFIG_HOME=self.config_home, XDG_STATE_HOME=self.state_home,
                        XDG_DATA_HOME=os.path.join(self.tmp, "data"))   # a private Trash too
        self.env.pop("WAYLAND_DISPLAY", None)
        self.log = open(os.path.join(self.tmp, "app.log"), "w")
        self.app = subprocess.Popen(
            [sys.executable, LAUNCHER, self.image],
            env=self.env, stdout=self.log, stderr=subprocess.STDOUT, start_new_session=True)
        self.wait_for(lambda s: s.get("loaded"), 15, "first image to load")
        self.window = self._find_window()
        if not self.wm:
            # no window manager here to maximise it, so fill the display ourselves
            subprocess.run(["xdotool", "windowsize", "--sync", self.window, str(w), str(h)],
                           env=self.env, capture_output=True)
        time.sleep(0.3)
        return self

    def __exit__(self, *_):
        try:
            os.killpg(self.app.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        if self.shell is not None:
            self._stop_shell()
        self.xvfb.terminate()
        self.xvfb.wait(timeout=10)    # (the next test reuses its display number)
        self.log.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _start_shell(self):
        """GNOME Shell as the X11 window manager, with its own D-Bus session and
        a throwaway home (your desktop and settings are not touched)."""
        home = os.path.join(self.tmp, "shell-home")
        os.makedirs(home)
        self.shell_runtime = tempfile.mkdtemp(prefix="dsh-", dir="/tmp")
        os.chmod(self.shell_runtime, 0o700)
        env = {"PATH": os.environ.get("PATH", ""), "HOME": home, "DISPLAY": self.display,
               "XDG_RUNTIME_DIR": self.shell_runtime, "LANG": os.environ.get("LANG", "C.UTF-8")}
        self.shell = subprocess.Popen(
            ["dbus-run-session", "--", "gnome-shell", "--x11", "--replace"], env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        time.sleep(6)                     # until it has taken over the display
        # it starts in the overview: leave it, as logging in would
        subprocess.run(["xdotool", "key", "Escape"], env=env, capture_output=True)
        time.sleep(1)

    def _stop_shell(self):
        try:
            os.killpg(self.shell.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        self.shell.wait(timeout=10)
        time.sleep(0.5)
        # the session's helpers mount a couple of folders in its runtime dir
        for line in open("/proc/mounts").read().splitlines():
            target = line.split()[1]
            if target.startswith(self.shell_runtime):
                subprocess.run(["fusermount", "-u", target], capture_output=True)
        shutil.rmtree(self.shell_runtime, ignore_errors=True)

    def _find_window(self):
        for _ in range(30):
            out = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", APP_NAME],
                                 env=self.env, capture_output=True, text=True).stdout.split()
            if out:
                wid = out[-1]
                subprocess.run(["xdotool", "windowfocus", "--sync", wid], env=self.env,
                               capture_output=True)
                return wid
            time.sleep(0.2)
        raise RuntimeError("Dahlia window never appeared:\n" + self.app_log())

    def app_log(self):
        self.log.flush()
        with open(self.log.name) as fh:
            return fh.read()

    def state(self):
        try:
            with open(self.state_file) as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return {}

    def wait_for(self, pred, timeout=5.0, what="condition"):
        end = time.time() + timeout
        while time.time() < end:
            s = self.state()
            if s and pred(s):
                return s
            if self.app.poll() is not None:
                raise RuntimeError("Dahlia exited early:\n" + self.app_log())
            time.sleep(0.05)
        raise TimeoutError(f"timed out waiting for {what}; last state: {self.state()}\n"
                           + self.app_log())

    def key(self, *keys, window=None):
        subprocess.run(["xdotool", "key", "--window", window or self.window, *keys],
                       env=self.env, check=True)

    def close_window(self, name):
        """Send Escape to every visible window called NAME (dialogs close on Escape)."""
        out = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", f"^{name}$"],
                             env=self.env, capture_output=True, text=True).stdout.split()
        for wid in out:
            subprocess.run(["xdotool", "windowfocus", "--sync", wid], env=self.env,
                           capture_output=True)
            # a real key press to the focused window, as a person would
            subprocess.run(["xdotool", "key", "Escape"], env=self.env, capture_output=True)
        time.sleep(0.3)
        # with no window manager nothing hands focus back, so do what the desktop would
        subprocess.run(["xdotool", "windowfocus", "--sync", self.window], env=self.env,
                       capture_output=True)

    def cli(self, *args):
        """Run `dahlia ARGS` as a user would; it talks to this test's instance."""
        return subprocess.run([sys.executable, LAUNCHER, *args], env=self.env,
                              capture_output=True, text=True, timeout=20)

    def recent_counts(self):
        try:
            with open(os.path.join(self.state_home, "dahlia", "recent.json")) as fh:
                return {p: v["count"] for p, v in json.load(fh)["images"].items()}
        except (OSError, ValueError, KeyError):
            return {}

    def mouse(self, *args):
        subprocess.run(["xdotool", *args], env=self.env, check=True)

    def popups(self):
        """Open menus on screen, as (x, y, width, height), in the order X lists them."""
        out = subprocess.run(
            "for w in $(xdotool search --onlyvisible --name '.*'); do "
            "xdotool getwindowgeometry --shell $w | tr '\\n' ' '; echo; done",
            shell=True, env=self.env, capture_output=True, text=True).stdout
        found = []
        for line in out.splitlines():
            geo = dict(kv.split("=", 1) for kv in line.split() if "=" in kv)
            if not geo:
                continue
            x, y, w, h = (int(geo[k]) for k in ("X", "Y", "WIDTH", "HEIGHT"))
            if 60 < w < 700 and 60 < h < 800:
                found.append((x, y, w, h))
        return found

    def glide(self, x, y, start=None):
        """Move the pointer to screen (X, Y) in small steps, as a hand would."""
        if start is None:
            out = subprocess.run(["xdotool", "getmouselocation", "--shell"], env=self.env,
                                 capture_output=True, text=True).stdout
            loc = dict(kv.split("=", 1) for kv in out.split() if "=" in kv)
            start = (int(loc.get("X", 0)), int(loc.get("Y", 0)))
        steps = max(1, int(max(abs(x - start[0]), abs(y - start[1])) / 6))
        for i in range(1, steps + 1):
            subprocess.run(["xdotool", "mousemove", str(round(start[0] + (x - start[0]) * i / steps)),
                            str(round(start[1] + (y - start[1]) * i / steps))], env=self.env)
            time.sleep(0.01)

    def screenshot(self, dest):
        """Save the main window to DEST; open Settings and menus go next to it
        (DEST-settings.png, DEST-menu0.png …)."""
        import glob
        for old in glob.glob(self.shot_file[:-4] + "*.png"):
            os.remove(old)
        for _attempt in range(3):            # ask again if the signal went unanswered
            os.kill(self.app.pid, signal.SIGUSR1)
            for _ in range(60):              # 6 s each: a busy machine can be slow
                if os.path.exists(self.shot_file):
                    time.sleep(0.1)
                    shutil.copyfile(self.shot_file, dest)
                    for extra in glob.glob(self.shot_file[:-4] + "-*.png"):
                        shutil.copyfile(extra, dest[:-4] + extra[len(self.shot_file) - 4:])
                    return dest
                time.sleep(0.1)
        raise RuntimeError("screenshot failed:\n" + self.app_log())


def cmd_shot(args):
    if not args:
        print("usage: devkit.py shot IMAGE [OUT.png]")
        return 2
    image = os.path.abspath(args[0])
    out = os.path.abspath(args[1]) if len(args) > 1 else os.path.join(ROOT, "screenshot.png")
    with Headless(image) as h:
        time.sleep(0.6)
        if "--bar" in args:
            h.mouse("mousemove", "800", "500", "mousemove", "820", "520")
            time.sleep(0.6)
        h.screenshot(out)
    say(f"Saved {out}", True)
    return 0


# -------------------------------------------------------------------- formats

# (file name, what it shows, animated?)
FORMAT_SAMPLES = [
    ("photo.jpg", "JPEG", False), ("photo.png", "PNG", False),
    ("animated.gif", "GIF, animated", True), ("animated.png", "APNG, animated", True),
    ("photo.webp", "WebP", False), ("animated.webp", "WebP, animated", True),
    ("vector.svg", "SVG (vector)", False), ("photo.avif", "AVIF", False),
    ("photo.jxl", "JPEG XL", False), ("photo.psd", "Adobe Photoshop", False),
    ("artwork.ai", "Adobe Illustrator", False), ("artwork.eps", "EPS (PostScript)", False),
    ("document.pdf", "PDF (first page)", False), ("camera.dng", "Adobe DNG (camera RAW)", False),
    ("photo.tiff", "TIFF", False), ("photo.bmp", "BMP", False), ("icon.ico", "Windows icon", False),
    ("photo.tga", "Targa", False), ("photo.jp2", "JPEG 2000", False), ("photo.qoi", "QOI", False),
    ("texture.dds", "DirectDraw Surface", False), ("photo.exr", "OpenEXR (HDR)", False),
    ("photo.hdr", "Radiance HDR", False), ("photo.pcx", "PCX", False), ("photo.sgi", "SGI", False),
    ("photo.ppm", "Netpbm PPM", False), ("mono.xbm", "X bitmap", False),
    ("photo-16bit.psd", "Photoshop, 16-bit", False),
    ("large.psb", "Photoshop large document (PSB)", False),
    ("print-cmyk.psd", "Photoshop, CMYK", False),
    ("layers-only.psd", "Photoshop without Maximize Compatibility", False),
    ("painting.xcf", "GIMP", False), ("painting.kra", "Krita", False),
    ("painting.ora", "OpenRaster", False),
]
if shutil.which("soffice"):
    FORMAT_SAMPLES.append(("drawing.emf", "Windows EMF (via LibreOffice)", False))


def _sample_layers(base):
    """Layers for the layered samples, top first: a hidden red layer, a
    half-transparent gold band, and the picture."""
    from PIL import Image
    w, h = base.size
    band = Image.new("RGBA", (w // 2, h // 5), (255, 200, 60, 255))
    return [{"im": Image.new("RGBA", base.size, (255, 0, 0, 255)), "visible": False},
            {"im": band, "x": w // 4, "y": h // 10, "opacity": 128},
            {"im": base.convert("RGBA")}]


def _write_emf(path):
    """An EMF drawing, made by LibreOffice from the SVG sample."""
    with tempfile.TemporaryDirectory(prefix="dahlia-emf-") as tmp:
        svg = os.path.join(tmp, "drawing.svg")
        _write_vector_svg(svg)
        profile = "file://" + os.path.join(tmp, "profile")
        subprocess.run(["soffice", f"-env:UserInstallation={profile}", "--headless",
                        "--norestore", "--convert-to", "emf", "--outdir", tmp, svg],
                       capture_output=True, timeout=120, check=True)
        shutil.move(os.path.join(tmp, "drawing.emf"), path)


def _sample_source(src):
    from PIL import Image, ImageDraw, ImageFont
    if src:
        im = Image.open(src).convert("RGB")
        im.thumbnail((1600, 1600))
        return im
    im = Image.new("RGB", (1600, 1000))
    d = ImageDraw.Draw(im)
    for y in range(1000):     # a dusk gradient with a horizon
        t = y / 999
        d.line([(0, y), (1600, y)], fill=(int(40 + 180 * t), int(40 + 90 * t), int(110 - 40 * t)))
    d.polygon([(0, 760), (420, 520), (760, 700), (1120, 480), (1600, 760), (1600, 1000), (0, 1000)],
              fill=(25, 22, 30))
    d.ellipse([1180, 260, 1320, 400], fill=(255, 214, 120))
    return im


def _write_dng(im, path):
    """A DNG laid out like a camera's: a small RGB thumbnail first (all most
    viewers show), plus a full-size JPEG preview further in the file."""
    import io
    thumb = im.copy()
    thumb.thumbnail((256, 256))
    tw, th = thumb.size
    jpeg = io.BytesIO()
    im.save(jpeg, "JPEG", quality=92)
    jpeg = jpeg.getvalue()
    tdata = thumb.tobytes()

    def ifd(entries, next_off):
        out = struct.pack("<H", len(entries))
        for tag, typ, count, value in sorted(entries):
            out += struct.pack("<HHI", tag, typ, count) + struct.pack("<I", value)
        return out + struct.pack("<I", next_off)

    SHORT, LONG = 3, 4
    n0 = 12
    ifd0_off = 8
    ifd0_len = 2 + 12 * n0 + 4
    bps_off = ifd0_off + ifd0_len
    thumb_off = bps_off + 6
    ifd1_off = thumb_off + len(tdata)
    jpeg_off = ifd1_off + 2 + 12 * 3 + 4
    ifd0 = ifd([
        (254, LONG, 1, 1),                      # NewSubfileType: reduced-size image
        (256, LONG, 1, tw), (257, LONG, 1, th),
        (258, SHORT, 3, bps_off),               # BitsPerSample 8,8,8
        (259, SHORT, 1, 1),                     # no compression
        (262, SHORT, 1, 2),                     # RGB
        (273, LONG, 1, thumb_off),
        (274, SHORT, 1, 1),                     # Orientation
        (277, SHORT, 1, 3), (278, LONG, 1, th), (279, LONG, 1, len(tdata)),
        (50706, 1, 4, 0x00000401),              # DNGVersion 1.4.0.0
    ], ifd1_off)
    ifd1 = ifd([(259, SHORT, 1, 6), (513, LONG, 1, jpeg_off), (514, LONG, 1, len(jpeg))], 0)
    with open(path, "wb") as fh:
        fh.write(b"II*\x00" + struct.pack("<I", ifd0_off) + ifd0)
        fh.write(struct.pack("<HHH", 8, 8, 8) + tdata + ifd1 + jpeg)


def _write_vector_svg(path):
    rings = []
    import math
    for r, n, op in ((300, 14, 0.55), (215, 12, 0.8), (130, 9, 1.0)):
        for i in range(n):
            a = math.radians(i * 360 / n + (12 if n == 12 else 0))
            x, y = 800 + math.cos(a) * r * 0.55, 500 + math.sin(a) * r * 0.55
            rings.append(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{r * 0.5:.1f}" ry="{r * 0.17:.1f}" '
                         f'transform="rotate({math.degrees(a):.1f} {x:.1f} {y:.1f})" '
                         f'fill="url(#petal)" opacity="{op}"/>')
    with open(path, "w") as fh:
        fh.write(f"""<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1000" viewBox="0 0 1600 1000">
  <defs>
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#1b1530"/><stop offset="1" stop-color="#6b3a5e"/>
    </linearGradient>
    <linearGradient id="petal" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#ffd36b"/><stop offset="1" stop-color="#c46a12"/>
    </linearGradient>
  </defs>
  <rect width="1600" height="1000" fill="url(#sky)"/>
  {''.join(rings)}
  <circle cx="800" cy="500" r="48" fill="#3a1d08"/>
  <text x="800" y="940" font-family="sans-serif" font-size="44" fill="#f3e6d0" text-anchor="middle">SVG — pure vector, sharp at any zoom</text>
</svg>""")


def _write_cairo(im, path, kind):
    """A vector page (PDF / Illustrator / EPS) with the photo placed on it,
    a frame and a caption drawn as real vector shapes and text."""
    import cairo
    w, h = 800, 520                          # points
    if kind == "eps":
        surf = cairo.PSSurface(path, w, h)
        surf.set_eps(True)
    else:
        surf = cairo.PDFSurface(path, w, h)
        surf.set_metadata(cairo.PDFMetadata.CREATOR, "Dahlia DevKit")
    cr = cairo.Context(surf)
    cr.set_source_rgb(0.08, 0.07, 0.1)
    cr.paint()
    rgba = im.convert("RGBA").resize((720, int(720 * im.height / im.width)))
    r, g, b, a = rgba.split()
    from PIL import Image as _I
    data = bytearray(_I.merge("RGBA", (b, g, r, a)).tobytes())
    img = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_ARGB32, rgba.width, rgba.height)
    scale = min(720 / rgba.width, 400 / rgba.height)
    cr.save()
    cr.translate(40, 30)
    cr.scale(scale, scale)
    cr.set_source_surface(img, 0, 0)
    cr.paint()
    cr.restore()
    cr.set_source_rgb(0.94, 0.69, 0.18)
    cr.set_line_width(4)
    cr.rectangle(40, 30, rgba.width * scale, rgba.height * scale)
    cr.stroke()
    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(26)
    label = {"ai": "Adobe Illustrator (.ai)", "eps": "Encapsulated PostScript (.eps)",
             "pdf": "PDF document — page 1"}[kind]
    ext = cr.text_extents(label)
    cr.move_to((w - ext.width) / 2, h - 40)
    cr.show_text(label)
    cr.show_page()
    if kind != "eps":                        # a second page, to show only page 1 is used
        cr.set_source_rgb(1, 1, 1)
        cr.paint()
        cr.show_page()
    surf.finish()


def make_format_samples(out, src=None, log=True):
    """Write FORMAT_SAMPLES into OUT. Returns the list of files written."""
    from PIL import Image, ImageEnhance
    os.makedirs(out, exist_ok=True)
    base = _sample_source(src)
    made = []

    def p(name):
        return os.path.join(out, name)

    def ffmpeg(name, *codec):
        tmp = p(".ffmpeg-src.png")
        base.save(tmp)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, *codec, p(name)], check=True)
        os.remove(tmp)

    frames = []                              # a slow push-in for the animations
    for i in range(16):
        k = 1 + i * 0.012
        w, h = base.size
        cw, ch = int(w / k), int(h / k)
        f = base.crop(((w - cw) // 2, (h - ch) // 2, (w + cw) // 2, (h + ch) // 2)).resize((800, int(800 * h / w)))
        frames.append(ImageEnhance.Brightness(f).enhance(0.85 + 0.15 * abs(8 - i) / 8))

    writers = {
        "photo.jpg": lambda: base.save(p("photo.jpg"), quality=92),
        "photo.png": lambda: base.save(p("photo.png")),
        "animated.gif": lambda: frames[0].save(p("animated.gif"), save_all=True,
                                              append_images=frames[1:], duration=90, loop=0),
        "animated.png": lambda: frames[0].save(p("animated.png"), save_all=True,
                                              append_images=frames[1:], duration=90, loop=0),
        "photo.webp": lambda: base.save(p("photo.webp"), quality=90),
        "animated.webp": lambda: frames[0].save(p("animated.webp"), save_all=True,
                                               append_images=frames[1:], duration=90, loop=0),
        "vector.svg": lambda: _write_vector_svg(p("vector.svg")),
        "photo.avif": lambda: ffmpeg("photo.avif", "-c:v", "libaom-av1", "-still-picture", "1",
                                     "-crf", "30", "-pix_fmt", "yuv420p"),
        "photo.jxl": lambda: ffmpeg("photo.jxl", "-c:v", "libjxl", "-distance", "1"),
        "photo.psd": lambda: format_writers.write_psd(base, p("photo.psd")),
        "photo-16bit.psd": lambda: format_writers.write_psd(base, p("photo-16bit.psd"), depth=16),
        "large.psb": lambda: format_writers.write_psd(base, p("large.psb"), version=2),
        "print-cmyk.psd": lambda: format_writers.write_psd(base, p("print-cmyk.psd"), mode="CMYK"),
        "layers-only.psd": lambda: format_writers.write_psd(
            base, p("layers-only.psd"), real_merged=False, layers=_sample_layers(base)[::-1]),
        "painting.xcf": lambda: format_writers.write_xcf(base.size, _sample_layers(base),
                                                        p("painting.xcf")),
        "painting.kra": lambda: format_writers.write_kra(base, p("painting.kra")),
        "painting.ora": lambda: format_writers.write_ora(
            base.size, [dict(d, opacity=d.get("opacity", 255) / 255) for d in _sample_layers(base)],
            p("painting.ora")),
        "drawing.emf": lambda: _write_emf(p("drawing.emf")),
        "artwork.ai": lambda: _write_cairo(base, p("artwork.ai"), "ai"),
        "artwork.eps": lambda: _write_cairo(base, p("artwork.eps"), "eps"),
        "document.pdf": lambda: _write_cairo(base, p("document.pdf"), "pdf"),
        "camera.dng": lambda: _write_dng(base, p("camera.dng")),
        "photo.tiff": lambda: base.save(p("photo.tiff"), compression="tiff_lzw"),
        "photo.bmp": lambda: base.save(p("photo.bmp")),
        "icon.ico": lambda: base.save(p("icon.ico"), sizes=[(256, 256), (48, 48)]),
        "photo.tga": lambda: base.save(p("photo.tga")),
        "photo.jp2": lambda: base.save(p("photo.jp2"), quality_mode="dB", quality_layers=[40]),
        "photo.qoi": lambda: ffmpeg("photo.qoi"),
        "texture.dds": lambda: base.convert("RGBA").resize((1024, 640)).save(p("texture.dds")),
        # EXR holds linear light: undo the screen gamma first, as a real render would
        "photo.exr": lambda: ffmpeg("photo.exr", "-vf",
                                    "format=gbrpf32le,zscale=tin=iec61966-2-1:t=linear:npl=100",
                                    "-pix_fmt", "gbrpf32le"),
        "photo.hdr": lambda: ffmpeg("photo.hdr"),
        "photo.pcx": lambda: base.save(p("photo.pcx")),
        "photo.sgi": lambda: base.save(p("photo.sgi")),
        "photo.ppm": lambda: base.save(p("photo.ppm")),
        "mono.xbm": lambda: base.convert("L").resize((640, 400)).point(lambda v: 255 if v > 110 else 0).convert("1").save(p("mono.xbm")),
    }
    for name, desc, _anim in FORMAT_SAMPLES:
        try:
            writers[name]()
            made.append(name)
        except Exception as e:  # noqa: BLE001
            if log:
                say(f"couldn't make {name} ({desc}): {e}", False)
    if log:
        say(f"Made {len(made)} format samples in {out}", True)
    return [p(n) for n in made]


def cmd_formats(args):
    src = None
    if "--from" in args:
        i = args.index("--from")
        src = os.path.abspath(args[i + 1])
        args = args[:i] + args[i + 2:]
    out = os.path.abspath(args[0]) if args else os.path.join(ROOT, "test-formats")
    make_format_samples(out, src)
    return 0


# --------------------------------------------------------------------- topbar

def cmd_topbar(args):
    """Run a nested GNOME Shell in a window, with a throwaway home folder that
    has Dahlia and its extension installed, plus a few pinned / recent images.
    Your real desktop, settings and extensions are not touched.

    With --shot OUT.png it runs off-screen instead: it clicks the dahlia, saves
    a picture of the open menu and checks the extension loaded without errors."""
    shot = None
    if "--shot" in args:
        i = args.index("--shot")
        shot = os.path.abspath(args[i + 1]) if i + 1 < len(args) else os.path.join(ROOT, "topbar.png")
    for tool in ("gnome-shell", "dbus-run-session"):
        if not shutil.which(tool):
            raise SystemExit(f"{tool} is required")
    home = tempfile.mkdtemp(prefix="dahlia-topbar-")
    runtime = tempfile.mkdtemp(prefix="dtb-", dir="/tmp")   # Wayland socket paths must be short
    os.chmod(runtime, 0o700)
    gallery = os.path.join(home, "gallery")
    with open(os.devnull, "w") as quiet:
        old, sys.stdout = sys.stdout, quiet
        try:
            cmd_gallery([gallery])
        finally:
            sys.stdout = old
    names = sorted(f for f in os.listdir(gallery)
                   if f.endswith((".png", ".jpg")) and not f.startswith("."))
    state = os.path.join(home, ".local", "state", "dahlia")
    os.makedirs(state)
    now = time.time()
    with open(os.path.join(state, "pins.json"), "w") as fh:
        json.dump({"images": {os.path.join(gallery, n): {"pinned_at": now - i}
                              for i, n in enumerate(names[:8])}}, fh)
    with open(os.path.join(state, "recent.json"), "w") as fh:
        json.dump({"images": {os.path.join(gallery, n): {"count": 20 - i, "last": now}
                              for i, n in enumerate(names[8:])}}, fh)
    # As if Dahlia had the first starred image open (this process stands in
    # for it, so the menu's "is Dahlia running?" check passes).
    os.makedirs(os.path.join(state, "open"))
    with open(os.path.join(state, "open", f"{os.getpid()}.json"), "w") as fh:
        json.dump({"pid": os.getpid(), "active": os.path.join(gallery, names[0]),
                   "open": [os.path.join(gallery, names[0])], "time": now}, fh)
    env = {"PATH": os.environ.get("PATH", ""), "HOME": home, "XDG_RUNTIME_DIR": runtime,
           "DISPLAY": os.environ.get("DISPLAY", ":0"), "LANG": os.environ.get("LANG", "C.UTF-8")}
    if shot is None:
        script = (f'cd "{ROOT}" && ./install.sh >/dev/null && '
                  'exec gnome-shell --nested --wayland --no-x11')
        say("Starting a nested GNOME Shell: the dahlia is next to Activities. Close the window to stop.")
        try:
            subprocess.run(["dbus-run-session", "--", "bash", "-c", script], env=env)
        finally:
            shutil.rmtree(home, ignore_errors=True)
            shutil.rmtree(runtime, ignore_errors=True)
        return 0

    # Off-screen: Xvfb, nested shell, click the dahlia, capture the screen.
    display = f":{150 + os.getpid() % 50}"
    xvfb = subprocess.Popen(["Xvfb", display, "-screen", "0", "1600x900x24", "-nolisten", "tcp"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    env["DISPLAY"] = display
    xwd = os.path.join(home, "screen.xwd")
    script = f"""
cd "{ROOT}" && ./install.sh >/dev/null 2>&1
gnome-shell --nested --wayland --no-x11 > "{home}/shell.log" 2>&1 &
pid=$!
for i in $(seq 1 60); do gdbus introspect --session --dest org.gnome.Shell \
    --object-path /org/gnome/Shell >/dev/null 2>&1 && break; sleep 0.5; done
sleep 4
gnome-extensions info {read_const("EXTENSION_UUID")} > "{home}/info.txt" 2>&1
# A real Dahlia with the third starred image, standing in for an older copy
# that doesn't say what it has open: the menu must find it by its window.
WAYLAND_DISPLAY=$(basename $(ls -d "$XDG_RUNTIME_DIR"/wayland-? | head -1)) GDK_BACKEND=wayland \
    "$HOME/.local/bin/dahlia" "{os.path.join(gallery, names[2])}" > "{home}/dahlia.log" 2>&1 &
for i in $(seq 1 40); do ls "{state}"/open/*.json 2>/dev/null | grep -v "/{os.getpid()}.json" \
    | grep -q . && break; sleep 0.25; done
sleep 1
find "{state}/open" -name '*.json' ! -name '{os.getpid()}.json' -delete
w=$(xdotool search --onlyvisible --name gnome-shell | tail -1)
xdotool windowfocus --sync "$w"
# the nested window is drawn at 3/4 scale: shell (93, 16) is window (124, 21)
xdotool mousemove --window "$w" 300 300; sleep 0.5
xdotool mousemove --window "$w" 124 21; sleep 0.8
xdotool click 1; sleep 1.5
xwd -root -silent > "{xwd}"
kill $pid
"""
    try:
        subprocess.run(["dbus-run-session", "--", "bash", "-c", script], env=env, timeout=120,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        import struct
        from PIL import Image
        with open(xwd, "rb") as fh:
            raw = fh.read()
        hd = struct.unpack(">25I", raw[:100])
        w, h, bpl, ncolors = hd[4], hd[5], hd[12], hd[19]
        off = hd[0] + ncolors * 12
        im = Image.frombuffer("RGBX", (w, h), raw[off:off + bpl * h], "raw", "BGRX", bpl, 1)
        im.convert("RGB").crop((0, 0, 600, 600)).save(shot)
        with open(os.path.join(home, "info.txt")) as fh:
            state = next((ln.split(":", 1)[1].strip() for ln in fh if "State:" in ln), "unknown")
        with open(os.path.join(home, "shell.log"), errors="replace") as fh:
            errors = [ln.rstrip() for ln in fh if "JS ERROR" in ln or "dahlia" in ln.lower()]
        say(f"extension state: {state}", state == "ACTIVE")
        say("no JavaScript errors" if not errors else "\n   ".join(["errors:"] + errors[:10]),
            not errors)
        say(f"menu screenshot: {shot}", True)
        return 0 if state == "ACTIVE" and not errors else 1
    finally:
        xvfb.terminate()
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(runtime, ignore_errors=True)


# ------------------------------------------------------------------- fluidity

def _xwd_png(xwd, png, crop=None):
    from PIL import Image
    with open(xwd, "rb") as fh:
        raw = fh.read()
    hd = struct.unpack(">25I", raw[:100])
    w, h, bpl, ncolors = hd[4], hd[5], hd[12], hd[19]
    off = hd[0] + ncolors * 12
    im = Image.frombuffer("RGBX", (w, h), raw[off:off + bpl * h], "raw", "BGRX", bpl, 1).convert("RGB")
    if crop:
        im = im.crop(crop)
    im.save(png)
    return im


def fluidity_in_shell(out_dir, model="midnight-water", fps=30, detail="standard", seconds=6,
                      extra=None, paused_model="molten-lava"):
    """Run a nested GNOME Shell off-screen with Fluidity on, in a throwaway
    home. Returns a dict: state, errors, cpu (percent of one core, with
    Fluidity on and off), and two frames a second apart (PNG paths)."""
    os.makedirs(out_dir, exist_ok=True)
    home = tempfile.mkdtemp(prefix="dahlia-fluidity-")
    runtime = tempfile.mkdtemp(prefix="dfl-", dir="/tmp")
    os.chmod(runtime, 0o700)
    config = os.path.join(home, ".config", "dahlia")
    os.makedirs(config)
    settings = {"fluidity_enabled": True, "fluidity_model": model, "fluidity_fps": fps,
                "fluidity_detail": detail}
    settings.update(extra or {})
    with open(os.path.join(config, "settings.json"), "w") as fh:
        json.dump(settings, fh)
    display = f":{150 + os.getpid() % 50}"
    xvfb = subprocess.Popen(["Xvfb", display, "-screen", "0", "1600x900x24", "-nolisten", "tcp"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    env = {"PATH": os.environ.get("PATH", ""), "HOME": home, "XDG_RUNTIME_DIR": runtime,
           "DISPLAY": display, "LANG": os.environ.get("LANG", "C.UTF-8")}
    uuid = read_const("EXTENSION_UUID")
    script = f"""
cd "{ROOT}" && ./install.sh >/dev/null 2>&1
gnome-shell --nested --wayland --no-x11 > "{home}/shell.log" 2>&1 &
pid=$!
for i in $(seq 1 60); do gdbus introspect --session --dest org.gnome.Shell \
    --object-path /org/gnome/Shell >/dev/null 2>&1 && break; sleep 0.5; done
sleep 3
gnome-extensions info {uuid} > "{home}/info.txt" 2>&1
w=$(xdotool search --onlyvisible --name gnome-shell | tail -1)
xdotool windowfocus --sync "$w"; xdotool mousemove --window "$w" 600 400
xdotool key Escape; sleep 2                     # leave the overview it starts in
cpu() {{ awk '{{print $14+$15}}' /proc/$pid/stat; }}
a=$(cpu); sleep {seconds}; b=$(cpu)
echo "on $a $b" > "{home}/cpu.txt"
xwd -root -silent > "{home}/a.xwd"; sleep 1; xwd -root -silent > "{home}/b.xwd"
# a maximised window over the whole desktop: Fluidity should stand still
WAYLAND_DISPLAY=$(basename $(ls -d "$XDG_RUNTIME_DIR"/wayland-? | head -1)) GDK_BACKEND=wayland \
    DAHLIA_APP_ID_SUFFIX=.FluidityTest "$HOME/.local/bin/dahlia" "{ROOT}/screens/1.jpg" \
    > "{home}/dahlia.log" 2>&1 &
viewer=$!
sleep 5; a=$(cpu); sleep {seconds}; b=$(cpu)
echo "covered $a $b" >> "{home}/cpu.txt"
kill $viewer; sleep 2
python3 -c "import json,sys; p='{config}/settings.json'; d=json.load(open(p)); d['fluidity_enabled']=False; json.dump(d,open(p,'w'))"
sleep 2; a=$(cpu); sleep {seconds}; b=$(cpu)
echo "off $a $b" >> "{home}/cpu.txt"
xwd -root -silent > "{home}/c.xwd"
# switched on while it can't move (Reduce Animation), with a scene the shell
# hasn't drawn yet: it still shows the scene, standing still, not black
gsettings set org.gnome.desktop.interface enable-animations false
python3 -c "import json,sys; p='{config}/settings.json'; d=json.load(open(p)); d['fluidity_enabled']=True; d['fluidity_model']='{paused_model}'; json.dump(d,open(p,'w'))"
sleep 3
xwd -root -silent > "{home}/d.xwd"
kill $pid
"""
    result = {}
    try:
        subprocess.run(["dbus-run-session", "--", "bash", "-c", script], env=env, timeout=180,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        hz = os.sysconf("SC_CLK_TCK")
        cpu = {}
        with open(os.path.join(home, "cpu.txt")) as fh:
            for line in fh:
                kind, a, b = line.split()
                cpu[kind] = round((int(b) - int(a)) / hz / seconds * 100, 1)
        result["cpu"] = cpu
        frames = []
        for name in ("a", "b", "c", "d"):
            png = os.path.join(out_dir, f"{model}-{name}.png")
            _xwd_png(os.path.join(home, f"{name}.xwd"), png)
            frames.append(png)
        result["frames"] = frames
        with open(os.path.join(home, "info.txt")) as fh:
            result["state"] = next((ln.split(":", 1)[1].strip() for ln in fh if "State:" in ln),
                                   "unknown")
        with open(os.path.join(home, "shell.log"), errors="replace") as fh:
            result["errors"] = [ln.rstrip() for ln in fh
                                if "JS ERROR" in ln or "Fluidity" in ln or "GLSL" in ln
                                or "shader" in ln.lower() or "dahlia" in ln.lower()]
        return result
    finally:
        xvfb.terminate()
        for line in open("/proc/mounts").read().splitlines():
            target = line.split()[1]
            if target.startswith(runtime):
                subprocess.run(["fusermount", "-u", target], capture_output=True)
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(runtime, ignore_errors=True)


_SCENES_SCRIPT = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import gi
gi.require_version('Gtk', '4.0'); gi.require_version('Gdk', '4.0'); gi.require_version('Gsk', '4.0')
from gi.repository import Gtk, Gsk, Gdk
Gtk.init()
from PIL import Image, ImageChops, ImageDraw, ImageStat
from dahlia import fluidity
out, sheet_path, image, cols, ids = sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), sys.argv[6:]
r = Gsk.GLRenderer.new(); r.realize_for_display(Gdk.Display.get_default())
W, H = 640, 360
TW = (4 * 480 + 3 * 6 - (cols - 1) * 6) // cols   # sheets are as wide as four 480 tiles
TH = TW * 9 // 16
report = {}
tiles = []
for mid in ids:
    if mid.startswith('picture:'):            # a picture motion: swirl, ripple or sway
        motion = mid[8:]
        m = fluidity.wallpaper_model(motion)
        m.update(id='picture-' + motion, image=image or m['image'],
                 name='Your wallpaper: Swirl' if motion == 'swirl' else motion.title())
        mid = m['id']
    else:
        m = fluidity.find_model(mid)
    frames = []
    for ph in (0.0, 0.25, 0.5, 0.9999995):
        path = os.path.join(out, f"{mid}-{ph:.2f}.png")
        fluidity.render_frame(m, ph, W, H, r).save_to_png(path)
        frames.append(Image.open(path).convert('RGB'))
    seam = max(ImageStat.Stat(ImageChops.difference(frames[0], frames[3])).mean)
    move = max(ImageStat.Stat(ImageChops.difference(frames[0], frames[1])).mean)
    sheet = Image.new('RGB', (W * 2 + 8, H * 2 + 8), 'white')
    for i, f in enumerate(frames):
        sheet.paste(f, ((i % 2) * (W + 8), (i // 2) * (H + 8)))
    ImageDraw.Draw(sheet).text((8, 6), m['name'], fill=(255, 0, 128))
    sheet.save(os.path.join(out, f"{mid}-sheet.png"))
    report[mid] = {'seam': round(seam, 3), 'motion': round(move, 2)}
    if sheet_path != '-':
        big = os.path.join(out, f"{mid}-tile.png")
        fluidity.render_frame(m, 0.3, TW * 2, TH * 2, r).save_to_png(big)
        tiles.append((m['name'], Image.open(big).convert('RGB').resize((TW, TH), Image.LANCZOS)))
r.unrealize()
if tiles:
    from PIL import ImageFont
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * TW + (cols - 1) * 6, rows * TH + (rows - 1) * 6), (0, 0, 0))
    font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 17)
    for i, (name, tile) in enumerate(tiles):
        over = Image.new('RGBA', tile.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(over)
        w = d.textlength(name, font=font)
        d.rounded_rectangle((6, TH - 38, 20 + w, TH - 8), radius=7, fill=(0, 0, 0, 150))
        d.text((13, TH - 33), name, font=font, fill=(255, 255, 255, 255))
        tile = Image.alpha_composite(tile.convert('RGBA'), over).convert('RGB')
        sheet.paste(tile, ((i % cols) * (TW + 6), (i // cols) * (TH + 6)))
    sheet.save(sheet_path, quality=88)
print(json.dumps(report))
"""


def cmd_scenes(args):
    """devkit.py scenes [SCENE…] [--out DIR] [--sheet FILE.jpg] [--cols N] [--image PICTURE]:
    render Fluidity scenes off-screen at four points of their loop; report how
    seamless the loop is and how much moves, and save a contact sheet of each
    (default: every scene). --sheet also makes one labelled sheet of them all,
    as in the README, N tiles across (default 4); picture:swirl / picture:ripple /
    picture:sway move --image (default: your wallpaper)."""
    from dahlia import fluidity

    def option(name, default):
        nonlocal args
        if name in args:
            i = args.index(name)
            value = os.path.abspath(args[i + 1])
            args = args[:i] + args[i + 2:]
            return value
        return default

    out = option("--out", os.path.join(ROOT, "fluidity-shots"))
    sheet = option("--sheet", "-")
    image = option("--image", "")
    cols = "4"
    if "--cols" in args:
        i = args.index("--cols")
        cols = str(max(1, int(args[i + 1])))
        args = args[:i] + args[i + 2:]
    os.makedirs(out, exist_ok=True)
    ids = args or [m["id"] for m in fluidity.models()[0]]
    display = f":{100 + os.getpid() % 10}"
    xvfb = subprocess.Popen(["Xvfb", display, "-screen", "0", "800x600x24", "-nolisten", "tcp"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    try:
        done = subprocess.run([sys.executable, "-c", _SCENES_SCRIPT, ROOT, out, sheet, image, cols, *ids],
                              env=dict(os.environ, DISPLAY=display, GDK_BACKEND="x11",
                                       GTK_A11Y="none"), capture_output=True, text=True)
    finally:
        xvfb.terminate()
    try:
        report = json.loads(done.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        print(done.stderr[-3000:])
        return 1
    for mid, r in report.items():
        say(f"{mid}: loop seam {r['seam']:.3f}, motion {r['motion']:.2f}",
            r["seam"] < 0.5 and r["motion"] > 0.3)
    say(f"frames and sheets: {out}" + (f"; contact sheet: {sheet}" if sheet != "-" else ""), True)
    return 0


def cmd_fluidity(args):
    """devkit.py fluidity [MODEL] [--fps N] [--light]: run Fluidity in an
    off-screen GNOME Shell; save two frames, report errors and CPU use."""
    from PIL import ImageChops, ImageStat
    fps = int(args[args.index("--fps") + 1]) if "--fps" in args else 30
    detail = "light" if "--light" in args else "standard"
    names = [a for i, a in enumerate(args) if not a.startswith("--")
             and (i == 0 or args[i - 1] != "--fps")]
    model = names[0] if names else "midnight-water"
    out = os.path.join(ROOT, "fluidity-shots")
    r = fluidity_in_shell(out, model, fps, detail)
    from PIL import Image
    a, b, c = (Image.open(f) for f in r["frames"][:3])
    moved = max(ImageStat.Stat(ImageChops.difference(a, b)).mean)
    say(f"extension: {r['state']}", r["state"] == "ACTIVE")
    say("no errors" if not r["errors"] else "\n   ".join(["log:"] + r["errors"][:12]),
        not r["errors"])
    say(f"the desktop moves (frame difference {moved:.2f})", moved > 0.05)
    say(f"GNOME Shell CPU, software rendering: {r['cpu'].get('on')}% with Fluidity at {fps} fps, "
        f"{r['cpu'].get('covered')}% under a maximised window, {r['cpu'].get('off')}% off", True)
    say(f"frames: {out}", True)
    return 0


# -------------------------------------------------------------------- screens

def cmd_screens(args):
    """Screenshots for the README. The images are copied to a temporary folder
    as 1.jpg, 2.jpg … so no real folder or file name can appear in them."""
    from PIL import Image
    start, all_controls = 1, False
    if "--start" in args:
        i = args.index("--start")
        start = int(args[i + 1])
        args = args[:i] + args[i + 2:]
    if "--controls" in args:
        i = args.index("--controls")
        all_controls = args[i + 1] == "all"
        args = args[:i] + args[i + 2:]
    images = [os.path.abspath(a) for a in args if not a.startswith("--")]
    if not images:
        print("usage: devkit.py screens IMAGE [IMAGE …] [--start N] [--controls all]\n"
              "       writes screens/N.jpg, N+1.jpg …; the first (or, with --controls all,\n"
              "       every) screenshot shows the controls, so the title shows e.g. 12.psd")
        return 2
    out_dir = os.path.join(ROOT, "screens")
    os.makedirs(out_dir, exist_ok=True)
    work = tempfile.mkdtemp(prefix="dahlia-screens-")
    for i, src in enumerate(images, start):
        ext = os.path.splitext(src)[1].lower() or ".jpg"
        shutil.copyfile(src, os.path.join(work, f"{i}{ext}"))
    names = sorted(os.listdir(work), key=lambda n: int(n.split(".")[0]))
    # controls in every shot: keep them up long enough for slow formats to render
    settings = {"hide_after_seconds": 10 if all_controls else 1, "remember_recent": False}
    with Headless(os.path.join(work, names[0]), size=(1920, 1080), settings=settings) as h:
        for i, name in enumerate(names, start):
            k = i - start                       # position in the folder
            if k:
                h.key("Right")
                h.wait_for(lambda s, k=k: s["index"] == k and s["loaded"] == s["path"], 30)
            if k == 0 or all_controls:          # show the controls (and so the file name)
                for _ in range(10):
                    h.mouse("mousemove", "--window", h.window, "900", "520",
                            "mousemove", "--window", h.window, "960", "560")
                    try:
                        h.wait_for(lambda s: s["bar_visible"] and s["top_visible"], 1)
                        break
                    except TimeoutError:
                        continue
                time.sleep(0.5)
            else:
                h.wait_for(lambda s: not s["bar_visible"], 5)
                time.sleep(0.4)
            png = os.path.join(h.tmp, f"{i}.png")
            h.screenshot(png)
            dest = os.path.join(out_dir, f"{i}.jpg")
            Image.open(png).convert("RGB").save(dest, quality=86, optimize=True, progressive=True)
            say(f"screens/{i}.jpg", True)
    shutil.rmtree(work, ignore_errors=True)
    return 0


# ----------------------------------------------------------------------- test

def _check_own_readers(check, out):
    """Dahlia's own readers (Photoshop, GIMP, embedded previews, LibreOffice)
    against files whose content is known."""
    import base64
    import gzip
    import io

    from PIL import Image, ImageChops, ImageStat

    from dahlia import loader
    os.makedirs(out, exist_ok=True)
    base = _sample_source(None).resize((400, 250))
    layered = _sample_layers(base)                    # top first
    expected = base.convert("RGBA")                   # what the layered files should look like
    band = layered[1]
    tinted = band["im"].copy()
    tinted.putalpha(128)
    expected.alpha_composite(tinted, (band["x"], band["y"]))

    def shown(path):
        img = loader.load_image(path)
        if img.error:
            return None, img
        pb = img.pixbuf
        mode = "RGBA" if pb.get_has_alpha() else "RGB"
        return Image.frombytes(mode, (pb.get_width(), pb.get_height()), pb.get_pixels(),
                               "raw", mode, pb.get_rowstride()).convert("RGB"), img

    def differs(path, ref, limit):
        im, img = shown(path)
        if im is None:
            return f"{os.path.basename(path)}: {img.error}"
        if im.size != ref.size:
            return f"{os.path.basename(path)}: {im.size} instead of {ref.size}"
        d = max(ImageStat.Stat(ImageChops.difference(im, ref.convert("RGB"))).mean)
        return f"{os.path.basename(path)}: differs by {d:.1f}" if d > limit else None

    psd_cases = {
        "rgb-8bit.psd": dict(), "rgb-uncompressed.psd": dict(rle=False),
        "rgb-16bit.psd": dict(depth=16), "rgb-32bit.psd": dict(depth=32),
        "large.psb": dict(version=2), "large-16bit.psb": dict(version=2, depth=16),
        "lab.psd": dict(mode="LAB"), "transparent.psd": dict(alpha=True, layers=layered[2:]),
    }
    bad = []
    for name, kw in psd_cases.items():
        format_writers.write_psd(base, os.path.join(out, name), **kw)
        bad.append(differs(os.path.join(out, name), base, 1.5))
    format_writers.write_psd(base, os.path.join(out, "cmyk.psd"), mode="CMYK")
    bad.append(differs(os.path.join(out, "cmyk.psd"), base, 6))
    format_writers.write_psd(base, os.path.join(out, "grey-16bit.psd"), mode="L", depth=16)
    bad.append(differs(os.path.join(out, "grey-16bit.psd"), base.convert("L"), 1.5))
    bad = [b for b in bad if b]
    check("Photoshop: 8/16/32-bit, PSB, CMYK, Lab, greyscale and transparent files all match "
          "the original", not bad, "\n".join(bad))

    bad = []
    format_writers.write_psd(base, os.path.join(out, "layers.psd"), real_merged=False,
                             layers=layered[::-1])
    format_writers.write_psd(base, os.path.join(out, "layers-16bit.psb"), version=2, depth=16,
                             real_merged=False, layers_in_block=True, layers=layered[::-1])
    for name in ("layers.psd", "layers-16bit.psb"):
        bad.append(differs(os.path.join(out, name), expected, 1.5))
    format_writers.write_psd(base, os.path.join(out, "preview-only.psd"), real_merged=False,
                             thumbnail=True)
    im, img = shown(os.path.join(out, "preview-only.psd"))
    if im is None or "preview" not in img.format_description:
        bad.append(f"preview-only.psd: {img.error or img.format_description}")
    bad = [b for b in bad if b]
    check("Photoshop saved without Maximize Compatibility: the layers are combined (hidden "
          "layer left out, opacity kept), or the stored preview is shown", not bad, "\n".join(bad))

    bad = []
    format_writers.write_xcf(base.size, layered, os.path.join(out, "gimp.xcf"))
    format_writers.write_xcf(base.size, layered, os.path.join(out, "gimp-plain.xcf"), rle=False)
    with open(os.path.join(out, "gimp.xcf"), "rb") as src:
        data = src.read()
    with open(os.path.join(out, "gimp.xcf.gz"), "wb") as fh:
        fh.write(gzip.compress(data))
    for name in ("gimp.xcf", "gimp-plain.xcf", "gimp.xcf.gz"):
        bad.append(differs(os.path.join(out, name), expected, 1.5))
    bad = [b for b in bad if b]
    check("GIMP XCF (also .xcf.gz): layers combined with offsets, opacity and hidden layers",
          not bad, "\n".join(bad))

    bad = []
    format_writers.write_kra(base, os.path.join(out, "art.kra"))
    bad.append(differs(os.path.join(out, "art.kra"), base, 0.5))
    format_writers.write_ora(base.size, [dict(d, opacity=d.get("opacity", 255) / 255)
                                         for d in layered], os.path.join(out, "art.ora"))
    bad.append(differs(os.path.join(out, "art.ora"), expected, 1.5))
    bad = [b for b in bad if b]
    check("Krita shows its full merged image; OpenRaster combines its layers",
          not bad, "\n".join(bad))

    # Apps that keep a picture inside an otherwise unreadable file. These files
    # are stand-ins (junk around real PNG / JPEG / base64 data), not real ones.
    def png(im):
        b = io.BytesIO()
        im.save(b, "PNG")
        return b.getvalue()

    def jpeg(im):
        b = io.BytesIO()
        im.save(b, "JPEG")
        return b.getvalue()

    small = base.resize((64, 40))
    junk = bytes(range(256)) * 20
    stand_ins = {
        "art.afdesign": junk + png(small) + junk + png(base) + junk,
        "art.clip": b"CSFCHUNK" + junk + png(base) + junk,
        "art.indd": junk + b"<xmpGImg:image>" + base64.encodebytes(jpeg(base))
        .replace(b"\n", b"&#xA;") + b"</xmpGImg:image>" + junk,
        "art.pdn": b"PDN3\x00\x10\x00<pdnImage><custom><thumb png=\""
        + base64.b64encode(png(base)) + b"\" /></custom></pdnImage>" + junk,
    }
    bad = []
    for name, data in stand_ins.items():
        with open(os.path.join(out, name), "wb") as fh:
            fh.write(data)
        bad.append(differs(os.path.join(out, name), base, 3))
    bad = [b for b in bad if b]
    check("the picture saved inside Affinity, Clip Studio, InDesign and Paint.NET files is "
          "found (the largest one)", not bad, "\n".join(bad))

    if shutil.which("soffice"):
        emf = os.path.join(out, "drawing.emf")
        _write_emf(emf)
        t0 = time.time()
        first = loader.load_image(emf, svg_edge=800)
        t1 = time.time()
        again = loader.load_image(emf, svg_edge=800)
        t2 = time.time()
        check("EMF opens through LibreOffice, and is quick the second time (cached)",
              not first.error and first.decoder == "LibreOffice" and not again.error
              and t2 - t1 < 1.5, f"{first.error} {t1 - t0:.1f}s then {t2 - t1:.1f}s")


def _check_image_menu(check, image):
    """The right-click menu, Rename, Convert To, Properties and About, on a
    copy of IMAGE in a folder of its own."""
    folder = tempfile.mkdtemp(prefix="dahlia-menu-")
    src = os.path.join(folder, "photo.png")
    shutil.copyfile(image, src)
    with Headless(src) as h:
        h.mouse("mousemove", "--window", h.window, "600", "260")
        time.sleep(0.3)
        h.mouse("click", "3")
        s = h.wait_for(lambda s: s["menu_open"], 3, "right-click menu")
        menus = h.popups()
        check("right-click opens the image's menu", bool(menus), str(menus))
        # Convert To (below the row of buttons, Open With… and Copy Path…);
        # its submenu opens beside it
        mx, my, mw, mh = menus[-1]
        h.glide(mx + 100, my + 291)
        time.sleep(0.9)
        subs = [m for m in h.popups() if m[0] > mx + mw / 2]
        if subs:
            sx, sy, _sw, _sh = subs[-1]
            h.glide(sx + 100, sy + 50, start=(mx + 100, my + 291))
            time.sleep(0.4)
            h.mouse("click", "1")
        converted = os.path.join(folder, "photo.jpg")
        for _ in range(40):
            if os.path.exists(converted):
                break
            time.sleep(0.1)
        check("Convert To ▸ JPEG saves a JPEG copy next to the original",
              os.path.exists(converted) and os.path.getsize(converted) > 1000,
              f"submenus: {subs} files: {os.listdir(folder)}")

        h.key("s")
        h.wait_for(lambda s: s["pinned"], 3, "star")
        h.key("F2")
        time.sleep(1)
        out = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", "^Rename$"],
                             env=h.env, capture_output=True, text=True).stdout.split()
        if out:
            subprocess.run(["xdotool", "windowfocus", "--sync", out[-1]], env=h.env,
                           capture_output=True)
            subprocess.run(["xdotool", "key", "ctrl+a"], env=h.env)
            subprocess.run(["xdotool", "type", "--delay", "20", "renamed photo.png"], env=h.env)
            subprocess.run(["xdotool", "key", "Return"], env=h.env)
        renamed = os.path.join(folder, "renamed photo.png")
        s = h.wait_for(lambda s: s["path"] == renamed, 5, "rename")
        subprocess.run(["xdotool", "windowfocus", "--sync", h.window], env=h.env,
                       capture_output=True)
        check("F2 renames the image; it stays starred and on screen",
              os.path.exists(renamed) and not os.path.exists(src) and s["pinned"]
              and s["loaded"] == renamed, str(s))

        h.key("ctrl+i")
        time.sleep(1.2)
        shot = os.path.join(folder, "shot.png")
        h.screenshot(shot)
        check("Ctrl+I opens Properties", os.path.exists(shot[:-4] + "-dialog0.png"))
        h.close_window("Properties")

        app_id = APP_ID + h.env["DAHLIA_APP_ID_SUFFIX"]
        subprocess.run(["gapplication", "action", app_id, "about"], env=h.env, capture_output=True)
        s = h.wait_for(lambda s: s["settings_open"], 5, "Help ▸ About")
        check("Help ▸ About opens Settings ▸ About", True)
        h.close_window("Settings")

        # Right-click ▸ Animate on the Desktop: the picture becomes a Fluidity scene
        h.mouse("mousemove", "--window", h.window, "600", "260")
        time.sleep(0.3)
        h.mouse("click", "3")
        h.wait_for(lambda s: s["menu_open"], 3, "right-click menu")
        mx, my, _mw, _mh = h.popups()[-1]
        h.glide(mx + 100, my + 433)                      # Animate on the Desktop
        time.sleep(0.3)
        h.mouse("click", "1")
        s = h.wait_for(lambda s: s["settings_open"], 5, "Settings ▸ Fluidity")
        models = os.path.join(h.tmp, "data", "dahlia", "fluidity")
        made = os.listdir(models) if os.path.isdir(models) else []
        with open(os.path.join(h.config_home, "dahlia", "settings.json")) as fh:
            stored = json.load(fh)
        check("Animate on the Desktop turns the picture into a Fluidity scene and switches it on",
              made == ["renamed-photo.fluidity"] and stored.get("fluidity_enabled") is True
              and stored.get("fluidity_model") == "renamed-photo", f"{made} {stored}")
        h.close_window("Settings")

        # A .fluidity file opened in Dahlia is added to your models
        shared = os.path.join(folder, "shared scene.fluidity")
        with open(shared, "w") as fh:
            json.dump({"fluidity": 1, "name": "Shared", "preset": "smoke",
                       "colors": ["#000000", "#111111", "#888888", "#ffffff"]}, fh)
        h.cli(shared)
        s = h.wait_for(lambda s: s["settings_open"], 5, "Settings for a .fluidity file")
        time.sleep(1)
        with open(os.path.join(h.config_home, "dahlia", "settings.json")) as fh:
            stored = json.load(fh)
        check("opening a .fluidity file adds it to your models and selects it",
              os.path.exists(os.path.join(models, "shared scene.fluidity"))
              and stored.get("fluidity_model") == "shared scene", str(stored.get("fluidity_model")))
        h.close_window("Settings")
    shutil.rmtree(folder, ignore_errors=True)


def _check_submenus(check, image):
    """With GNOME Shell as the window manager (menus behave as on the desktop):
    a submenu closes when the pointer moves off it, and the menu stays open."""
    if not shutil.which("gnome-shell"):
        say("skipped the submenu checks: they need gnome-shell", None)
        return
    with Headless(image, wm=True) as h:
        h.mouse("mousemove", "--window", h.window, "26", "18",
                "mousemove", "--window", h.window, "28", "20")
        time.sleep(0.4)
        h.mouse("click", "1")
        h.wait_for(lambda s: s["menu_open"], 3, "File menu")
        time.sleep(0.5)
        fx, fy, _fw, _fh = h.popups()[-1]
        recent, plain = (fx + 100, fy + 135), (fx + 100, fy + 206)   # Open Recent, Export As…
        h.glide(*recent)
        s = h.wait_for(lambda s: s["menus_open"] == 2, 3, "Open Recent submenu")
        h.glide(*plain, start=recent)
        time.sleep(0.8)
        s = h.state()
        check("a submenu closes when you move to another item; the menu stays open",
              s["menus_open"] == 1, str(s.get("menus_open")))
        h.glide(*recent, start=plain)
        h.wait_for(lambda s: s["menus_open"] == 2, 3, "Open Recent again")
        h.glide(fx + 700, fy + 400, start=recent)
        time.sleep(0.8)
        s = h.state()
        check("…and when you move off the menus altogether", s["menus_open"] == 1,
              str(s.get("menus_open")))
        h.mouse("key", "Escape")
        time.sleep(0.5)
        h.mouse("mousemove", "--window", h.window, "600", "300")
        time.sleep(0.2)
        h.mouse("click", "3")
        h.wait_for(lambda s: s["menu_open"], 3, "right-click menu")
        h.mouse("key", "Escape")
        time.sleep(0.6)
        s = h.state()
        check("Esc closes the right-click menu, not the window",
              not s["menu_open"] and h.app.poll() is None and s["windows"] == 1, str(s))


_RENDER_CHECK = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Gsk, Gdk
Gtk.init()
from PIL import Image, ImageChops, ImageStat
from dahlia import fluidity
r = Gsk.GLRenderer.new()
r.realize_for_display(Gdk.Display.get_default())
out = {}
models, _ = fluidity.models()
for motion in sorted(fluidity.IMAGE_PRESETS):
    m = fluidity.wallpaper_model(motion)
    m.update(id='picture-' + motion, image=sys.argv[2])
    models.append(m)
for m in models:
    frames = []
    for i, ph in enumerate((0.0, 0.25, 0.9999995)):
        path = os.path.join(sys.argv[3], f"{m['id']}-{i}.png")
        fluidity.render_frame(m, ph, 320, 180, r).save_to_png(path)
        frames.append(Image.open(path).convert('RGB'))
    pink = frames[0].getpixel((5, 5)) == (255, 105, 180)
    # every physics setting must change the picture: its lowest vs its highest
    dead = []
    for prm in fluidity.preset_info()[m['preset']]['params']:
        shots = []
        for v in (prm['min'], prm['max']):
            mm = dict(m)
            mm['physics'] = dict(fluidity.physics_values(m['preset'], m.get('physics')))
            mm['physics'][prm['id']] = v
            path = os.path.join(sys.argv[3], f"{m['id']}-{prm['id']}-{v}.png")
            fluidity.render_frame(mm, 0.3, 160, 90, r).save_to_png(path)
            shots.append(Image.open(path).convert('RGB'))
        if max(ImageStat.Stat(ImageChops.difference(*shots)).mean) < 0.05:
            dead.append(prm['id'])
    out[m['id']] = {
        'dead': dead,
        'spread': max(ImageStat.Stat(frames[0]).stddev),
        'motion': max(ImageStat.Stat(ImageChops.difference(frames[0], frames[1])).mean),
        'seam': max(ImageStat.Stat(ImageChops.difference(frames[0], frames[2])).mean),
        'failed': pink,
    }
r.unrealize()
print(json.dumps(out))
"""


def _check_fluidity(check, image):
    """Fluidity: models, safety, every shader (drawn by GTK's GL renderer in an
    off-screen display), and the real thing in an off-screen GNOME Shell."""
    from dahlia import fluidity
    models, problems = fluidity.models()
    presets = fluidity.presets()
    covered = {m["preset"] for m in models} | fluidity.IMAGE_PRESETS
    check(f"all {len(models)} built-in Fluidity models load, covering all {len(presets)} presets",
          not problems and covered == presets and len(models) >= 12,
          f"problems: {problems} missing: {presets - covered}")

    tmp = tempfile.mkdtemp(prefix="dahlia-fluidity-check-")
    bad_models = {
        "escape.fluidity": {"fluidity": 1, "preset": "../../../etc/passwd"},
        "code.fluidity": {"fluidity": 1, "preset": "water; void main(){}"},
        "notone.fluidity": {"preset": "water"},
        "colour.fluidity": {"fluidity": 1, "preset": "water", "colors": ["red", 1, 2, 3]},
    }
    rejected = []
    for name, data in bad_models.items():
        with open(os.path.join(tmp, name), "w") as fh:
            json.dump(data, fh)
        try:
            fluidity.load_model(os.path.join(tmp, name))
        except fluidity.ModelError:
            rejected.append(name)
    check("models can only pick Dahlia's own shaders: paths, code and bad values are refused",
          len(rejected) == len(bad_models), str(rejected))

    display = f":{120 + os.getpid() % 30}"
    xvfb = subprocess.Popen(["Xvfb", display, "-screen", "0", "800x600x24", "-nolisten", "tcp"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    try:
        done = subprocess.run([sys.executable, "-c", _RENDER_CHECK, ROOT, image, tmp],
                              env=dict(os.environ, DISPLAY=display, GDK_BACKEND="x11",
                                       GTK_A11Y="none"),
                              capture_output=True, text=True, timeout=300)
    finally:
        xvfb.terminate()
    try:
        stats = json.loads(done.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        stats = {}
    failed = [k for k, v in stats.items() if v["failed"] or v["spread"] < 2]
    still = [k for k, v in stats.items() if v["motion"] < 0.3]
    seams = [f"{k} ({v['seam']:.2f})" for k, v in stats.items() if v["seam"] > 0.5]
    check(f"every Fluidity scene draws ({len(stats)} of them, by GTK's GL renderer)",
          stats and not failed, f"{failed}\n{done.stderr[-800:]}")
    check("…moves", stats and not still, str(still))
    check("…and loops seamlessly: the end of a loop matches its start",
          stats and not seams, ", ".join(seams))
    dead = [f"{k}: {', '.join(v['dead'])}" for k, v in stats.items() if v.get("dead")]
    check("every physics setting of every motion changes what you see",
          stats and not dead, "\n".join(dead))
    shutil.rmtree(tmp, ignore_errors=True)

    if not shutil.which("gnome-shell"):
        say("skipped the desktop checks: they need gnome-shell", None)
        return
    r = fluidity_in_shell(tempfile.mkdtemp(prefix="dahlia-fluidity-shots-"), seconds=4)
    from PIL import Image, ImageChops, ImageStat
    a, b = (Image.open(f) for f in r["frames"][:2])
    moved = max(ImageStat.Stat(ImageChops.difference(a, b)).mean)
    cpu = r["cpu"]
    check("Fluidity runs on the desktop in GNOME Shell, without errors",
          r["state"] == "ACTIVE" and not r["errors"] and moved > 0.05,
          f"{r['state']} moved {moved:.2f}\n" + "\n".join(r["errors"][:8]))
    check("…stands still under a maximised window, and stops when switched off",
          cpu.get("covered", 999) < cpu.get("on", 0) * 0.3 and cpu.get("off", 999) < 5,
          str(cpu))
    # below the top bar: a scene that starts paused (molten lava, bright) is
    # shown standing still, not as a black desktop (the old fault: 0)
    d = Image.open(r["frames"][3]).crop((0, 60, a.width, a.height))
    bright = max(ImageStat.Stat(d).mean)
    check("…and when it starts paused, it shows the scene standing still, not a black desktop",
          bright > 8, f"brightness {bright:.1f}")
    shutil.rmtree(os.path.dirname(r["frames"][0]), ignore_errors=True)


def _check_studio(check):
    """Fluidity Studio: inspiration from pictures and GIFs, saving a scene and
    loading it back, opening the Studio, and exporting a loop."""
    from PIL import Image, ImageDraw, ImageFilter
    from dahlia import fluidity, inspiration
    tmp = tempfile.mkdtemp(prefix="dahlia-studio-")
    rng = __import__("random").Random(1)
    drops = [(rng.randint(0, 320), rng.randint(0, 200)) for _ in range(120)]
    frames = []
    for i in range(12):                                   # rain falling down the picture
        im = Image.new("RGB", (320, 200), (20, 60, 25))
        d = ImageDraw.Draw(im)
        for x, y in drops:
            yy = (y + i * 14) % 200
            d.line([(x, yy), (x + 2, yy + 10)], fill=(220, 230, 230), width=2)
        frames.append(im)
    rain = os.path.join(tmp, "rain.gif")
    frames[0].save(rain, save_all=True, append_images=frames[1:], duration=60, loop=0)
    sky = Image.new("RGB", (640, 200), (60, 120, 200))
    d = ImageDraw.Draw(sky)
    for _ in range(25):
        x, y = rng.randint(0, 640), rng.randint(10, 120)
        d.ellipse([x, y, x + 90, y + 40], fill=(250, 250, 250))
    clouds = os.path.join(tmp, "clouds.gif")
    shots = [sky.crop((i * 12, 0, i * 12 + 320, 200)) for i in range(16)]   # view pans right
    shots[0].save(clouds, save_all=True, append_images=shots[1:], duration=100, loop=0)
    a, b = inspiration.analyse(rain), inspiration.analyse(clouds)
    check("Studio inspiration: a GIF of falling rain is read as rain, falling",
          a["preset"] == "rain" and a["motion"]["dy"] > 0.2, str(a["motion"]))
    check("…a panning sky as clouds, with the wind the way they drift",
          b["preset"] == "clouds" and b["motion"]["dx"] < -0.1 and b["physics"]["wind"] < 0,
          f"{b['preset']} {b['motion']} {b['physics']}")
    art = Image.new("RGB", (400, 300), (248, 248, 246))     # line art on white
    d = ImageDraw.Draw(art)
    for k in range(6):
        d.line([(60 + k * 50, 40), (340 - k * 40, 260)], fill=(30, 30, 30), width=3)
    line_art = os.path.join(tmp, "lines.png")
    art.save(line_art)
    g = inspiration.analyse(line_art)
    check("…line art on a plain ground as geometry, with the lines' colour in the palette",
          g["preset"] in ("polyhedron", "pulsegrid", "sierpinski")
          and int(g["colors"][0][1:3], 16) < 120, f"{g['preset']} {g['colors']}")
    night = Image.new("RGB", (400, 250))                    # an aurora photo, roughly
    night.putdata([(2 + y // 25, 8 + y // 8, 12 + y // 14) for y in range(250) for _x in range(400)])
    d = ImageDraw.Draw(night)
    for k in range(40):
        x = 10 + k * 9
        top = 30 + int(25 * math.sin(k / 5))
        d.line([(x, top), (x + 4, top + 110)], fill=(40, 140 + k % 3 * 30, 70), width=6)
    night = night.filter(ImageFilter.GaussianBlur(3))
    d = ImageDraw.Draw(night)
    d.polygon([(0, 250), (0, 190), (120, 150), (250, 185), (400, 160), (400, 250)], fill=(8, 18, 22))
    aurora_pic = os.path.join(tmp, "aurora.png")
    night.save(aurora_pic)
    au = inspiration.analyse(aurora_pic)
    au_rgb = [tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in au["colors"]]
    check("…a dark sky glowing green as the northern lights, with a vivid green aurora",
          au["preset"] == "aurora" and au_rgb[2][1] > 200 and au_rgb[2][1] > au_rgb[2][0]
          and au_rgb[2][1] > au_rgb[2][2], f"{au['preset']} {au['colors']}")
    lumas = [sum(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in a["colors"]]
    check("…and the palette is four different colours, darkest first",
          len(set(a["colors"])) == 4 and lumas == sorted(lumas), str(a["colors"]))

    model = fluidity.find_model("summer-rain")
    model["physics"]["wind"] = -0.7
    model["name"] = "Round trip"
    path = os.path.join(tmp, "round-trip.fluidity")
    with open(path, "w") as fh:
        json.dump(fluidity.model_json(model), fh)
    back = fluidity.load_model(path)
    check("a scene saved by the Studio loads back the same, physics included",
          back["physics"] == {k: round(v, 3) for k, v in model["physics"].items()}
          and back["preset"] == "rain" and back["name"] == "Round trip", str(back["physics"]))

    gallery_image = os.path.join(tmp, "photo.png")
    _sample_source(None).resize((400, 250)).save(gallery_image)
    with Headless(gallery_image, gl=True) as h:
        h.cli("--studio", rain)
        time.sleep(4)
        shot = os.path.join(tmp, "shot.png")
        h.screenshot(shot)
        check("dahlia --studio GIF opens Fluidity Studio, inspired by the GIF",
              os.path.exists(shot[:-4] + "-window0.png"))
    export = os.path.join(tmp, "loop.webp")
    script = (
        "import sys, gi; sys.path.insert(0, sys.argv[1]); gi.require_version('Gtk', '4.0')\n"
        "from gi.repository import Gtk, GLib\n"
        "from dahlia.settings import Settings\n"
        "from dahlia.studio import StudioWindow\n"
        "app = Gtk.Application(application_id='dahlia.studio.check%d' % __import__('os').getpid())\n"
        "def go(a):\n"
        "    w = StudioWindow(a, Settings(sys.argv[3])); w.model['loop'] = 4.0; w.present()\n"
        "    w._export(sys.argv[2], size=(160, 90))\n"
        "    def wait():\n"
        "        import os\n"
        "        if getattr(w, 'last_export', None):\n"
        "            a.quit(); return False\n"
        "        return True\n"
        "    GLib.timeout_add(300, wait)\n"
        "app.connect('activate', go); app.run([])\n")
    display = f":{110 + os.getpid() % 10}"
    xvfb = subprocess.Popen(["Xvfb", display, "-screen", "0", "1400x900x24", "-nolisten", "tcp"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    try:
        subprocess.run([sys.executable, "-c", script, ROOT, export, os.path.join(tmp, "s.json")],
                       env=dict(os.environ, DISPLAY=display, GDK_BACKEND="x11", GTK_A11Y="none",
                                GSK_RENDERER="ngl"), capture_output=True, timeout=180)
    finally:
        xvfb.terminate()
    n = 0
    if os.path.exists(export):
        with Image.open(export) as im:
            n = getattr(im, "n_frames", 1)
    check("Export Loop writes an animated WebP of one whole loop",
          n == 4 * 20, f"{n} frames")
    shutil.rmtree(tmp, ignore_errors=True)


def _check_recent_limit(check):
    from dahlia.settings import RecentImages
    tmp = tempfile.mkdtemp(prefix="dahlia-recent-")
    files = []
    for i in range(30):
        path = os.path.join(tmp, f"{i}.png")
        open(path, "w").close()
        files.append(path)
    recent = RecentImages(os.path.join(tmp, "recent.json"))
    for i, path in enumerate(files):
        for _ in range(i + 1):               # the later files are viewed more
            recent.record(path)
    recent.set_limit(10)
    kept = {p for p, _ in recent.top(50)}
    check("Settings ▸ How many to remember: Most viewed is trimmed, the most viewed are kept",
          len(recent) == 10 and kept == set(files[-10:]), f"{len(recent)} kept")
    shutil.rmtree(tmp, ignore_errors=True)


def _check_app_icon(check):
    """Settings ▸ Desktop ▸ App icon: each colouring installs the icon, at every
    size, into the person's own icon theme; the shipped icon is white and gold."""
    from PIL import Image
    tmp = tempfile.mkdtemp(prefix="dahlia-icon-")
    script = (
        "import sys; sys.path.insert(0, sys.argv[1]); from dahlia import icons, APP_ID; "
        "icons.apply(sys.argv[2]); print(APP_ID)")

    def colours(style):
        out = subprocess.run([sys.executable, "-c", script, ROOT, style], capture_output=True,
                             text=True, env=dict(os.environ, XDG_DATA_HOME=tmp))
        app_id = out.stdout.strip().splitlines()[-1]
        base = os.path.join(tmp, "icons", "hicolor")
        sizes = [d for d in os.listdir(base)
                 if os.path.exists(os.path.join(base, d, "apps", f"{app_id}.png"))]
        im = Image.open(os.path.join(base, "256x256", "apps", f"{app_id}.png")).convert("RGB")
        petal = im.getpixel((128, 40))          # a petal near the top
        centre = im.getpixel((128, 128))        # the stamens
        svg = os.path.exists(os.path.join(base, "scalable", "apps", f"{app_id}.svg"))
        return petal, centre, len(sizes), svg

    petal, centre, n, svg = colours("white-gold")
    check(f"App icon: white & gold installs at every size ({n}) and as SVG; white petals, "
          "gold centre",
          n >= 8 and svg and min(petal) > 170 and max(petal) - min(petal) < 40
          and centre[0] > 180 and centre[2] < centre[0] - 80, f"{petal} {centre}")
    petal, centre, n, svg = colours("purple-gold")
    check("…and choosing purple & gold puts a purple dahlia in its place",
          petal[2] > petal[1] + 40 and petal[0] > petal[1] + 20, str(petal))
    with open(os.path.join(ROOT, "data", f"{read_const('APP_ID')}.svg")) as fh:
        shipped = "white, gold centre" in fh.read(2000)
    from dahlia.settings import Settings
    with open(os.path.join(tmp, "s.json"), "w") as fh:
        json.dump({"app_icon": "tartan"}, fh)
    check("…the shipped icon is white & gold, and a made-up colouring falls back to it",
          shipped and Settings(os.path.join(tmp, "s.json"))["app_icon"] == "white-gold")
    shutil.rmtree(tmp, ignore_errors=True)


def _check_info_overlay(check):
    """I shows the camera settings, size and file over the picture, follows
    you from image to image, steps aside for the grid, and is remembered."""
    from PIL import Image, ExifTags
    tmp = tempfile.mkdtemp(prefix="dahlia-info-")
    tags = {v: k for k, v in ExifTags.TAGS.items()}
    exif = Image.Exif()
    exif[tags["Make"]] = "Fujifilm"
    exif[tags["Model"]] = "X-T5"
    exif[ExifTags.IFD.Exif] = {tags["ExposureTime"]: 1 / 250, tags["FNumber"]: 2.8,
                               tags["ISOSpeedRatings"]: 200, tags["FocalLength"]: 23.0,
                               tags["DateTimeOriginal"]: "2026:03:14 18:42:05"}
    photo = os.path.join(tmp, "a-photo.jpg")
    Image.new("RGB", (1600, 1100), (40, 90, 160)).save(photo, exif=exif)
    plain = os.path.join(tmp, "b-plain.png")
    Image.new("RGB", (640, 440), (200, 80, 40)).save(plain)
    with Headless(photo) as h:
        h.key("i")
        st = h.wait_for(lambda st: st.get("info_visible") and len(st.get("info_lines", [])) > 3,
                        5, "the info overlay")
        text = " | ".join(st["info_lines"])
        check("I shows the info overlay: exposure, camera, when taken, size and file",
              all(t in text for t in ("1/250 s", "f/2.8", "ISO 200", "23 mm", "Fujifilm X-T5",
                                      "14 March 2026", "1600 × 1100", "JPEG", "1 of 2")), text)
        h.key("Right")
        st = h.wait_for(lambda st: "b-plain.png" in st.get("info_lines", [""])[:1], 5,
                        "the overlay to follow")
        text = " | ".join(st["info_lines"])
        check("…follows you to the next image (a picture without camera details: just its size "
              "and file)", "640 × 440" in text and "PNG" in text and "f/" not in text, text)
        h.key("g")
        hidden = not h.wait_for(lambda st: st.get("grid_visible"), 5, "the grid")["info_visible"]
        h.key("g")
        back = h.wait_for(lambda st: not st.get("grid_visible"), 5, "the grid to close")
        check("…steps aside for the folder grid, and comes back after it",
              hidden and back["info_visible"])
        h.key("i")
        off = h.wait_for(lambda st: not st.get("info_visible"), 5, "the overlay to hide")
        with open(os.path.join(h.config_home, "dahlia", "settings.json")) as fh:
            saved = json.load(fh).get("info_overlay")
        check("…and I hides it again; the choice is remembered", not off["info_visible"]
              and saved is False)
    shutil.rmtree(tmp, ignore_errors=True)


def _check_explorer(check):
    """E pulls the Explorer out from the left: folders first, then pictures;
    the keyboard moves through it, shows pictures as it goes, opens folders,
    goes up and filters; Esc puts it away; it follows the viewer; it's remembered."""
    from PIL import Image
    tmp = tempfile.mkdtemp(prefix="dahlia-explorer-")
    trip = os.path.join(tmp, "Trip")
    os.makedirs(os.path.join(trip, "Beach"))
    os.makedirs(os.path.join(trip, "Night"))
    for i, name in enumerate(("a.png", "b.png", "c.png")):
        Image.new("RGB", (320, 200), (60 * i, 120, 200)).save(os.path.join(trip, name))
    for name in ("sand.png", "waves.png"):
        Image.new("RGB", (200, 200), (220, 200, 120)).save(os.path.join(trip, "Beach", name))
    with open(os.path.join(trip, "notes.txt"), "w") as fh:
        fh.write("not a picture")
    a, b, c = (os.path.join(trip, n) for n in ("a.png", "b.png", "c.png"))
    with Headless(a) as h:
        h.key("e")
        st = h.wait_for(lambda st: st.get("explorer_visible") and st.get("explorer_items")
                        and st.get("explorer_focus"), 5, "the Explorer")
        check("E pulls the Explorer out where the picture is: folders first, then pictures "
              "(nothing else), the picture on screen highlighted",
              st["explorer_items"] == ["/Beach", "/Night", "a.png", "b.png", "c.png"]
              and st["explorer_selected"] == a and st["explorer_crumbs"][-1] == "Trip",
              str(st["explorer_items"]))
        st = h.wait_for(lambda st: st["canvas_origin"] and st["canvas_origin"][0] > 200, 5,
                        "the picture to make room")
        check("…and the picture moves over to make room for it",
              st["canvas_origin"][0] == st["explorer_allocated"], str(st["canvas_origin"]))
        h.key("Down")
        st = h.wait_for(lambda st: st["path"] == b and st["loaded"] == b, 5, "the next picture")
        check("↓ in the Explorer shows the next picture as you go",
              st["explorer_selected"] == b and st["explorer_focus"])
        h.key("Home")
        h.wait_for(lambda st: st["explorer_selected"] == os.path.join(trip, "Beach"), 5,
                   "the first row")
        h.key("Return")
        st = h.wait_for(lambda st: st["explorer_folder"] == os.path.join(trip, "Beach"), 5,
                        "the Beach folder")
        st = h.wait_for(lambda st: st["explorer_items"] == ["sand.png", "waves.png"], 5,
                        "its pictures")
        check("Enter on a folder opens it in the Explorer (the picture on screen stays)",
              st["path"] == b and st["explorer_crumbs"][-2:] == ["Trip", "Beach"])
        h.key("BackSpace")
        st = h.wait_for(lambda st: st["explorer_folder"] == trip
                        and st["explorer_selected"] == os.path.join(trip, "Beach"), 5,
                        "the way back up")
        check("Backspace goes up, landing on the folder you came from", True)
        h.key("N", "i")
        st = h.wait_for(lambda st: st["explorer_filter"].lower() == "ni", 5, "the filter")
        st = h.wait_for(lambda st: st["explorer_items"] == ["/Night"], 5, "the filtered list")
        check("Typing filters the folder by name", True)
        for _try in range(3):     # xdotool's sent keys are now and then lost on the way
            h.key("Escape")
            try:
                st = h.wait_for(lambda st: not st["explorer_filter"], 1.5, "the filter to clear")
                break
            except TimeoutError:
                continue
        check("Esc clears the filter first…", st["explorer_visible"]
              and len(st["explorer_items"]) == 5)
        h.key("Escape")
        st = h.wait_for(lambda st: not st["explorer_visible"], 5, "the Explorer to close")
        with open(os.path.join(h.config_home, "dahlia", "settings.json")) as fh:
            saved = json.load(fh)
        check("…then puts the Explorer away; open or closed is remembered",
              saved.get("explorer_open") is False and not st["explorer_focus"])
        h.key("Right")
        h.wait_for(lambda st: st["path"] == c, 5, "→ for the picture again")
        h.key("e")
        st = h.wait_for(lambda st: st["explorer_visible"] and st["explorer_selected"] == c, 5,
                        "the Explorer on c.png")
        check("→ is the picture's again once it's away; E brings it back on the new picture",
              True)
        ox = st["explorer_allocated"] + 300
        h.mouse("mousemove", "--window", h.window, str(ox), "450", "click", "1")
        h.wait_for(lambda st: not st["explorer_focus"], 5, "a click on the picture")
        h.key("Left")
        st = h.wait_for(lambda st: st["path"] == b and st["explorer_selected"] == b, 5,
                        "the Explorer to follow")
        check("With the Explorer open, ← → step through and the highlight follows", True)
    with Headless(a, settings={"explorer_open": True, "explorer_view": "tiles"}) as h:
        st = h.wait_for(lambda st: st.get("explorer_visible") and st.get("explorer_selected") == a,
                        8, "the Explorer at start")
        check("Left open, it's there next time (with your choice of list or tiles)",
              st["explorer_view"] == "tiles" and st["explorer_items"][0] == "/Beach")
    shutil.rmtree(tmp, ignore_errors=True)


def _check_shortcuts(check):
    """Settings ▸ Keyboard Shortcuts: your own keys work, the menus show them,
    and the key-capture window adds a key, asks before taking one, and keeps
    Ctrl+Q to itself."""
    from PIL import Image
    folder = tempfile.mkdtemp(prefix="dahlia-keys-")
    for i in range(4):
        Image.new("RGB", (320, 200), (60 * i, 120, 200)).save(os.path.join(folder, f"pic{i}.png"))
    first = os.path.join(folder, "pic0.png")
    keys = {"win.explorer": ["x", "F9"], "win.next": ["n"], "win.grid": []}
    with Headless(first, settings={"shortcuts": keys}) as h:
        h.wait_for(lambda s: s["loaded"] == first, 5, "first picture")
        h.key("Right")
        time.sleep(0.6)
        moved = h.state()["path"] != first
        h.key("n")
        s = h.wait_for(lambda s: s["path"] != first, 3, "N for next")
        check("your own keys work, and the ones you took away don't",
              not moved and s["path"].endswith("pic1.png"), s["path"])
        h.key("e")
        time.sleep(0.6)
        opened_by_e = h.state().get("explorer_visible")
        h.key("x")
        s = h.wait_for(lambda s: s.get("explorer_visible"), 3, "X for the Explorer")
        check("E no longer opens the Explorer; X does", not opened_by_e, str(opened_by_e))
        h.key("F9")
        h.wait_for(lambda s: not s.get("explorer_visible"), 3, "F9 to close it")
        accels = s.get("menu_accels", {})
        check("the menus show your keys", accels.get("win.explorer") == "x"
              and accels.get("win.next") == "n" and "win.grid" not in accels,
              str({k: accels.get(k) for k in ("win.explorer", "win.next", "win.grid")}))

        def stored():
            try:
                with open(os.path.join(h.config_home, "dahlia", "settings.json")) as fh:
                    return json.load(fh).get("shortcuts", {})
            except (OSError, ValueError):
                return {}

        def window_at(name):
            out = subprocess.run(["xdotool", "search", "--onlyvisible", "--name", name],
                                 env=h.env, capture_output=True, text=True).stdout.split()
            if not out:
                return None, 0, 0
            geo = subprocess.run(["xdotool", "getwindowgeometry", "--shell", out[-1]],
                                 env=h.env, capture_output=True, text=True).stdout
            d = dict(kv.split("=", 1) for kv in geo.split() if "=" in kv)
            return out[-1], int(d["X"]), int(d["Y"])

        h.key("F1")
        h.wait_for(lambda s: s["settings_open"], 4, "Settings ▸ Keyboard Shortcuts")
        time.sleep(1)
        _wid, x, y = window_at("^Settings$")
        h.mouse("mousemove", str(x + 806), str(y + 227))      # + beside Next image
        time.sleep(0.3)
        h.mouse("click", "1")
        time.sleep(1)
        cap, _cx, _cy = window_at("^Set Shortcut$")
        check("+ opens the key-capture window", cap is not None)
        if cap is None:
            return
        h.mouse("windowfocus", "--sync", cap)
        h.mouse("key", "ctrl+q")
        time.sleep(0.8)
        check("Ctrl+Q there is a key to set, not Quit",
              h.app.poll() is None and "app.quit" not in stored(), str(stored()))
        h.mouse("key", "r")
        time.sleep(0.8)
        asked = stored().get("win.next") == ["n"]
        h.mouse("key", "Return")
        time.sleep(0.8)
        now = stored()
        check("a key another command has is only taken when you say so",
              asked and now.get("win.next") == ["n", "r"] and now.get("win.rotate-right") == [],
              str(now))
        h.close_window("Settings")
        h.wait_for(lambda s: not s["settings_open"], 3, "Settings to close")
        before = h.state()["path"]
        h.key("r")
        s = h.wait_for(lambda s: s["path"] != before, 3, "R for next")
        check("the new key works straight away", s["path"] != before, s["path"])
    shutil.rmtree(folder, ignore_errors=True)


def _check_curated(check):
    """The Curated menu holds the 12 most used curated images; the rest, and
    the tools to add, edit and remove them, are in the Curated window."""
    from PIL import Image
    from dahlia import curated
    from dahlia.settings import PinnedImages, RecentImages
    tmp = tempfile.mkdtemp(prefix="dahlia-curated-")
    folder = os.path.join(tmp, "Holiday")
    os.makedirs(folder)
    files = []
    for i in range(16):
        path = os.path.join(folder, f"photo{i:02d}.png")
        Image.new("RGB", (160, 120), (i * 15, 90, 255 - i * 15)).save(path)
        files.append(path)

    # the ranking and the stored titles, in-process
    pins = PinnedImages(os.path.join(tmp, "pins.json"))
    recent = RecentImages(os.path.join(tmp, "recent.json"))
    pins.add(files)
    for i, path in enumerate(files[4:9]):          # viewed most: 4..8
        for _ in range(10 - i):
            recent.record(path)
    pins.edit(files[15], "Our favourite", keep=True)
    order = curated.ranked(pins, recent)
    again = PinnedImages(os.path.join(tmp, "pins.json"))
    check("Curated: images you keep come first, then the most viewed; titles and keeps are saved",
          order[0] == files[15] and order[1:6] == files[4:9] and len(order) == 16
          and again.title(files[15]) == "Our favourite" and again.keep(files[15])
          and not again.keep(files[0]),
          f"{[os.path.basename(p) for p in order[:6]]}")
    at = pins.pinned_at(files[15])
    pins.set(files[15], False)
    pins.restore(files[15], at, "Our favourite", True)
    check("…and Undo after Remove brings one back exactly as it was",
          pins.title(files[15]) == "Our favourite" and pins.keep(files[15])
          and pins.pinned_at(files[15]) == at)

    # the real app: menu, window, live updates
    with Headless(files[0]) as h:
        h.cli("--pin", *files)
        h.wait_for(lambda st: len(st.get("pins", [])) == 16, 10, "16 curated images")
        for _ in range(2):                         # view the first five more than the rest
            for _k in range(4):
                h.key("Right")
                time.sleep(0.2)
            h.key("Home")
            time.sleep(0.2)
        st = h.wait_for(lambda st: len(st.get("curated_menu", [])) >= 12, 10, "the Curated menu")
        menu = st["curated_menu"]
        images = [m for m in menu if "  —  " in m]
        shown = [m.split("  —  ")[0] for m in images]
        check("the Curated menu lists only the 12 most used, then More… and Manage Curated…",
              len(images) == 12 and any(m.startswith("_More…") and "4 more" in m for m in menu)
              and "_Manage Curated…" in menu
              and all(os.path.basename(f) in shown for f in files[:5]), str(menu))
        h.cli("--curated")
        st = h.wait_for(lambda st: st.get("curated_open")
                        and [len(c) for c in st.get("curated_cards", [])] == [12, 4],
                        10, "the Curated window")
        check("Manage Curated… shows all of them: the 12 on the menu, and the other 4 under More",
              set(st["curated_cards"][0]) == {f for f in files if any(
                  os.path.basename(f) == n for n in shown)}, str(st["curated_cards"]))
        h.cli("--unpin", files[0])
        st = h.wait_for(lambda st: [len(c) for c in st.get("curated_cards", [])] == [12, 3],
                        10, "the window to follow a removal")
        check("…and follows changes as they happen (one removed: one moves up from More)",
              files[0] not in sum(st["curated_cards"], []), str(st["curated_cards"]))
        h.close_window("Curated")
        st = h.wait_for(lambda st: not st.get("curated_open"), 5, "the window to close")
        check("Esc closes the Curated window", not st["curated_open"])
    shutil.rmtree(tmp, ignore_errors=True)


def _check_categories(check):
    """Categories: Ctrl+1… put the picture in a category and take it out, the
    info overlay names them, and Send to Phone gives each its own album (but
    not the ones kept off the phone)."""
    from PIL import Image
    folder = tempfile.mkdtemp(prefix="dahlia-cats-")
    for i in range(3):
        Image.new("RGB", (320, 200), (80 * i, 90, 160)).save(os.path.join(folder, f"pic{i}.png"))
    first = os.path.join(folder, "pic0.png")
    with Headless(first) as h:
        s = h.wait_for(lambda s: s["loaded"] == first, 5, "first picture")
        check("a first list of categories to start with",
              s.get("category_names") == ["Family", "Memes", "Sexy"], str(s.get("category_names")))
        h.key("ctrl+1")
        h.key("ctrl+2")
        s = h.wait_for(lambda s: len(s.get("categories", [])) == 2, 3, "Ctrl+1 and Ctrl+2")
        h.key("ctrl+1")
        s = h.wait_for(lambda s: s.get("categories") == ["Memes"], 3, "Ctrl+1 again")
        check("Ctrl+1, 2… put the picture in a category, and again takes it out",
              s.get("categories") == ["Memes"], str(s.get("categories")))
        h.key("i")
        s = h.wait_for(lambda s: s.get("info_visible"), 3, "the info overlay")
        check("the info overlay names its categories", "Memes" in s.get("info_lines", []),
              str(s.get("info_lines")))
        h.key("Right")
        h.wait_for(lambda s: s["path"].endswith("pic1.png"), 3, "next picture")
        h.key("ctrl+3")
        h.wait_for(lambda s: s.get("categories") == ["Sexy"], 3, "Ctrl+3")
        out = tempfile.mkdtemp(prefix="dahlia-phone-")
        r = h.cli("--send-starred", out)
        albums = sorted(os.listdir(out))
        check("Send to Phone: each category gets its own album",
              albums == ["Dahlia Memes", "Dahlia Sexy", "Dahlia Starred"]
              and "pic0.png" in os.listdir(os.path.join(out, "Dahlia Memes")),
              f"{albums} {r.stdout.strip()}")
        state = os.path.join(h.state_home, "dahlia")
        sys.path.insert(0, ROOT)
        from dahlia import phone
        from dahlia.settings import Categories, PinnedImages
        from gi.repository import Gio
        cats = Categories(os.path.join(state, "categories.json"))
        cats.set_on_phone("Sexy", False)
        phone.send(phone.collect(PinnedImages(os.path.join(state, "pins.json")), cats),
                   Gio.File.new_for_path(out))
        albums = sorted(os.listdir(out))
    check("a category kept off the phone is taken off it the next time",
          albums == ["Dahlia Memes", "Dahlia Starred"], str(albums))



def _check_explorer_resize(check):
    """Dragging the Explorer's right edge really resizes it, both ways."""
    from PIL import Image
    folder = tempfile.mkdtemp(prefix="dahlia-grip-")
    picture = os.path.join(folder, "a.png")
    Image.new("RGB", (320, 200), (60, 120, 90)).save(picture)
    with Headless(picture, settings={"explorer_open": True}) as h:
        def edge(s):
            return s.get("explorer_allocated", 0)

        s = h.wait_for(lambda s: edge(s) > 240, 5, "the Explorer")
        time.sleep(0.5)
        for by in (120, -100):
            before = edge(h.state())
            x = before - 2                    # on the grip
            h.mouse("mousemove", str(x), "450")
            h.mouse("mousedown", "1")
            for i in range(1, 11):
                h.mouse("mousemove", str(x + by * i // 10), "450")
                time.sleep(0.05)
            h.mouse("mouseup", "1")
            time.sleep(0.5)
            h.key("i")                        # (writes the state afresh)
            time.sleep(0.4)
            s = h.state()
            check(f"dragging the Explorer's edge by {by:+d} px resizes it by that much",
                  abs(edge(s) - before - by) <= 8, f"{before} -> {edge(s)} {s['explorer_width']}")


def _check_media_keys(check):
    """Media keys run a slideshow through MPRIS, on a private D-Bus so your own
    media controls are left alone."""
    from PIL import Image
    folder = tempfile.mkdtemp(prefix="dahlia-media-")
    paths = [os.path.join(folder, f"{i}.png") for i in range(3)]
    for i, path in enumerate(paths):
        Image.new("RGB", (320, 200), (80 * i, 120, 90)).save(path)
    conf = os.path.join(folder, "bus.conf")        # no services it could start
    with open(conf, "w") as fh:
        fh.write('<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen>'
                 '<policy context="default"><allow send_destination="*"/>'
                 '<allow own="*"/><allow eavesdrop="true"/></policy></busconfig>')
    daemon = subprocess.Popen(["dbus-daemon", f"--config-file={conf}", "--nofork",
                               "--print-address"], stdout=subprocess.PIPE, text=True)
    before = os.environ.get("DBUS_SESSION_BUS_ADDRESS")
    os.environ["DBUS_SESSION_BUS_ADDRESS"] = daemon.stdout.readline().strip()
    try:
        with Headless(paths[0], settings={"slideshow_seconds": 60}) as h:
            name = "org.mpris.MediaPlayer2.dahlia" + h.env["DAHLIA_APP_ID_SUFFIX"]

            def gdbus(method, *args, dest=name, path="/org/mpris/MediaPlayer2"):
                return subprocess.run(
                    ["gdbus", "call", "--session", "--dest", dest, "--object-path", path,
                     "--method", method, *args], env=h.env, capture_output=True, text=True,
                    timeout=10).stdout

            def listed():
                return name in gdbus("org.freedesktop.DBus.ListNames",
                                     dest="org.freedesktop.DBus", path="/org/freedesktop/DBus")

            def player(method):
                gdbus("org.mpris.MediaPlayer2.Player." + method)
                time.sleep(0.5)

            def status():
                return gdbus("org.freedesktop.DBus.Properties.Get",
                             "org.mpris.MediaPlayer2.Player", "PlaybackStatus")

            check("media controls don't list Dahlia until a slideshow starts", not listed())
            h.key("F5")
            h.wait_for(lambda s: s["slideshow"], 5, "the slideshow")
            time.sleep(0.5)
            check("…then they show it playing", listed() and "Playing" in status(), status())
            player("Next")
            h.wait_for(lambda s: s["loaded"] == paths[1], 5, "the next picture")
            player("Previous")
            h.wait_for(lambda s: s["loaded"] == paths[0], 5, "the previous picture")
            check("next and previous step through it", h.state()["slideshow"])
            player("PlayPause")
            check("play/pause pauses it, and it stays listed",
                  not h.state()["slideshow"] and "Paused" in status(), status())
            player("PlayPause")
            check("…and resumes it", h.state()["slideshow"] and "Playing" in status())
            player("Stop")
            check("stop ends it and takes it off the list",
                  not h.state()["slideshow"] and not listed(), str(h.state()))
    finally:
        daemon.terminate()
        daemon.wait(timeout=10)
        if before is None:
            del os.environ["DBUS_SESSION_BUS_ADDRESS"]
        else:
            os.environ["DBUS_SESSION_BUS_ADDRESS"] = before


def _check_folders(check):
    """Whole folders in categories: copied in once, or linked so that pictures
    saved there later are in the category too."""
    from PIL import Image
    top = tempfile.mkdtemp(prefix="dahlia-folders-")
    folder, sub = os.path.join(top, "Trip"), os.path.join(top, "Trip", "More")
    os.makedirs(sub)

    def picture(path):
        Image.new("RGB", (320, 200), (90, 120, 60)).save(path)
        return path

    a, b = (picture(os.path.join(folder, n)) for n in ("a.png", "b.png"))
    picture(os.path.join(sub, "deeper.png"))
    with Headless(a) as h:
        cats_file = os.path.join(h.state_home, "dahlia", "categories.json")
        window = "/" + APP_ID.replace(".", "/") + \
            h.env["DAHLIA_APP_ID_SUFFIX"].replace(".", "/") + "/window/1"

        def act(action, name):
            subprocess.run(
                ["gdbus", "call", "--session", "--dest", APP_ID + h.env["DAHLIA_APP_ID_SUFFIX"],
                 "--object-path", window, "--method", "org.gtk.Actions.Activate", action,
                 f"[<('{folder}', '{name}')>]", "{}"], env=h.env, check=True,
                capture_output=True, timeout=10)
            time.sleep(0.6)

        def saved():
            with open(cats_file) as fh:
                return json.load(fh)

        act("folder-add", "Family")
        inside = sorted(p for p, v in saved()["images"].items() if "Family" in v)
        check("a folder's pictures can all be put in a category (not its subfolders')",
              inside == [a, b], str(inside))
        act("folder-link", "Memes")
        s = h.wait_for(lambda s: "Memes" in s.get("categories", []), 3, "the link")
        check("a linked folder's pictures are in the category", "Memes" in s["categories"])
        c = picture(os.path.join(folder, "c.png"))
        sys.path.insert(0, ROOT)
        from dahlia.settings import Categories
        check("…and so are pictures saved there later",
              sorted(Categories(cats_file).images("Memes")) == [a, b, c],
              str(Categories(cats_file).images("Memes")))
        h.key("ctrl+2")
        h.wait_for(lambda s: "Memes" not in s.get("categories", []), 3, "taking one out")
        check("…and one taken out of it stays out",
              sorted(Categories(cats_file).images("Memes")) == [b, c])
        out = tempfile.mkdtemp(prefix="dahlia-phone-")
        h.cli("--send-starred", out)
        sent = sorted(n for n in os.listdir(os.path.join(out, "Dahlia Memes"))
                      if n.endswith(".png"))
        check("…and Send to Phone takes what is linked", sent == ["b.png", "c.png"], str(sent))
        act("folder-link", "Memes")
        check("unlinking takes them out again (the files stay)",
              Categories(cats_file).images("Memes") == [] and os.path.exists(b))


def _check_hidden(check):
    """Out of sight: Ctrl+Alt+H moves a picture away (after choosing a PIN the
    first time) and out of Starred; Ctrl+Shift+Alt+H asks for the PIN and shows
    it; Ctrl+Alt+H there puts it back, starred again; Send to Phone puts the
    hidden ones in the phone app's own folder, not in an album."""
    from PIL import Image
    folder = tempfile.mkdtemp(prefix="dahlia-out-")
    for i in range(3):
        Image.new("RGB", (320, 200), (60 * i, 120, 90)).save(os.path.join(folder, f"pic{i}.png"))
    first = os.path.join(folder, "pic0.png")

    def press(h, keys):
        # real key presses to whatever has the keyboard, as a person would
        subprocess.run(["xdotool", "key", keys], env=h.env, check=True)

    def pin(h, title, digits):
        end = time.time() + 5
        while time.time() < end and not subprocess.run(
                ["xdotool", "search", "--onlyvisible", "--name", f"^{title}$"],
                env=h.env, capture_output=True, text=True).stdout.split():
            time.sleep(0.1)
        if time.time() >= end:
            raise TimeoutError(f"no “{title}” box")
        time.sleep(0.3)
        subprocess.run(["xdotool", "type", "--delay", "40", digits], env=h.env, check=True)
        press(h, "Return")
        time.sleep(0.6)

    with Headless(first, wm=True) as h:      # (a real window manager hands focus back)
        h.wait_for(lambda s: s["loaded"] == first, 8, "first picture")
        press(h, "s")
        h.wait_for(lambda s: s.get("pinned"), 3, "star")
        press(h, "ctrl+alt+h")
        pin(h, "Choose a PIN", "2468")
        pin(h, "Once more", "2468")
        s = h.wait_for(lambda s: s["count"] == 2, 5, "the picture to go")
        store = os.path.join(h.state_home, "dahlia", ".store")
        check("Ctrl+Alt+H moves the picture out of its folder, after choosing a PIN",
              not os.path.exists(first) and os.listdir(store).count("pic0.png") == 1
              and s["path"].endswith("pic1.png"), f"{os.listdir(folder)} {s}")
        with open(os.path.join(h.state_home, "dahlia", "pins.json")) as fh:
            starred = list(json.load(fh)["images"])
        check("…and out of Starred", first not in starred and not any(".store" in p for p in starred),
              str(starred))
        press(h, "ctrl+alt+shift+H")
        pin(h, "Enter PIN", "1111")
        time.sleep(0.3)
        check("a wrong PIN shows nothing", h.state().get("collection") is None, str(h.state()))
        press(h, "Escape")
        time.sleep(0.4)
        press(h, "ctrl+alt+shift+H")
        pin(h, "Enter PIN", "2468")
        s = h.wait_for(lambda s: s.get("collection") == "Hidden", 5, "the hidden pictures")
        check("Ctrl+Shift+Alt+H and the PIN show them", s["count"] == 1
              and s["path"].endswith("pic0.png") and ".store" in s["path"], str(s))
        open_json = os.path.join(h.state_home, "dahlia", "open")
        published = "".join(open(os.path.join(open_json, f)).read() for f in os.listdir(open_json)) \
            if os.path.isdir(open_json) else ""
        check("…and never tell the top bar what is open", ".store" not in published, published)
        out = tempfile.mkdtemp(prefix="dahlia-phone-")
        app_dir = os.path.join(out, "Android", "data", "io.github.J_Briggs_the_First.dahlia", "files")
        os.makedirs(app_dir)
        os.makedirs(os.path.join(out, "Pictures"))
        h.cli("--send-starred", os.path.join(out, "Pictures"))
        sent = sorted(os.listdir(os.path.join(app_dir, "store")))
        albums = os.listdir(os.path.join(out, "Pictures"))
        check("Send to Phone puts them in the phone app's own folder, in no album",
              "pic0.png" in sent and ".nomedia" in sent and not any(
                  "pic0" in f for a in albums for f in os.listdir(os.path.join(out, "Pictures", a))),
              f"{sent} {albums}")
        press(h, "ctrl+alt+h")
        time.sleep(0.8)
        s = h.state()
        with open(os.path.join(h.state_home, "dahlia", "pins.json")) as fh:
            starred = list(json.load(fh)["images"])
        check("Ctrl+Alt+H there puts it back, starred again, and locks when none are left",
              os.path.exists(first) and first in starred and s.get("collection") is None,
              f"{os.listdir(folder)} {starred} {s}")
        h.cli("--send-starred", os.path.join(out, "Pictures"))
        check("…and the next Send takes it off the phone",
              "pic0.png" not in os.listdir(os.path.join(app_dir, "store")),
              str(os.listdir(os.path.join(app_dir, "store"))))
        press(h, "ctrl+alt+shift+H")
        pin(h, "Enter PIN", "2468")
        time.sleep(0.4)
        check("with nothing hidden it stays put", h.state().get("collection") is None, str(h.state()))

def cmd_test(_args):
    gallery = os.path.join(tempfile.mkdtemp(prefix="dahlia-gallery-"), "gallery")
    with open(os.devnull, "w") as quiet:
        old = sys.stdout
        sys.stdout = quiet
        try:
            cmd_gallery([gallery])
        finally:
            sys.stdout = old
    from dahlia import loader
    files = loader.list_images(gallery)
    names = [os.path.basename(f) for f in files]
    failures = []

    def check(name, cond, detail=""):
        say(f"{name}{(' — ' + detail) if detail and not cond else ''}", bool(cond))
        if not cond:
            failures.append(name)

    check("folder scan skips text, hidden and unknown files",
          "notes.txt" not in names and ".hidden.png" not in names, str(names))
    check("natural sort puts img2 before img10",
          names.index("img2.png") < names.index("img10.png"), str(names))

    start = os.path.join(gallery, names[0])
    with Headless(start) as h:
        s = h.state()
        check("opens first image, fitted", s["index"] == 0 and s["fit"], str(s))
        check("all images in folder counted", s["count"] == len(files), str(s))

        h.key("Right")
        s = h.wait_for(lambda s: s["index"] == 1 and s["loaded"] == s["path"], what="Right")
        check("Right arrow → next image", s["index"] == 1)
        h.key("Left")
        s = h.wait_for(lambda s: s["index"] == 0 and s["loaded"] == s["path"], what="Left")
        check("Left arrow → previous image", s["index"] == 0)
        h.key("Left")
        s = h.wait_for(lambda s: s["index"] == len(files) - 1, what="wrap")
        check("Left on first image wraps to last", s["index"] == len(files) - 1)
        h.key("Home")
        s = h.wait_for(lambda s: s["index"] == 0, what="Home")
        check("Home → first image", True)

        # The top-bar menu learns what is open from open/<pid>.json.
        def open_json():
            try:
                with open(os.path.join(h.state_home, "dahlia", "open",
                                       f"{h.app.pid}.json")) as fh:
                    return json.load(fh)
            except (OSError, ValueError):
                return {}
        h.key("Right")
        s = h.wait_for(lambda s: s["index"] == 1 and s["loaded"] == s["path"], 5, "Right")
        for _ in range(20):
            data = open_json()
            if data.get("active") == s["path"]:
                break
            time.sleep(0.1)
        check("the open image is shared with the top-bar menu (open/<pid>.json)",
              data.get("active") == s["path"] and s["path"] in data.get("open", [])
              and data.get("pid") == h.app.pid, str(data))
        h.key("Home")
        h.wait_for(lambda s: s["index"] == 0, 5, "Home")

        t0 = time.time()
        for _ in range(5):
            h.key("Right")
        s = h.wait_for(lambda s: s["index"] == 5 and s["loaded"] == s["path"], 10, "rapid Right")
        check(f"5 rapid Right presses land on image 6 ({time.time() - t0:.2f}s)", True)

        huge = names.index("04 huge 8000x5000.jpg")
        h.key("Home")
        h.wait_for(lambda s: s["index"] == 0)
        for _ in range(huge):
            h.key("Right")
        s = h.wait_for(lambda s: s["index"] == huge and s["loaded"] == s["path"], 15, "huge image")
        fit_zoom = s["zoom"]
        check("huge image starts fitted to the screen", s["fit"] and fit_zoom < 1, str(s))

        h.mouse("mousemove", "--window", h.window, "800", "450")
        h.mouse("click", "4")  # wheel up
        s = h.wait_for(lambda s: s["zoom"] > fit_zoom, what="wheel zoom in")
        check("mouse wheel up zooms in", s["zoom"] > fit_zoom and not s["fit"], str(s))
        h.mouse("click", "5", "click", "5", "click", "5")
        s = h.wait_for(lambda s: s["fit"] or s["zoom"] <= fit_zoom, what="wheel zoom out")
        check("mouse wheel down zooms out", True)
        h.key("1")
        s = h.wait_for(lambda s: s["zoom"] == 1.0, what="actual size")
        check("'1' shows actual size", True)
        h.key("f")
        s = h.wait_for(lambda s: s["fit"], what="fit")
        check("'f' returns to best fit", True)

        # Ctrl + wheel zooms in much smaller steps than the wheel alone.
        fit = s["zoom"]
        h.mouse("mousemove", "--window", h.window, "800", "450", "click", "4")
        s = h.wait_for(lambda s: s["zoom"] > fit, what="wheel")
        coarse = s["zoom"] / fit
        h.key("f")
        h.wait_for(lambda s: s["fit"], what="fit")
        h.mouse("keydown", "ctrl", "click", "4", "keyup", "ctrl")
        s = h.wait_for(lambda s: s["zoom"] > fit, what="ctrl+wheel")
        fine = s["zoom"] / fit
        check(f"Ctrl+wheel zooms finely (×{fine:.3f} a notch, the wheel alone ×{coarse:.2f})",
              1 < fine < 1.06 and coarse > 1.12, f"{fine} {coarse}")
        h.key("f")
        h.wait_for(lambda s: s["fit"], what="fit")

        # Moving to another image brings the controls up for the usual time,
        # without showing the cursor.
        h.wait_for(lambda s: not s["bar_visible"], 6, "bars to hide")
        h.key("Right")
        s = h.wait_for(lambda s: s["bar_visible"], 3, "bars on navigation")
        check("→ shows the controls (cursor stays hidden)",
              s["top_visible"] and s["cursor_hidden"], str(s))
        s = h.wait_for(lambda s: not s["bar_visible"], 6, "bars to hide again")
        check("…and they hide again after the usual time", True)
        h.key("Left")
        h.wait_for(lambda s: s["fit"] and s["loaded"] == s["path"], 5, "back")

        h.mouse("mousemove", "--window", h.window, "700", "400",
                "mousemove", "--window", h.window, "760", "430")
        s = h.wait_for(lambda s: s["bar_visible"], 3, "bar to show")
        check("bottom bar appears when the mouse moves", True)
        check("menu strip appears with it", s["top_visible"], str(s))
        s = h.wait_for(lambda s: not s["bar_visible"], 5, "bar to hide")
        check("bottom bar hides again when the mouse rests", True)
        check("menu strip hides with it", not s["top_visible"], str(s))
        check("image starts at the very top of the window (no title bar)",
              s["canvas_origin"] == [0, 0], str(s))

        # A menu that is open must keep the bars up, even with the mouse elsewhere.
        h.mouse("mousemove", "--window", h.window, "26", "18",
                "mousemove", "--window", h.window, "28", "20")
        time.sleep(0.4)
        h.mouse("click", "1")
        s = h.wait_for(lambda s: s["menu_open"], 3, "File menu to open")
        check("clicking File opens the menu", True)
        h.mouse("mousemove", "--window", h.window, "800", "500")
        time.sleep(HIDE_WAIT)
        s = h.state()
        check("menus stay visible while a menu is open", s["top_visible"] and s["menu_open"], str(s))
        h.mouse("key", "Escape")          # a real key press: the open menu has the keyboard
        s = h.wait_for(lambda s: not s["top_visible"], 6, "bars to hide after menu closes")
        check("…and hide again once it is closed", True)

        h.key("Right")
        h.wait_for(lambda s: s["index"] == huge + 1 and s["loaded"] == s["path"])
        w0, h0 = h.state()["image_size"]
        h.key("r")
        s = h.wait_for(lambda s: s["edited"], what="rotate")
        check("'r' rotates the image", s["image_size"] == [h0, w0], str(s))

        idx = names.index("09 exif rotated.jpg") if "09 exif rotated.jpg" in names else None
        if idx is not None:
            h.key("Home")
            h.wait_for(lambda s: s["index"] == 0)
            for _ in range(idx):
                h.key("Right")
            s = h.wait_for(lambda s: s["index"] == idx and s["loaded"] == s["path"], 10)
            check("EXIF-rotated photo is shown upright", s["image_size"] == [1200, 800], str(s))

        bad = names.index("12 broken.jpg")
        h.key("End")
        h.wait_for(lambda s: s["index"] == len(files) - 1)
        h.key("Home")
        h.wait_for(lambda s: s["index"] == 0)
        for _ in range(bad):
            h.key("Right")
        s = h.wait_for(lambda s: s["index"] == bad and s["loaded"] == s["path"], 10)
        check("broken file shows a message instead of crashing", bool(s["error"]), str(s))
        h.key("Right")
        s = h.wait_for(lambda s: s["index"] == bad + 1, what="next after broken")
        check("navigation keeps working after a broken file", True)

        # Fullscreen. Without a window manager the window can't actually go
        # fullscreen, so check that the request was made.
        t0 = h.state()["fullscreen_toggles"]
        h.key("F11")
        s = h.wait_for(lambda s: s["fullscreen_toggles"] == t0 + 1, 3, "F11")
        check("F11 asks for fullscreen", True)
        zoom = s["zoom"]
        h.mouse("mousemove", "--window", h.window, "800", "450", "click", "--repeat", "2",
                "--delay", "80", "1")
        s = h.wait_for(lambda s: s["fullscreen_toggles"] == t0 + 2, 3, "double-click")
        check("double-click toggles fullscreen (and leaves the zoom alone)", s["zoom"] == zoom, str(s))

        # Recent images: ranked by how often each was viewed.
        counts = h.recent_counts()
        recent = h.state()["recent"]
        ranked = sorted(counts, key=lambda p: -counts[p])
        check("viewed images are remembered", len(recent) >= 5, str(recent))
        check("Open Recent is ranked by most viewed",
              [counts[p] for p in recent] == sorted((counts[p] for p in recent), reverse=True)
              and recent[0] == ranked[0], f"{recent}\n{counts}")
        check("the most-viewed image (the first, via Home) tops the list",
              os.path.basename(recent[0]) == names[0], recent[0])

        # Settings window (Ctrl+,) and its Keyboard Shortcuts tab (F1).
        h.key("ctrl+comma")
        h.wait_for(lambda s: s["settings_open"], 3, "Settings to open")
        check("Ctrl+, opens Settings", True)
        time.sleep(0.5)
        h.close_window("Settings")
        s = h.wait_for(lambda s: not s["settings_open"], 3, "Settings to close")
        check("Esc closes Settings", True)
        h.key("F1")
        h.wait_for(lambda s: s["settings_open"], 3, "F1")
        check("F1 opens the shortcuts (in Settings)", True)
        time.sleep(0.5)
        h.close_window("Settings")
        h.wait_for(lambda s: not s["settings_open"], 3, "Settings to close")

        # Pin as Important: S (or the star) turns it gold; it hides with the bars.
        h.key("s")
        s = h.wait_for(lambda s: s["pinned"], 3, "pin")
        check("S pins the image as Important", s["path"] in s["pins"], str(s))
        s = h.wait_for(lambda s: not s["top_visible"], 6, "bars to hide")
        check("the star hides with the bars (nothing left over the image)",
              s["pinned"] and not s["top_visible"], str(s))
        pinned_path = s["path"]
        h.key("s")
        s = h.wait_for(lambda s: not s["pinned"], 3, "unpin")
        check("S again unpins it", pinned_path not in s["pins"], str(s))

        # Folder grid: G opens it on the current image; → and Enter open the next one.
        start_index = h.state()["index"]
        h.key("g")
        s = h.wait_for(lambda s: s["grid_visible"], 3, "grid")
        check("G shows every image in the folder as a grid, on the current one",
              s["grid_selected"] == start_index, str(s))
        time.sleep(0.3)
        h.key("Right")
        h.wait_for(lambda s: s["grid_selected"] == start_index + 1, 3, "grid →")
        h.key("Return")
        s = h.wait_for(lambda s: not s["grid_visible"] and s["index"] == start_index + 1, 5,
                       "grid Enter")
        check("→ then Enter in the grid opens that image", True)
        h.key("g")
        h.wait_for(lambda s: s["grid_visible"], 3, "grid again")
        h.key("Escape")
        h.wait_for(lambda s: not s["grid_visible"], 3, "grid Esc")
        check("Esc closes the grid", True)
        h.key("Left")
        h.wait_for(lambda s: s["index"] == start_index and s["loaded"] == s["path"], 5, "back")

        # Command line, talking to the running Dahlia.
        other = os.path.join(gallery, names[1])
        r = h.cli("--pin", other)
        s = h.wait_for(lambda s: other in s["pins"], 5, "--pin")
        check("dahlia --pin FILE pins it in the running app", r.returncode == 0, r.stderr)
        r = h.cli("--list-pinned")
        check("dahlia --list-pinned prints the pinned images",
              r.returncode == 0 and r.stdout.strip() == other, repr(r.stdout))
        r = h.cli("--version")
        check("dahlia --version", r.stdout.startswith(f"{APP_NAME} "), repr(r.stdout))
        r = h.cli("--help")
        check("dahlia --help lists the options", "--new-window" in r.stdout and "--pin" in r.stdout,
              r.stdout[:300])
        third = os.path.join(gallery, names[2])
        h.cli(third)
        s = h.wait_for(lambda s: s["path"] == third, 5, "open FILE")
        check("dahlia FILE opens it in the same window (one window by default)",
              s["windows"] == 1, str(s))
        h.cli("--new-window", os.path.join(gallery, names[3]))
        s = h.wait_for(lambda s: s["windows"] == 2, 5, "--new-window")
        check("dahlia --new-window FILE opens a second window", True)
        same = os.path.join(gallery, names[3])
        h.cli(same)
        h.cli("--new-window", same)
        time.sleep(1.5)
        s = h.state()
        check("opening an image that's already open brings its window forward (no duplicate)",
              s["windows"] == 2 and s["path"] == same, str(s))
        subprocess.run(["xdotool", "windowfocus", "--sync", h.window], env=h.env,
                       capture_output=True)
        h.key("Escape")                   # nothing to leave: Esc closes this window only
        s = h.wait_for(lambda s: s["windows"] == 1, 5, "Esc to close one window")
        check("Esc closes the window (with no fullscreen or slideshow to leave); the other stays",
              h.app.poll() is None, str(s))

        # Starred images as one set, and as a slideshow.
        h.cli("--pin", os.path.join(gallery, names[4]))
        h.cli("--starred", "--slideshow")
        s = h.wait_for(lambda s: s["collection"] == "Starred" and s["slideshow"], 5, "--starred")
        check("dahlia --starred --slideshow plays every starred image",
              s["count"] == 2 and set(s["pins"]) == {other, os.path.join(gallery, names[4])}
              and s["slideshow"], str(s))

        out = os.path.join(ROOT, "test-screenshot.png")
        h.screenshot(out)
        check(f"screenshot saved to {os.path.relpath(out, ROOT)}", os.path.getsize(out) > 1000)

        log = h.app_log()
        problems = [ln for ln in log.splitlines()
                    if ("Traceback" in ln or "Error" in ln or "CRITICAL" in ln)
                    and "dbind" not in ln and "at-spi" not in ln]
        check("no Python errors or GTK criticals in the app log", not problems,
              "\n".join(problems[:10]))

    # A second run with "Loop around" switched off in Settings.
    last = os.path.join(gallery, names[-1])
    with Headless(last, settings={"loop": False, "multiple_windows": True}) as h:
        h.key("Right")
        time.sleep(0.8)
        check("with Loop around off, → on the last image stays put", h.state()["index"] == len(files) - 1)
        h.key("Left")
        s = h.wait_for(lambda s: s["index"] == len(files) - 2, 3, "Left")
        check("…and ← still goes back", True)
        h.cli(os.path.join(gallery, names[0]))
        s = h.wait_for(lambda s: s["windows"] == 2, 5, "second window")
        check("with 'Open each image in its own window' on, dahlia FILE opens a new window", True)

    # Lossless JPEG rotation, and Undo for Move to Trash, in a folder of their own.
    work = tempfile.mkdtemp(prefix="dahlia-edit-")
    for n in ("02 portrait.jpg", "01 landscape.png", "03 tiny.png"):
        shutil.copy(os.path.join(gallery, n), work)
    jpg = os.path.join(work, "02 portrait.jpg")
    from dahlia import jpegtools
    before = jpegtools.image_data(jpg)
    with Headless(jpg) as h:
        s = h.wait_for(lambda s: s["loaded"] == jpg, 10, "jpeg")
        w0, h0 = s["image_size"]
        h.key("r")
        h.wait_for(lambda s: s["edited"], 3, "rotate")
        h.key("ctrl+s")
        s = h.wait_for(lambda s: not s["edited"] and s["loaded"] == jpg
                       and s["image_size"] == [h0, w0], 10, "save")
        check("R then Ctrl+S saves a JPEG losslessly: the orientation tag changes, the photo "
              "data is byte-for-byte the same",
              jpegtools.read_orientation(jpg) == 6 and jpegtools.image_data(jpg) == before, str(s))
        h.key("Delete")
        s = h.wait_for(lambda s: s["path"] != jpg, 5, "trash")
        check("Delete moves the image to the Trash", not os.path.exists(jpg)
              and s["undo_available"], str(s))
        h.key("ctrl+z")
        s = h.wait_for(lambda s: s["path"] == jpg and s["loaded"] == jpg, 8, "undo")
        check("Ctrl+Z puts it back where it was, and shows it",
              os.path.exists(jpg) and jpegtools.image_data(jpg) == before, str(s))
    shutil.rmtree(work, ignore_errors=True)

    # Sort order (no window needed): give three images distinct dates.
    for age, name in enumerate([names[2], names[0], names[1]]):
        t = time.time() - 1000 * (age + 1)
        os.utime(os.path.join(gallery, name), (t, t))
    newest = [os.path.basename(p) for p in loader.list_images(gallery, "newest")]
    oldest = [os.path.basename(p) for p in loader.list_images(gallery, "oldest")]
    check("Order images by: newest first / oldest first",
          newest.index(names[2]) < newest.index(names[0]) < newest.index(names[1])
          and oldest.index(names[1]) < oldest.index(names[0]) < oldest.index(names[2]),
          f"{newest}\n{oldest}")

    # Every format: decoded by the loader, then shown in a window one after another.
    fmt_dir = os.path.join(os.path.dirname(gallery), "formats")
    samples = make_format_samples(fmt_dir, log=False)
    check(f"made {len(samples)} sample files, one per format", len(samples) == len(FORMAT_SAMPLES),
          str(len(samples)))
    bad = []
    for name, desc, animated in FORMAT_SAMPLES:
        img = loader.load_image(os.path.join(fmt_dir, name))
        if img.error or not img.width or (img.animation is not None) != animated:
            bad.append(f"{name}: {img.error or 'animation missing or unexpected'}")
    check(f"all {len(FORMAT_SAMPLES)} formats decode (GIF/APNG/WebP animated; PSD, AI, EPS, "
          "DNG, JXL, AVIF, EXR, HDR, DDS, QOI, JPEG 2000…)", not bad, "\n".join(bad))
    dng = loader.load_image(os.path.join(fmt_dir, "camera.dng"))
    check("camera RAW shows the full-size preview, not the tiny thumbnail",
          dng.width == 1600, f"{dng.width}x{dng.height}")
    _check_own_readers(check, os.path.join(os.path.dirname(gallery), "own-readers"))
    _check_image_menu(check, files[0])
    _check_submenus(check, files[0])
    _check_recent_limit(check)
    _check_curated(check)
    _check_info_overlay(check)
    _check_explorer(check)
    _check_explorer_resize(check)
    _check_shortcuts(check)
    _check_categories(check)
    _check_hidden(check)
    _check_folders(check)
    _check_media_keys(check)
    _check_app_icon(check)
    _check_fluidity(check, files[0])
    _check_studio(check)
    in_folder = loader.list_images(fmt_dir)
    check("← → step through every image format (PDFs are left out of folder view)",
          len(in_folder) == len(samples) - 1, str(len(in_folder)))
    with Headless(in_folder[0]) as h:
        seen, errors = set(), []
        for i in range(len(in_folder)):
            if i:
                h.key("Right")
            s = h.wait_for(lambda s, i=i: s["index"] == i and s["loaded"] == s["path"], 20,
                           f"format {i}")
            seen.add(s["path"])
            if s["error"]:
                errors.append(f"{os.path.basename(s['path'])}: {s['error']}")
        check(f"a window shows all {len(in_folder)} of them, one after another",
              len(seen) == len(in_folder) and not errors, "\n".join(errors))

    shutil.rmtree(os.path.dirname(gallery), ignore_errors=True)
    print()
    if failures:
        say(f"{len(failures)} check(s) failed", False)
        return 1
    say("all checks passed", True)
    return 0



# -------------------------------------------------------------------- rebrand

COLOR_PRESETS = {
    "red": 0, "rose": 345, "pink": 330, "magenta": 310, "purple": 275, "violet": 260,
    "blue": 215, "cyan": 190, "teal": 175, "green": 130, "lime": 90, "gold": 40,
    "orange": 28,
}

REBRAND_HELP = """\
devkit.py rebrand [--name NAME] [--id APP_ID] [--icon FILE.svg] [--color COLOR] [--preview]

  --name "Rose Light"         the name people see: menus, title, About, Activities
  --id io.example.RoseLight   the internal app ID (reverse-DNS; renames the icon and .desktop files)
  --icon new-logo.svg         use a different SVG as the icon
  --color pink                recolour the icon (and the gold accent in the app) to a colour:
                              a name (""" + ", ".join(COLOR_PRESETS) + """)
                              or any hex colour such as "#ff4fa3"
  --preview                   change nothing: just write icon-preview.png showing the new icon

Then run ./install.sh to update the installed copy (the old menu entry is replaced).
The previous icon is kept in data/backups/.
"""


def _hex_to_hls(h):
    import colorsys
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hls(r, g, b)


def _hls_to_hex(h, l, s):
    import colorsys
    r, g, b = colorsys.hls_to_rgb(h % 1.0, l, s)
    return "#%02x%02x%02x" % tuple(round(v * 255) for v in (r, g, b))


def _target_color(color):
    """(hue, lightness, saturation); lightness/saturation are None for named colours."""
    color = color.strip().lower()
    if color in COLOR_PRESETS:
        return COLOR_PRESETS[color] / 360, None, None
    import re
    if re.fullmatch(r"#?[0-9a-f]{6}", color):
        h, l, s = _hex_to_hls("#" + color.lstrip("#"))
        if s < 0.15:
            raise SystemExit(f"{color} is grey, so it has no hue to recolour to. Pick a colour.")
        return h, l, s
    raise SystemExit(f"Unknown colour {color!r}. Use a name ({', '.join(COLOR_PRESETS)}) or a hex like #ff4fa3.")


def _icon_color(svg_text):
    """The icon's main colour: average (hue, lightness, saturation) of its coloured stops."""
    import math
    import re
    xs = ys = ls = ss = w = 0.0
    for h in re.findall(r"#[0-9a-fA-F]{6}\b", svg_text):
        hue, l, s = _hex_to_hls(h)
        if s >= 0.25:
            xs += s * math.cos(2 * math.pi * hue)
            ys += s * math.sin(2 * math.pi * hue)
            ls += s * l
            ss += s * s
            w += s
    if not w:
        return None
    return (math.atan2(ys, xs) / (2 * math.pi)) % 1.0, ls / w, ss / w


def _recolor(text, base, target):
    """Move every coloured hex colour from the icon's main colour to the target,
    keeping the light and dark shading; greys and blacks stay as they are."""
    import re
    shift = target[0] - base[0]
    dl = 0.0 if target[1] is None else target[1] - base[1]
    ks = 1.0 if target[2] is None else target[2] / base[2]

    def swap(m):
        h, l, s = _hex_to_hls(m.group(0))
        if s < 0.25:
            return m.group(0)
        return _hls_to_hex(h + shift, min(0.97, max(0.03, l + dl)), min(1.0, s * ks))

    return re.sub(r"#[0-9a-fA-F]{6}\b", swap, text)


def _render_preview(svg_text, out):
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.set_size(256, 256)
    loader.write(svg_text.encode())
    loader.close()
    loader.get_pixbuf().savev(out, "png", [], [])


def _sub_file(path, pattern, repl, count=1):
    import re
    with open(path) as fh:
        text = fh.read()
    new, n = re.subn(pattern, repl, text, count=count, flags=re.M)
    if n == 0:
        raise SystemExit(f"Couldn't find {pattern!r} in {os.path.relpath(path, ROOT)}")
    with open(path, "w") as fh:
        fh.write(new)


def cmd_rebrand(args):
    import argparse
    import re
    import time as _time

    if not args or "-h" in args or "--help" in args:
        print(REBRAND_HELP)
        return 0 if args else 2
    ap = argparse.ArgumentParser(prog="devkit.py rebrand", add_help=False)
    ap.add_argument("--name")
    ap.add_argument("--id", dest="app_id")
    ap.add_argument("--icon")
    ap.add_argument("--color")
    ap.add_argument("--preview", action="store_true")
    opts = ap.parse_args(args)

    old_id, old_name = read_const("APP_ID"), read_const("APP_NAME")
    new_id = opts.app_id or old_id
    new_name = opts.name or old_name
    if opts.app_id and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*){2,}", new_id):
        raise SystemExit("The app ID must look like io.example.AppName "
                         "(three or more parts, letters, digits and _ only).")
    if opts.name is not None and not new_name.strip():
        raise SystemExit("The name can't be empty.")

    data = os.path.join(ROOT, "data")
    old_svg = os.path.join(data, f"{old_id}.svg")

    # --- work out the new icon (in memory first)
    if opts.icon:
        src = os.path.abspath(opts.icon)
        if not src.lower().endswith(".svg"):
            raise SystemExit("Please give the icon as an SVG file (it stays sharp at every size).")
        with open(src) as fh:
            svg_text = fh.read()
    else:
        with open(old_svg) as fh:
            svg_text = fh.read()
    original_svg = svg_text
    recolor = None
    if opts.color:
        base = _icon_color(svg_text)
        if base is None:
            raise SystemExit("This icon has no colour to recolour (it's all grey).")
        target = _target_color(opts.color)
        recolor = lambda text: _recolor(text, base, target)  # noqa: E731
        svg_text = recolor(svg_text)
    try:
        _render_preview(svg_text, os.path.join(ROOT, "icon-preview.png"))
    except Exception as e:  # noqa: BLE001
        raise SystemExit(f"That icon doesn't render: {e}")

    if opts.preview:
        say("Preview written to icon-preview.png (nothing else changed)", True)
        return 0
    os.remove(os.path.join(ROOT, "icon-preview.png"))

    # --- apply
    changes = []
    if svg_text != original_svg or opts.icon:
        backups = os.path.join(data, "backups")
        os.makedirs(backups, exist_ok=True)
        stamp = _time.strftime("%Y%m%d-%H%M%S")
        shutil.copyfile(old_svg, os.path.join(backups, f"{old_id}-{stamp}.svg"))
        with open(old_svg, "w") as fh:
            fh.write(svg_text)
        what = []
        if opts.icon:
            what.append(f"replaced with {os.path.basename(opts.icon)}")
        if opts.color:
            what.append(f"recoloured {opts.color}")
        changes.append(f"icon {' and '.join(what)} (old one saved in data/backups/)")
    if recolor:
        css = os.path.join(ROOT, "dahlia", "style.css")
        with open(css) as fh:
            m = re.search(r"^@define-color accent (#[0-9a-fA-F]{6});", fh.read(), re.M)
        if m:
            _sub_file(css, r"^@define-color accent #[0-9a-fA-F]{6};",
                      f"@define-color accent {recolor(m.group(1))};")
            changes.append("accent colour in the app matched to the icon")

    if new_id != old_id:
        for ext in ("svg", "desktop", "Studio.desktop", "Studio.svg", "-symbolic.svg"):
            sep = "" if ext.startswith("-") else "."
            src = os.path.join(data, f"{old_id}{sep}{ext}")
            if os.path.exists(src):
                os.replace(src, os.path.join(data, f"{new_id}{sep}{ext}"))
        desktop = os.path.join(data, f"{new_id}.desktop")
        _sub_file(desktop, r"^Icon=.*$", f"Icon={new_id}")
        _sub_file(os.path.join(data, f"{new_id}.Studio.desktop"), r"^Icon=.*$",
                  f"Icon={new_id}.Studio")
        _sub_file(desktop, r"^StartupWMClass=.*$", f"StartupWMClass={new_id}")
        _sub_file(os.path.join(ROOT, "dahlia", "__init__.py"),
                  r'^APP_ID = ".*"$', f'APP_ID = "{new_id}"')
        readme = os.path.join(ROOT, "README.md")
        if os.path.exists(readme):
            with open(readme) as fh:
                text = fh.read()
            with open(readme, "w") as fh:
                fh.write(text.replace(old_id, new_id))
        changes.append(f"app ID {old_id} → {new_id}")

    if new_name != old_name:
        _sub_file(os.path.join(ROOT, "dahlia", "__init__.py"),
                  r'^APP_NAME = ".*"$', f'APP_NAME = "{new_name}"')
        _sub_file(os.path.join(data, f"{new_id}.desktop"), r"^Name=.*$", f"Name={new_name}")
        _sub_file(os.path.join(data, f"{new_id}.Studio.desktop"), r"^Name=.*$",
                  f"Name={new_name} Fluidity Studio")
        readme = os.path.join(ROOT, "README.md")
        if os.path.exists(readme):
            with open(readme) as fh:
                text = fh.read()
            with open(readme, "w") as fh:
                fh.write(re.sub(rf"\b{re.escape(old_name)}\b", new_name, text))
        changes.append(f"name {old_name} → {new_name}")

    if not changes:
        say("Nothing to change.")
        return 0
    cmd_icons([])
    for c in changes:
        say(c, True)
    say("Next: run ./install.sh to update the installed app (the old menu entry is replaced).")
    return 0


COMMANDS = {"doctor": cmd_doctor, "icons": cmd_icons, "gallery": cmd_gallery,
            "rebrand": cmd_rebrand,
            "run": cmd_run, "shot": cmd_shot, "test": cmd_test, "screens": cmd_screens,
            "topbar": cmd_topbar, "formats": cmd_formats, "fluidity": cmd_fluidity,
            "scenes": cmd_scenes}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(2)
    sys.exit(COMMANDS[sys.argv[1]](sys.argv[2:]) or 0)
