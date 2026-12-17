// Your settings, starred pictures and categories, kept on the phone.

import 'dart:convert';

import 'package:flutter/foundation.dart' show listEquals;
import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'library.dart' show desktopPrefix, desktopStarred;

/// Dahlia's gold, matched to the desktop app and its icon.
const accent = Color(0xFFF0AF2F);

enum SortOrder { newest, oldest }

class Store extends ChangeNotifier {
  Store._(this._prefs) {
    _starred = (_prefs.getStringList('starred') ?? const []).toList();
    _loadCategories();
  }

  final SharedPreferences _prefs;
  late List<String> _starred; // asset ids, newest star first

  static Future<Store> load() async => Store._(await SharedPreferences.getInstance());

  // ------------------------------------------------------------ starred

  List<String> get starred => List.unmodifiable(_starred);
  bool isStarred(String id) => _starred.contains(id);

  /// Star or unstar a picture; returns whether it is starred now.
  bool toggleStar(String id) {
    final on = !_starred.remove(id);
    if (on) _starred.insert(0, id);
    _prefs.setStringList('starred', _starred);
    notifyListeners();
    return on;
  }

  void forget(Iterable<String> ids) {
    final gone = ids.toSet();
    final before = _starred.length;
    _starred.removeWhere(gone.contains);
    var changed = _starred.length != before;
    for (final members in _members.values) {
      final n = members.length;
      members.removeWhere(gone.contains);
      changed |= members.length != n;
    }
    if (changed) {
      _prefs.setStringList('starred', _starred);
      _saveCategories();
      notifyListeners();
    }
  }

  // --------------------------------------------------------- categories

  /// The first list, the same as the desktop's; yours to change.
  static const starters = ['Family', 'Memes', 'Sexy'];

  late List<String> _categories;
  late Map<String, List<String>> _members; // category -> asset ids, newest first

  void _loadCategories() {
    _categories = _prefs.getStringList('categories') ?? List.of(starters);
    _members = {};
    try {
      final raw = jsonDecode(_prefs.getString('category_members') ?? '{}') as Map;
      raw.forEach((k, v) {
        if (_categories.contains(k) && v is List) _members[k] = v.whereType<String>().toList();
      });
    } catch (_) {}
    for (final c in _categories) {
      _members.putIfAbsent(c, () => []);
    }
  }

  void _saveCategories() {
    _prefs.setStringList('categories', _categories);
    _prefs.setString('category_members', jsonEncode(_members));
  }

  List<String> get categories => List.unmodifiable(_categories);
  List<String> idsIn(String category) => List.unmodifiable(_members[category] ?? const []);
  bool isIn(String id, String category) => _members[category]?.contains(id) ?? false;
  List<String> categoriesOf(String id) => [for (final c in _categories) if (isIn(id, c)) c];

  /// Put the picture in the category, or take it out; returns whether it is in now.
  bool toggleCategory(String id, String category) {
    final members = _members[category];
    if (members == null) return false;
    final on = !members.remove(id);
    if (on) members.insert(0, id);
    _saveCategories();
    notifyListeners();
    return on;
  }

  /// Why NAME can't be a category, or null when it can.
  String? whyNot(String name, {String? besides}) {
    final n = name.trim();
    if (n.isEmpty) return 'Give it a name';
    if (n.length > 40) return 'That’s too long (40 letters at most)';
    if (n.contains('/')) return 'A name can’t have / in it';
    if (n.toLowerCase() == 'starred') return '“$n” is kept for your stars';
    final taken = _categories.where((c) => c != besides).map((c) => c.toLowerCase());
    if (taken.contains(n.toLowerCase())) return 'There’s already a category called $n';
    return null;
  }

  String? addCategory(String name) {
    final why = whyNot(name);
    if (why != null) return why;
    _categories.add(name.trim());
    _members[name.trim()] = [];
    _saveCategories();
    notifyListeners();
    return null;
  }

  String? renameCategory(String old, String name) {
    final why = whyNot(name, besides: old);
    if (why != null) return why;
    final n = name.trim();
    final i = _categories.indexOf(old);
    if (i < 0) return null;
    _categories[i] = n;
    _members[n] = _members.remove(old) ?? [];
    _saveCategories();
    notifyListeners();
    return null;
  }

  void removeCategory(String name) {
    _categories.remove(name);
    _members.remove(name);
    _saveCategories();
    notifyListeners();
  }

  void moveCategory(String name, int step) {
    final i = _categories.indexOf(name);
    final j = (i + step).clamp(0, _categories.length - 1);
    if (i < 0 || i == j) return;
    _categories.insert(j, _categories.removeAt(i));
    _saveCategories();
    notifyListeners();
  }

  // ------------------------------------------------ from your computer

  /// Use the albums Dahlia on your computer sends: Dahlia Starred is starred,
  /// and Dahlia Memes (say) is filed under Memes.
  bool get fromDesktop => _prefs.getBool('from_desktop') ?? true;
  set fromDesktop(bool v) => _set(() => _prefs.setBool('from_desktop', v));

  /// Bring stars and categories up to date with the desktop's ALBUMS
  /// ({album name: asset ids, newest first}). Pictures new to an album are
  /// starred or filed; those the desktop took out are unstarred or taken out.
  /// A change you make here to one of them stays. A category the desktop sends
  /// that the phone doesn't have yet is added.
  void syncDesktop(Map<String, List<String>>? albums) {
    if (albums == null || !fromDesktop) return;
    Map<String, dynamic> seenAll;
    try {
      seenAll = jsonDecode(_prefs.getString('desktop_albums') ?? '{}') as Map<String, dynamic>;
    } catch (_) {
      seenAll = {};
    }
    var changed = false;
    final made = (_prefs.getStringList('desktop_made') ?? const []).toSet();
    final names = {...albums.keys, ...seenAll.keys};
    for (final album in names) {
      final ids = albums[album] ?? const <String>[];
      final seen = ((seenAll[album] as List?) ?? const []).whereType<String>().toSet();
      final now = ids.toSet();
      final List<String> list;
      if (album == desktopStarred) {
        list = _starred;
      } else {
        final category = album.substring(desktopPrefix.length);
        if (!_members.containsKey(category)) {
          if (ids.isEmpty || whyNot(category) != null) continue;
          _categories.add(category);
          _members[category] = [];
          made.add(category);
          changed = true;
        }
        list = _members[category]!;
      }
      final before = List.of(list);
      list.removeWhere((id) => seen.contains(id) && !now.contains(id));
      list.insertAll(0, ids.where((id) => !seen.contains(id) && !list.contains(id)));
      changed |= !listEquals(before, list);
      // a category that came from the desktop and went again (renamed there, say)
      final category = album.substring(desktopPrefix.length);
      if (album != desktopStarred && !albums.containsKey(album) && made.contains(category) &&
          list.isEmpty) {
        _categories.remove(category);
        _members.remove(category);
        made.remove(category);
        changed = true;
      }
    }
    _prefs.setStringList('desktop_made', made.toList());
    final kept = {for (final e in albums.entries) e.key: e.value};
    _prefs.setString('desktop_albums', jsonEncode(kept));
    if (changed) {
      _prefs.setStringList('starred', _starred);
      _saveCategories();
      notifyListeners();
    }
  }

  // ----------------------------------------------------------- settings

  int get slideshowSeconds => _prefs.getInt('slideshow_seconds') ?? 4;
  set slideshowSeconds(int v) => _set(() => _prefs.setInt('slideshow_seconds', v.clamp(1, 60)));

  bool get loop => _prefs.getBool('loop') ?? true;
  set loop(bool v) => _set(() => _prefs.setBool('loop', v));

  bool get infoOverlay => _prefs.getBool('info_overlay') ?? false;
  set infoOverlay(bool v) => _set(() => _prefs.setBool('info_overlay', v));

  bool get confirmDelete => _prefs.getBool('confirm_delete') ?? true;
  set confirmDelete(bool v) => _set(() => _prefs.setBool('confirm_delete', v));

  SortOrder get order =>
      (_prefs.getString('order') ?? 'newest') == 'oldest' ? SortOrder.oldest : SortOrder.newest;
  set order(SortOrder v) => _set(() => _prefs.setString('order', v.name));

  /// Pictures per row in an album (pinch the grid to change it).
  int get columns => _prefs.getInt('columns') ?? 3;
  set columns(int v) => _set(() => _prefs.setInt('columns', v.clamp(2, 6)));

  void _set(void Function() write) {
    write();
    notifyListeners();
  }
}

/// The store, for any widget below the app.
class StoreScope extends InheritedNotifier<Store> {
  const StoreScope({super.key, required Store store, required super.child})
      : super(notifier: store);

  static Store of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<StoreScope>()!.notifier!;

  static Store read(BuildContext context) =>
      (context.getElementForInheritedWidgetOfExactType<StoreScope>()!.widget as StoreScope)
          .notifier!;
}
