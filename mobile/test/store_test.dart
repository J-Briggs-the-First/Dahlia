// The phone's stars and categories, and how they follow what the desktop sends.

import 'package:dahlia/store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

Future<Store> fresh() async {
  SharedPreferences.setMockInitialValues({});
  return Store.load();
}

void main() {
  test('starts with the same categories as the desktop', () async {
    final store = await fresh();
    expect(store.categories, ['Family', 'Memes', 'Sexy']);
  });

  test('a picture goes in and out of a category', () async {
    final store = await fresh();
    expect(store.toggleCategory('a', 'Memes'), isTrue);
    expect(store.categoriesOf('a'), ['Memes']);
    expect(store.toggleCategory('a', 'Memes'), isFalse);
    expect(store.idsIn('Memes'), isEmpty);
  });

  test('names are checked', () async {
    final store = await fresh();
    expect(store.addCategory('memes'), isNotNull); // already there
    expect(store.addCategory('Starred'), isNotNull); // kept for stars
    expect(store.addCategory(' Holidays '), isNull);
    expect(store.categories.last, 'Holidays');
    expect(store.renameCategory('Holidays', 'Trips'), isNull);
    expect(store.categories.last, 'Trips');
  });

  test('the desktop\'s albums star and file pictures, and take them back', () async {
    final store = await fresh();
    store.syncDesktop({'Dahlia Starred': ['s1', 's2'], 'Dahlia Memes': ['m1'], 'Dahlia Cats': ['c1']});
    expect(store.starred, ['s1', 's2']);
    expect(store.idsIn('Memes'), ['m1']);
    expect(store.categories, contains('Cats')); // new on the desktop: added here

    // unstarred here: stays unstarred when the same album comes again
    store.toggleStar('s1');
    store.syncDesktop({'Dahlia Starred': ['s1', 's2'], 'Dahlia Memes': ['m1'], 'Dahlia Cats': ['c1']});
    expect(store.starred, ['s2']);

    // the desktop unstarred s2, took Memes off the phone and renamed Cats
    store.syncDesktop({'Dahlia Starred': ['s3'], 'Dahlia Kittens': ['c1b']});
    expect(store.starred, ['s3']);
    expect(store.idsIn('Memes'), isEmpty);
    expect(store.categories, contains('Memes')); // yours: kept, only emptied
    expect(store.categories, isNot(contains('Cats'))); // came from the desktop: gone
    expect(store.idsIn('Kittens'), ['c1b']);
  });

  test('nothing changes when the phone has no albums from the desktop', () async {
    final store = await fresh();
    store.syncDesktop({'Dahlia Starred': ['s1']});
    store.syncDesktop(null);
    expect(store.starred, ['s1']);
  });

  test('a deleted picture leaves its stars and categories', () async {
    final store = await fresh();
    store.toggleStar('x');
    store.toggleCategory('x', 'Family');
    store.forget(['x']);
    expect(store.starred, isEmpty);
    expect(store.idsIn('Family'), isEmpty);
  });
}
