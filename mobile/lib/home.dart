// Home: your starred pictures along the top, then every album.

import 'package:material_ui/material_ui.dart';
import 'package:photo_manager/photo_manager.dart';

import 'album.dart';
import 'categories.dart';
import 'hidden.dart';
import 'library.dart';
import 'settings_page.dart';
import 'store.dart';
import 'viewer.dart';

class Home extends StatefulWidget {
  const Home({super.key});

  @override
  State<Home> createState() => _HomeState();
}

enum _Access { asking, granted, refused }

class _HomeState extends State<Home> with WidgetsBindingObserver {
  _Access _access = _Access.asking;
  List<Album>? _albums;
  SortOrder? _loadedOrder;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _ask();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    PhotoManager.removeChangeCallback(_onLibraryChanged);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // back from the system settings (where access may have been given)
    if (state == AppLifecycleState.resumed && _access == _Access.refused) _ask();
  }

  Future<void> _ask() async {
    final ok = await askForPictures();
    if (!mounted) return;
    setState(() => _access = ok ? _Access.granted : _Access.refused);
    if (ok) {
      PhotoManager.addChangeCallback(_onLibraryChanged);
      PhotoManager.startChangeNotify();
      await _load();
    }
  }

  void _onLibraryChanged(_) => _load();

  Future<void> _load() async {
    final store = StoreScope.read(context);
    final order = store.order;
    store.syncDesktop(await desktopAlbums());
    final all = await loadAlbums(order);
    // the desktop's albums show as Starred and as categories instead
    final albums = store.fromDesktop
        ? all.where((a) => a.path.isAll || !isDesktopAlbum(a.path.name)).toList()
        : all;
    if (mounted) {
      setState(() {
        _albums = albums;
        _loadedOrder = order;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final store = StoreScope.of(context);
    if (_access == _Access.granted && _loadedOrder != null && _loadedOrder != store.order) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _load());
      _loadedOrder = store.order;
    }
    return Scaffold(
      backgroundColor: Colors.black,
      body: switch (_access) {
        _Access.asking => const Center(child: CircularProgressIndicator(color: accent)),
        _Access.refused => _NoAccess(onAsk: _ask),
        _Access.granted => RefreshIndicator(
            color: accent,
            backgroundColor: const Color(0xFF1C1C21),
            onRefresh: _load,
            child: CustomScrollView(
              slivers: [
                SliverAppBar(
                  pinned: true,
                  backgroundColor: const Color(0xF0000000),
                  surfaceTintColor: Colors.transparent,
                  titleSpacing: 16,
                  title: GestureDetector(
                    onLongPress: () => openPrivate(context), // (unlisted: see hidden.dart)
                    child: Row(children: [
                      ClipRRect(
                        borderRadius: BorderRadius.circular(8),
                        child: Image.asset('assets/icon.png', width: 30, height: 30),
                      ),
                      const SizedBox(width: 12),
                      const Text('Dahlia',
                          style: TextStyle(fontWeight: FontWeight.w600, letterSpacing: 0.2)),
                    ]),
                  ),
                  actions: [
                    IconButton(
                      icon: const Icon(Icons.settings_outlined),
                      tooltip: 'Settings',
                      onPressed: () => Navigator.push(
                          context, MaterialPageRoute(builder: (_) => const SettingsPage())),
                    ),
                  ],
                ),
                if (store.starred.isNotEmpty) ..._starredSection(context, store),
                ..._categoriesSection(context, store),
                _heading('Albums'),
                if (_albums == null)
                  const SliverFillRemaining(
                      child: Center(child: CircularProgressIndicator(color: accent)))
                else if (_albums!.isEmpty)
                  const SliverFillRemaining(
                    child: Center(
                      child: Text('No pictures on this phone yet',
                          style: TextStyle(color: Colors.white54)),
                    ),
                  )
                else
                  SliverPadding(
                    padding: const EdgeInsets.fromLTRB(12, 4, 12, 24),
                    sliver: SliverGrid(
                      gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
                        maxCrossAxisExtent: 220,
                        mainAxisSpacing: 14,
                        crossAxisSpacing: 12,
                        childAspectRatio: 0.82,
                      ),
                      delegate: SliverChildBuilderDelegate(
                        (context, i) => _AlbumCard(album: _albums![i]),
                        childCount: _albums!.length,
                      ),
                    ),
                  ),
              ],
            ),
          ),
      },
    );
  }

  Widget _heading(String text, {Widget? trailing}) => SliverToBoxAdapter(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 18, 8, 8),
          child: Row(children: [
            Expanded(
              child: Text(text.toUpperCase(),
                  style: const TextStyle(
                      color: Color(0x80FFFFFF),
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                      letterSpacing: 1.2)),
            ),
            ?trailing,
          ]),
        ),
      );

  List<Widget> _categoriesSection(BuildContext context, Store store) {
    final names = store.categories;
    return [
      _heading('Categories',
          trailing: TextButton(
            onPressed: () => Navigator.push(
                context, MaterialPageRoute(builder: (_) => const CategoriesPage())),
            style: TextButton.styleFrom(foregroundColor: Colors.white70),
            child: const Text('Manage'),
          )),
      SliverToBoxAdapter(
        child: SizedBox(
          height: 96,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            itemCount: names.length + 1,
            separatorBuilder: (_, _) => const SizedBox(width: 8),
            itemBuilder: (context, i) {
              if (i == names.length) {
                return SizedBox(
                  width: 96,
                  child: OutlinedButton(
                    onPressed: () async {
                      final name = await askCategoryName(context);
                      if (name != null) store.addCategory(name);
                    },
                    style: OutlinedButton.styleFrom(
                      foregroundColor: accent,
                      side: const BorderSide(color: Color(0x30FFFFFF)),
                      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                    ),
                    child: const Icon(Icons.add_rounded),
                  ),
                );
              }
              return _CategoryCard(name: names[i], ids: store.idsIn(names[i]));
            },
          ),
        ),
      ),
    ];
  }

  List<Widget> _starredSection(BuildContext context, Store store) {
    final ids = store.starred;
    void open({int start = 0, bool slideshow = false}) {
      Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) => Viewer(
              pictures: Pictures.ids(List.of(ids), 'Starred'), start: start, slideshow: slideshow),
        ),
      );
    }

    return [
      _heading('Starred',
          trailing: Row(mainAxisSize: MainAxisSize.min, children: [
            TextButton.icon(
              onPressed: () => open(slideshow: true),
              icon: const Icon(Icons.play_arrow_rounded, size: 18),
              label: const Text('Slideshow'),
              style: TextButton.styleFrom(foregroundColor: accent),
            ),
            TextButton(
              onPressed: () => Navigator.push(
                  context,
                  MaterialPageRoute(
                      builder: (_) => AlbumPage(pictures: Pictures.ids(List.of(ids), 'Starred')))),
              style: TextButton.styleFrom(foregroundColor: Colors.white70),
              child: const Text('See all'),
            ),
          ])),
      SliverToBoxAdapter(
        child: SizedBox(
          height: 118,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            itemCount: ids.length.clamp(0, 30),
            separatorBuilder: (_, _) => const SizedBox(width: 8),
            itemBuilder: (context, i) => _StarredThumb(id: ids[i], onTap: () => open(start: i)),
          ),
        ),
      ),
    ];
  }
}

class _CategoryCard extends StatelessWidget {
  const _CategoryCard({required this.name, required this.ids});
  final String name;
  final List<String> ids;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: () => openCategory(context, name),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(12),
        child: SizedBox(
          width: 132,
          height: 96,
          child: Stack(fit: StackFit.expand, children: [
            if (ids.isEmpty)
              const ColoredBox(color: Color(0xFF16161A))
            else
              FutureBuilder<AssetEntity?>(
                future: AssetEntity.fromId(ids.first),
                builder: (context, snap) => PictureThumb(snap.data, edge: 300),
              ),
            const DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [Color(0x00000000), Color(0xC0000000)],
                ),
              ),
            ),
            Positioned(
              left: 10,
              right: 8,
              bottom: 8,
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                        color: Colors.white, fontSize: 14, fontWeight: FontWeight.w600)),
                Text('${ids.length}',
                    style: const TextStyle(color: Color(0xB3FFFFFF), fontSize: 12)),
              ]),
            ),
          ]),
        ),
      ),
    );
  }
}

class _StarredThumb extends StatelessWidget {
  const _StarredThumb({required this.id, required this.onTap});
  final String id;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<AssetEntity?>(
      future: AssetEntity.fromId(id),
      builder: (context, snap) => GestureDetector(
        onTap: onTap,
        child: ClipRRect(
          borderRadius: BorderRadius.circular(12),
          child: SizedBox(width: 118, height: 118, child: PictureThumb(snap.data, edge: 300)),
        ),
      ),
    );
  }
}

class _AlbumCard extends StatelessWidget {
  const _AlbumCard({required this.album});
  final Album album;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: () => Navigator.push(
        context,
        MaterialPageRoute(
          builder: (_) =>
              AlbumPage(pictures: Pictures.album(album.path, album.count, album.name)),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(14),
              child: PictureThumb(album.cover, edge: 400),
            ),
          ),
          const SizedBox(height: 8),
          Text(album.name,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(color: Colors.white, fontSize: 14, fontWeight: FontWeight.w500)),
          Text('${album.count} ${album.count == 1 ? 'picture' : 'pictures'}',
              style: const TextStyle(color: Color(0x80FFFFFF), fontSize: 12)),
        ],
      ),
    );
  }
}

class _NoAccess extends StatelessWidget {
  const _NoAccess({required this.onAsk});
  final VoidCallback onAsk;

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      child: Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            ClipRRect(
              borderRadius: BorderRadius.circular(20),
              child: Image.asset('assets/icon.png', width: 84, height: 84),
            ),
            const SizedBox(height: 24),
            const Text('Dahlia needs your pictures',
                style: TextStyle(color: Colors.white, fontSize: 20, fontWeight: FontWeight.w600)),
            const SizedBox(height: 10),
            const Text(
              'Allow access to your photos to see them here. Nothing leaves your phone.',
              textAlign: TextAlign.center,
              style: TextStyle(color: Colors.white60, height: 1.4),
            ),
            const SizedBox(height: 24),
            FilledButton(
              onPressed: onAsk,
              style: FilledButton.styleFrom(
                  backgroundColor: accent, foregroundColor: const Color(0xFF17120A)),
              child: const Text('Allow Access'),
            ),
            TextButton(
              onPressed: PhotoManager.openSetting,
              style: TextButton.styleFrom(foregroundColor: Colors.white70),
              child: const Text('Open Settings'),
            ),
          ]),
        ),
      ),
    );
  }
}
