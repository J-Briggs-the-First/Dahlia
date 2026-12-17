// The phone's pictures: albums, the pictures in them, and thumbnails.

import 'dart:typed_data';

import 'package:material_ui/material_ui.dart';
import 'package:photo_manager/photo_manager.dart';

import 'store.dart';

/// Asks for the pictures (once); true when Dahlia may see some or all of them.
Future<bool> askForPictures() async {
  final state = await PhotoManager.requestPermissionExtend(
    requestOption: const PermissionRequestOption(
      androidPermission: AndroidPermission(type: RequestType.image, mediaLocation: false),
    ),
  );
  return state.hasAccess;
}

FilterOptionGroup _filter(SortOrder order) => FilterOptionGroup(
      orders: [OrderOption(type: OrderOptionType.createDate, asc: order == SortOrder.oldest)],
    );

class Album {
  Album(this.path, this.count, this.cover);
  final AssetPathEntity path;
  final int count;
  final AssetEntity? cover;
  String get name => path.isAll ? 'All Pictures' : path.name;
}

/// Every album with pictures in it, "All Pictures" first, then the fullest.
Future<List<Album>> loadAlbums(SortOrder order) async {
  final paths = await PhotoManager.getAssetPathList(
    type: RequestType.image,
    filterOption: _filter(order),
  );
  final albums = <Album>[];
  for (final path in paths) {
    final count = await path.assetCountAsync;
    if (count == 0) continue;
    final first = await path.getAssetListRange(start: 0, end: 1);
    albums.add(Album(path, count, first.isEmpty ? null : first.first));
  }
  albums.sort((a, b) {
    if (a.path.isAll != b.path.isAll) return a.path.isAll ? -1 : 1;
    return b.count.compareTo(a.count);
  });
  return albums;
}

/// The albums "Send Starred to Phone" on the desktop fills: Dahlia Starred,
/// and one per category (Dahlia Memes…).
const desktopStarred = 'Dahlia Starred';
const desktopPrefix = 'Dahlia ';

bool isDesktopAlbum(String name) => name.startsWith(desktopPrefix) && name.length > desktopPrefix.length;

/// The desktop's albums on this phone, {name: asset ids, newest first} (the
/// desktop dates each copy by when it was starred or filed); null when the
/// phone has none of them.
Future<Map<String, List<String>>?> desktopAlbums() async {
  final paths = await PhotoManager.getAssetPathList(
    type: RequestType.image,
    filterOption: FilterOptionGroup(
      orders: [const OrderOption(type: OrderOptionType.updateDate, asc: false)],
    ),
  );
  Map<String, List<String>>? albums;
  for (final path in paths) {
    if (path.isAll || !isDesktopAlbum(path.name)) continue;
    final count = await path.assetCountAsync;
    final list = await path.getAssetListRange(start: 0, end: count);
    (albums ??= {}).putIfAbsent(path.name, () => []).addAll(list.map((e) => e.id));
  }
  return albums;
}

/// The pictures of an album, fetched a page at a time as you scroll.
class Pictures extends ChangeNotifier {
  Pictures.album(this._path, this.count, this.title) : _ids = null;
  Pictures.ids(List<String> ids, this.title)
      : _path = null,
        _ids = ids,
        count = ids.length;

  final AssetPathEntity? _path;
  final List<String>? _ids;
  final String title;
  int count;
  final Map<int, AssetEntity> _loaded = {};
  final Set<int> _pages = {};
  static const _page = 60;

  AssetEntity? at(int index) {
    final entity = _loaded[index];
    if (entity == null) _fetch(index ~/ _page);
    return entity;
  }

  Future<AssetEntity?> get(int index) async {
    if (_loaded[index] == null) await _fetch(index ~/ _page);
    return _loaded[index];
  }

  Future<void> _fetch(int page) async {
    if (!_pages.add(page)) return;
    if (_path != null) {
      final list = await _path.getAssetListPaged(page: page, size: _page);
      for (var i = 0; i < list.length; i++) {
        _loaded[page * _page + i] = list[i];
      }
    } else {
      final ids = _ids!;
      final end = ((page + 1) * _page).clamp(0, ids.length);
      for (var i = page * _page; i < end; i++) {
        final entity = await AssetEntity.fromId(ids[i]);
        if (entity != null) _loaded[i] = entity;
      }
    }
    notifyListeners();
  }

  /// A picture was deleted: everything after it moves up one.
  void removeAt(int index) {
    final moved = <int, AssetEntity>{};
    _loaded.forEach((i, e) {
      if (i < index) moved[i] = e;
      if (i > index) moved[i - 1] = e;
    });
    _loaded
      ..clear()
      ..addAll(moved);
    _ids?.removeAt(index);
    count -= 1;
    notifyListeners();
  }
}

/// Recently drawn thumbnails, so scrolling back is instant.
class ThumbCache {
  static final _cache = <String, Uint8List>{};  // (insertion-ordered: oldest first)
  static const _keep = 600;

  static Uint8List? peek(String key) {
    final data = _cache.remove(key);
    if (data != null) _cache[key] = data;
    return data;
  }

  static Future<Uint8List?> load(AssetEntity entity, int edge) async {
    final key = '${entity.id}@$edge';
    final hit = peek(key);
    if (hit != null) return hit;
    final data = await entity.thumbnailDataWithSize(ThumbnailSize.square(edge), quality: 85);
    if (data != null) {
      _cache[key] = data;
      while (_cache.length > _keep) {
        _cache.remove(_cache.keys.first);
      }
    }
    return data;
  }
}

/// A square thumbnail that fades in.
class PictureThumb extends StatefulWidget {
  const PictureThumb(this.entity, {super.key, this.edge = 300, this.fit = BoxFit.cover});
  final AssetEntity? entity;
  final int edge;
  final BoxFit fit;

  @override
  State<PictureThumb> createState() => _PictureThumbState();
}

class _PictureThumbState extends State<PictureThumb> {
  Uint8List? _data;

  @override
  void initState() {
    super.initState();
    _start();
  }

  @override
  void didUpdateWidget(PictureThumb old) {
    super.didUpdateWidget(old);
    if (old.entity?.id != widget.entity?.id) _start();
  }

  void _start() {
    final entity = widget.entity;
    if (entity == null) {
      _data = null;
      return;
    }
    _data = ThumbCache.peek('${entity.id}@${widget.edge}');
    if (_data != null) return;
    ThumbCache.load(entity, widget.edge).then((data) {
      if (mounted && widget.entity?.id == entity.id) setState(() => _data = data);
    });
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    return AnimatedSwitcher(
      duration: const Duration(milliseconds: 180),
      child: data == null
          ? const ColoredBox(color: Color(0xFF16161A), child: SizedBox.expand())
          : Image.memory(data,
              key: ValueKey(widget.entity?.id),
              fit: widget.fit,
              gaplessPlayback: true,
              width: double.infinity,
              height: double.infinity),
    );
  }
}
