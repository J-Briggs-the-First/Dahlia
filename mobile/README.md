# Dahlia for phones

Dahlia on Android and iOS: the same black, edge-to-edge viewer and gold accent as the desktop
app, made for a touch screen. Built with Flutter, so one set of code runs on both.

## What it does

- **Home** shows your starred pictures along the top (with a slideshow of them), then every album
  on the phone, fullest first. Pull down to refresh. New pictures appear on their own.
- **An album** is a grid of its pictures. The grid button cycles from 2 to 5 pictures a row; ▶
  starts a slideshow.
- **The viewer** works like this:

  | To | Do this |
  |---|---|
  | Next or previous picture | Swipe |
  | Zoom | Pinch, or double-tap (double-tap again to zoom back out) |
  | Bring back the controls | Tap. They fade after a few seconds, with the phone's own bars. |
  | Star the picture | ☆, top right |

  The dock along the bottom has **Share**, **Rotate**, **Info**, **Delete** and **Slideshow**.
  Rotate turns the picture on screen only; the file isn't changed. Info shows the size, the
  date and where the picture is kept. Delete asks first, and your phone may ask as well. Tap
  the picture to stop a slideshow.
- **Settings** has these:
  - newest or oldest first
  - the info overlay
  - slideshow speed, and whether it starts again after the last picture
  - asking before deleting

Your pictures stay on the phone. Dahlia only reads them, and only after you allow it.

## Build and install

You need Flutter (3.50 or newer).

**Android** (works from Linux): build the app, then connect the phone with USB debugging on.

```bash
cd mobile
```

```bash
flutter build apk --release
```

```bash
flutter install
```

Or copy `build/app/outputs/flutter-apk/app-release.apk` to the phone and open it there. The
phone asks before installing an app that doesn't come from the Play Store.

**iPhone and iPad**: iOS apps can only be built on a Mac with Xcode. Copy this folder to the Mac,
then run:

```bash
cd mobile && flutter build ios
```

Then open `ios/Runner.xcworkspace` in Xcode, choose your Apple ID under *Signing & Capabilities*,
and press Run with the phone plugged in. A free Apple ID works, but the app has to be re-installed
every 7 days. A paid developer account removes that limit.

## Layout

```
lib/main.dart           the app and its dark, gold theme
lib/home.dart           starred pictures and albums
lib/album.dart          an album's grid
lib/viewer.dart         the viewer: swipe, zoom, dock, info, slideshow
lib/library.dart        albums, paged picture lists, thumbnails (photo_manager)
lib/settings_page.dart  settings
lib/store.dart          settings and stars, kept with shared_preferences
assets/icon.png         the app icon (white and gold, as on the desktop)
```

The app id is `io.github.J_Briggs_the_First.dahlia` on Android. On iOS it's
`io.github.J-Briggs-the-First.Dahlia`, because iOS doesn't allow underscores.

## Not on the phone yet

The desktop has some things the phone app doesn't yet:

- the Explorer
- Curated
- converting files
- Fluidity (the animated desktop)
- the rarer formats, such as PSD, RAW and XCF

Phones show what their own photo library can open, which covers JPEG, PNG, HEIC, WebP and GIF.
