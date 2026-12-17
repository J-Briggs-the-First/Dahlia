import 'package:flutter_test/flutter_test.dart';

import 'package:dahlia/store.dart';

void main() {
  test('the accent is Dahlia gold', () {
    expect(accent.toARGB32(), 0xFFF0AF2F);
  });
}
