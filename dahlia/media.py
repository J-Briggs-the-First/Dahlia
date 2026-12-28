"""The keyboard's media keys (and the desktop's media controls) for slideshows,
through MPRIS, the interface music players use.

Dahlia is only listed there while a slideshow is on, or was paused from there,
so it doesn't take the keys from your music the rest of the time. It tells the
desktop "Slideshow" and nothing about the pictures."""

import os

from gi.repository import Gio, GLib

from . import APP_ID, APP_NAME

NAME = "org.mpris.MediaPlayer2.dahlia"
PATH = "/org/mpris/MediaPlayer2"
ROOT = "org.mpris.MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"

XML = f"""<node>
  <interface name="{ROOT}">
    <method name="Raise"/><method name="Quit"/>
    <property name="CanQuit" type="b" access="read"/>
    <property name="CanRaise" type="b" access="read"/>
    <property name="HasTrackList" type="b" access="read"/>
    <property name="Identity" type="s" access="read"/>
    <property name="DesktopEntry" type="s" access="read"/>
    <property name="SupportedUriSchemes" type="as" access="read"/>
    <property name="SupportedMimeTypes" type="as" access="read"/>
  </interface>
  <interface name="{PLAYER}">
    <method name="Next"/><method name="Previous"/><method name="Pause"/>
    <method name="PlayPause"/><method name="Stop"/><method name="Play"/>
    <method name="Seek"><arg type="x" direction="in"/></method>
    <method name="SetPosition"><arg type="o" direction="in"/><arg type="x" direction="in"/></method>
    <method name="OpenUri"><arg type="s" direction="in"/></method>
    <property name="PlaybackStatus" type="s" access="read"/>
    <property name="Rate" type="d" access="read"/>
    <property name="MinimumRate" type="d" access="read"/>
    <property name="MaximumRate" type="d" access="read"/>
    <property name="Volume" type="d" access="read"/>
    <property name="Position" type="x" access="read"/>
    <property name="Metadata" type="a{{sv}}" access="read"/>
    <property name="CanGoNext" type="b" access="read"/>
    <property name="CanGoPrevious" type="b" access="read"/>
    <property name="CanPlay" type="b" access="read"/>
    <property name="CanPause" type="b" access="read"/>
    <property name="CanSeek" type="b" access="read"/>
    <property name="CanControl" type="b" access="read"/>
  </interface>
</node>"""


class MediaKeys:
    """One per app. It controls the window whose slideshow started last."""

    def __init__(self, app):
        self.app = app
        self.window = None
        self._bus = None
        self._objects = []
        self._owner = 0
        self._pausing = False
        # (the tests' private instances get names of their own)
        self.name = NAME + os.environ.get("DAHLIA_APP_ID_SUFFIX", "")

    # ------------------------------------------------- told by the window

    def slideshow_changed(self, window, on):
        if on:
            self.window = window
            self._register()
            self._announce()
        elif window is self.window:
            if self._pausing:
                self._announce()          # stays listed, so Play can resume
            else:
                self.release()

    def window_closed(self, window):
        if window is self.window:
            self.release()

    def release(self):
        self.window = None
        if self._owner:
            Gio.bus_unown_name(self._owner)
            self._owner = 0
        for number in self._objects:
            self._bus.unregister_object(number)
        self._objects = []

    # ------------------------------------------------------------ the bus

    def _register(self):
        if self._objects:
            return
        try:
            self._bus = self._bus or Gio.bus_get_sync(Gio.BusType.SESSION, None)
            for interface in Gio.DBusNodeInfo.new_for_xml(XML).interfaces:
                self._objects.append(self._bus.register_object(
                    PATH, interface, self._on_call, self._on_get, None))
            self._owner = Gio.bus_own_name_on_connection(
                self._bus, self.name, Gio.BusNameOwnerFlags.NONE, None, None)
        except GLib.Error:
            pass                          # no session bus: no media keys

    def _playing(self):
        return bool(self.window is not None and self.window.slideshow_running)

    def _status(self):
        return GLib.Variant("s", "Playing" if self._playing() else "Paused")

    def _announce(self):
        if self._objects:
            self._bus.emit_signal(
                None, PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                GLib.Variant("(sa{sv}as)", (PLAYER, {"PlaybackStatus": self._status()}, [])))

    def _on_get(self, _bus, _sender, _path, interface, prop):
        if prop == "PlaybackStatus":
            return self._status()
        if prop == "Metadata":
            return GLib.Variant("a{sv}", {
                "mpris:trackid": GLib.Variant("o", "/io/github/dahlia/slideshow"),
                "xesam:title": GLib.Variant("s", "Slideshow")})
        kind, value = {
            "CanQuit": ("b", False), "CanRaise": ("b", True), "HasTrackList": ("b", False),
            "Identity": ("s", APP_NAME), "DesktopEntry": ("s", APP_ID),
            "SupportedUriSchemes": ("as", []), "SupportedMimeTypes": ("as", []),
            "Rate": ("d", 1.0), "MinimumRate": ("d", 1.0), "MaximumRate": ("d", 1.0),
            "Volume": ("d", 1.0), "Position": ("x", 0), "CanSeek": ("b", False),
        }.get(prop, ("b", True))          # CanPlay, CanPause, CanGoNext …
        return GLib.Variant(kind, value)

    def _on_call(self, _bus, _sender, _path, _interface, method, _params, invocation):
        invocation.return_value(None)
        win = self.window
        if win is None:
            return
        playing = self._playing()
        if method == "Raise":
            win.present()
        elif method in ("Next", "Previous"):
            win.slideshow_step(1 if method == "Next" else -1)
        elif method == "Play" or (method == "PlayPause" and not playing):
            win.start_slideshow()
        elif method in ("Pause", "PlayPause") and playing:
            self._pausing = True
            win.stop_slideshow()
            self._pausing = False
        elif method == "Stop":
            win.stop_slideshow()
            self.release()
