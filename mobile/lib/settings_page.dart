// Settings: the few that matter on a phone.

import 'package:material_ui/material_ui.dart';

import 'categories.dart';
import 'store.dart';

class SettingsPage extends StatelessWidget {
  const SettingsPage({super.key});

  @override
  Widget build(BuildContext context) {
    final store = StoreScope.of(context);
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        title: const Text('Settings'),
        backgroundColor: Colors.black,
        surfaceTintColor: Colors.transparent,
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(12, 4, 12, 32),
        children: [
          const _Heading('Viewing'),
          _Group(children: [
            ListTile(
              title: const Text('Order'),
              subtitle: const Text('In albums and on the home screen'),
              trailing: SegmentedButton<SortOrder>(
                showSelectedIcon: false,
                segments: const [
                  ButtonSegment(value: SortOrder.newest, label: Text('Newest')),
                  ButtonSegment(value: SortOrder.oldest, label: Text('Oldest')),
                ],
                selected: {store.order},
                onSelectionChanged: (v) => store.order = v.first,
              ),
            ),
            SwitchListTile(
              title: const Text('Info overlay'),
              subtitle: const Text('Size, date and file over the picture'),
              value: store.infoOverlay,
              onChanged: (v) => store.infoOverlay = v,
            ),
          ]),
          const _Heading('Slideshow'),
          _Group(children: [
            ListTile(
              title: const Text('Each picture for'),
              trailing: Text('${store.slideshowSeconds} s',
                  style: const TextStyle(color: accent, fontWeight: FontWeight.w600)),
            ),
            Slider(
              value: store.slideshowSeconds.toDouble(),
              min: 1,
              max: 20,
              divisions: 19,
              label: '${store.slideshowSeconds} s',
              onChanged: (v) => store.slideshowSeconds = v.round(),
            ),
            SwitchListTile(
              title: const Text('Start again after the last'),
              value: store.loop,
              onChanged: (v) => store.loop = v,
            ),
          ]),
          const _Heading('Categories'),
          _Group(children: [
            ListTile(
              leading: const Icon(Icons.sell_outlined, color: accent),
              title: const Text('Your categories'),
              subtitle: Text(store.categories.join(', ')),
              trailing: const Icon(Icons.chevron_right_rounded),
              onTap: () => Navigator.push(
                  context, MaterialPageRoute(builder: (_) => const CategoriesPage())),
            ),
          ]),
          const _Heading('From your computer'),
          _Group(children: [
            SwitchListTile(
              title: const Text('Use what Dahlia sends'),
              subtitle: const Text('The Dahlia Starred album is starred for you, and '
                  'Dahlia Memes (say) filed under Memes. On your computer: '
                  'File ▸ Send Starred to Phone.'),
              value: store.fromDesktop,
              onChanged: (v) => store.fromDesktop = v,
            ),
          ]),
          const _Heading('Deleting'),
          _Group(children: [
            SwitchListTile(
              title: const Text('Ask before deleting'),
              subtitle: const Text('Your phone may ask as well'),
              value: store.confirmDelete,
              onChanged: (v) => store.confirmDelete = v,
            ),
          ]),
          const _Heading('About'),
          _Group(children: [
            ListTile(
              leading: ClipRRect(
                borderRadius: BorderRadius.circular(8),
                child: Image.asset('assets/icon.png', width: 36, height: 36),
              ),
              title: const Text('Dahlia'),
              subtitle: const Text('The picture is the interface.'),
            ),
          ]),
        ],
      ),
    );
  }
}

class _Heading extends StatelessWidget {
  const _Heading(this.text);
  final String text;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(8, 20, 8, 8),
        child: Text(text.toUpperCase(),
            style: const TextStyle(
                color: Color(0x80FFFFFF),
                fontSize: 12,
                fontWeight: FontWeight.w700,
                letterSpacing: 1.2)),
      );
}

class _Group extends StatelessWidget {
  const _Group({required this.children});
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Container(
        decoration: BoxDecoration(
          color: const Color(0xFF16161A),
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: const Color(0x12FFFFFF)),
        ),
        clipBehavior: Clip.antiAlias,
        child: Column(children: children),
      );
}
