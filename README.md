<p align="center">
  <img src="data/icons/hicolor/128x128/apps/io.github.J_Briggs_the_First.Dahlia.png" width="96" height="96" alt="Dahlia icon">
</p>

<h1 align="center">Dahlia</h1>

A minimalist image viewer for Ubuntu. The picture comes first: a black screen, the image edge to
edge, and the window maximised when it opens (the maximise / restore button works as usual).
The menu strip at the top and the control bar at the bottom appear only when you move the mouse,
and fade away with the cursor when you stop.

Built with **Python 3 + GTK 4** (PyGObject). Ubuntu 24.04 ships with everything it needs, so
there is nothing to compile and nothing to download. Images are drawn on the GPU and decoded on
background threads, and the images on either side of the current one are loaded in advance,
so Left / Right is instant.

**What's in it:** a black, edge-to-edge viewer · ← → through the folder · wheel zoom ·
double-click for fullscreen · ☆ **Pin as Important** · **Open Pinned** and **Open Recent**
(most viewed) · a **top-bar dahlia** with your pinned images · **one window or many** ·
a **command line** · print, wallpaper, export, properties with camera details.

![Dahlia with its menu strip and controls showing](screens/1.jpg)

<p align="center"><sub>Move the mouse and the menus and controls fade in. Stop, and they fade out with the cursor.</sub></p>

## Install

```bash
./install.sh               # installs for your user only (~/.local), no sudo, with the top-bar dahlia
./install.sh --default     # …and makes Dahlia the default for image files
./install.sh --no-topbar   # …without the top-bar dahlia
./install.sh --uninstall   # removes it (your settings, pins and recent list are kept)
```

Or run it straight from this folder: `bin/dahlia path/to/image.jpg`

The top-bar dahlia appears the next time GNOME Shell starts: log out and back in once
(on X11 you can also press **Alt+F2**, type **r** and press **Enter**).

## Using it

| Do this | To |
|---|---|
| **← / →** (also Page Up/Down, Space, Backspace, mouse back/forward buttons, touch swipe) | previous / next image in the folder |
| **Mouse wheel** / touchpad pinch | zoom at the pointer |
| Drag | pan when zoomed in |
| **Double-click** the picture | fullscreen on / off |
| **S**, or click the ☆ next to the file name | pin the image as **Important** (the star turns gold) |
| **1** / **F** (or click the zoom %) | actual size / best fit |
| **+ / −** | zoom in / out |
| **R**, **Shift+R**, **H**, **V** | rotate right / left, flip horizontally / vertically |
| **F11**, **F5**, **Esc** | fullscreen, slideshow, leave either |
| **Delete** | move to Trash |
| **Ctrl+S**, **Ctrl+Shift+S**, **Ctrl+P**, **Ctrl+F8** | save, export as, print, set as wallpaper |
| **Ctrl+I**, **Alt+Enter** | image properties (incl. camera EXIF), file properties |
| **Ctrl+N**, **Ctrl+W** | new window, close window |
| **Ctrl+,** | Settings |
| **F1** | all keyboard shortcuts (in Settings) |

Menus: **File** (New Window, Open, **Open Pinned**, **Open Recent**, Save, Export As, Print,
Set as Wallpaper, Open With, Show in Folder, Properties, Move to Trash, Close Window, Quit),
**Edit** (Copy Image, Copy Path, **Settings**), **View** (zoom, Slideshow, Fullscreen), **Go**,
**Image** (**Pin as Important**, rotate, flip, Image Properties), **Help** (Keyboard Shortcuts, About).

### Pin as Important

Next to the file name in the menu strip is a quiet outline star. Click it, or press **S**, and it
turns gold: the image is pinned as Important. While the controls are hidden, a small gold star
stays in the corner so you can still tell. Pinned images are listed under **File ▸ Open Pinned**,
at the top of the top-bar menu, and in Settings, where each can be unpinned.

**Open Recent** lists the images you look at most, most viewed first (slideshows don't count).
Pins and the recent list are kept only on this computer, in `~/.local/state/dahlia/`.

### One window or many

By default Dahlia reuses one window: opening another image from Files or the terminal shows it
there. Turn on **Settings ▸ Windows & Files ▸ Open each image in its own window** and every image
you open gets its own window, so several can be open at once. **File ▸ New Window** (Ctrl+N)
always opens a second window on the current image, which is handy for comparing. All windows are
one running Dahlia, so pins, recent images and settings stay in step between them.

### Settings

**Edit ▸ Settings** (Ctrl+,) has only what's worth changing, on five short pages:

- **Viewing** — how quickly the controls hide, the order ← → go in (name, newest or oldest
  first), loop around at the end of a folder, slideshow speed.
- **Windows & Files** — one window or many; ask before moving to the Trash.
- **Pinned & Recent** — your pinned images (unpin any of them), remember recent images, clear them.
- **Desktop** — show Dahlia in the top bar; make Dahlia your default image viewer.
- **Keyboard Shortcuts** — every key and mouse action (also **F1**).

Settings are saved straight away in `~/.config/dahlia/settings.json`.

Reads PNG, JPEG, GIF (animated too), WebP, SVG, TIFF, BMP, HEIC/AVIF, ICO, TGA, PNM, XPM and others
your system has loaders for. It writes PNG, JPEG, WebP, TIFF, BMP and ICO. Photos are turned
upright using their EXIF orientation. The folder is watched, so files added or removed while
you're viewing show up straight away.

Note: rotating and then saving re-encodes the file and does not keep its EXIF metadata. Use
Export As if you want to keep the original.

## The top bar

<img align="right" src="data/icons/hicolor/symbolic/apps/io.github.J_Briggs_the_First.Dahlia-symbolic.svg" width="32" alt="">

`install.sh` adds a small GNOME Shell extension that puts a monochrome dahlia in the top bar,
**second from the left**, straight after Activities. Click it for:

- **Important** — your pinned images (gold stars), newest first
- **Most viewed** — your five most-viewed images
- **Open Image…**, **New Window** and **Settings**

The menu reads the same files as the viewer, fresh each time it opens. It can be switched off in
**Settings ▸ Desktop**, or left out with `./install.sh --no-topbar`. Dahlia's dock icon has
the same New Window, Open Image… and Settings items when you right-click it. If you also keep
another extension in the left of the top bar (such as Empress), whichever starts last takes
the second place.

## Command line

```
dahlia [OPTION…] [FILE or FOLDER…]

  dahlia photo.jpg               open an image, with the rest of its folder
  dahlia ~/Pictures/Holiday      open the first image in a folder
  dahlia -n a.jpg b.jpg          open each in a new window
  dahlia -f -s ~/Pictures        fullscreen slideshow of a folder
  dahlia --pin a.jpg b.jpg       pin as Important without opening them
  dahlia --list-pinned           print the pinned images, newest first

  -n, --new-window     Open in a new window
  -f, --fullscreen     Start in fullscreen
  -s, --slideshow      Start a slideshow of the folder
  -o, --open-dialog    Show the Open dialog
      --settings       Show Settings
  -p, --pin            Pin FILEs as Important (doesn't open them)
  -u, --unpin          Unpin FILEs
      --list-pinned    Print the pinned images, newest first
      --list-recent    Print the most-viewed images, with view counts
  -v, --version        Print the version
  -h, --help           Show all of this
```

If Dahlia is already running, the command is passed to it (so `dahlia --pin` updates the open
window's star straight away); otherwise it starts.

## Screenshots

Nothing but the picture until you move the mouse:

<p>
  <img src="screens/2.jpg" width="32%" alt="Screenshot 2">
  <img src="screens/3.jpg" width="32%" alt="Screenshot 3">
  <img src="screens/4.jpg" width="32%" alt="Screenshot 4">
</p>
<p>
  <img src="screens/5.jpg" width="32%" alt="Screenshot 5">
  <img src="screens/6.jpg" width="32%" alt="Screenshot 6">
</p>

## DevKit: tools for working on Dahlia

`tools/devkit.py` is a set of helpers for developing Dahlia:

```bash
tools/devkit.py doctor          # check this machine has everything needed
tools/devkit.py gallery         # make test-gallery/: every format, huge and tiny images, EXIF, animated GIF, broken file…
tools/devkit.py run IMAGE       # run Dahlia and restart it every time you save a source file
tools/devkit.py test            # 49 automated checks with real key presses and mouse wheel, in an off-screen display
tools/devkit.py shot IMAGE      # screenshot of the app showing IMAGE (add --bar to show the bottom bar;
                                # open dialogs and menus are saved next to it)
tools/devkit.py icons           # re-render data/icons from the SVG icon
tools/devkit.py rebrand …       # new name, app ID, icon or icon colour in one step (below)
tools/devkit.py screens IMG…    # regenerate screens/1.jpg, 2.jpg … for this README
tools/devkit.py topbar          # try the top-bar extension in a GNOME Shell window, without logging out
python3 tools/make_symbolic_icon.py data/io.github.J_Briggs_the_First.Dahlia-symbolic.svg
                                # redraw the monochrome dahlia, then run `devkit.py icons`
```

`test` and `shot` run inside a private off-screen X display (Xvfb) as their own Dahlia instance
with their own settings, pins and recent list, so they never touch your desktop, a Dahlia you have
open, or your real settings. `topbar` does the same for GNOME Shell: a throwaway home folder in a
window of its own.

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
dahlia/app.py       application, windows, menus, accelerators, command line
dahlia/window.py    window, auto-hiding bars, navigation, star, pinned/recent menus, file actions
dahlia/canvas.py    GPU image canvas: zoom, pan, animation
dahlia/loader.py    folder scan, natural sort, background decoding + cache
dahlia/settings.py  settings, pinned images and the most-viewed list (small JSON files)
dahlia/dialogs.py   properties, Settings (with keyboard shortcuts), about
dahlia/style.css    the black look
gnome-extension/    the top-bar dahlia (GNOME Shell 45–48)
data/               icons (colour, PNG sizes, monochrome) and .desktop entry
screens/            README screenshots
tools/devkit.py     developer tools
tools/make_symbolic_icon.py   draws the monochrome dahlia
```
