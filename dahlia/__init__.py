"""Dahlia — a minimalist image viewer for Ubuntu (GTK 4 + Python)."""

import os

APP_ID = "io.github.J_Briggs_the_First.Dahlia"
APP_NAME = "Dahlia"
# "Make Dahlia the default" covers everyday photo and web formats only: design
# files (Photoshop, Illustrator, EPS) and camera RAW keep opening in their own apps.
DEFAULT_VIEWER_MIMES = [
    "image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp", "image/tiff",
    "image/svg+xml", "image/svg+xml-compressed", "image/heif", "image/heic", "image/avif",
    "image/jxl", "image/apng", "image/x-icon", "image/vnd.microsoft.icon", "image/x-tga",
    "image/x-portable-anymap", "image/x-portable-bitmap", "image/x-portable-graymap",
    "image/x-portable-pixmap", "image/x-xpixmap", "image/x-xbitmap", "image/jp2", "image/qoi",
]
# the top-bar (GNOME Shell) extension that install.sh adds
EXTENSION_UUID = "dahlia@j-briggs-the-first.github.io"
VERSION = "1.2.0"
REPO_URL = "https://github.com/J-Briggs-the-First/Dahlia"

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
# When run from a source checkout the data folder sits next to the package;
# the installer copies it to the same relative place.
DATA_DIR = os.path.join(os.path.dirname(PACKAGE_DIR), "data")
