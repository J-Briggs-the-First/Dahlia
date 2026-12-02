#!/usr/bin/env bash
# Install the viewer for the current user (no sudo needed).
#
#   ./install.sh               install / update
#   ./install.sh --default     install and make it the default image viewer
#   ./install.sh --uninstall   remove it again
#
# The app's name and ID are read from dahlia/__init__.py, so after a rebrand
# (tools/devkit.py rebrand) running this again replaces the old menu entry and icon.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
read_const() { sed -n "s/^$1 = \"\(.*\)\"$/\1/p" "$SRC/dahlia/__init__.py"; }
APP_ID="$(read_const APP_ID)"
APP_NAME="$(read_const APP_NAME)"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
PREFIX="$DATA_HOME/dahlia"
BIN="$HOME/.local/bin"
APPS="$DATA_HOME/applications"
ICONS="$DATA_HOME/icons/hicolor"
# The ID of the copy that is installed now (it differs after a rebrand).
OLD_ID="$(cat "$PREFIX/app-id" 2>/dev/null || echo "$APP_ID")"

refresh() {
  update-desktop-database -q "$APPS" 2>/dev/null || true
  gtk-update-icon-cache -q -t -f "$ICONS" 2>/dev/null || true
}

remove_entry() {  # $1 = app ID
  rm -f "$APPS/$1.desktop"
  find "$ICONS" -name "$1.*" -delete 2>/dev/null || true
}

if [[ "${1:-}" == "--uninstall" ]]; then
  rm -rf "$PREFIX"
  rm -f "$BIN/dahlia"
  remove_entry "$OLD_ID"
  remove_entry "$APP_ID"
  refresh
  echo "$APP_NAME removed."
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

# Program files
rm -rf "$PREFIX"
mkdir -p "$PREFIX" "$BIN" "$APPS"
cp -r "$SRC/dahlia" "$SRC/bin" "$PREFIX/"
mkdir -p "$PREFIX/data"
cp -r "$SRC/data/icons" "$PREFIX/data/"
find "$PREFIX" -name "__pycache__" -prune -exec rm -rf {} +
chmod +x "$PREFIX/bin/dahlia"
ln -sf "$PREFIX/bin/dahlia" "$BIN/dahlia"
echo "$APP_ID" > "$PREFIX/app-id"

# Icons and menu entry (dropping the old ones after a rebrand)
[[ "$OLD_ID" != "$APP_ID" ]] && remove_entry "$OLD_ID"
for dir in "$SRC"/data/icons/hicolor/*/apps; do
  size="$(basename "$(dirname "$dir")")"
  mkdir -p "$ICONS/$size/apps"
  cp "$dir"/"$APP_ID".* "$ICONS/$size/apps/"
done
sed "s|^Exec=.*|Exec=$BIN/dahlia %U|" "$SRC/data/$APP_ID.desktop" > "$APPS/$APP_ID.desktop"
refresh

if [[ "${1:-}" == "--default" || -n "$was_default" ]]; then
  mimes="$(grep '^MimeType=' "$APPS/$APP_ID.desktop" | cut -d= -f2 | tr ';' ' ')"
  # shellcheck disable=SC2086
  xdg-mime default "$APP_ID.desktop" $mimes
  echo "$APP_NAME is now the default image viewer."
fi

echo "$APP_NAME installed. Find it in Activities, or run: dahlia <image>"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "Note: $BIN is not on your PATH yet (log out and in once).";; esac
