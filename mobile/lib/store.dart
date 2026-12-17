// Your settings and starred pictures, kept on the phone.

import 'package:material_ui/material_ui.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Dahlia's gold, matched to the desktop app and its icon.
const accent = Color(0xFFF0AF2F);

enum SortOrder { newest, oldest }

class Store extends ChangeNotifier {
  Store._(this._prefs) {
    _starred = (_prefs.getStringList('starred') ?? const []).toList();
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
    final before = _starred.length;
    _starred.removeWhere(ids.contains);
    if (_starred.length != before) {
      _prefs.setStringList('starred', _starred);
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
