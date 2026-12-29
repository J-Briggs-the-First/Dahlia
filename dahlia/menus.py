"""The menu bar and the right-click menu, as Gio menu models.

The keys shown beside each item come from the shortcuts in force (yours, or
the defaults), so the menus always tell the truth; the window rebuilds them
when you change a shortcut. Items name actions; the window and the
application provide them.
"""

from gi.repository import Gio, GLib

from . import APP_NAME

# Convert To: (GdkPixbuf writer, menu label, extension for the copy)
CONVERT_FORMATS = [("png", "PNG", "png"), ("jpeg", "JPEG", "jpg"), ("webp", "WebP", "webp"),
                   ("tiff", "TIFF", "tiff"), ("bmp", "BMP", "bmp")]

SORTS = [("name", "By _Name"), ("newest", "_Newest First"), ("oldest", "_Oldest First")]

# (title, sections). An item is (label, action) or (label, action, target);
# a string names a submenu the window fills in: RECENT, PINNED, CONVERT, SORT,
# CATEGORIES (tick the image's) and CATEGORIES_GO (look through one).
# A menu whose sections are "CURATED" is filled in whole by the window.
# Mnemonics (the underlined letters) are unique within each menu.
MENUBAR = [
    ("_File", [
        [("_New Window", "app.new-window"), ("_Open…", "win.open"),
         ("Open S_tarred", "PINNED"), ("Open _Recent", "RECENT")],
        [("_Save", "win.save"), ("_Export As…", "win.save-as"), ("Con_vert To", "CONVERT")],
        [("_Print…", "win.print"), ("Sen_d Starred to Phone…", "app.send-to-phone")],
        [("Open _With…", "win.open-with"), ("Show in _Files", "win.show-in-folder"),
         ("Rena_me…", "win.rename"), ("Propert_ies", "win.file-properties")],
        [("Move to Tras_h", "win.trash")],
        [("_Close Window", "win.close"), ("_Quit", "app.quit")],
    ]),
    ("_Edit", [
        [("_Undo Move to Trash", "win.undo")],
        [("_Copy Image", "win.copy"), ("Copy _Path", "win.copy-path")],
        [("_Settings…", "app.settings"), ("_Keyboard Shortcuts…", "app.shortcuts")],
    ]),
    ("_View", [
        [("Zoom _In", "win.zoom-in"), ("Zoom _Out", "win.zoom-out"),
         ("Best _Fit", "win.zoom-fit"), ("_Actual Size", "win.zoom-100")],
        [("_Explorer", "win.explorer"), ("All Images (_Grid)", "win.grid"),
         ("I_nfo Overlay", "win.info")],
        [("_Sort Images", "SORT")],
        [("S_lideshow", "win.slideshow"), ("F_ullscreen", "win.fullscreen")],
    ]),
    ("_Go", [
        [("_Previous Image", "win.prev"), ("_Next Image", "win.next")],
        [("_First Image", "win.first"), ("_Last Image", "win.last")],
        [("_Starred Images", "win.show-starred"), ("Starred Sli_deshow", "app.starred-slideshow")],
        [("_Categories", "CATEGORIES_GO")],
    ]),
    ("_Image", [
        [("_Star as Important", "win.pin"), ("Ca_tegories", "CATEGORIES")],
        [("Rotate _Left", "win.rotate-left"), ("Rotate _Right", "win.rotate-right"),
         ("Flip _Horizontally", "win.flip-h"), ("Flip _Vertically", "win.flip-v")],
        [("Set as _Wallpaper", "win.wallpaper"), ("_Animate on the Desktop", "win.fluidity-image"),
         ("Make a Fluidity S_cene…", "win.fluidity-studio")],
        [("Image _Properties", "win.image-properties")],
    ]),
    ("_Curated", "CURATED"),
    ("_Help", [
        [("_Keyboard Shortcuts", "app.shortcuts")],
        [("Fluidity _Studio", "app.studio")],
        [(f"_About {APP_NAME}", "app.about")],
    ]),
]


def item(label, action, shortcuts=None, target=None, icon=None):
    """A menu item, with the first key of ACTION beside it."""
    entry = Gio.MenuItem.new(label, None)
    if target is not None:
        entry.set_action_and_target_value(action, GLib.Variant.new_string(target))
    else:
        entry.set_detailed_action(action)
    key = shortcuts.first(action) if shortcuts is not None and target is None else None
    if key:
        entry.set_attribute_value("accel", GLib.Variant.new_string(key))
    if icon:
        entry.set_attribute_value("verb-icon", GLib.Variant.new_string(icon))
    return entry


def convert_menu(menu, current_format=None):
    """Fill MENU with the formats a copy can be saved in (not the one it's in)."""
    menu.remove_all()
    current = (current_format or "").lower()
    for writer, label, ext in CONVERT_FORMATS:
        if current not in (writer, ext):
            menu.append_item(item(label, "win.convert", target=writer))


def sort_menu():
    menu = Gio.Menu()
    for value, label in SORTS:
        menu.append_item(item(label, "win.sort", target=value))
    return menu


def build_menubar(shortcuts, submenus):
    """The menu bar. SUBMENUS: {"RECENT"|"PINNED"|"CONVERT"|"CURATED": Gio.Menu}."""
    bar = Gio.Menu()
    for title, sections in MENUBAR:
        if isinstance(sections, str):
            bar.append_submenu(title, submenus[sections])
            continue
        menu = Gio.Menu()
        for section in sections:
            sec = Gio.Menu()
            for label, action in section:
                if action == "SORT":
                    sec.append_submenu(label, sort_menu())
                elif action.isupper():
                    sec.append_submenu(label, submenus[action])
                else:
                    sec.append_item(item(label, action, shortcuts))
            menu.append_section(None, sec)
        bar.append_submenu(title, menu)
    return bar


def context_menu(shortcuts, path, image_format=None, starred=False, has_image=True,
                 recent=None, categories=None):
    """The right-click menu, made fresh for the image shown."""
    menu = Gio.Menu()

    def section(*entries, hint=None):
        sec = Gio.Menu()
        for e in entries:
            sec.append_item(e if isinstance(e, Gio.MenuItem) else item(*e[:2], shortcuts))
        part = Gio.MenuItem.new_section(None, sec)
        if hint:
            part.set_attribute_value("display-hint", GLib.Variant.new_string(hint))
        menu.append_item(part)

    if path is None:
        section(("_Open…", "win.open"), ("_Explorer", "win.explorer"))
        if recent is not None:
            section(Gio.MenuItem.new_submenu("Open _Recent", recent))
        return menu

    # the everyday ones, as a row of buttons along the top
    row = [item("Copy Image", "win.copy", icon="edit-copy-symbolic"),
           item("Rotate Left", "win.rotate-left", icon="object-rotate-left-symbolic"),
           item("Rotate Right", "win.rotate-right", icon="object-rotate-right-symbolic"),
           item("Remove Star" if starred else "Star as Important", "win.toggle-star",
                icon="starred-symbolic" if starred else "non-starred-symbolic")]
    section(*row, hint="horizontal-buttons")
    if categories is not None:
        section(Gio.MenuItem.new_submenu("Ca_tegories", categories))
    section(("Open _With…", "win.open-with"), ("Show in _Files", "win.show-in-folder"),
            ("Show in _Explorer", "win.reveal"))
    convert = Gio.Menu()
    convert_menu(convert, image_format)
    section(("Copy _Path", "win.copy-path"), ("Rena_me…", "win.rename"),
            Gio.MenuItem.new_submenu("Con_vert To", convert))
    section(("Flip _Horizontally", "win.flip-h"), ("Flip _Vertically", "win.flip-v"))
    section(("Set as _Wallpaper", "win.wallpaper"),
            ("_Animate on the Desktop", "win.fluidity-image"),
            ("Make a Fluidity _Scene…", "win.fluidity-studio"))
    section(("Move to Tras_h", "win.trash"))
    section(("_Properties", "win.image-properties"))
    return menu


def folder_menu(categories, folder):
    """A whole folder and the categories: copy what's in it now into one, or
    link it, so what you add to it later is there too."""
    menu, once, linked = Gio.Menu(), Gio.Menu(), Gio.Menu()
    for name in categories.names():
        label = name.replace("_", "__")
        for section, text, action in (
                (once, label, "win.folder-add"),
                (linked, f"Unlink from {label}" if folder in categories.folders(name)
                 else f"Link to {label}", "win.folder-link")):
            it = Gio.MenuItem.new(text, None)
            it.set_action_and_target_value(action, GLib.Variant("(ss)", (folder, name)))
            section.append_item(it)
    menu.append_section("Add its pictures to", once)
    menu.append_section("Keep it linked", linked)
    return menu
