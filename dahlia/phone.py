"""Send Starred to Phone: copy your starred images into a folder named
"Dahlia Starred", which Dahlia on the phone stars automatically, and each of
your categories into "Dahlia <name>" ("Dahlia Memes"), which the phone files
under that category.

The folder can be anywhere GIO can write: a phone plugged in by USB (it shows
up in the folder picker), a synced folder (Syncthing, Nextcloud, Google Drive)
or a plain folder you copy over yourself. Sending again brings the folder up
to date: new stars are copied, changed files copied again, and the images you
have unstarred since are taken out. Only files Dahlia put there itself are
ever removed; it keeps a list of them in .dahlia-sent.json in each folder."""

import json
import os

from gi.repository import Gio, GLib

FOLDER = "Dahlia Starred"
PREFIX = "Dahlia "            # categories go to "Dahlia Memes" and so on
MANIFEST = ".dahlia-sent.json"
# the phone app's own storage, which the Gallery never looks in
PHONE_APP = "io.github.J_Briggs_the_First.dahlia"
APP_FOLDER = ("Android", "data", PHONE_APP, "files", "store")


def _read_manifest(folder):
    try:
        ok, data, _etag = folder.get_child(MANIFEST).load_contents(None)
        files = json.loads(data.decode()).get("files", {})
        return {name: v for name, v in files.items()
                if isinstance(name, str) and isinstance(v, dict) and "/" not in name}
    except (GLib.Error, ValueError, AttributeError):
        return {}


def _write_manifest(folder, files):
    data = json.dumps({"app": "Dahlia", "files": files}, indent=1).encode()
    folder.get_child(MANIFEST).replace_contents(
        data, None, False, Gio.FileCreateFlags.REPLACE_DESTINATION, None)


def _unique(name, taken, folder, before):
    """NAME, or "NAME (2)" and so on when another starred image has it, or a
    file of your own in the folder (which is never overwritten)."""
    def free(n):
        return n.casefold() not in taken and (n in before or not _exists(folder.get_child(n)))
    if free(name):
        return name
    stem, ext = os.path.splitext(name)
    n = 2
    while not free(f"{stem} ({n}){ext}"):
        n += 1
    return f"{stem} ({n}){ext}"


def _exists(file):
    return file.query_exists(None)


def collect(pins, categories=None, hidden=None):
    """What to send, read now (on the main thread): [(album, [(path, date)])].
    The starred images go to "Dahlia Starred", each category you send to the
    phone to "Dahlia <its name>"; the date (when it was starred or put in the
    category) puts the newest first on the phone."""
    sets = [(FOLDER, [(p, pins.pinned_at(p)) for p in pins.list()])]
    if categories is not None:
        for name in categories.names():
            if categories.on_phone(name):
                sets.append((PREFIX + name, [(p, categories.added_at(p, name))
                                             for p in categories.images(name)]))
    if hidden is not None and hidden.has_pin():
        sets.append((None, hidden.items()))       # (None: the app's own storage)
    return sets


def send(sets, chosen, progress=None):
    """Bring the albums in CHOSEN (a Gio.File) up to date with SETS (from
    collect()). PROGRESS(done, total) is called after each image. Albums Dahlia
    sent before that are no longer wanted (a category renamed, removed or kept
    off the phone) are emptied of Dahlia's files and removed if then empty.
    Returns {folder, albums, copied, unchanged, removed, failed}; the lists
    hold names, failed holds (name, message). Runs in any thread."""
    if chosen.get_basename() == FOLDER and chosen.get_parent() is not None:
        chosen = chosen.get_parent()
    result = {"folder": chosen, "albums": 0,
              "copied": [], "unchanged": [], "removed": [], "failed": []}
    total = sum(len(items) for _album, items in sets)
    done = [0]

    def tick():
        done[0] += 1
        if progress:
            progress(done[0], total)

    wanted = set()
    for album, items in sets:
        if album is None:
            _send_private(chosen, items, result, tick)
            continue
        if not items and album != FOLDER:
            continue
        wanted.add(album)
        folder = chosen.get_child(album)
        _sync(folder, items, result, tick)
        if items:
            result["albums"] += 1
    for album in _sent_before(chosen):
        if album not in wanted:
            _sync(chosen.get_child(album), [], result, None)
            try:
                chosen.get_child(album).get_child(MANIFEST).delete(None)
                chosen.get_child(album).delete(None)        # only when empty
            except GLib.Error:
                pass
    return result


def _app_folder(chosen):
    """The phone app's own folder (Android/data/…/files/store), found by
    going up from CHOSEN to the phone's storage. None when it isn't a phone
    or Dahlia hasn't been opened on it yet (its folder isn't there)."""
    root = chosen
    while root is not None:
        app = root
        for part in APP_FOLDER[:-1]:
            app = app.get_child(part)
        if _exists(app):
            return app.get_child(APP_FOLDER[-1])
        if _exists(root.get_child("Android")):
            return None                  # the phone, but the app isn't on it
        root = root.get_parent()
    return None


def _send_private(chosen, items, result, tick):
    folder = _app_folder(chosen)
    if folder is None:
        return
    private = {"copied": [], "unchanged": [], "removed": [], "failed": []}
    _sync(folder, items, private, tick)
    for key in private:                  # counted in the total, no album named
        result[key] += private[key]
    try:
        folder.get_child(".nomedia").create(Gio.FileCreateFlags.NONE, None).close(None)
    except GLib.Error:
        pass


def _sent_before(chosen):
    """The albums in CHOSEN that Dahlia filled (they hold its manifest)."""
    found = []
    try:
        children = chosen.enumerate_children("standard::name,standard::type",
                                             Gio.FileQueryInfoFlags.NONE, None)
        for info in children:
            name = info.get_name()
            if (info.get_file_type() == Gio.FileType.DIRECTORY and name.startswith("Dahlia ")
                    and _exists(chosen.get_child(name).get_child(MANIFEST))):
                found.append(name)
    except GLib.Error:
        pass
    return found


def _sync(folder, items, result, tick):
    """Make FOLDER hold ITEMS [(path, date)], copying only what changed."""
    try:
        folder.make_directory_with_parents(None)
    except GLib.Error as e:
        if not e.matches(Gio.io_error_quark(), Gio.IOErrorEnum.EXISTS):
            raise
    before = _read_manifest(folder)
    by_source = {v.get("source"): name for name, v in before.items()}

    taken, plan = set(), []
    for path, _date in items:              # keep the names they had last time
        name = by_source.get(path)
        if name and name.casefold() not in taken:
            taken.add(name.casefold())
            plan.append([path, name])
        else:
            plan.append([path, None])
    for entry in plan:
        if entry[1] is None:
            entry[1] = _unique(os.path.basename(entry[0]), taken, folder, before)
            taken.add(entry[1].casefold())
    dates = dict(items)

    after = {}
    for path, name in plan:
        try:
            st = os.stat(path)
        except OSError as e:
            result["failed"].append((name, e.strerror or str(e)))
            continue
        entry = {"source": path, "size": st.st_size, "mtime": int(st.st_mtime),
                 "starred_at": int(dates.get(path) or 0)}
        dest = folder.get_child(name)
        old = before.get(name)
        if (old and old.get("source") == path and old.get("size") == st.st_size
                and old.get("mtime") == int(st.st_mtime) and _exists(dest)):
            result["unchanged"].append(name)
            after[name] = entry
        else:
            try:
                Gio.File.new_for_path(path).copy(
                    dest, Gio.FileCopyFlags.OVERWRITE, None, None, None)
                _stamp(dest, entry["starred_at"])
                result["copied"].append(name)
                after[name] = entry
            except GLib.Error as e:
                result["failed"].append((name, e.message))
        if tick:
            tick()

    for name in before:                    # not wanted here any more: take them out
        if name in after:
            continue
        try:
            folder.get_child(name).delete(None)
            result["removed"].append(name)
        except GLib.Error as e:
            if not e.matches(Gio.io_error_quark(), Gio.IOErrorEnum.NOT_FOUND):
                result["failed"].append((name, e.message))

    _write_manifest(folder, after)


def _stamp(dest, when):
    """Date the copy by when it was starred, so the phone can put the newest
    star first. Not every place keeps file times (a phone over USB may not)."""
    if not when:
        return
    try:
        info = Gio.FileInfo()
        info.set_attribute_uint64(Gio.FILE_ATTRIBUTE_TIME_MODIFIED, when)
        dest.set_attributes_from_info(info, Gio.FileQueryInfoFlags.NONE, None)
    except GLib.Error:
        pass


def summary(result):
    """One line for a toast: what changed."""
    parts = []
    if result["copied"]:
        parts.append(f"{len(result['copied'])} copied")
    if result["removed"]:
        parts.append(f"{len(result['removed'])} removed")
    if result["unchanged"]:
        parts.append(f"{len(result['unchanged'])} already there")
    if result["failed"]:
        parts.append(f"{len(result['failed'])} failed")
    total = len(result["copied"]) + len(result["unchanged"])
    albums = result.get("albums", 1)
    head = (f"{total} {'image' if total == 1 else 'images'} sent"
            + (f" in {albums} albums" if albums > 1 else f" to {FOLDER}"))
    return head + (f" ({', '.join(parts)})" if parts else "")
