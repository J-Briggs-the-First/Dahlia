"""The app icon's colours: Settings ▸ Desktop ▸ App icon.

Every colouring is the same dahlia. The icon is a greyscale picture of the
flower drawn through two colour tables, one for the petals and one for the
stamens at the centre, so a colouring is just those two tables. Choosing one
writes the icon, at every size, into your own icon theme
(~/.local/share/icons), where the menus, the dash and the window list find it
straight away. Nothing outside your home folder changes, and reinstalling puts
your choice back (install.sh calls apply_saved).
"""

import os
import re
import subprocess

import gi

gi.require_version("GdkPixbuf", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import GdkPixbuf, GLib  # noqa: E402

from . import APP_ID, DATA_DIR  # noqa: E402

DEFAULT = "white-gold"
SIZES = (16, 24, 32, 48, 64, 128, 256, 512)

# id: (name, petals table, stamens table); each table is six (r, g, b) stops
# from the darkest grey of the picture to the lightest.
STYLES = {
    "white-gold": ("White, gold centre",
                   ((0.32549, 0.29412, 0.26667), (0.56471, 0.52941, 0.47843),
                    (0.74118, 0.72157, 0.68235), (0.86275, 0.85098, 0.81569),
                    (0.94118, 0.93333, 0.90588), (1.00000, 0.99608, 0.97647)),
                   ((0.33333, 0.19216, 0.04706), (0.56471, 0.32549, 0.09020),
                    (0.76471, 0.52549, 0.14902), (0.92157, 0.70980, 0.27059),
                    (1.00000, 0.85490, 0.48627), (1.00000, 0.95686, 0.76863))),
    "white-copper": ("White, copper centre",
                     ((0.32549, 0.29412, 0.26667), (0.56471, 0.52941, 0.47843),
                      (0.74118, 0.72157, 0.68235), (0.86275, 0.85098, 0.81569),
                      (0.94118, 0.93333, 0.90588), (1.00000, 0.99608, 0.97647)),
                     ((0.33333, 0.14902, 0.12549), (0.52157, 0.18824, 0.12941),
                      (0.70588, 0.31765, 0.15294), (0.85098, 0.48627, 0.23529),
                      (0.95294, 0.67059, 0.37647), (1.00000, 0.78824, 0.54510))),
    "purple-gold": ("Purple, gold centre",
                    ((0.09804, 0.04706, 0.16863), (0.22745, 0.09020, 0.32549),
                     (0.41569, 0.17647, 0.54902), (0.62745, 0.29020, 0.72157),
                     (0.77647, 0.45490, 0.83529), (0.90196, 0.70980, 0.94118)),
                    ((0.33333, 0.19216, 0.04706), (0.56471, 0.32549, 0.09020),
                     (0.76471, 0.52549, 0.14902), (0.92157, 0.70980, 0.27059),
                     (1.00000, 0.85490, 0.48627), (1.00000, 0.95686, 0.76863))),
    "gold-plum": ("Gold, plum centre",
                  ((0.23529, 0.10980, 0.03529), (0.46667, 0.25490, 0.07451),
                   (0.70588, 0.46275, 0.13725), (0.86667, 0.66667, 0.25882),
                   (0.95686, 0.79216, 0.45882), (1.00000, 0.90980, 0.65490)),
                  ((0.13725, 0.05490, 0.14118), (0.20784, 0.07451, 0.18039),
                   (0.31765, 0.10980, 0.26275), (0.46275, 0.19608, 0.34118),
                   (0.62353, 0.32157, 0.47843), (0.78039, 0.54510, 0.64706))),
    "black-amber": ("Black, amber centre",
                    None, None),          # the tables the shipped icon was drawn with
}


def _base_svg():
    with open(os.path.join(DATA_DIR, "icons", "hicolor", "scalable", "apps", f"{APP_ID}.svg"),
              encoding="utf-8") as fh:
        return fh.read()


def _set_table(svg, filter_id, stops):
    """Put STOPS into the colour table of the filter FILTER_ID in SVG."""
    m = re.search(rf'<filter id="{filter_id}".*?</filter>', svg, re.S)
    if not m:
        return svg
    part = m.group(0)
    for i, channel in enumerate("RGB"):
        values = " ".join(f"{stop[i]:.5f}" for stop in stops)
        part = re.sub(rf'(<feFunc{channel} type="table" tableValues=")[^"]*(")',
                      rf"\g<1>{values}\g<2>", part)
    return svg[:m.start()] + part + svg[m.end():]



def svg_for(style):
    """The icon as SVG text, coloured STYLE (one of STYLES)."""
    svg = _base_svg()
    name, petals, stamens = STYLES.get(style, STYLES[DEFAULT])
    if petals is None:                    # black & amber: the original tables
        petals, stamens = BLACK_AMBER
    svg = _set_table(svg, "petals", petals)
    svg = _set_table(svg, "stamens", stamens)
    return re.sub(r'(<title id="title">)[^<]*', rf"\g<1>Dahlia — {name.lower()}", svg, count=1)


# The original icon's tables: black petals, an amber centre.
BLACK_AMBER = (
    ((0.03137, 0.02745, 0.04314), (0.08627, 0.07843, 0.10980), (0.14902, 0.13725, 0.17255),
     (0.22353, 0.21176, 0.25098), (0.31765, 0.29804, 0.34118), (0.48235, 0.45882, 0.50196)),
    ((0.33333, 0.19216, 0.04706), (0.56471, 0.32549, 0.09020), (0.76471, 0.52549, 0.14902),
     (0.92157, 0.70980, 0.27059), (1.00000, 0.85490, 0.48627), (1.00000, 0.95686, 0.76863)),
)


def pixbuf(style, size):
    """The icon coloured STYLE, SIZE pixels square."""
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.set_size(size, size)
    loader.write(svg_for(style).encode())
    loader.close()
    return loader.get_pixbuf()


def _theme_dir():
    return os.path.join(GLib.get_user_data_dir(), "icons", "hicolor")


def apply(style):
    """Install the icon coloured STYLE into your own icon theme, at every size,
    and tell the desktop it changed. Returns True when it was written."""
    if style not in STYLES:
        return False
    base = _theme_dir()
    svg = svg_for(style)
    os.makedirs(os.path.join(base, "scalable", "apps"), exist_ok=True)
    tmp = os.path.join(base, "scalable", "apps", f".{APP_ID}.svg.tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(svg)
    os.replace(tmp, os.path.join(base, "scalable", "apps", f"{APP_ID}.svg"))
    for size in SIZES:
        folder = os.path.join(base, f"{size}x{size}", "apps")
        os.makedirs(folder, exist_ok=True)
        tmp = os.path.join(folder, f".{APP_ID}.png.tmp")
        pixbuf(style, size).savev(tmp, "png", [], [])
        os.replace(tmp, os.path.join(folder, f"{APP_ID}.png"))
    _refresh(base)
    return True


def _refresh(base):
    """Rebuild the icon cache and touch the theme and the menu entry, so GNOME
    Shell and running apps load the new icon."""
    try:
        subprocess.run(["gtk-update-icon-cache", "-q", "-t", "-f", base],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
    except (OSError, subprocess.SubprocessError):
        pass
    for path in (base, os.path.join(GLib.get_user_data_dir(), "applications", f"{APP_ID}.desktop")):
        try:
            os.utime(path)
        except OSError:
            pass


def apply_saved():
    """Put back the colour chosen in Settings (after install.sh has copied the
    default icon over it)."""
    from .settings import Settings
    style = Settings()["app_icon"]
    if style != DEFAULT:
        apply(style)
    return style
