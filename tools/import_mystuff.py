#!/usr/bin/env python3
"""One-time import of a MyStuff2 CSV export into a Loadout backup file.

Usage:
    python3 -I tools/import_mystuff.py <backup.json> <mystuff_dir> <names.json> <out.json>

<mystuff_dir> holds the CSV export and its photo folders (one folder per item id).
<names.json> maps English names (items and places) to Hebrew; anything missing keeps its English name.
The output is the input backup plus every non-car item, as home places, with photos and draft trip lists.
Restore it in the app (More -> restore). Standard library only; photos are resized with macOS `sips`.
"""
import base64, copy, csv, glob, json, os, subprocess, sys, tempfile

ROOTS = {'Garage': ('מחסן', '🏚️'), 'Home': ('בית', '🏠'), 'Motorcycle': ('אופנוע', '🏍️')}
UNASSIGNED = ('לא משויך', '❓')
GIVEN_ICON = '🤝'
BOX_ICON = '📦'
# MyStuff2 list columns -> draft trip list names
LIST_COLUMNS = [('Car Camping Phase', 'קמפינג משפחתי', '⛺'), ('Beach Gear Phase', 'ים', '🏖️'), ('Emergency Phase', 'חירום', '🚨')]
LIST_BUNDLES = [('Motorcycle Camping', 'קמפינג סולו', '🏍️')]
PHOTO_MAX_SIDE, PHOTO_QUALITY = 1280, 75   # same as the app (PHOTO_MAX_SIDE, PHOTO_QUALITY 0.75)


class AlreadyImported(Exception):
    """The backup already holds home places (an earlier import): importing again would duplicate items and photo ids."""


def _has_import(locations):
    for l in locations:
        if l.get('area') == 'home' or '_imp_' in str(l.get('id', '')):
            return True
    return False


def read_rows(csv_path):
    with open(csv_path, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def _parts(container):
    return [p.strip() for p in (container or '').split('|') if p.strip()]


def is_car(row):
    parts = _parts(row.get('item container'))
    return bool(parts) and parts[0] == 'Car'


def place_path(container):
    """'Garage|Box 1|Bag' -> ['מחסן', 'Box 1', 'Bag']; '' -> ['לא משויך']."""
    parts = _parts(container)
    if not parts:
        return [UNASSIGNED[0]]
    return [ROOTS.get(parts[0], (parts[0],))[0]] + parts[1:]


def _lists_of(row):
    out = [name for col, name, _ in LIST_COLUMNS if (row.get(col) or '').strip()]
    bundles = [b.strip() for b in (row.get('item bundles') or '').split(',')]
    out += [name for b, name, _ in LIST_BUNDLES if b in bundles]
    return out


def group_items(rows):
    """Importable rows (not car, not sold), merged by (name, place) into one item with a quantity."""
    groups, order = {}, []
    for r in rows:
        if is_car(r) or (r.get('Sold Phase') or '').strip():
            continue
        name = r['Name'].strip()
        given = (r.get('Given to') or '').strip()
        path = ['אצל ' + given] if given else place_path(r.get('item container'))
        key = (name.lower(), tuple(path))
        if key not in groups:
            groups[key] = {'name': name, 'path': path, 'qty': 0, 'images': [], 'lists': []}
            order.append(key)
        g = groups[key]
        g['qty'] += 1
        g['images'] += [p for p in (r.get('item images') or '').split('|') if p.strip()]
        g['lists'] += [l for l in _lists_of(r) if l not in g['lists']]
    return [groups[k] for k in order]


def _root_icon(name):
    for heb, icon in list(ROOTS.values()) + [UNASSIGNED]:
        if heb == name:
            return icon
    return GIVEN_ICON if name.startswith('אצל ') else BOX_ICON


def _new_loc(lid, name, icon):
    return {'id': lid, 'name': name, 'category': '', 'x': 0.5, 'y': 0.5, 'icon': icon, 'color': '', 'children': [], 'items': []}


def merge(backup, rows, photo_loader, names=None):
    """Return (new backup, report). `photo_loader(relative_path) -> bytes | None` gives JPEG bytes."""
    names = names or {}
    if _has_import(backup.get('locations', [])):
        raise AlreadyImported('בגיבוי כבר יש מקומות בבית. מריצים את הייבוא רק על גיבוי מלפני הייבוא.')
    out = copy.deepcopy(backup)
    out.setdefault('meta', {})
    photos = out.setdefault('photos', {})
    report = {'imported': 0, 'skipped_car': 0, 'skipped_sold': 0, 'untranslated': [], 'no_photo': [],
              'draft_car_omitted': [], 'places': 0}
    counter = {'loc': 0, 'it': 0, 'ph': 0, 'trip': 0}

    def nid(kind):
        counter[kind] += 1
        return f'{kind}_imp_{counter[kind]}'

    def tr(name):
        if name in names:
            return names[name]
        if name not in report['untranslated']:
            report['untranslated'].append(name)
        return name

    for r in rows:
        if is_car(r):
            report['skipped_car'] += 1
            if _lists_of(r):
                report['draft_car_omitted'].append(r['Name'].strip())
        elif (r.get('Sold Phase') or '').strip():
            report['skipped_sold'] += 1

    def place(path):
        level = out['locations']
        top = next((l for l in level if l['name'] == path[0] and l.get('area') == 'home'), None)
        if not top:
            top = _new_loc(nid('loc'), path[0], _root_icon(path[0]))
            top['area'] = 'home'
            level.append(top)
            report['places'] += 1
        loc = top
        for part in path[1:]:
            heb = tr(part)
            child = next((c for c in loc['children'] if c['name'] == heb), None)
            if not child:
                child = _new_loc(nid('loc'), heb, BOX_ICON)
                loc['children'].append(child)
                report['places'] += 1
            loc = child
        return loc

    drafts = {}
    for g in group_items(rows):
        loc = place(g['path'])
        item = {'id': nid('it'), 'name': tr(g['name']), 'qty': g['qty'], 'note': ''}
        data = next((d for d in (photo_loader(p) for p in g['images']) if d), None)
        if data:
            pid = nid('ph')
            photos[pid] = 'data:image/jpeg;base64,' + base64.b64encode(data).decode('ascii')
            item['photo'] = pid
        else:
            report['no_photo'].append(item['name'])
        loc['items'].append(item)
        report['imported'] += 1
        for l in g['lists']:
            drafts.setdefault(l, []).append({'itemId': item['id'], 'qty': g['qty']})

    trips = out['meta'].setdefault('trips', [])
    have = {t['name'] for t in trips}
    for _, name, icon in LIST_COLUMNS[:1] + LIST_BUNDLES + LIST_COLUMNS[1:]:
        if name in drafts and name not in have:
            trips.append({'id': nid('trip'), 'name': name, 'icon': icon, 'entries': drafts[name]})
    if not photos:
        del out['photos']
    return out, report


def sips_loader(base_dir):
    """Resize a photo like the app does and return JPEG bytes (None if missing or unreadable)."""
    def load(rel):
        src = os.path.join(base_dir, rel)
        if not os.path.isfile(src):
            return None
        with tempfile.TemporaryDirectory() as tmp:
            dst = os.path.join(tmp, 'p.jpg')
            res = subprocess.run(['sips', '-Z', str(PHOTO_MAX_SIDE), '-s', 'format', 'jpeg', '-s', 'formatOptions', str(PHOTO_QUALITY), src, '--out', dst],
                                 capture_output=True)
            if res.returncode or not os.path.isfile(dst):
                return None
            with open(dst, 'rb') as f:
                return f.read()
    return load


def main(argv):
    if len(argv) != 5:
        print(__doc__)
        return 2
    backup_path, ms_dir, names_path, out_path = argv[1:]
    with open(backup_path, encoding='utf-8') as f:
        backup = json.load(f)
    csvs = glob.glob(os.path.join(ms_dir, '*.csv'))
    if len(csvs) != 1:
        print(f'צריך קובץ CSV אחד בתיקייה {ms_dir}, נמצאו {len(csvs)}')
        return 1
    names = {}
    if os.path.exists(names_path):
        with open(names_path, encoding='utf-8') as f:
            names = json.load(f)
    try:
        out, rep = merge(backup, read_rows(csvs[0]), sips_loader(ms_dir), names)
    except AlreadyImported as e:
        print(e)
        return 1
    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"יובאו {rep['imported']} פריטים ל-{rep['places']} מקומות חדשים.")
    print(f"דולגו {rep['skipped_car']} פריטי רכב ו-{rep['skipped_sold']} שנמכרו.")
    print('רשימות:', ', '.join(f"{t['name']} ({len(t['entries'])})" for t in out['meta'].get('trips', [])))
    if rep['draft_car_omitted']:
        print('פריטי רכב שהיו ברשימות ולא נכנסו:', ', '.join(rep['draft_car_omitted']))
    if rep['no_photo']:
        print('בלי תמונה:', ', '.join(rep['no_photo']))
    if rep['untranslated']:
        print('לא תורגמו:', ', '.join(rep['untranslated']))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
