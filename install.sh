#!/usr/bin/env bash
# Install the viewer for the current user (no sudo needed).
#
#   ./install.sh               install / update (with the top-bar extension)
#   ./install.sh --default     …and make it the default image viewer
#   ./install.sh --no-topbar   …without the GNOME top-bar extension
#   ./install.sh --uninstall   remove it again
#
# The app's name and ID are read from dahlia/__init__.py, so after a rebrand
# (tools/devkit.py rebrand) running this again replaces the old menu entry and icon.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
read_const() { sed -n "s/^$1 = \"\(.*\)\"$/\1/p" "$SRC/dahlia/__init__.py"; }
APP_ID="$(read_const APP_ID)"
APP_NAME="$(read_const APP_NAME)"
EXT_UUID="$(read_const EXTENSION_UUID)"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
PREFIX="$DATA_HOME/dahlia"
BIN="$HOME/.local/bin"
APPS="$DATA_HOME/applications"
MIME="$DATA_HOME/mime"
ICONS="$DATA_HOME/icons/hicolor"
EXT_DIR="$DATA_HOME/gnome-shell/extensions/$EXT_UUID"
# The ID of the copy that is installed now (it differs after a rebrand).
OLD_ID="$(cat "$PREFIX/app-id" 2>/dev/null || echo "$APP_ID")"

make_default="" topbar=1 uninstall=""
for arg in "$@"; do
  case "$arg" in
    --default) make_default=1 ;;
    --no-topbar) topbar="" ;;
    --uninstall) uninstall=1 ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg (try --help)" >&2; exit 2 ;;
  esac
done

refresh() {
  update-mime-database "$MIME" 2>/dev/null || true
  update-desktop-database -q "$APPS" 2>/dev/null || true
  gtk-update-icon-cache -q -t -f "$ICONS" 2>/dev/null || true
}

remove_entry() {  # $1 = app ID
  rm -f "$APPS/$1.desktop" "$APPS/$1.Studio.desktop"
  find "$ICONS" \( -name "$1.*" -o -name "$1-symbolic.*" \) -delete 2>/dev/null || true
}

# Turn the top-bar extension on or off in GNOME's list of enabled extensions.
set_topbar_enabled() {  # $1 = 1 to enable, "" to disable
  python3 - "$EXT_UUID" "$1" <<'EOF' || true
import sys
from gi.repository import Gio
uuid, on = sys.argv[1], sys.argv[2] == "1"
source = Gio.SettingsSchemaSource.get_default()
if source is None or source.lookup("org.gnome.shell", True) is None:
    sys.exit(0)                      # not GNOME: nothing to do
s = Gio.Settings.new("org.gnome.shell")
enabled = [u for u in s.get_strv("enabled-extensions") if u != uuid]
if on:
    enabled.append(uuid)
    s.set_strv("disabled-extensions", [u for u in s.get_strv("disabled-extensions") if u != uuid])
s.set_strv("enabled-extensions", enabled)
Gio.Settings.sync()
EOF
}

if [[ -n "$uninstall" ]]; then
  # ($PREFIX/fluidity holds your own Fluidity scenes: it stays)
  rm -rf "$PREFIX/bin" "$PREFIX/dahlia" "$PREFIX/data" "$PREFIX/app-id" "$EXT_DIR"
  rmdir "$PREFIX" 2>/dev/null || true
  rm -f "$BIN/dahlia" "$MIME/packages/dahlia.xml"
  find "$ICONS" -name "application-x-dahlia-fluidity.*" -delete 2>/dev/null || true
  remove_entry "$OLD_ID"
  remove_entry "$APP_ID"
  set_topbar_enabled ""
  refresh
  echo "$APP_NAME removed. (Your settings, pins and recent list are kept in ~/.config/dahlia and ~/.local/state/dahlia.)"
  exit 0
fi

python3 - "$APP_NAME" <<'EOF'
import sys
try:
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk
    assert (Gtk.get_major_version(), Gtk.get_minor_version()) >= (4, 10)
except Exception:
    sys.exit(f"{sys.argv[1]} needs GTK 4.10+ for Python:  sudo apt install python3-gi gir1.2-gtk-4.0")
EOF

# Was the old copy the default viewer? Then the renamed one should be too.
was_default=""
if [[ "$OLD_ID" != "$APP_ID" ]] && command -v xdg-mime >/dev/null \
   && [[ "$(xdg-mime query default image/jpeg 2>/dev/null)" == "$OLD_ID.desktop" ]]; then
  was_default=1
fi

# Program files (only ours: $PREFIX/fluidity holds your own Fluidity scenes)
rm -rf "$PREFIX/bin" "$PREFIX/dahlia" "$PREFIX/data"
mkdir -p "$PREFIX" "$BIN" "$APPS"
cp -r "$SRC/dahlia" "$SRC/bin" "$PREFIX/"
mkdir -p "$PREFIX/data"
cp -r "$SRC/data/icons" "$SRC/data/fluidity" "$PREFIX/data/"
find "$PREFIX" -name "__pycache__" -prune -exec rm -rf {} +
chmod +x "$PREFIX/bin/dahlia"
ln -sf "$PREFIX/bin/dahlia" "$BIN/dahlia"
echo "$APP_ID" > "$PREFIX/app-id"

# Icons and menu entry (dropping the old ones after a rebrand)
[[ "$OLD_ID" != "$APP_ID" ]] && remove_entry "$OLD_ID"
for dir in "$SRC"/data/icons/hicolor/*/apps; do
  size="$(basename "$(dirname "$dir")")"
  mkdir -p "$ICONS/$size/apps"
  cp "$dir"/"$APP_ID"* "$ICONS/$size/apps/"
done
# the icon's colours, if you chose others in Settings ▸ Desktop
PYTHONPATH="$PREFIX" python3 -c "from dahlia import icons; icons.apply_saved()" 2>/dev/null || true
# the red dahlia on .fluidity files
for dir in "$SRC"/data/icons/hicolor/*/mimetypes; do
  [[ -d "$dir" ]] || continue
  size="$(basename "$(dirname "$dir")")"
  mkdir -p "$ICONS/$size/mimetypes"
  cp "$dir"/* "$ICONS/$size/mimetypes/"
done
# file types Ubuntu doesn't know yet (Affinity, Clip Studio, InDesign, Sketch …)
mkdir -p "$MIME/packages"
cp "$SRC/data/dahlia-mime.xml" "$MIME/packages/dahlia.xml"
# Design files (XCF, CorelDRAW, EMF …) that another app already opens keep
# opening in it: note those apps before Dahlia's entry lists new types.
keep_defaults="$(mktemp)"
python3 - "$APPS/$APP_ID.desktop" "$SRC/data/$APP_ID.desktop" "$APP_ID" "$SRC" > "$keep_defaults" <<'PY'
import sys
from gi.repository import Gio, GLib
installed, source, app_id, src = sys.argv[1:]
sys.path.insert(0, src)
from dahlia import DEFAULT_VIEWER_MIMES

def mimes(path):
    kf = GLib.KeyFile()
    try:
        kf.load_from_file(path, GLib.KeyFileFlags.NONE)
        return set(kf.get_string_list("Desktop Entry", "MimeType"))
    except GLib.Error:
        return set()

for mime in sorted(mimes(source) - mimes(installed) - set(DEFAULT_VIEWER_MIMES)):
    app = Gio.AppInfo.get_default_for_type(mime, False)
    if app is not None and app.get_id() != f"{app_id}.desktop":
        print(mime, app.get_id())
PY
# every Exec line (the app and its New Window / Open / Settings actions)
sed "s|^Exec=dahlia|Exec=$BIN/dahlia|" "$SRC/data/$APP_ID.desktop" > "$APPS/$APP_ID.desktop"
# Dahlia Fluidity Studio: its own entry in Activities
sed "s|^Exec=dahlia|Exec=$BIN/dahlia|" "$SRC/data/$APP_ID.Studio.desktop" > "$APPS/$APP_ID.Studio.desktop"
refresh
while read -r mime app; do
  if [[ "$(xdg-mime query default "$mime" 2>/dev/null)" == "$APP_ID.desktop" ]]; then
    xdg-mime default "$app" "$mime"
  fi
done < "$keep_defaults"
rm -f "$keep_defaults"

if [[ -n "$make_default" || -n "$was_default" ]]; then
  # everyday photo and web formats only: design files and camera RAW keep their own apps
  mimes="$(cd "$SRC" && python3 -c 'from dahlia import DEFAULT_VIEWER_MIMES as m; print(" ".join(m))')"
  # shellcheck disable=SC2086
  xdg-mime default "$APP_ID.desktop" $mimes
  echo "$APP_NAME is now the default image viewer."
fi

# GNOME top bar
if [[ -n "$topbar" ]]; then
  rm -rf "$EXT_DIR"
  mkdir -p "$EXT_DIR/icons"
  for f in metadata.json extension.js fluidity.js stylesheet.css; do
    sed -e "s|@APP_ID@|$APP_ID|g" -e "s|@APP_NAME@|$APP_NAME|g" "$SRC/gnome-extension/$f" > "$EXT_DIR/$f"
  done
  cp "$SRC/data/$APP_ID-symbolic.svg" "$EXT_DIR/icons/dahlia-symbolic.svg"
  # Fluidity: the shaders and models the desktop is drawn with
  mkdir -p "$EXT_DIR/fluidity"
  cp -r "$SRC/data/fluidity/shaders" "$SRC/data/fluidity/models" \
        "$SRC/data/fluidity/presets.json" "$EXT_DIR/fluidity/"
  set_topbar_enabled 1
  echo "Top bar: installed and switched on. It appears the next time GNOME starts:"
  echo "         log out and back in (on X11 you can also press Alt+F2, type r, press Enter)."
else
  rm -rf "$EXT_DIR"
  set_topbar_enabled ""
fi

echo "$APP_NAME installed. Find it in Activities, or run: dahlia <image>   (dahlia --help for more)"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "Note: $BIN is not on your PATH yet (log out and in once).";; esac
# A copy started before this install keeps running the old code until it quits.
if pgrep -u "$(id -u)" -f "$PREFIX/bin/dahlia|$BIN/dahlia" >/dev/null 2>&1; then
  echo "Note: $APP_NAME is running from before this install. Quit it (Ctrl+Q) and open it again to get the update."
fi
