// An album: every picture in it, as a grid. Tap one to view it.

import 'package:material_ui/material_ui.dart';

import 'library.dart';
import 'store.dart';
import 'viewer.dart';

class AlbumPage extends StatefulWidget {
  const AlbumPage({super.key, required this.pictures});
  final Pictures pictures;

  @override
  State<AlbumPage> createState() => _AlbumPageState();
}

class _AlbumPageState extends State<AlbumPage> {
  Pictures get pictures => widget.pictures;

  @override
  void initState() {
    super.initState();
    pictures.addListener(_changed);
  }

  @override
  void dispose() {
    pictures.removeListener(_changed);
    super.dispose();
  }

  void _changed() => mounted ? setState(() {}) : null;

  void _open(int index, {bool slideshow = false}) {
    Navigator.push(
      context,
      MaterialPageRoute(
          builder: (_) => Viewer(pictures: pictures, start: index, slideshow: slideshow)),
    );
  }

  @override
  Widget build(BuildContext context) {
    final store = StoreScope.of(context);
    final columns = store.columns;
    return Scaffold(
      backgroundColor: Colors.black,
      body: CustomScrollView(
        slivers: [
          SliverAppBar(
            pinned: true,
            backgroundColor: const Color(0xF0000000),
            surfaceTintColor: Colors.transparent,
            title: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(pictures.title, style: const TextStyle(fontSize: 18)),
                Text('${pictures.count} ${pictures.count == 1 ? 'picture' : 'pictures'}',
                    style: const TextStyle(fontSize: 12, color: Color(0x80FFFFFF))),
              ],
            ),
            actions: [
              IconButton(
                icon: Icon(columns >= 5 ? Icons.grid_view_rounded : Icons.apps_rounded),
                tooltip: 'Bigger or smaller',
                onPressed: () => store.columns = columns >= 5 ? 2 : columns + 1,
              ),
              IconButton(
                icon: const Icon(Icons.play_arrow_rounded, color: accent),
                tooltip: 'Slideshow',
                onPressed: pictures.count > 1 ? () => _open(0, slideshow: true) : null,
              ),
            ],
          ),
          SliverPadding(
            padding: const EdgeInsets.all(2),
            sliver: SliverGrid(
              gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                crossAxisCount: columns,
                mainAxisSpacing: 2,
                crossAxisSpacing: 2,
              ),
              delegate: SliverChildBuilderDelegate(
                (context, i) {
                  final entity = pictures.at(i);
                  final starred = entity != null && store.isStarred(entity.id);
                  return GestureDetector(
                    onTap: () => _open(i),
                    child: Stack(fit: StackFit.expand, children: [
                      PictureThumb(entity, edge: columns <= 2 ? 500 : 300),
                      if (starred)
                        const Positioned(
                          right: 5,
                          top: 5,
                          child: Icon(Icons.star_rounded, color: accent, size: 18,
                              shadows: [Shadow(color: Color(0xA0000000), blurRadius: 6)]),
                        ),
                    ]),
                  );
                },
                childCount: pictures.count,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
