<p align="center">
  <img src="data/icons/hicolor/256x256/apps/io.github.J_Briggs_the_First.Dahlia.png" width="200" height="200" alt="Dahlia">
</p>

<h1 align="center">Dahlia</h1>

<p align="center">
  <b>A minimalist image viewer for Ubuntu.</b><br>
  A black screen, the picture edge to edge, and controls only when you move the mouse.
</p>

<p align="center">
  Version 1.2.0 ·
  <a href="https://github.com/J-Briggs-the-First/Dahlia">Source code</a> ·
  <a href="https://github.com/J-Briggs-the-First/Dahlia/issues">Report a problem</a> ·
  <a href="#built-with">Built with</a>
</p>

![Dahlia showing a photo, with its menus and controls visible](screens/1.jpg)

---

## Install

```bash
git clone https://github.com/J-Briggs-the-First/Dahlia.git
cd Dahlia
./install.sh
```

That's it: Dahlia is in Activities, and `dahlia` works in a terminal. Nothing is installed
system-wide and you don't need `sudo`.

To see the **top-bar icon**, restart GNOME once (see [Restart GNOME](#restart-gnome)).

| Command | What it does |
|---|---|
| `./install.sh` | Install, or update after you change or pull the code |
| `./install.sh --default` | Also make Dahlia the default viewer for everyday image files |
| `./install.sh --no-topbar` | Install without the top-bar icon |
| `./install.sh --uninstall` | Remove Dahlia (your stars, recent list and settings are kept) |

### Install on another computer (.deb)

Build a package here:

```bash
tools/package-deb.sh
```

Copy `dist/dahlia_<version>_all.deb` to the other computer and install it there. apt fetches
what it needs:

```bash
sudo apt install ./dahlia_<version>_all.deb
```

It installs for everyone on that computer, and `sudo apt remove dahlia` takes it off again. For
the top-bar icon, log out and in once, then turn it on in Dahlia's Settings ▸ Desktop. Don't use
both this and `./install.sh` on one computer: your own copy would hide the package's. Your
pictures, stars and settings are not in the package.

**Needs:** Ubuntu 24.04 or another GNOME 45–48 desktop with GTK 4 (Ubuntu has it). The extra
formats use tools Ubuntu usually has already; to make sure you have them all:

```bash
sudo apt install ffmpeg python3-pil ghostscript poppler-utils
```

CorelDRAW, Visio, Publisher and EMF files are drawn by LibreOffice. Ubuntu's desktop includes
it; if yours doesn't, add `sudo apt install libreoffice-draw`.

### On your phone

Dahlia also runs on Android and iPhone. It shows your albums, starred pictures and
[categories](#categories), with a swipe-through viewer, pinch-zoom, info, slideshows, share and
delete. It's in `mobile/`; see [mobile/README.md](mobile/README.md) to build it and put it on your
phone. Android builds on this computer; an iPhone build needs a Mac. To take your stars and
categories with you, see [Send to your phone](#send-to-your-phone).

---

## Using Dahlia

Open an image by double-clicking it in Files (once Dahlia is the default), with **Ctrl+O**, by
dragging it onto the window, or with `dahlia photo.jpg`. Dahlia shows that image and lets you
step through the rest of its folder.

**The controls stay out of the way.** Move the mouse and the menu bar and control bar fade in;
stop, and they fade out with the cursor. They also come up briefly when you change image.

| To | Do this |
|---|---|
| Next / previous image | **→ / ←** (or Space / Backspace, or the mouse's side buttons) |
| Zoom | **Mouse wheel**. Hold **Ctrl** for small steps. Drag to move around. |
| Fit to screen / actual size | **F** / **1**, or click the zoom percentage |
| Fullscreen | **Double-click** the picture, or **F11**. **Esc** leaves. |
| Close the window | **Esc** (when you're not in fullscreen or a slideshow), or **Ctrl+W** |
| Rename, convert, copy… | **Right-click** the picture |
| Find pictures in other folders | **E** (or **F9**): the Explorer |
| See the whole folder | **G** |
| Camera settings over the picture | **I** |
| Star an image | **S**, or click the ☆ next to the file name |
| Slideshow | **F5** (**Esc** stops) |
| Rotate / flip | **R** and **Shift+R** / **H** and **V**, then **Ctrl+S** to save |
| Move to Trash, and undo | **Delete**, then **Ctrl+Z** |
| Settings | **Ctrl+,** |
| Every shortcut, and changing them | **F1** |

### Star your favourites

Press **S** (or click the ☆ beside the file name) and the star turns gold. Starred images are
under **File ▸ Open Pinned**, at the top of the [top-bar menu](#the-top-bar), and in
**Settings ▸ Pinned & Recent**, where you can unstar them.

The **Curated** menu keeps to your **12 most used** starred images (the ones you view most, plus
any you keep there). Pick one and ← / → step through the curated images alone, wherever they
are; **View Curated**, **Curated as a Grid** and **Curated Slideshow** show them all.

**More…** and **Manage Curated…** (or `dahlia --curated`) open the **Curated** window. It shows
every curated image as a card: first the ones on the menu, then the rest under **More**. From
there you can:

- **Add** images, several at once (**Ctrl+O**);
- **Edit** one (**F2**, or ⋮ ▸ **Edit…**): give it a title of your own, shown instead of its
  file name, and keep it **always on the menu**, marked with a pin;
- **Remove** one (**Delete**, or ⋮ ▸ **Remove from Curated**), with **Undo** (**Ctrl+Z**);
- **Search** titles, names and folders (**Ctrl+F**), and sort by most used, recently starred or
  name;
- **Open** one (double-click or **Enter**), show it in its folder, or play them all as a
  **Slideshow**.

### Categories

Sort pictures into groups of your own: **Family**, **Memes**, **Sexy** to begin with, and as
many more as you like. A picture can be in several.

- **Ctrl+1** to **Ctrl+9** put the picture in the first nine categories, or take it out again.
- **Image ▸ Categories** and the right-click menu tick the picture's categories; **New
  Category…** makes one and puts the picture straight in.
- **Go ▸ Categories** looks through one, newest first, wherever its pictures are.
- A whole folder: **Image ▸ Categories ▸ This Folder** (also in the right-click menu), or
  right-click a folder in the [Explorer](#the-explorer). **Add its pictures to** copies in what
  is there now. **Link to** keeps the folder and the category together, so pictures you save
  there later are in it too (Settings ▸ Categories can link and unlink folders as well).
  Subfolders aren't included. A picture you take out of a linked category stays out.
- The [info overlay](#the-info-overlay) (**I**) names the picture's categories.
- **Settings ▸ Categories** renames, reorders and removes them (the pictures stay where they
  are), and chooses which go to your phone.

### Send to your phone

**File ▸ Send Starred to Phone…** (or **Settings ▸ Pinned & Recent ▸ Send to Phone…**) copies
your starred images into a folder named **Dahlia Starred**, and each category into its own
(**Dahlia Memes**, **Dahlia Family**…). Pick your phone in the folder picker if it's plugged in
by USB, or a folder you sync to it (Syncthing, Nextcloud, Google Drive) or copy over yourself.

Dahlia on the phone stars everything in Dahlia Starred and files the rest under their categories.
Send again whenever you like: only new and changed pictures are copied, and what you've unstarred
or taken out of a category leaves the phone too. Dahlia only ever removes files it put there
itself. A category whose phone switch is off in **Settings ▸ Categories** stays on this
computer. A picture that is both starred and in a category is copied once for each.

### The info overlay

Press **I** for the essentials over the picture, without opening Properties: the exposure as a
row of chips (shutter speed, aperture, ISO, focal length, exposure compensation), the camera and
lens, when the photo was taken, its size in pixels and megapixels, the file's size and format,
where it sits in the folder, how often you've viewed it, and where it was taken. It follows you
from image to image, never gets in the way of dragging or zooming, steps aside for the folder
grid, and stays on until you press **I** again (even after a restart). Also **View ▸ Info
Overlay**.

### The Explorer

Press **E** (or **F9**, **View ▸ Explorer**, the ◧ button in the control bar, or the small tab
on the left edge of the picture) and the Explorer slides out from the left. The picture moves
over to make room.

![The Explorer beside a picture](screens/20.jpg)

- **Places** at the top: Starred, Home, Pictures, Desktop, Downloads, your Files bookmarks and
  any drives plugged in. Click **PLACES** to fold them away.
- **Back**, **forward** and **up**, with the path as breadcrumbs. Click any part of the path to
  go there.
- **The folder**: its folders first, each with how many pictures it holds, then its pictures,
  with thumbnails, size in pixels and file size. Other files are left out. Switch between a
  **list** and **tiles** at the top. In tiles, a folder shows its first picture as a cover.
- **One click** on a folder goes into it. One click on a picture shows it. The highlighted
  row is always the picture on screen, so when you step through with ← → the highlight
  follows.
- **Keyboard**: **↑ ↓** move through the folder and show each picture as you go. **Enter**
  opens a folder. **Backspace** (or **Alt+↑**) goes up, landing on the folder you came from.
  **Alt+← / →** go back and forward. Start typing to filter the folder by name. **Esc** clears
  the filter, then closes the Explorer.
- **At the bottom**: how many pictures and folders, the order (name, newest first or oldest
  first, which ← → follow too), and ▶ to step through this folder's pictures in the viewer.
- **⋮** shows hidden files, opens the folder in Files or copies its path. Right-click a row to
  show it, open it in Files or copy its path.
- **Drag the right edge** to make it wider (240 to 600 pixels): tiles go up to four to a row.

Whether it's open, its width, list or tiles, and whether Places is open are all remembered.
Click the picture to give the arrow keys back to the viewer.

### See the whole folder

Press **G** for a grid of every image in the folder, with the current one highlighted. Use the
arrow keys and **Enter**, or click a thumbnail, to open one. **G** or **Esc** goes back.

### Slideshows

**F5** plays the folder. The keyboard's media keys and the desktop's media controls work
while it plays: play/pause, next and previous (stop ends it). **View ▸ Slideshow of Starred** plays every starred image, wherever it
is, fullscreen. You can also start it from the dock icon's right-click menu. Set the speed in
Settings.

### Rotating and saving

Rotate or flip with **R**, **Shift+R**, **H** and **V**, then save with **Ctrl+S**. JPEG photos
are saved **losslessly**: only the orientation tag changes, so the photo keeps its full quality
and camera details. Other formats are re-encoded; use **File ▸ Export As** to keep the original.

### Undo Move to Trash

**Delete** moves the image to the Trash. Click **Undo** in the message that appears, or press
**Ctrl+Z**, to put it back.

### One window or many

Dahlia normally uses one window. To give every image you open its own window, turn on
**Settings ▸ Windows & Files ▸ Open each image in its own window**. **Ctrl+N** always opens a
second window on the current image, which is handy for comparing. If an image is already open
in a window, opening it again brings that window to the front.

### The menus

The menu bar sits in the strip along the top and fades with the controls. Press **F10** or
**Alt** to bring it back from the keyboard.

| Menu | What's in it |
|---|---|
| File | New Window, Open, Open Starred ▸, Open Recent ▸ · Save, Export As, Convert To ▸ · Print, Send Starred to Phone · Open With, Show in Files, Rename, Properties · Move to Trash · Close, Quit |
| Edit | Undo Move to Trash · Copy Image, Copy Path · Settings, Keyboard Shortcuts |
| View | Zoom In / Out, Best Fit, Actual Size · Explorer, All Images, Info Overlay · Sort Images ▸ (by name, newest or oldest first) · Slideshow, Fullscreen |
| Go | Previous, Next, First, Last · Starred Images, Starred Slideshow · Categories ▸ |
| Image | Star, Categories ▸ · Rotate, Flip · Set as Wallpaper, Animate on the Desktop, Make a Fluidity Scene · Image Properties |
| Curated | Your most used starred images, and the Curated window |
| Help | Keyboard Shortcuts · Fluidity Studio · About |

Every item shows its key, and if you change a key the menus show the new one straight away.
Each item has its own underlined letter, so **Alt+F**, then **V** opens Convert To.

### The right-click menu

Right-click the picture (or press the **Menu** key or **Shift+F10**). A row of buttons along the
top copies, rotates and stars the picture. Below it are:

- **Categories**, to tick the picture's

- Open With, Show in Files, and **Show in Explorer** (the Explorer opens on that picture)
- Copy Path, **Rename** (**F2**) and **Convert To**. Convert To saves a PNG, JPEG, WebP, TIFF or
  BMP copy next to the original, then offers to open it. It works from any format Dahlia opens,
  so it's a quick way to turn a PSD, HEIC or RAW file into a JPEG.
- Flip
- Set as Wallpaper, Animate on the Desktop and Make a Fluidity Scene
- Move to Trash
- Properties

### Your own keyboard shortcuts

**Settings ▸ Keyboard Shortcuts** (**F1**) lists every command with its keys.

- **Change a key**: click it, then press the new one.
- **Add another key**: click **+**.
- **Remove a key**: click its **×**.
- **Undo your changes**: **↺** puts one command's keys back. **Reset All** puts every command's
  keys back.
- **Find a command**: type in the search box, by name or by key.

If the key you press already belongs to another command, Dahlia tells you which one. Nothing
changes until you click **Use It Here** (or press **Enter**). Esc cancels.

Keys with **Ctrl** or **Alt** work anywhere in the window. Plain keys (**E**, **R**, **Space**…)
work while you're looking at a picture, so typing in a box never sets them off. The keypad
follows the main keys. A few keys always do the same thing, and the page lists them under
*Keys that stay the same*: Esc, F10, and the Explorer's own keys. Only the commands you change are
saved, in `settings.json`, so new commands in later versions still get their own keys.

### Image properties

**Ctrl+I** shows a summary with a thumbnail, then three tabs:

- **Image**: size, aspect ratio, print size, colour mode and profile, animation length, and a
  levels histogram.
- **Camera** (for photos): camera and lens, exposure, aperture, ISO, focal length, flash, and
  where it was taken, with **Show on a Map**.
- **File**: where it is, size, dates, owner and permissions, whether it's starred, how often
  you've viewed it, and a SHA-256 checksum on request.

The copy button at the top left copies all of it as text.

### Everything else

- **File ▸ Open Recent** lists the images you look at most.
- **Print**, **Set as Wallpaper**, **Export As** (PNG, JPEG, WebP, TIFF, BMP, ICO), **Copy Image**
  and **Show in Folder** are in the File and Edit menus.
- New or deleted files in the folder show up straight away.

---

## Settings

**Edit ▸ Settings** (**Ctrl+,**). Changes are saved immediately.

| Page | What you can change |
|---|---|
| Viewing | How quickly the controls hide · the order ← → go in (name, newest, oldest) · loop back to the first image · slideshow speed |
| Windows & Files | One window or many · ask before moving to the Trash |
| Pinned & Recent | Your starred images · send them to your phone · remember recently viewed images, how many (10 to 200), or clear them |
| Categories | Your categories: look through, rename, reorder or remove them · which go to your phone |
| Desktop | Show the top-bar icon · make Dahlia your default image viewer · the app icon's colours |
| Fluidity | Animate the desktop · the scene, with a live preview · speed · frame rate · detail · pause on battery · add your own scenes |
| About | Version, what Dahlia is built with, which extra-format tools this computer has, where Dahlia keeps its files, and links (also **Help ▸ About**) |
| Keyboard Shortcuts | Every command's keys: change them, add more, or put them back |

### The app icon

Dahlia's icon is a white dahlia with a gold centre, which stands out on a dark desktop. To change
it, open **Settings ▸ Desktop ▸ App icon** and click one of the five colourings: white with a gold
centre, white with a copper centre, purple with a gold centre, gold with a plum centre, or the
original black with an amber centre. The menus, the dash and the window list change straight away.
The icon is written into your own icon theme (`~/.local/share/icons`), so nothing outside your
home folder changes, and reinstalling keeps your choice.

---

## The top bar

`install.sh` adds a small dahlia to the top bar, just after Activities. Click it for:

- **The image open in Dahlia**, at the top (click it to bring Dahlia to the front)
- **Dahlia**: Open Image…, New Window and Settings
- **Starred**: your starred images. A **solid gold star** means it's open in Dahlia right now;
  a **gold outline** means it isn't.
- **Fluidity**: switch the [moving desktop](#fluidity) on or off, and its settings
- **Most viewed**: the images you look at most (as many as **Settings ▸ Pinned & Recent** keeps)

Each list shows its first three; the rest are under **More (n)**.

### Restart GNOME

GNOME only loads extensions when it starts. **After installing, and after each update**, restart
GNOME so the top bar picks up the new version.

First check which kind of session you're in:

```bash
echo $XDG_SESSION_TYPE
```

- **x11**: press **Alt+F2**, type **r**, press **Enter**. GNOME restarts in a second and your
  windows stay open.
- **wayland**: log out and log back in. (Wayland can't restart GNOME in place.)

### Turn the top-bar icon on or off

Use **Settings ▸ Desktop** in Dahlia, the **Extensions** app, or:

```bash
gnome-extensions disable dahlia@j-briggs-the-first.github.io
gnome-extensions enable dahlia@j-briggs-the-first.github.io
```

### If the icon doesn't appear

1. Check that GNOME has loaded it. It should say `State: ACTIVE`:
   ```bash
   gnome-extensions info dahlia@j-briggs-the-first.github.io
   ```
2. If it says the extension doesn't exist, or shows the wrong version, [restart GNOME](#restart-gnome).
3. If it says `ERROR`, see what went wrong:
   ```bash
   journalctl -b -o cat /usr/bin/gnome-shell | grep -i dahlia
   ```
4. If you use another extension that also sits on the left of the top bar, the one that loads
   last takes second place.

---

## Fluidity

Fluidity sets your desktop gently in motion. Pick a scene in **Settings ▸ Fluidity**, switch on
**Animate the desktop**, and the desktop behind your windows starts to move: water, ink, smoke,
rain, the northern lights, flowing lines, or your own wallpaper swirling like ink in water. You can also switch it on
and off from the [top-bar menu](#the-top-bar).

![Fluidity scenes](screens/15.jpg)

| Scene | What moves it |
|---|---|
| Midnight Water | **Wave dispersion**: deep-water waves obey ω² = g·k, so long swells outrun short chop; random phases and directions around the wind |
| Summer Rain | **Gravity**: every drop falls at the terminal velocity for its size (Gunn & Kinzer), so big drops fall faster and streak longer; wind and gusts tilt them |
| Dune Wind | **Saltation**: grains hop downwind, building ripples on the windward slopes and blowing off sharp crests; sinuous dunes with steep slip faces |
| Molten Lava | **Viscous channel flow**: fastest in the middle, still at the banks (Poiseuille), which shears the crust into plates |
| Cloud Drift | **Wind shear and convection**: higher clouds travel faster, and their tops billow |
| Coloured Smoke | **Buoyancy**: up to three coloured plumes rise smoothly, turn turbulent, spread and mix, lit from above |
| Ink Bloom | **Incompressible flow**: dye folds and curls without gaining or losing volume |
| Flow Lines | The **streamlines** of an incompressible flow, drawn exactly |
| Dappled Light | **Pinhole images**: each gap in the leaves throws a round image of the sun on a wall; branches sway as damped springs in the gusts |
| Data Flow | **Vortices**: two vortices turning opposite ways; particles cycle round their closed streamlines, fastest near the cores (speed ∝ 1/r) |
| Flow Field | **Streamlines**: streaks of light run along an incompressible flow, like an animated wind map (line integral convolution) |
| Sound Waves | **Superposition**: rings from up to six moving sources reinforce and cancel; drawn as bands, contour lines or a rainbow, with damping, sharpness and colour shift |
| Golden Spiral | **Self-similarity**: logarithmic spirals zooming in for ever |
| Northern Lights, Aurora Storm | **Auroral emission**: see [below](#northern-lights) |
| **Your wallpaper** | **Swirl**, **Ripple** (refraction through water) or **Sway** (wind) |

**Geometric loops**, in the spirit of mathematical GIF art:

![Geometric Fluidity scenes](screens/17.jpg)

| Scene | The idea behind it |
|---|---|
| Pendulum Wave | **Real pendulums**: lengths chosen so each swings one more time per loop than its neighbour; they fall into waves and back into line |
| Sunflower | **Phyllotaxis**: seeds at the golden angle (137.5°), packing into Fibonacci spirals that gather and dissolve |
| Warp Stars | **Perspective**: stars at depth z appear at their position ÷ z, racing outwards |
| Metaballs | Blobs that merge and split: a sum of r²/d² fields, cut at 1 |
| Pulse Grid | A lattice of bars turning in a wave from the middle, each a little behind the last, eased to pause on the beat |
| Tusi Circle | **Al-Tusi's couple** (1247): dots moving only in straight lines that together roll as a circle |
| Moiré Rings | Two sets of rings sliding through each other: interference fringes |
| Hex Swell | A hexagonal lattice to the horizon, with a swell passing beneath it |
| Sierpiński Zoom | **Self-similarity**: a triangle of triangles, zooming in by two per loop for ever |
| Trefoil Knot | A **torus knot** turning in space, with a ripple along it |
| Star Polyhedron | Kepler's star (two tetrahedra) inside a dashed cube, turning |
| Ripple Rings | Rainbow rings on water with circular waves running through them |

These draw everything from formulas as they go. They keep no frames, so each uses next to no
memory. A 500 × 500 GIF of 240 frames, by contrast, takes about 240 MB once decoded.

Each motion has its own physics settings, such as wind, gusts, drop size, viscosity or wave
height. You change them in [Fluidity Studio](#fluidity-studio). Every drop, dune, wave and leaf
gets its own random size, position and timing, and the result still loops exactly.

To animate any picture, right-click it in Dahlia and choose **Animate on the Desktop**.

**How it moves.** Each motion follows the physics in the table above. The fluids (ink, smoke,
lava, clouds, a swirled picture) are carried by *divergence-free* velocity fields, as an
incompressible fluid is (curl noise, the technique films and games use for smoke and water), with
the flow-map method that keeps the picture from smearing. This is not a full Navier–Stokes
simulation: GNOME draws the desktop in a single shader pass, which rules one out. Every scene loops
seamlessly. Each wave, drop and eddy completes a whole number of cycles per loop, so the last frame
meets the first exactly and it never jumps.

**What it costs.** Fluidity is drawn by your graphics card inside GNOME Shell, with nothing
running on the processor between frames. It stops drawing whenever nobody can see it: when a
maximised or fullscreen window covers that screen (and on an X11 session, which redraws every
screen together, on all your screens while a video or game plays fullscreen on any of them), in
the Activities overview, when the screen is
locked, when **Reduce Animation** is on in GNOME's Accessibility settings, and (if you want) on
battery. To make it lighter still, lower the **Frame rate** (slow scenes look smooth at 15) or set
**Detail** to **Light**. It needs the top-bar extension switched on.

### Northern Lights

![Northern Lights and Aurora Storm](screens/18.jpg)

Electrons from the solar wind are funnelled down the Earth's magnetic field lines, which near the
poles are almost vertical, and make the upper air glow:
- oxygen glows **green** at 100–250 km, and **red** above that;
- in strong displays, nitrogen adds a **pink-violet fringe** along the bottom edge.

So each curtain has a sharp lower edge where the electrons stop, fades upwards, and is striped
with **rays** along the field lines, fanning out from overhead. The curtains **fold** as the
currents in them shear. Where a fold turns a curtain edge-on, you look through more of it, so it
shines brighter. Surges of light run along the curtains, and the whole display pulses slowly.

The landscape stays still: snowy mountains, a far shore with village lights, a lake that mirrors
the sky (more at a glancing angle, as real water does), and spruces, one of which sways in a gust
now and then. The snow is lit by the aurora above it. Stars twinkle more near the horizon, where
their light crosses more air.

| Setting | What it changes |
|---|---|
| Activity | How strong the display is: how many curtains, how bright, how fast they move, the violet fringe |
| Folds | How much the curtains fold and swing towards you |
| Curtain height | How tall the curtains and their rays reach |
| Stars, Twinkle | How many stars, and how much they scintillate |
| Mountains | From flat tundra to high peaks |
| Forest | From bare snow to a spruce forest |
| Lake | From a snowfield to a lake reaching the bottom of the screen |

The four colours are the night sky, the land, the aurora's green, and its colour high up (red, or
violet). A photo of an aurora in **From a Picture or GIF…** picks the Northern Lights motion and
takes its colours.

### Knicker Parade

![Knicker Parade](screens/19.jpg)

Black and pink lace lingerie falling slowly, like snowflakes, on to a heap. There are sixteen
styles:

- **Thongs:** lace thongs, strappy thongs with three thin straps at each hip, thongs with a
  cage of straps across the back, and thongs with a deep lace V laced up the front.
- **Next to nothing:** G-strings, some strung with pearls, and satin string bikinis tied with
  bows or held by gold O-rings.
- **Briefs:** cheeky lace briefs laced up the back, cheeky briefs with rows of frills behind,
  satin briefs with a lace V in front, and sheer tulle briefs flocked with dots.
- **Fuller cuts:** lace boyshorts, high-waisted lace briefs (some with suspenders and gold
  clips), satin French knickers with a lace hem, and sheer mesh tangas bound in a contrasting
  trim.

Every piece keeps the same hip width, so they're all the same size and in proportion, but no two
are quite alike: the rise, the leg and the gusset vary a little. The lace is a sheer net carrying
flowers, roses and sprays of leaves outlined in raised cord, at a scale that varies piece to piece,
with scalloped edges. Satin has a sheen that moves as it turns.

Each piece drifts down on a slight slant, swinging from side to side like a falling leaf, tilting
into each swing and rippling, and now and then turning right over to show its back. As it reaches
the heap it slows, settles flat and lies there, and later sinks in. A smaller, hazier layer falls
behind the heap.

| Setting | What it changes |
|---|---|
| Wind (slant) | How far they slant as they fall, and which way |
| Sway | How far they swing from side to side, and tilt |
| Turning over | How many turn right over as they fall |
| Flutter | How much they turn and ripple |
| Sheerness | How see-through the lace and mesh are |
| Heap | How high the heap is |
| Colour variety | How far the colours stray from the three fabric colours |
| Crowd | How many fall at once |

The four colours are the background and three fabric colours.

### Fluidity Studio

**Dahlia Fluidity Studio** (the red dahlia in Activities; `.fluidity` files show it too, or **Fluidity Studio…** in Settings ▸ Fluidity and in
the top-bar menu) is where you make and edit scenes.

![Fluidity Studio](screens/16.jpg)

- **Left:** every scene, Dahlia's and yours. Click one to open it. Changes to a built-in scene
  are saved as your own copy.
- **Middle:** a live preview. **Play / pause** and the **Loop** scrubber step through one loop, and
  **Seamless loop ✓** confirms the end meets the start. Underneath, the physical principle the
  motion follows.
- **Right:** the scene's name, the **kind of motion**, its **physics** (sliders for that motion:
  wind, gusts, drop size, viscosity, wave height…), the **loop length**, **scale**, **intensity**,
  a **variation** (with a shuffle button), and its four **colours**.
- **From a Picture or GIF…** takes inspiration from a file. A picture's colours become the
  palette. An animation is also measured for how it moves: falling movement suggests rain, with
  matching wind; drifting suggests clouds or a flow in that direction; and its length becomes the
  loop. A dark sky glowing green or violet suggests the northern lights. Picture motions (swirl, ripple, sway) move the picture itself.
- **Use on Desktop** saves the scene into your scenes and puts it on the desktop straight away.
- **Export Loop as Animated WebP…** (menu) saves one loop as an animation to share.

You can also start the Studio from a picture: right-click it in Dahlia and choose **Make a
Fluidity Scene…**, or run `dahlia --studio picture.gif`.

### Making scenes by hand

A scene is a small `.fluidity` file (JSON). Open one in Dahlia, or use **Add a Model…** in
Settings ▸ Fluidity, to add it to your scenes. For example:

```json
{
  "fluidity": 1,
  "name": "Deep Purple Sea",
  "description": "Midnight Water, in purple and gold.",
  "preset": "water",
  "loop": 24,
  "scale": 1.5,
  "intensity": 1.3,
  "seed": 5,
  "colors": ["#05020a", "#2a1040", "#c9a7ff", "#ffc65a"],
  "physics": {"wind": -0.3, "height": 1.4, "choppiness": 1.0}
}
```

| Field | Meaning |
|---|---|
| `preset` | Which motion: `water`, `ink`, `lines`, `rain`, `lava`, `smoke`, `clouds`, `sand`, `leaves`, `particles`, `vectorfield`, `waves`, `spiral`, or for a picture `swirl`, `ripple`, `sway` |
| `loop` | Seconds for one seamless loop at normal speed (4–120) |
| `scale` | Size of the features: higher means more, smaller detail |
| `intensity` | Strength of the motion (0–3, 1 is normal) |
| `seed` | Any number: a different version of the same pattern |
| `colors` | Four colours, from the darkest or background colour to the brightest highlight |
| `physics` | The motion's own settings; anything left out takes its default. `data/fluidity/presets.json` lists them all, with their ranges and the principle each motion follows |
| `image` | For `swirl`, `ripple` and `sway`: the picture (next to the file, or a full path) |

A scene can only choose one of Dahlia's own shaders and set these values, so a `.fluidity` file
from someone else can't run its own code on your graphics card.

---

## Image formats

Dahlia opens over 100 formats. **Image ▸ Image Properties** shows what read each file.

| Formats | Notes |
|---|---|
| JPEG, PNG, GIF, WebP, SVG, TIFF, BMP, ICO, TGA, HEIC, AVIF, and more | Animated GIF, WebP and PNG play |
| **Photoshop** (`.psd`, `.psb`) | Every colour mode (RGB, CMYK, Lab, greyscale, indexed) at 8, 16 or 32 bits, with the file's colour profile. Files saved without *Maximize Compatibility* are rebuilt from their layers |
| **GIMP** (`.xcf`, `.xcf.gz`) | The layers combined as GIMP shows them (blend modes other than Normal are drawn as Normal) |
| **Krita** (`.kra`), **OpenRaster** (`.ora`) | The full image |
| **Illustrator** (`.ai`), PDF, EPS | First page, sharp at any zoom |
| **Camera RAW**: DNG, CR2, CR3, NEF, ARW, ORF, RW2, RAF, PEF and more | Shows the full-size preview the camera saved in the file |
| **Affinity** Photo / Designer / Publisher, **Clip Studio Paint**, **InDesign**, **Paint.NET**, **Sketch**, **Figma**, **Adobe XD**, **Procreate**, **Pixelmator Pro** | Shows the preview the app saves in the file, which can be smaller than the artwork |
| **CorelDRAW**, **Visio**, **Publisher**, **FreeHand**, **PageMaker**, **EMF**, Mac **PICT**, CGM, WordPerfect Graphics | Drawn by LibreOffice: a second or two the first time, then instant |
| JPEG XL, OpenEXR, HDR | Need ffmpeg (see [Install](#install)) |
| JPEG 2000, QOI, DDS, PCX, SGI, and others | |

← → skip PDFs, Publisher and PageMaker files in a folder, since they're usually documents; open
them directly if you want to see one. **Make Dahlia the default** covers everyday photo and web formats only. Design files (Photoshop,
GIMP, CorelDRAW, Illustrator, RAW…) keep opening in the app you already use for them, and Dahlia
is listed under **Open With**.

<p>
  <img src="screens/7.jpg" width="24%" alt="An animated GIF">
  <img src="screens/8.jpg" width="24%" alt="An SVG">
  <img src="screens/9.jpg" width="24%" alt="A WebP image">
  <img src="screens/10.jpg" width="24%" alt="An AVIF image">
</p>
<p>
  <img src="screens/11.jpg" width="24%" alt="A JPEG XL image">
  <img src="screens/12.jpg" width="24%" alt="A Photoshop file">
  <img src="screens/13.jpg" width="24%" alt="An Illustrator file">
  <img src="screens/14.jpg" width="24%" alt="A camera RAW file">
</p>
<p align="center"><sub>GIF · SVG · WebP · AVIF · JPEG XL · Photoshop · Illustrator · camera RAW (DNG)</sub></p>

---

## Command line

```
dahlia photo.jpg              open an image, with the rest of its folder
dahlia ~/Pictures/Holiday     open the first image in a folder
dahlia -n a.jpg b.jpg         open each in a new window
dahlia -f -s ~/Pictures       fullscreen slideshow of a folder
dahlia --starred -s -f        fullscreen slideshow of your starred images
dahlia --pin a.jpg            star an image without opening it  (--unpin to unstar)
dahlia --list-pinned          print your starred images
dahlia --send-starred DIR     copy your stars and categories to DIR, for the phone
dahlia --list-recent          print your most-viewed images
dahlia --curated              your curated images, to add, edit or remove them
dahlia --settings             open Settings
dahlia --fluidity-settings    open Settings ▸ Fluidity
dahlia scene.fluidity         add a Fluidity scene
dahlia --studio [FILE]        Fluidity Studio (a .fluidity file to edit, or a picture/GIF for ideas)
dahlia --help                 all options
```

If Dahlia is already running, the command goes to it.

---

## Screenshots

<p>
  <img src="screens/2.jpg" width="32%" alt="Screenshot 2">
  <img src="screens/3.jpg" width="32%" alt="Screenshot 3">
  <img src="screens/4.jpg" width="32%" alt="Screenshot 4">
</p>
<p>
  <img src="screens/5.jpg" width="32%" alt="Screenshot 5">
  <img src="screens/6.jpg" width="32%" alt="Screenshot 6">
</p>

---

## Where Dahlia keeps things

| What | Where |
|---|---|
| Settings | `~/.config/dahlia/settings.json` |
| Starred and recent images, categories | `~/.local/state/dahlia/` |
| The installed app | `~/.local/share/dahlia/` and `~/.local/bin/dahlia` |
| The top-bar extension | `~/.local/share/gnome-shell/extensions/dahlia@j-briggs-the-first.github.io/` |
| CorelDRAW, Visio, EMF… already drawn once | `~/.cache/dahlia/` (safe to delete) |
| Your Fluidity scenes | `~/.local/share/dahlia/fluidity/` |
| The app icon, in the colours you chose | `~/.local/share/icons/hicolor/` |

---

## Built with

| Part | What it uses |
|---|---|
| Language | Python 3 (3.12 on Ubuntu 24.04) |
| Interface | GTK 4 through PyGObject; the picture is drawn on the GPU |
| Image decoding | GdkPixbuf for everyday formats; Dahlia's own readers for Photoshop (PSD/PSB), GIMP (XCF) and the previews inside Krita, Affinity, Sketch and similar files |
| Extra formats | Pillow, ffmpeg, Poppler, Ghostscript and LibreOffice, when installed |
| Top bar | A GNOME Shell extension in JavaScript (GJS), for GNOME 45–48 |
| Fluidity | GLSL fragment shaders, drawn by GNOME Shell on the desktop and by GTK for the preview: curl-noise flow, flow noise and flow-map advection, written for Dahlia |
| Install | A shell script that installs into your home folder; no root, no packages |

**Settings ▸ About** shows the exact versions on your computer, and **Copy Version Details**
copies them for a bug report.

**Links:** [source code](https://github.com/J-Briggs-the-First/Dahlia) ·
[report a problem](https://github.com/J-Briggs-the-First/Dahlia/issues) ·
version **1.2.0** (in `dahlia/__init__.py`).

---

## Inspiration and thanks

Fluidity's geometric loops were inspired by the ideas in two bodies of work, written from
scratch for Dahlia (no code or artwork is copied):

- [The Coding Train](https://thecodingtrain.com) by Daniel Shiffman: coding challenges on
  [phyllotaxis](https://thecodingtrain.com/challenges/30-phyllotaxis), [polar noise
  loops](https://thecodingtrain.com/challenges/136-polar-noise-loops), [4D noise
  loops](https://thecodingtrain.com/challenges/137-4d-opensimplex-noise-loop), [making a GIF
  loop](https://thecodingtrain.com/challenges/135-making-a-gif-loop-in-processing) and
  [Cube Wave by Bees and Bombs](https://thecodingtrain.com/challenges/86-cube-wave-by-bees-and-bombs).
- [Bees & Bombs](https://beesandbombs.com) by Dave Whyte: geometric loops built on phase delays
  and easing.

Looking for more looping animations to take inspiration from? Wikimedia Commons has a
[Seamless animations](https://commons.wikimedia.org/wiki/Category:Seamless_animations)
category. Check each file's licence on its page before sharing anything made from it.

---

## For developers

Dahlia is Python 3 and GTK 4 (PyGObject), with nothing to build. Run it straight from the
source folder:

```bash
bin/dahlia path/to/image.jpg
```

`tools/devkit.py` has the helpers:

| Command | What it does |
|---|---|
| `devkit.py doctor` | Check this machine has everything Dahlia needs |
| `devkit.py run IMAGE` | Run Dahlia and restart it whenever you save a source file |
| `devkit.py test` | 160 automated checks with real key presses, in an off-screen display |
| `devkit.py gallery` | Make `test-gallery/`: tricky test images (huge, tiny, rotated, broken…) |
| `devkit.py formats` | One sample of every supported format (`--from PHOTO` to use your own) |
| `devkit.py scenes [SCENE…]` | Render scenes off-screen: checks each loop is seamless and moves, saves frames (`--sheet FILE` makes a labelled contact sheet, `--cols N` tiles across) |
| `devkit.py fluidity [SCENE]` | Run Fluidity in an off-screen GNOME Shell: saves frames, reports errors and checks it pauses |
| `devkit.py topbar` | Try the top-bar extension in a GNOME window, without logging out (`--shot FILE` saves a picture of its menu) |
| `devkit.py shot IMAGE` | Screenshot Dahlia showing an image |
| `devkit.py screens IMAGE…` | Remake the README screenshots (`--start N --controls all`) |
| `devkit.py icons` | Re-render the icon sizes from the SVG |
| `devkit.py rebrand …` | New name, app ID, icon or colour in one step (see below) |

Tests and screenshots run in a private off-screen display, with their own settings, stars and
Trash, so they never touch your desktop.

### Rebranding

```bash
tools/devkit.py rebrand --color pink --preview     # look first: writes icon-preview.png
tools/devkit.py rebrand --name "New Name" --icon logo.svg --id io.github.you.NewName
./install.sh                                       # then restart GNOME
```

`--color` takes a name (pink, rose, blue, teal, gold…) or a hex code such as `"#ff8fc8"`.
`--id` is optional. The old icon is kept in `data/backups/`. To change only the dahlia's
colours, use **Settings ▸ Desktop ▸ App icon** instead (the colourings are in `dahlia/icons.py`).

### Project layout

```
bin/dahlia              launcher
dahlia/app.py           application, windows, command line
dahlia/menus.py         the menu bar and the right-click menu
dahlia/shortcuts.py     every keyboard shortcut, and the ones you changed
dahlia/window.py        the viewer window: bars, navigation, stars, file actions
dahlia/canvas.py        GPU image canvas: zoom, pan, animation
dahlia/grid.py          the folder grid (G)
dahlia/explorer.py      the Explorer (E): the folder panel on the left
dahlia/info.py          the info overlay (I)
dahlia/curated.py       the Curated window and menu ranking
dahlia/icons.py         the app icon's colours
dahlia/loader.py        folder scanning and background decoding
dahlia/decoders.py      RAW, Illustrator/PDF/EPS and the other extra formats
dahlia/psd.py           Photoshop PSD / PSB reader
dahlia/xcf.py           GIMP XCF reader
dahlia/previews.py      the picture saved inside Krita, Affinity, Sketch… files
dahlia/office.py        CorelDRAW, Visio, EMF… through LibreOffice
dahlia/jpegtools.py     lossless JPEG rotation
dahlia/trash.py         undo for Move to Trash
dahlia/settings.py      settings, stars, categories and recent images
dahlia/phone.py         Send Starred to Phone
dahlia/dialogs.py       Properties, Settings, About
dahlia/fluidity.py      Fluidity scenes, settings and the live preview
dahlia/studio.py        Fluidity Studio
dahlia/inspiration.py   palette and motion from a picture or GIF (for the Studio)
dahlia/style.css        the look
gnome-extension/        the top-bar extension (GNOME 45–48); fluidity.js draws the desktop
data/                   icons and the desktop entry
data/fluidity/          Fluidity's shaders (GLSL), built-in scenes (.fluidity) and presets.json
                        (each motion's physics settings and principle)
screens/                README screenshots
mobile/                 Dahlia for Android and iOS (Flutter): see mobile/README.md
tools/                  developer tools (format_writers.py makes test files)
```
