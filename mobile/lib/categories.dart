// Categories: your own groups of pictures (Memes, Family…). A picture can be
// in several. The sheet files the picture you're looking at; the page manages
// the list.

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'album.dart';
import 'library.dart';
import 'store.dart';

/// Ask for a category name; null when cancelled. The box stays open with the
/// reason while the name can't be used.
Future<String?> askCategoryName(BuildContext context,
    {String initial = '', String title = 'New category', String ok = 'Add', String? besides}) {
  final store = StoreScope.read(context);
  final controller = TextEditingController(text: initial);
  String? why;
  return showDialog<String>(
    context: context,
    builder: (context) => StatefulBuilder(
      builder: (context, setState) {
        void done() {
          final problem = store.whyNot(controller.text, besides: besides);
          if (problem != null) {
            setState(() => why = problem);
          } else {
            Navigator.pop(context, controller.text.trim());
          }
        }

        return AlertDialog(
          title: Text(title),
          content: TextField(
            controller: controller,
            autofocus: true,
            textCapitalization: TextCapitalization.sentences,
            decoration: InputDecoration(hintText: 'Memes, Family, Holidays…', errorText: why),
            onSubmitted: (_) => done(),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
            TextButton(
                onPressed: done,
                style: TextButton.styleFrom(foregroundColor: accent),
                child: Text(ok)),
          ],
        );
      },
    ),
  );
}

/// The sheet that files picture ID: tap a category to put it in or take it out.
Future<void> showCategorySheet(BuildContext context, String id) {
  return showModalBottomSheet<void>(
    context: context,
    backgroundColor: const Color(0xFF16161A),
    showDragHandle: true,
    isScrollControlled: true,
    builder: (context) {
      final store = StoreScope.of(context);
      final names = store.categories;
      return SafeArea(
        child: ConstrainedBox(
          constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.7),
          child: ListView(
            shrinkWrap: true,
            padding: const EdgeInsets.only(bottom: 8),
            children: [
              const Padding(
                padding: EdgeInsets.fromLTRB(20, 0, 20, 8),
                child: Text('Categories',
                    style: TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.w600)),
              ),
              for (final name in names)
                CheckboxListTile(
                  value: store.isIn(id, name),
                  title: Text(name),
                  subtitle: Text(_count(store.idsIn(name).length),
                      style: const TextStyle(color: Color(0x80FFFFFF))),
                  activeColor: accent,
                  checkColor: const Color(0xFF17120A),
                  controlAffinity: ListTileControlAffinity.leading,
                  onChanged: (_) {
                    HapticFeedback.selectionClick();
                    store.toggleCategory(id, name);
                  },
                ),
              ListTile(
                leading: const Icon(Icons.add_rounded, color: accent),
                title: const Text('New category…', style: TextStyle(color: accent)),
                onTap: () async {
                  final name = await askCategoryName(context);
                  if (name == null) return;
                  store.addCategory(name);
                  store.toggleCategory(id, name);
                },
              ),
            ],
          ),
        ),
      );
    },
  );
}

String _count(int n) => '$n ${n == 1 ? 'picture' : 'pictures'}';

/// Open category NAME as an album.
void openCategory(BuildContext context, String name) {
  final store = StoreScope.read(context);
  Navigator.push(
    context,
    MaterialPageRoute(
        builder: (_) => AlbumPage(pictures: Pictures.ids(List.of(store.idsIn(name)), name))),
  );
}

/// Every category: open, rename, reorder (drag), remove, add.
class CategoriesPage extends StatelessWidget {
  const CategoriesPage({super.key});

  @override
  Widget build(BuildContext context) {
    final store = StoreScope.of(context);
    final names = store.categories;
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        title: const Text('Categories'),
        backgroundColor: Colors.black,
        surfaceTintColor: Colors.transparent,
      ),
      floatingActionButton: FloatingActionButton.extended(
        backgroundColor: accent,
        foregroundColor: const Color(0xFF17120A),
        icon: const Icon(Icons.add_rounded),
        label: const Text('New category'),
        onPressed: () async {
          final name = await askCategoryName(context);
          if (name != null) store.addCategory(name);
        },
      ),
      body: names.isEmpty
          ? const Center(
              child: Text('No categories yet', style: TextStyle(color: Colors.white54)))
          : ReorderableListView.builder(
              padding: const EdgeInsets.fromLTRB(12, 4, 12, 96),
              itemCount: names.length,
              onReorderItem: (from, to) => store.moveCategory(names[from], to - from),
              itemBuilder: (context, i) {
                final name = names[i];
                return Card(
                  key: ValueKey(name),
                  color: const Color(0xFF16161A),
                  margin: const EdgeInsets.symmetric(vertical: 4),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(14),
                    side: const BorderSide(color: Color(0x12FFFFFF)),
                  ),
                  child: ListTile(
                    leading: const Icon(Icons.sell_outlined, color: accent),
                    title: Text(name),
                    subtitle: Text(_count(store.idsIn(name).length),
                        style: const TextStyle(color: Color(0x80FFFFFF))),
                    onTap: () => openCategory(context, name),
                    trailing: Row(mainAxisSize: MainAxisSize.min, children: [
                      IconButton(
                        icon: const Icon(Icons.edit_outlined),
                        tooltip: 'Rename',
                        onPressed: () async {
                          final next = await askCategoryName(context,
                              initial: name, title: 'Rename category', ok: 'Rename', besides: name);
                          if (next != null) store.renameCategory(name, next);
                        },
                      ),
                      IconButton(
                        icon: const Icon(Icons.delete_outline),
                        tooltip: 'Remove',
                        onPressed: () => _remove(context, store, name),
                      ),
                      const SizedBox(width: 4),
                      ReorderableDragStartListener(
                          index: i, child: const Icon(Icons.drag_handle_rounded)),
                    ]),
                  ),
                );
              },
            ),
    );
  }

  Future<void> _remove(BuildContext context, Store store, String name) async {
    final n = store.idsIn(name).length;
    if (n > 0) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text('Remove $name?'),
          content: Text('The ${_count(n)} in it stay on your phone; only the category goes.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
            TextButton(
                onPressed: () => Navigator.pop(context, true),
                style: TextButton.styleFrom(foregroundColor: const Color(0xFFF26B6B)),
                child: const Text('Remove')),
          ],
        ),
      );
      if (ok != true) return;
    }
    store.removeCategory(name);
  }
}
