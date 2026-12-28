// Dahlia for phones: the picture is the interface.

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'hidden.dart';
import 'home.dart';
import 'store.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
  SystemChrome.setSystemUIOverlayStyle(const SystemUiOverlayStyle(
    statusBarColor: Colors.transparent,
    systemNavigationBarColor: Colors.transparent,
    statusBarIconBrightness: Brightness.light,
  ));
  final store = await Store.load();
  privateFolder(); // (makes the app's own folder, for the computer to send to)
  runApp(DahliaApp(store: store));
}

class DahliaApp extends StatelessWidget {
  const DahliaApp({super.key, required this.store});
  final Store store;

  @override
  Widget build(BuildContext context) {
    final scheme = ColorScheme.fromSeed(
      seedColor: accent,
      brightness: Brightness.dark,
      primary: accent,
      onPrimary: const Color(0xFF17120A),
      surface: const Color(0xFF101013),
    );
    return StoreScope(
      store: store,
      child: MaterialApp(
        title: 'Dahlia',
        debugShowCheckedModeBanner: false,
        themeMode: ThemeMode.dark,
        darkTheme: ThemeData(
          colorScheme: scheme,
          scaffoldBackgroundColor: Colors.black,
          snackBarTheme: const SnackBarThemeData(
            backgroundColor: Color(0xF01C1C21),
            contentTextStyle: TextStyle(color: Colors.white),
            shape: StadiumBorder(),
          ),
          switchTheme: SwitchThemeData(
            thumbColor: WidgetStateProperty.resolveWith(
                (s) => s.contains(WidgetState.selected) ? const Color(0xFF17120A) : null),
            trackColor: WidgetStateProperty.resolveWith(
                (s) => s.contains(WidgetState.selected) ? accent : null),
          ),
        ),
        home: const Home(),
      ),
    );
  }
}
