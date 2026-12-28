#!/usr/bin/env bash
# Build Dahlia as an Ubuntu/Debian package, to install on another computer:
#
#   tools/package-deb.sh          → dist/dahlia_<version>_all.deb
#
# Then, on that computer (apt fetches what it needs):
#   sudo apt install ./dahlia_<version>_all.deb
#
# Packages the source folder as it is now, uncommitted changes included.
# install.sh is the per-user install; this is the system-wide one.
set -euo pipefail

SRC="$(cd "$(dirname "$0")/.." && pwd)"
read_const() { sed -n "s/^$1 = \"\(.*\)\"$/\1/p" "$SRC/dahlia/__init__.py"; }
APP_ID="$(read_const APP_ID)"
APP_NAME="$(read_const APP_NAME)"
EXT_UUID="$(read_const EXTENSION_UUID)"
VERSION="$(read_const VERSION)"
REPO_URL="$(read_const REPO_URL)"

umask 022
ROOT="$(mktemp -d)"
trap 'rm -rf "$ROOT"' EXIT
chmod 755 "$ROOT"
SHARE="$ROOT/usr/share"
PREFIX="$SHARE/dahlia"
EXT="$SHARE/gnome-shell/extensions/$EXT_UUID"
mkdir -p "$ROOT/DEBIAN" "$ROOT/usr/bin" "$PREFIX/data" "$SHARE/applications" \
         "$SHARE/mime/packages" "$SHARE/icons" "$EXT/icons" "$EXT/fluidity"

# Program files, laid out as in the source folder
cp -r "$SRC/dahlia" "$SRC/bin" "$PREFIX/"
cp -r "$SRC/data/icons" "$SRC/data/fluidity" "$PREFIX/data/"
find "$PREFIX" -name "__pycache__" -prune -exec rm -rf {} +
ln -s ../share/dahlia/bin/dahlia "$ROOT/usr/bin/dahlia"

# Menu entries, icons, file types
cp "$SRC/data/$APP_ID.desktop" "$SRC/data/$APP_ID.Studio.desktop" "$SHARE/applications/"
cp -r "$SRC/data/icons/hicolor" "$SHARE/icons/"
cp "$SRC/data/dahlia-mime.xml" "$SHARE/mime/packages/dahlia.xml"

# GNOME top bar (each person switches it on in Settings ▸ Desktop)
for f in metadata.json extension.js fluidity.js stylesheet.css; do
  sed -e "s|@APP_ID@|$APP_ID|g" -e "s|@APP_NAME@|$APP_NAME|g" "$SRC/gnome-extension/$f" > "$EXT/$f"
done
cp "$SRC/data/$APP_ID-symbolic.svg" "$EXT/icons/dahlia-symbolic.svg"
cp -r "$SRC/data/fluidity/shaders" "$SRC/data/fluidity/models" \
      "$SRC/data/fluidity/presets.json" "$EXT/fluidity/"

chmod -R u=rwX,go=rX "$ROOT"
chmod 755 "$PREFIX/bin/dahlia"

cat > "$ROOT/DEBIAN/control" <<CONTROL
Package: dahlia
Version: $VERSION
Architecture: all
Maintainer: $APP_NAME contributors <noreply@dahlia.invalid>
Installed-Size: $(du -sk "$ROOT/usr" | cut -f1)
Depends: python3 (>= 3.10), python3-gi, python3-gi-cairo, gir1.2-gtk-4.0 (>= 4.10), gir1.2-gdkpixbuf-2.0, gir1.2-graphene-1.0, librsvg2-common
Recommends: python3-pil, ffmpeg, ghostscript, poppler-utils, webp-pixbuf-loader, heif-gdk-pixbuf
Suggests: libreoffice-draw
Section: graphics
Priority: optional
Homepage: $REPO_URL
Description: A minimalist image viewer: the picture first
 $APP_NAME opens images with the controls out of the way, with an explorer panel,
 slideshows, stars and categories, and moving desktop backgrounds.
CONTROL

mkdir -p "$SRC/dist"
DEB="$SRC/dist/dahlia_${VERSION}_all.deb"
dpkg-deb --root-owner-group --build "$ROOT" "$DEB" >/dev/null
echo "Done: $DEB"
echo "Install it with:  sudo apt install $DEB"
echo "Remove it with:   sudo apt remove dahlia"
