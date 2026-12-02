"""Dahlia — a minimalist image viewer for Ubuntu (GTK 4 + Python)."""

import os

APP_ID = "io.github.J_Briggs_the_First.Dahlia"
APP_NAME = "Dahlia"
# the top-bar (GNOME Shell) extension that install.sh adds
EXTENSION_UUID = "dahlia@j-briggs-the-first.github.io"
VERSION = "1.0.0"

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
# When run from a source checkout the data folder sits next to the package;
# the installer copies it to the same relative place.
DATA_DIR = os.path.join(os.path.dirname(PACKAGE_DIR), "data")
