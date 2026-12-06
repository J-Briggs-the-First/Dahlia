"""The image surface: a GPU-drawn black canvas with zoom and pan."""

import math

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Gsk", "4.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Gdk, GLib, GObject, Graphene, Gsk, Gtk, Pango  # noqa: E402

MIN_ZOOM = 0.02
MAX_ZOOM = 40.0
WHEEL_STEP = 1.18
FINE_STEP = 1.035      # Ctrl + wheel: small steps for precise zooming

_BLACK = Gdk.RGBA()
_BLACK.parse("#000000")
_MESSAGE = Gdk.RGBA()
_MESSAGE.parse("rgba(255,255,255,0.55)")


def _rect(x, y, w, h):
    return Graphene.Rect().init(x, y, w, h)


class ImageCanvas(Gtk.Widget):
    __gtype_name__ = "DahliaCanvas"
    __gsignals__ = {
        # zoom, pan or image changed
        "view-changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        # a touch swipe: +1 = next image, -1 = previous
        "swipe": (GObject.SignalFlags.RUN_FIRST, None, (int,)),
        # the picture was double-clicked
        "double-click": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self):
        super().__init__()
        self.set_focusable(True)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.add_css_class("canvas")

        self.texture = None
        self.img_w = 0
        self.img_h = 0
        self.zoom = 1.0
        self.fit_mode = True
        self.ox = 0.0   # top-left of the image, in widget coordinates
        self.oy = 0.0
        self.message = ""
        self.pointer = None
        self.cursor_hidden = False

        self._drag_start = None
        self._pinch_start = None
        self._anim_iter = None
        self._anim_source = 0

        motion = Gtk.EventControllerMotion()
        motion.connect("motion", self._on_motion)
        motion.connect("leave", lambda *_: setattr(self, "pointer", None))
        self.add_controller(motion)

        scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect("scroll", self._on_scroll)
        self.add_controller(scroll)

        drag = Gtk.GestureDrag()
        drag.set_button(Gdk.BUTTON_PRIMARY)
        drag.connect("drag-begin", self._on_drag_begin)
        drag.connect("drag-update", self._on_drag_update)
        drag.connect("drag-end", self._on_drag_end)
        self.add_controller(drag)

        click = Gtk.GestureClick()
        click.set_button(Gdk.BUTTON_PRIMARY)
        click.connect("pressed", self._on_click)
        self.add_controller(click)

        pinch = Gtk.GestureZoom()
        pinch.connect("begin", self._on_pinch_begin)
        pinch.connect("scale-changed", self._on_pinch)
        self.add_controller(pinch)

        swipe = Gtk.GestureSwipe()
        swipe.set_touch_only(True)
        swipe.connect("swipe", self._on_swipe)
        self.add_controller(swipe)

    # ------------------------------------------------------------------ image

    def set_pixbuf(self, pixbuf, keep_view=False):
        self.stop_animation()
        self.message = ""
        if pixbuf is None:
            self.texture = None
            self.img_w = self.img_h = 0
        else:
            self.texture = Gdk.Texture.new_for_pixbuf(pixbuf)
            self.img_w, self.img_h = pixbuf.get_width(), pixbuf.get_height()
        if not keep_view:
            self.fit_mode = True
        self._relayout()

    def set_animation(self, animation):
        self.set_pixbuf(animation.get_static_image())
        self._anim_iter = animation.get_iter(None)
        self._show_frame()

    def stop_animation(self):
        if self._anim_source:
            GLib.source_remove(self._anim_source)
            self._anim_source = 0
        self._anim_iter = None

    def _show_frame(self):
        self._anim_source = 0
        it = self._anim_iter
        if it is None:
            return False
        frame = it.get_pixbuf()
        self.texture = Gdk.Texture.new_for_pixbuf(frame)
        self.queue_draw()
        delay = it.get_delay_time()
        if delay >= 0:
            self._anim_source = GLib.timeout_add(max(delay, 20), self._advance_frame)
        return False

    def _advance_frame(self):
        self._anim_source = 0
        if self._anim_iter is not None:
            self._anim_iter.advance(None)
            self._show_frame()
        return False

    def show_message(self, text):
        self.stop_animation()
        self.texture = None
        self.img_w = self.img_h = 0
        self.message = text
        self.queue_draw()
        self.emit("view-changed")

    @property
    def has_image(self):
        return self.texture is not None

    # ------------------------------------------------------------------- zoom

    def fit_zoom(self):
        w, h = self.get_width(), self.get_height()
        if not self.img_w or not self.img_h or w <= 0 or h <= 0:
            return 1.0
        return min(w / self.img_w, h / self.img_h, 1.0)

    def zoom_fit(self):
        self.fit_mode = True
        self._relayout()

    def zoom_actual(self, anchor=None):
        self.zoom_to(1.0, anchor)

    def zoom_by(self, factor, anchor=None):
        self.zoom_to(self.zoom * factor, anchor)

    def zoom_to(self, new_zoom, anchor=None):
        if not self.has_image:
            return
        fit = self.fit_zoom()
        new_zoom = max(MIN_ZOOM, min(MAX_ZOOM, new_zoom))
        # A soft detent at "best fit" when zooming out past it.
        if self.zoom > fit * 1.001 and new_zoom < fit:
            self.zoom_fit()
            return
        w, h = self.get_width(), self.get_height()
        ax, ay = anchor if anchor else (w / 2, h / 2)
        ux = (ax - self.ox) / self.zoom
        uy = (ay - self.oy) / self.zoom
        self.zoom = new_zoom
        self.fit_mode = abs(new_zoom - fit) < 1e-6
        self.ox = ax - ux * new_zoom
        self.oy = ay - uy * new_zoom
        self._clamp()
        self._update_cursor()
        self.queue_draw()
        self.emit("view-changed")

    @property
    def can_pan(self):
        return self.has_image and (
            self.img_w * self.zoom > self.get_width() + 0.5
            or self.img_h * self.zoom > self.get_height() + 0.5
        )

    def _relayout(self):
        if self.fit_mode:
            self.zoom = self.fit_zoom()
        self._clamp()
        self._update_cursor()
        self.queue_draw()
        self.emit("view-changed")

    def _clamp(self):
        w, h = self.get_width(), self.get_height()
        dw, dh = self.img_w * self.zoom, self.img_h * self.zoom
        self.ox = (w - dw) / 2 if dw <= w else min(0.0, max(w - dw, self.ox))
        self.oy = (h - dh) / 2 if dh <= h else min(0.0, max(h - dh, self.oy))
        # whole pixels keep 100% crisp
        self.ox, self.oy = round(self.ox), round(self.oy)

    # ---------------------------------------------------------------- drawing

    def do_size_allocate(self, width, height, baseline):
        self._relayout()
        # A popover attached here (the right-click menu) must be laid out with
        # us, as GTK asks of any widget that holds one; otherwise it keeps its
        # first size and scrolls instead of growing.
        child = self.get_first_child()
        while child is not None:
            if isinstance(child, Gtk.Popover):
                child.present()
            child = child.get_next_sibling()

    def do_snapshot(self, snapshot):
        w, h = self.get_width(), self.get_height()
        bounds = _rect(0, 0, w, h)
        snapshot.append_color(_BLACK, bounds)
        if self.texture is not None:
            if self.zoom >= 3:
                filt = Gsk.ScalingFilter.NEAREST       # pixel peeping
            elif self.zoom < 1:
                filt = Gsk.ScalingFilter.TRILINEAR     # smooth down-scaling
            else:
                filt = Gsk.ScalingFilter.LINEAR
            snapshot.push_clip(bounds)
            snapshot.append_scaled_texture(
                self.texture,
                filt,
                _rect(self.ox, self.oy, self.img_w * self.zoom, self.img_h * self.zoom),
            )
            snapshot.pop()
        elif self.message:
            layout = self.create_pango_layout(self.message)
            layout.set_alignment(Pango.Alignment.CENTER)
            tw, th = layout.get_pixel_size()
            snapshot.save()
            snapshot.translate(Graphene.Point().init((w - tw) / 2, (h - th) / 2))
            snapshot.append_layout(layout, _MESSAGE)
            snapshot.restore()

    # ------------------------------------------------------------------ input

    def set_cursor_hidden(self, hidden):
        self.cursor_hidden = hidden
        self._update_cursor()

    def _update_cursor(self):
        if self.cursor_hidden:
            self.set_cursor_from_name("none")
        elif self._drag_start is not None and self.can_pan:
            self.set_cursor_from_name("grabbing")
        elif self.can_pan:
            self.set_cursor_from_name("grab")
        else:
            self.set_cursor_from_name("default")

    def _on_motion(self, _ctrl, x, y):
        self.pointer = (x, y)

    def _on_scroll(self, ctrl, _dx, dy):
        if not self.has_image or dy == 0:
            return False
        fine = bool(ctrl.get_current_event_state() & Gdk.ModifierType.CONTROL_MASK)
        if ctrl.get_unit() == Gdk.ScrollUnit.WHEEL:
            factor = (FINE_STEP if fine else WHEEL_STEP) ** (-dy)
        else:  # smooth touchpad scrolling
            factor = math.exp(-dy * (0.003 if fine else 0.012))
        self.zoom_by(factor, self.pointer)
        return True

    def _on_drag_begin(self, _gesture, _x, _y):
        self._drag_start = (self.ox, self.oy)
        self._update_cursor()

    def _on_drag_update(self, _gesture, dx, dy):
        if self._drag_start is None or not self.can_pan:
            return
        self.ox = self._drag_start[0] + dx
        self.oy = self._drag_start[1] + dy
        self._clamp()
        self.queue_draw()
        self.emit("view-changed")

    def _on_drag_end(self, *_):
        self._drag_start = None
        self._update_cursor()

    def _on_click(self, _gesture, n_press, x, y):
        self.grab_focus()
        if n_press == 2:
            self.emit("double-click")

    def _on_pinch_begin(self, *_):
        self._pinch_start = self.zoom

    def _on_pinch(self, gesture, scale):
        if self._pinch_start is None:
            return
        ok, x, y = gesture.get_bounding_box_center()
        self.zoom_to(self._pinch_start * scale, (x, y) if ok else None)

    def _on_swipe(self, _gesture, vx, vy):
        if self.can_pan or abs(vx) < 400 or abs(vx) < abs(vy):
            return
        self.emit("swipe", 1 if vx < 0 else -1)
