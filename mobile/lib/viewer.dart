// The viewer: the picture, edge to edge on black. Swipe for the next one,
// pinch or double-tap to zoom, tap to bring the controls back.

import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:photo_manager/photo_manager.dart';
import 'package:share_plus/share_plus.dart';

import 'categories.dart';
import 'library.dart';
import 'store.dart';

class Viewer extends StatefulWidget {
  const Viewer({super.key, required this.pictures, required this.start, this.slideshow = false});
  final Pictures pictures;
  final int start;
  final bool slideshow;

  @override
  State<Viewer> createState() => _ViewerState();
}

class _ViewerState extends State<Viewer> {
  late final PageController _pages = PageController(initialPage: widget.start);
  late int _index = widget.start;
  bool _chrome = true;
  bool _zoomed = false;
  Timer? _hide;
  Timer? _slideshow;
  final Map<String, int> _turns = {}; // quarter turns, per picture (not saved)

  Store get store => StoreScope.read(context);
  Pictures get pictures => widget.pictures;

  @override
  void initState() {
    super.initState();
    pictures.addListener(_changed);
    _scheduleHide();
    if (widget.slideshow) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _toggleSlideshow());
    }
  }

  @override
  void dispose() {
    pictures.removeListener(_changed);
    _hide?.cancel();
    _slideshow?.cancel();
    _pages.dispose();
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
    super.dispose();
  }

  void _changed() => mounted ? setState(() {}) : null;

  // ------------------------------------------------------------ chrome

  void _setChrome(bool on) {
    if (on == _chrome) return;
    setState(() => _chrome = on);
    SystemChrome.setEnabledSystemUIMode(
        on ? SystemUiMode.edgeToEdge : SystemUiMode.immersiveSticky);
    if (on) _scheduleHide();
  }

  void _scheduleHide() {
    _hide?.cancel();
    _hide = Timer(const Duration(seconds: 4), () {
      if (mounted && _slideshow == null) _setChrome(false);
    });
  }

  void _onTap() {
    if (_slideshow != null) {
      _toggleSlideshow();
      return;
    }
    _setChrome(!_chrome);
  }

  // --------------------------------------------------------- slideshow

  void _toggleSlideshow() {
    if (_slideshow != null) {
      _slideshow!.cancel();
      setState(() => _slideshow = null);
      _toast('Slideshow stopped');
      _setChrome(true);
      return;
    }
    if (pictures.count < 2) return;
    setState(() {
      _slideshow = Timer.periodic(Duration(seconds: store.slideshowSeconds), (_) => _advance());
    });
    _setChrome(false);
    _toast('Slideshow — tap to stop');
  }

  void _advance() {
    var next = _index + 1;
    if (next >= pictures.count) {
      if (!store.loop) {
        _toggleSlideshow();
        return;
      }
      _pages.jumpToPage(0);
      return;
    }
    _pages.animateToPage(next, duration: const Duration(milliseconds: 450), curve: Curves.easeOut);
  }

  // ----------------------------------------------------------- actions

  AssetEntity? get _current => pictures.at(_index);

  void _toast(String text) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(
        content: Text(text),
        behavior: SnackBarBehavior.floating,
        duration: const Duration(milliseconds: 1400),
        width: 280,
      ));
  }

  void _star() {
    final entity = _current;
    if (entity == null) return;
    HapticFeedback.selectionClick();
    final on = store.toggleStar(entity.id);
    _toast(on ? 'Starred' : 'No longer starred');
    setState(() {});
  }

  Future<void> _categories() async {
    final entity = _current;
    if (entity == null) return;
    _hide?.cancel();
    await showCategorySheet(context, entity.id);
    if (mounted) setState(() {});
    _scheduleHide();
  }

  void _rotate() {
    final entity = _current;
    if (entity == null) return;
    setState(() => _turns[entity.id] = ((_turns[entity.id] ?? 0) + 1) % 4);
    _scheduleHide();
  }

  Future<void> _share() async {
    final entity = _current;
    final file = await entity?.file;
    if (file == null) {
      _toast('This picture can’t be shared');
      return;
    }
    await SharePlus.instance.share(ShareParams(files: [XFile(file.path)]));
  }

  Future<void> _delete() async {
    final entity = _current;
    if (entity == null) return;
    if (store.confirmDelete) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Delete this picture?'),
          content: const Text('It’s removed from your phone, and from every album it’s in.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
            TextButton(
                onPressed: () => Navigator.pop(context, true),
                style: TextButton.styleFrom(foregroundColor: const Color(0xFFF26B6B)),
                child: const Text('Delete')),
          ],
        ),
      );
      if (ok != true) return;
    }
    final gone = await PhotoManager.editor.deleteWithIds([entity.id]);
    if (!mounted || !gone.contains(entity.id)) return;
    store.forget(gone);
    pictures.removeAt(_index);
    if (pictures.count == 0) {
      Navigator.pop(context);
      return;
    }
    setState(() => _index = _index.clamp(0, pictures.count - 1));
    _toast('Deleted');
  }

  void _toggleInfo() {
    store.infoOverlay = !store.infoOverlay;
    setState(() {});
    _scheduleHide();
  }

  // ------------------------------------------------------------ build

  @override
  Widget build(BuildContext context) {
    final entity = _current;
    final starred = entity != null && store.isStarred(entity.id);
    final padding = MediaQuery.paddingOf(context);
    return Scaffold(
      backgroundColor: Colors.black,
      body: Stack(
        children: [
          Positioned.fill(
            child: PageView.builder(
              controller: _pages,
              itemCount: pictures.count,
              physics: _zoomed ? const NeverScrollableScrollPhysics() : const PageScrollPhysics(),
              onPageChanged: (i) {
                setState(() {
                  _index = i;
                  _zoomed = false;
                });
              },
              itemBuilder: (context, i) {
                final e = pictures.at(i);
                return _PicturePage(
                  key: ValueKey(e?.id ?? 'loading-$i'),
                  entity: e,
                  turns: e == null ? 0 : _turns[e.id] ?? 0,
                  onTap: _onTap,
                  onZoom: (z) {
                    if (z != _zoomed) setState(() => _zoomed = z);
                  },
                );
              },
            ),
          ),
          // the info overlay, bottom left, clear of the dock
          if (store.infoOverlay && entity != null)
            Positioned(
              left: 14,
              bottom: padding.bottom + (_chrome ? 96 : 18),
              child: IgnorePointer(child: _InfoCard(
                  entity: entity,
                  album: pictures.title,
                  categories: store.categoriesOf(entity.id))),
            ),
          // top: back, name, position, star
          _Fade(
            visible: _chrome,
            alignment: Alignment.topCenter,
            child: Container(
              padding: EdgeInsets.fromLTRB(4, padding.top + 2, 8, 22),
              decoration: const BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [Color(0xE0000000), Color(0x00000000)],
                ),
              ),
              child: Row(children: [
                IconButton(
                  icon: const Icon(Icons.arrow_back),
                  color: Colors.white,
                  tooltip: 'Back',
                  onPressed: () => Navigator.pop(context),
                ),
                Expanded(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(entity?.title ?? '',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(color: Colors.white, fontSize: 15)),
                      Text('${_index + 1} / ${pictures.count}',
                          style: const TextStyle(
                              color: Color(0x99FFFFFF),
                              fontSize: 12,
                              fontFeatures: [FontFeature.tabularFigures()])),
                    ],
                  ),
                ),
                IconButton(
                  icon: Icon(starred ? Icons.star_rounded : Icons.star_outline_rounded),
                  color: starred ? accent : Colors.white70,
                  tooltip: starred ? 'Unstar' : 'Star',
                  onPressed: _star,
                ),
              ]),
            ),
          ),
          // bottom: the dock
          _Fade(
            visible: _chrome,
            alignment: Alignment.bottomCenter,
            child: Padding(
              padding: EdgeInsets.only(bottom: padding.bottom + 16),
              child: _Dock(children: [
                _DockButton(Icons.ios_share, 'Share', _share),
                _DockButton(Icons.rotate_right, 'Rotate', _rotate),
                _DockButton(Icons.sell_outlined, 'Categories', _categories,
                    on: entity != null && store.categoriesOf(entity.id).isNotEmpty),
                _DockButton(Icons.info_outline, 'Info', _toggleInfo, on: store.infoOverlay),
                _DockButton(Icons.delete_outline, 'Delete', _delete),
                _PlayButton(playing: _slideshow != null, onPressed: _toggleSlideshow),
              ]),
            ),
          ),
        ],
      ),
    );
  }
}

/// One picture: a quick thumbnail at once, then the sharp one; pinch and
/// double-tap zoom.
class _PicturePage extends StatefulWidget {
  const _PicturePage({
    super.key,
    required this.entity,
    required this.turns,
    required this.onTap,
    required this.onZoom,
  });
  final AssetEntity? entity;
  final int turns;
  final VoidCallback onTap;
  final ValueChanged<bool> onZoom;

  @override
  State<_PicturePage> createState() => _PicturePageState();
}

class _PicturePageState extends State<_PicturePage> with SingleTickerProviderStateMixin {
  final _transform = TransformationController();
  late final AnimationController _anim =
      AnimationController(vsync: this, duration: const Duration(milliseconds: 220));
  Animation<Matrix4>? _zoomAnim;
  Uint8List? _sharp;
  bool _asked = false;
  Offset _tapAt = Offset.zero;

  @override
  void initState() {
    super.initState();
    _transform.addListener(() => widget.onZoom(_transform.value.getMaxScaleOnAxis() > 1.01));
    _anim.addListener(() {
      if (_zoomAnim != null) _transform.value = _zoomAnim!.value;
    });
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (!_asked) {
      _asked = true;
      _loadSharp();
    }
  }

  @override
  void dispose() {
    _anim.dispose();
    _transform.dispose();
    super.dispose();
  }

  Future<void> _loadSharp() async {
    final entity = widget.entity;
    if (entity == null) return;
    // twice the screen, so zooming stays crisp, but never more than the original
    final screen = MediaQuery.sizeOf(context) * MediaQuery.devicePixelRatioOf(context);
    final longest = (screen.longestSide * 2).clamp(1024, 4096).round();
    final size = entity.orientatedSize;
    final scale = (longest / size.longestSide).clamp(0.0, 1.0);
    final w = (size.width * scale).round().clamp(1, 1 << 14);
    final h = (size.height * scale).round().clamp(1, 1 << 14);
    final data = await entity.thumbnailDataWithSize(ThumbnailSize(w, h), quality: 92);
    if (mounted) setState(() => _sharp = data);
  }

  void _doubleTap() {
    final zoomed = _transform.value.getMaxScaleOnAxis() > 1.01;
    final Matrix4 end;
    if (zoomed) {
      end = Matrix4.identity();
    } else {
      const s = 2.5;
      end = Matrix4.identity()
        ..translateByDouble(-_tapAt.dx * (s - 1), -_tapAt.dy * (s - 1), 0, 1)
        ..scaleByDouble(s, s, 1, 1);
    }
    _zoomAnim = Matrix4Tween(begin: _transform.value, end: end)
        .animate(CurvedAnimation(parent: _anim, curve: Curves.easeOutCubic));
    _anim.forward(from: 0);
  }

  @override
  Widget build(BuildContext context) {
    final entity = widget.entity;
    if (entity == null) {
      return const Center(child: CircularProgressIndicator(color: accent, strokeWidth: 2));
    }
    final Widget picture = _sharp != null
        ? Image.memory(_sharp!, fit: BoxFit.contain, gaplessPlayback: true)
        : PictureThumb(entity, edge: 300, fit: BoxFit.contain);
    return GestureDetector(
      onTap: widget.onTap,
      onDoubleTapDown: (d) => _tapAt = d.localPosition,
      onDoubleTap: _doubleTap,
      child: InteractiveViewer(
        transformationController: _transform,
        minScale: 1,
        maxScale: 8,
        child: SizedBox.expand(
          child: RotatedBox(quarterTurns: widget.turns, child: Center(child: picture)),
        ),
      ),
    );
  }
}

class _InfoCard extends StatelessWidget {
  const _InfoCard({required this.entity, required this.album, this.categories = const []});
  final AssetEntity entity;
  final String album;
  final List<String> categories;

  @override
  Widget build(BuildContext context) {
    final size = entity.orientatedSize;
    final mp = size.width * size.height / 1e6;
    final date = entity.createDateTime;
    String two(int n) => n.toString().padLeft(2, '0');
    final when = '${date.year}-${two(date.month)}-${two(date.day)}  ${two(date.hour)}:${two(date.minute)}';
    final rows = <String>[
      entity.title ?? '',
      '${size.width.round()} × ${size.height.round()}  ·  ${mp.toStringAsFixed(1)} MP',
      when,
      if ((entity.relativePath ?? '').isNotEmpty) entity.relativePath! else album,
      if (categories.isNotEmpty) categories.join('  ·  '),
    ];
    return Container(
      constraints: const BoxConstraints(maxWidth: 300),
      padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
      decoration: BoxDecoration(
        color: const Color(0xB0101014),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0x18FFFFFF)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          for (var i = 0; i < rows.length; i++)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 1.5),
              child: Text(rows[i],
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: TextStyle(
                      color: i == 0 ? Colors.white : const Color(0xB3FFFFFF),
                      fontSize: i == 0 ? 13.5 : 12.5,
                      fontWeight: i == 0 ? FontWeight.w600 : FontWeight.normal,
                      fontFeatures: const [FontFeature.tabularFigures()])),
            ),
        ],
      ),
    );
  }
}

/// Slides and fades with the controls.
class _Fade extends StatelessWidget {
  const _Fade({required this.visible, required this.alignment, required this.child});
  final bool visible;
  final Alignment alignment;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: alignment,
      child: IgnorePointer(
        ignoring: !visible,
        child: AnimatedOpacity(
          opacity: visible ? 1 : 0,
          duration: const Duration(milliseconds: 220),
          child: AnimatedSlide(
            offset: visible ? Offset.zero : Offset(0, alignment.y * 0.3),
            duration: const Duration(milliseconds: 220),
            curve: Curves.easeOut,
            child: child,
          ),
        ),
      ),
    );
  }
}

/// A capsule of smoked glass, as on the desktop.
class _Dock extends StatelessWidget {
  const _Dock({required this.children});
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 5),
      decoration: BoxDecoration(
        gradient: const LinearGradient(
          begin: Alignment.topCenter,
          end: Alignment.bottomCenter,
          colors: [Color(0xDC2E2E34), Color(0xE616161A)],
        ),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: const Color(0x1AFFFFFF)),
        boxShadow: const [BoxShadow(color: Color(0x80000000), blurRadius: 18, offset: Offset(0, 6))],
      ),
      child: Row(mainAxisSize: MainAxisSize.min, children: children),
    );
  }
}

class _DockButton extends StatelessWidget {
  const _DockButton(this.icon, this.tooltip, this.onPressed, {this.on = false});
  final IconData icon;
  final String tooltip;
  final VoidCallback onPressed;
  final bool on;

  @override
  Widget build(BuildContext context) {
    return IconButton(
      icon: Icon(icon, size: 22),
      tooltip: tooltip,
      color: on ? accent : const Color(0xE6FFFFFF),
      style: IconButton.styleFrom(
        backgroundColor: on ? accent.withValues(alpha: 0.14) : Colors.transparent,
        fixedSize: const Size(48, 44),
      ),
      onPressed: onPressed,
    );
  }
}

class _PlayButton extends StatelessWidget {
  const _PlayButton({required this.playing, required this.onPressed});
  final bool playing;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(left: 4),
      child: IconButton.filled(
        icon: Icon(playing ? Icons.pause_rounded : Icons.play_arrow_rounded, size: 24),
        tooltip: playing ? 'Stop the slideshow' : 'Slideshow',
        style: IconButton.styleFrom(
          backgroundColor: accent,
          foregroundColor: const Color(0xFF17120A),
          fixedSize: const Size(46, 46),
        ),
        onPressed: onPressed,
      ),
    );
  }
}
