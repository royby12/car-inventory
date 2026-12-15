import copy, json, os, sys, unittest
sys.path.insert(0, os.path.dirname(__file__))
import import_mystuff as im

HERE = os.path.dirname(__file__)
FIX = os.path.join(HERE, 'fixtures')
NAMES = {'Camp Stool': 'שרפרף', 'Tiny Pot': 'סיר קטן', 'Box One': 'ארגז אחד', 'Pouch': 'נרתיק', 'Study': 'חדר עבודה', 'Small Tent': 'אוהל קטן'}

def load():
    with open(os.path.join(FIX, 'backup.json'), encoding='utf-8') as f:
        backup = json.load(f)
    rows = im.read_rows(os.path.join(FIX, 'mystuff', 'export.csv'))
    return backup, rows

def fake_photo(path):
    return b'JPEGDATA' if os.path.exists(path) else None

def run():
    backup, rows = load()
    out, report = im.merge(backup, rows, lambda rel: fake_photo(os.path.join(FIX, 'mystuff', rel)), NAMES)
    return backup, out, report

def find(locs, name):
    for l in locs:
        if l['name'] == name: return l
        f = find(l.get('children', []), name)
        if f: return f
    return None

def all_items(locs):
    for l in locs:
        yield from ((it, l) for it in l.get('items', []))
        yield from all_items(l.get('children', []))

class ImportTest(unittest.TestCase):
    def test_place_path(self):
        self.assertEqual(im.place_path('Garage|Big Folding Box 1|Pegs Storage Bag'), ['מחסן', 'Big Folding Box 1', 'Pegs Storage Bag'])
        self.assertEqual(im.place_path('Home|Office'), ['בית', 'Office'])
        self.assertEqual(im.place_path('Motorcycle'), ['אופנוע'])
        self.assertEqual(im.place_path(''), ['לא משויך'])

    def test_skips_car_and_sold(self):
        _, out, report = run()
        names = [it['name'] for it, _ in all_items(out['locations'])]
        self.assertNotIn('Car Torch', names)
        self.assertNotIn('Old Stove', names)
        self.assertEqual(report['skipped_car'], 1)
        self.assertEqual(report['skipped_sold'], 1)

    def test_given_goes_to_person(self):
        _, out, _ = run()
        dana = next(l for l in out['locations'] if l['name'] == 'אצל Dana')
        self.assertEqual(dana.get('area'), 'home')
        self.assertEqual([it['name'] for it in dana['items']], ['אוהל קטן'])

    def test_duplicates_merge_to_qty(self):
        _, out, _ = run()
        box = find(out['locations'], 'ארגז אחד')
        stools = [it for it in box['items'] if it['name'] == 'שרפרף']
        self.assertEqual(len(stools), 1)
        self.assertEqual(stools[0]['qty'], 2)

    def test_existing_data_untouched(self):
        backup, out, _ = run()
        self.assertEqual(out['locations'][0], backup['locations'][0])
        self.assertEqual(out['photos']['ph_old'], backup['photos']['ph_old'])
        self.assertEqual(out['car'], backup['car'])

    def test_input_not_mutated(self):
        backup, rows = load()
        before = copy.deepcopy(backup)
        im.merge(backup, rows, lambda rel: None, NAMES)
        self.assertEqual(backup, before)

    def test_home_roots_are_home(self):
        _, out, _ = run()
        tops = [l for l in out['locations'] if l.get('area') == 'home']
        self.assertEqual(sorted(l['name'] for l in tops), sorted(['מחסן', 'בית', 'אופנוע', 'לא משויך', 'אצל Dana']))
        for l in tops:
            self.assertNotIn('zone', l)
        self.assertEqual(sum(1 for l in out['locations'] if l['name'] == 'מחסן'), 1)
        self.assertIsNotNone(find(find(out['locations'], 'ארגז אחד')['children'], 'נרתיק'))

    def test_names_translated(self):
        _, out, report = run()
        names = [it['name'] for it, _ in all_items(out['locations'])]
        self.assertIn('סיר קטן', names)
        self.assertIn('Rope', names)
        self.assertIn('Rope', report['untranslated'])
        self.assertNotIn('מחסן', report['untranslated'])
        self.assertIsNotNone(find(out['locations'], 'חדר עבודה'))

    def test_photo_attached(self):
        _, out, _ = run()
        pot = next(it for it, _ in all_items(out['locations']) if it['name'] == 'סיר קטן')
        self.assertTrue(out['photos'][pot['photo']].startswith('data:image/jpeg;base64,'))
        rope = next(it for it, _ in all_items(out['locations']) if it['name'] == 'Rope')
        self.assertNotIn('photo', rope)

    def test_draft_lists(self):
        _, out, report = run()
        trips = {t['name']: t for t in out['meta']['trips']}
        self.assertEqual(set(trips), {'קמפינג משפחתי', 'קמפינג סולו', 'ים', 'חירום'})
        by_id = {it['id']: it['name'] for it, _ in all_items(out['locations'])}
        fam = [(by_id[e['itemId']], e['qty']) for e in trips['קמפינג משפחתי']['entries']]
        self.assertEqual(sorted(fam), sorted([('שרפרף', 2), ('אוהל קטן', 1)]))
        self.assertEqual([by_id[e['itemId']] for e in trips['קמפינג סולו']['entries']], ['סיר קטן'])
        self.assertEqual(report['draft_car_omitted'], ['Car Torch'])

class ReimportTest(unittest.TestCase):
    def test_refuses_a_backup_that_already_has_an_import(self):
        _, out, _ = run()
        _, rows = load()
        with self.assertRaises(im.AlreadyImported):
            im.merge(out, rows, lambda rel: None, NAMES)

    def test_refuses_a_backup_with_home_places(self):
        backup, rows = load()
        backup['locations'].append({'id': 'loc_x', 'name': 'מחסן', 'area': 'home', 'children': [], 'items': []})
        with self.assertRaises(im.AlreadyImported):
            im.merge(backup, rows, lambda rel: None, NAMES)

if __name__ == '__main__':
    unittest.main()
