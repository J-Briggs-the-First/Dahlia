# Dahlia

A minimalist image viewer for Ubuntu. The picture comes first: a black screen, the image edge to
edge, and the window maximised when it opens (the maximise / restore button works as usual).
The menu strip at the top and the control bar at the bottom appear only when you move the mouse,
and fade away with the cursor when you stop.

Built with **Python 3 + GTK 4** (PyGObject). Ubuntu 24.04 ships with everything it needs, so
there is nothing to compile and nothing to download. Images are drawn on the GPU and decoded on
background threads, and the images on either side of the current one are loaded in advance,
so Left / Right is instant.

## Install

```bash
./install.sh             # installs for your user only (~/.local), no sudo
./install.sh --default   # same, and makes Dahlia the default for image files
./install.sh --uninstall
```

Or run it straight from this folder: `bin/dahlia path/to/image.jpg`

## Using it

| Do this | To |
|---|---|
| **← / →** (also Page Up/Down, Space, Backspace, mouse back/forward buttons, touch swipe) | previous / next image in the folder |
| **Mouse wheel** / touchpad pinch | zoom at the pointer |
| Drag | pan when zoomed in |
| **Double-click** the picture | fullscreen on / off |
| **1** / **F** (or click the zoom %) | actual size / best fit |
| **+ / −** | zoom in / out |
| **R**, **Shift+R**, **H**, **V** | rotate right / left, flip horizontally / vertically |
| **F11**, **F5**, **Esc** | fullscreen, slideshow, leave either |
| **Delete** | move to Trash |
| **Ctrl+S**, **Ctrl+Shift+S**, **Ctrl+P**, **Ctrl+F8** | save, export as, print, set as wallpaper |
| **Ctrl+I**, **Alt+Enter** | image properties (incl. camera EXIF), file properties |
| **Ctrl+,** | Settings |
| **F1** | all keyboard shortcuts (in Settings) |

Menus: **File** (Open, **Open Recent**, Save, Export As, Print, Set as Wallpaper, Open With,
Show in Folder, Properties, Move to Trash, Close), **Edit** (Copy Image, Copy Path, **Settings**),
**View** (zoom, Slideshow, Fullscreen), **Go**, **Image** (rotate, flip, Image Properties),
**Help** (Keyboard Shortcuts, About).

**Open Recent** lists the images you look at most, most viewed first (slideshows don't count).
It's kept only on this computer, in `~/.local/state/dahlia/recent.json`, and can be cleared or
switched off in Settings.

**Settings** (Edit ▸ Settings) has only what's worth changing: how quickly the controls hide,
slideshow speed, whether → loops back to the first image, whether to ask before moving to the
Trash, the recent list, and a button to make Dahlia your default image viewer. Its second tab
lists every keyboard shortcut. Settings are saved straight away in `~/.config/dahlia/settings.json`.

Reads PNG, JPEG, GIF (animated too), WebP, SVG, TIFF, BMP, HEIC/AVIF, ICO, TGA, PNM, XPM and others
your system has loaders for. It writes PNG, JPEG, WebP, TIFF, BMP and ICO. Photos are turned
upright using their EXIF orientation. The folder is watched, so files added or removed while
you're viewing show up straight away.

Note: rotating and then saving re-encodes the file and does not keep its EXIF metadata. Use
Export As if you want to keep the original.

## DevKit: tools for working on Dahlia

`tools/devkit.py` is a set of helpers for developing Dahlia:

```bash
tools/devkit.py doctor          # check this machine has everything needed
tools/devkit.py gallery         # make test-gallery/: every format, huge and tiny images, EXIF, animated GIF, broken file…
tools/devkit.py run IMAGE       # run Dahlia and restart it every time you save a source file
tools/devkit.py test            # 38 automated checks with real key presses and mouse wheel, in an off-screen display
tools/devkit.py shot IMAGE      # screenshot of the app showing IMAGE (add --bar to show the bottom bar;
                                # open dialogs and menus are saved next to it)
tools/devkit.py icons           # re-render data/icons from the SVG icon
tools/devkit.py rebrand …       # new name, app ID, icon or icon colour in one step (below)
```

`test` and `shot` run inside a private off-screen X display (Xvfb) with their own settings and
recent list, so they never touch your desktop or your real settings.

## Rebranding (new name, icon or colour)

```bash
tools/devkit.py rebrand --color pink --preview          # look first: writes icon-preview.png, changes nothing
tools/devkit.py rebrand --name "New Name" --color pink
tools/devkit.py rebrand --icon client-logo.svg --name "New Name" --id io.github.example.NewName
./install.sh                                            # updates the installed app
```

- `--color` takes a name (pink, rose, magenta, purple, blue, teal, green, gold, …) or an exact hex
  such as `"#ff8fc8"`. It recolours the coloured parts of the icon (greys and blacks stay put —
  for the dahlia that's the amber centre) and the app's accent colour follows.
- `--name` changes what people see: title, menus, About, Activities and this README.
- `--id` is the internal reverse-DNS ID, used for the icon and menu-entry file names. It's optional.
- The previous icon is kept in `data/backups/`. Running `./install.sh` afterwards replaces the old
  menu entry, and if the old version was your default image viewer, the new one becomes the default.

## Layout

```
bin/dahlia          launcher
dahlia/app.py       application, menus, accelerators
dahlia/window.py    window, auto-hiding bars, navigation, recent menu, save/print/wallpaper/trash
dahlia/canvas.py    GPU image canvas: zoom, pan, animation
dahlia/loader.py    folder scan, natural sort, background decoding + cache
dahlia/settings.py  settings and the most-viewed list (small JSON files)
dahlia/dialogs.py   properties, Settings (with keyboard shortcuts), about
dahlia/style.css    the black look
data/               icon (SVG + PNG sizes) and .desktop entry
tools/devkit.py     developer tools
```
