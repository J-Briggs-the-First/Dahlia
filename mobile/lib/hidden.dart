// Pictures kept out of sight. The computer's Send to Phone copies the
// pictures you hid there into this app's own storage
// (Android/data/<app>/files/store), which the Gallery and Google Photos never
// look in. A long press on the name at the top of the home screen asks for a
// PIN and shows them. Nothing else in the app mentions it.

import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:crypto/crypto.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:path_provider/path_provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'store.dart';

const _window = MethodChannel('dahlia/window');
const _pictures = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp', '.heic', '.heif', '.avif'};

/// Make sure the app's own folder exists, so the computer can send to it.
Future<Directory?> privateFolder() async {
  try {
    final base = await getExternalStorageDirectory(); // (Android only)
    if (base == null) return null;
    // made by the app itself, so the app owns it (and can read what the
    // computer puts in it)
    return await Directory('${base.path}/store').create(recursive: true);
  } catch (_) {
    return null;
  }
}

/// The pictures, the most recently hidden first (the computer's list says when).
Future<List<File>> privatePictures() async {
  final folder = await privateFolder();
  if (folder == null || !await folder.exists()) return [];
  final when = <String, num>{};
  try {
    final sent = jsonDecode(await File('${folder.path}/.dahlia-sent.json').readAsString());
    (sent['files'] as Map).forEach((name, v) => when[name as String] = (v['starred_at'] ?? 0) as num);
  } catch (_) {}
  final files = <File>[];
  await for (final e in folder.list()) {
    final name = e.uri.pathSegments.last;
    final dot = name.lastIndexOf('.');
    if (e is File && dot > 0 && _pictures.contains(name.substring(dot).toLowerCase())) {
      files.add(e);
    }
  }
  num key(File f) =>
      when[f.uri.pathSegments.last] ?? f.lastModifiedSync().millisecondsSinceEpoch / 1000;
  files.sort((a, b) => key(b).compareTo(key(a)));
  return files;
}

// ------------------------------------------------------------------ the PIN

class _Pin {
  static const _saltKey = 'lock_salt', _hashKey = 'lock_hash';
  static final _wrong = <DateTime>[];

  static String _hash(String pin, String salt) {
    List<int> bytes = utf8.encode('$salt:$pin');
    for (var i = 0; i < 20000; i++) {
      bytes = sha256.convert(bytes).bytes;
    }
    return base64.encode(bytes);
  }

  static Future<bool> isSet() async =>
      (await SharedPreferences.getInstance()).getString(_hashKey) != null;

  static Future<void> choose(String pin) async {
    final prefs = await SharedPreferences.getInstance();
    final r = Random.secure();
    final salt = base64.encode(List.generate(16, (_) => r.nextInt(256)));
    await prefs.setString(_saltKey, salt);
    await prefs.setString(_hashKey, _hash(pin, salt));
  }

  /// Seconds to wait before another try (after five wrong ones in a minute).
  static int wait() {
    final now = DateTime.now();
    _wrong.removeWhere((t) => now.difference(t).inSeconds >= 60);
    if (_wrong.length < 5) return 0;
    return max(0, 31 - now.difference(_wrong.last).inSeconds);
  }

  static Future<bool> check(String pin) async {
    final prefs = await SharedPreferences.getInstance();
    final salt = prefs.getString(_saltKey), hash = prefs.getString(_hashKey);
    if (salt == null || hash == null || wait() > 0) return false;
    final ok = _hash(pin, salt) == hash;
    ok ? _wrong.clear() : _wrong.add(DateTime.now());
    return ok;
  }
}

Future<String?> _askPin(BuildContext context, {required bool choose}) {
  final controller = TextEditingController();
  String? first, note;
  var title = choose ? 'Choose a PIN' : 'Enter PIN';
  return showDialog<String>(
    context: context,
    builder: (context) => StatefulBuilder(builder: (context, setState) {
      Future<void> done() async {
        final pin = controller.text;
        if (!RegExp(r'^\d+$').hasMatch(pin) || (choose && pin.length < 4)) {
          setState(() => note = choose ? '4 or more digits' : null);
          return;
        }
        controller.clear();
        if (choose) {
          if (first == null) {
            setState(() {
              first = pin;
              title = 'Once more';
              note = null;
            });
          } else if (first != pin) {
            setState(() {
              first = null;
              title = 'Choose a PIN';
              note = 'Those weren’t the same. Start again';
            });
          } else {
            await _Pin.choose(pin);
            if (context.mounted) Navigator.pop(context, pin);
          }
          return;
        }
        final wait = _Pin.wait();
        if (wait > 0) {
          setState(() => note = 'Try again in $wait s');
        } else if (await _Pin.check(pin)) {
          if (context.mounted) Navigator.pop(context, pin);
        } else {
          setState(() => note = 'That’s not it');
        }
      }

      return AlertDialog(
        title: Text(title),
        content: TextField(
          controller: controller,
          autofocus: true,
          obscureText: true,
          keyboardType: TextInputType.number,
          inputFormatters: [FilteringTextInputFormatter.digitsOnly],
          decoration: InputDecoration(hintText: choose ? '4 or more digits' : 'PIN', errorText: note),
          onEditingComplete: done, // (keeps the keyboard up for the second go)
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
          TextButton(
              onPressed: done,
              style: TextButton.styleFrom(foregroundColor: accent),
              child: const Text('OK')),
        ],
      );
    }),
  );
}

/// The long press: ask for the PIN (choose one the first time), then show them.
Future<void> openPrivate(BuildContext context) async {
  final chosen = await _Pin.isSet();
  if (!context.mounted) return;
  final pin = await _askPin(context, choose: !chosen);
  if (pin == null || !context.mounted) return;
  await Navigator.push(context, MaterialPageRoute(builder: (_) => const _PrivatePage()));
}

// --------------------------------------------------------------- the pages

/// Keeps the screen out of screenshots and the recent-apps view, and goes
/// back to the home screen (locked) as soon as the app is left.
mixin _Guarded<T extends StatefulWidget> on State<T>, WidgetsBindingObserver {
  void guard() {
    WidgetsBinding.instance.addObserver(this);
    _window.invokeMethod('secure', true).catchError((_) {});
  }

  void unguard() {
    WidgetsBinding.instance.removeObserver(this);
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused || state == AppLifecycleState.hidden) {
      Navigator.of(context).popUntil((route) => route.isFirst);
    }
  }
}

class _PrivatePage extends StatefulWidget {
  const _PrivatePage();

  @override
  State<_PrivatePage> createState() => _PrivatePageState();
}

class _PrivatePageState extends State<_PrivatePage> with WidgetsBindingObserver, _Guarded {
  List<File>? _files;

  @override
  void initState() {
    super.initState();
    guard();
    privatePictures().then((f) => mounted ? setState(() => _files = f) : null);
  }

  @override
  void dispose() {
    unguard();
    _window.invokeMethod('secure', false).catchError((_) {});
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final files = _files;
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black,
        surfaceTintColor: Colors.transparent,
        title: const Text('Private'),
      ),
      body: files == null
          ? const Center(child: CircularProgressIndicator(color: accent))
          : files.isEmpty
              ? const Center(
                  child: Text('Nothing here', style: TextStyle(color: Colors.white54)))
              : GridView.builder(
                  padding: const EdgeInsets.all(2),
                  gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
                      maxCrossAxisExtent: 130, mainAxisSpacing: 2, crossAxisSpacing: 2),
                  itemCount: files.length,
                  itemBuilder: (context, i) => Semantics(
                    label: 'Picture ${i + 1} of ${files.length}',
                    button: true,
                    child: GestureDetector(
                      onTap: () => Navigator.push(context,
                          MaterialPageRoute(builder: (_) => _PrivateViewer(files: files, start: i))),
                      child: Image.file(files[i], fit: BoxFit.cover, cacheWidth: 300,
                          errorBuilder: (_, _, _) => const ColoredBox(color: Color(0xFF1C1C21))),
                    ),
                  ),
                ),
    );
  }
}

class _PrivateViewer extends StatefulWidget {
  const _PrivateViewer({required this.files, required this.start});
  final List<File> files;
  final int start;

  @override
  State<_PrivateViewer> createState() => _PrivateViewerState();
}

class _PrivateViewerState extends State<_PrivateViewer> with WidgetsBindingObserver, _Guarded {
  late final _pages = PageController(initialPage: widget.start);
  final _zoom = <int, TransformationController>{};
  bool _zoomed = false;

  @override
  void initState() {
    super.initState();
    guard();
  }

  @override
  void dispose() {
    unguard();
    _pages.dispose();
    for (final c in _zoom.values) {
      c.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.black,
      body: PageView.builder(
        controller: _pages,
        physics: _zoomed ? const NeverScrollableScrollPhysics() : null,
        itemCount: widget.files.length,
        itemBuilder: (context, i) {
          final zoom = _zoom.putIfAbsent(i, TransformationController.new);
          return GestureDetector(
            onDoubleTap: () => setState(() {
              zoom.value = Matrix4.identity();
              _zoomed = false;
            }),
            child: InteractiveViewer(
              transformationController: zoom,
              maxScale: 6,
              onInteractionEnd: (_) =>
                  setState(() => _zoomed = zoom.value.getMaxScaleOnAxis() > 1.01),
              child: Center(
                child: Image.file(widget.files[i], fit: BoxFit.contain,
                    semanticLabel: 'Picture ${i + 1} of ${widget.files.length}',
                    errorBuilder: (_, _, _) => const Icon(Icons.broken_image_outlined,
                        color: Colors.white38, size: 48)),
              ),
            ),
          );
        },
        onPageChanged: (_) => setState(() => _zoomed = false),
      ),
    );
  }
}
