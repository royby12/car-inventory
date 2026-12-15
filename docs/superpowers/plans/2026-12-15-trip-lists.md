# Trip Lists + Home Gear Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add home/garage places, a one-time MyStuff2 import, trip-list templates with quantities, a loading run that marks items "ברכב", and an unload screen.

**Architecture:** Home places are ordinary top-level entries in `state.locations` with `area:'home'`; everything that walks locations (sheet, items, photos, move, search, photo grid, backup) works on them unchanged, and only car-specific code (zones map, zone rows, car header count) filters them out. Trip templates and the active trip live in `state.meta`; an item being loaded carries `item.inCar` (a date, like `item.out`). The import is a stdlib Python script that merges the MyStuff2 CSV export into an app backup JSON.

**Tech Stack:** single-file vanilla JS/CSS PWA (`car-inventory/index.html`), in-page self-tests (`?test`), Python 3 stdlib + macOS `sips` for the import script.

**Spec:** `docs/superpowers/specs/2026-12-15-trip-lists-design.md`

## Global Constraints

- All UI copy in Hebrew, RTL, iOS style matching existing components (`.group`, `.row`, `.sec-head`, `makeSheet`, `confirmDialog`, `.seg-pick`, `.switch`, `.stepper`).
- Tabs, in order: `רכב · בית · נסיעות · עוד` (ids `map`, `home`, `trips`, `more`).
- The car screen (zones map, its header count, edit mode) must look and behave exactly as today.
- Only name, place and photo are imported from MyStuff2. Items whose `item container` starts with `Car` and items with `Sold Phase` are not imported.
- Imported photos: JPEG, longest side `PHOTO_MAX_SIDE` (1280), quality `PHOTO_QUALITY` (0.75).
- `item.inCar` and `item.out` are `YYYY-MM-DD` strings (`todayStr()`), deleted when cleared.
- Template quantity is an integer 1…(item qty).
- At most one active trip.
- Every release: Hebrew `car-inventory/CHANGELOG.md` entry, `README.md` update, bump `VERSION` in `car-inventory/sw.js`.
- Self-tests must never touch real user data (state is restored in `finally`; never `Photos.gc` against a fake state).
- Run self-tests: open `http://localhost:8765/index.html?test&v<N>` (new N each time); pass = page shows `Self-tests: N passed, 0 failed`; failures in `__testResults.filter(r=>!r.ok)`.

## Review Focus

1. **Old backups / boot migrations:** a location with `area:'home'` must never get a `zone`, even after `ensureZones`/`migrateZones`/`migrateCarLayout` run at boot; a backup without `area` loads as all-car (Task 1 tests).
2. **Nesting across areas:** nesting a home place under a car location (or the reverse) — area is taken from the top-level root (`areaOf`), never stored on children; un-nesting a child to top level gives it the area of the root it came from (Task 1 test).
3. **Deleted items in templates / the active trip:** deleting an item (or its whole location) must not break the template view, loading or unload; dead entries are dropped (Task 4 test).
4. **Item moved while loaded:** an item moved to another place while `inCar` shows its *new* place on the unload screen (Task 7 test).
5. **Template qty after the item shrinks:** item qty lowered below a template's qty → shown and loaded as the clamped value (Task 4 test).

---

### Task 0: Land 2.16.0 first

The working tree holds the uncommitted 2.16.0 release (photo grid in search, self-test photo-gc fix).

- [ ] **Step 1:** Ask the user before committing; commit only `README.md`, `car-inventory/CHANGELOG.md`, `car-inventory/index.html`, `car-inventory/sw.js` (never the untracked `docs/superpowers/*/2026-07-29-*` files). Pushing is the user's call.

---

### Task 1: Areas in the data model

**Files:** Modify `car-inventory/index.html` (model helpers near `walk`/`getPath`, `ensureZones`, `renderZonesMap`, `renderSearchResults` empty-query branch, `inventoryCounts`, `openNestModal`/un-nest code, self-tests).

**Interfaces:**
- Produces: `areaOf(state, locId) -> 'car'|'home'` (area of the top-level root; missing `area` = `'car'`); `carLocations(state) -> Location[]` (top-level car only); `homeLocations(state) -> Location[]` (top-level home only); `inventoryCounts(area='car') -> {items, locs}`.

- [ ] **Step 1: Write failing tests** (new block `// areas: car vs home` in `runSelfTests`, fresh state with car `C` and home `H` (`area:'home'`, child `H1`, item `h1`)):
  - `areas: areaOf follows the root` — `areaOf(S,'H1')==='home' && areaOf(S,'C')==='car'`
  - `areas: home gets no zone` — after `ensureZones(S)`, `migrateZones(S)`: `!('zone' in H)` and `C.zone` valid
  - `areas: zones map shows only car` — after `renderApp()` on map: `.zcell[data-id="H"]` absent, `.zcell[data-id="C"]` present
  - `areas: car header counts car only` — `#stats` text counts C's items, not h1
  - `areas: empty search lists car rows only` — no `[data-open="H"]` in `#sres` with empty query
  - `areas: typed search finds home items` — `searchQuery='h1-name'` → result row with `data-id="H1"`
  - `areas: backup without area is all car` — `areaOf` of every top-level in a fixture with no `area` is `'car'`
  - `areas: un-nesting keeps the root's area` — un-nest `H1` to top level → `H1.area==='home'`, no zone
- [ ] **Step 2:** Run tests → the new ones fail (`areaOf is not defined`).
- [ ] **Step 3: Implement.** `ensureZones` skips `l.area==='home'` (and deletes a stray `zone` on them); zone map / zone row lists / empty search / car counts use `carLocations`; the un-nest path copies `area` from the old root (and only gives a zone when the result is car). `addLocation` keeps ignoring `area` for children.
- [ ] **Step 4:** Run tests → all pass.
- [ ] **Step 5:** Commit `feat: home area in the data model`.

### Task 2: Home tab (release 2.17.0)

**Files:** Modify `car-inventory/index.html` (`TABS`, `renderApp`, `panelHtml`, `wireToolbar`, `renderStats`, `switchTab`, new `renderHomeList()`, location sheet subtitle at the `rowName` line, `openCreateLocationDialog`, item editor out-row); `CHANGELOG.md`, `README.md`, `sw.js`.

**Interfaces:**
- Consumes: `areaOf`, `homeLocations`, `inventoryCounts(area)` (Task 1).
- Produces: tab id `home`; `openCreateLocationDialog(parentId, presetZone, area)` (third param `'home'` creates a top-level home place, no zone).

- [ ] **Step 1: Write failing tests** (`// home tab`):
  - `home: tabs are car, home, trips, more` — `TABS.map(t=>t.id).join()==='map,home,trips,more'` (Task 5 adds the trips panel; until then it may render an empty panel)
  - `home: lists top-level home places in order with item counts` — rows `[data-open]` ids `H,H2`, `.r-count` = nested counts, subtitle = child names joined by ` · `
  - `home: tap opens the location sheet` — click row → `viewCurrentId==='H'`
  - `home: sheet subtitle says בית` — top-level home sheet subtitle contains `בית`
  - `home: header counts home only` — `#stats` = home items/places
  - `home: search on home finds car and home` — typed query matches both a car and a home item
  - `home: edit mode adds a home place` — `#btn-add-loc` in edit mode → dialog → save → new top-level with `area:'home'`, no `zone`
  - `home: edit mode reorders and deletes places` — move-up control swaps order in `state.locations` among home places; delete asks `confirmDialog`
  - `home: no out-of-car switch on home items` — item editor of `h1` has no `[data-out-toggle]`
  - `home: move dialog offers home places` — `openMoveModal` tree contains a row for `H1`
- [ ] **Step 2:** Run → fail.
- [ ] **Step 3: Implement.** Home panel = same `.car-search` bar (reuse `wireCarSearch`/`#sres`, the `searching` class flips list↔results) over a scrolling `.group` list of home places (icon, name, children names as `<small>`, count, chevron). Edit mode on the home tab: ＋ in the nav (creates home place), each row gets ✎ (existing `openEditDialog`), ↑/↓ and delete. Header subtitle on home: `N פריטים · M מקומות`. Location sheet subtitle for a top-level home place: `בית`. Hide the "מחוץ לרכב" row for items where `areaOf(...)==='home'`.
- [ ] **Step 4:** Run → all pass. Visual check at 390×844 on real data (home tab empty state, list, edit mode, search).
- [ ] **Step 5:** CHANGELOG `## 2.17.0` (לשונית בית), README tabs table, `sw.js` VERSION +1.
- [ ] **Step 6:** Commit `feat: home places tab (2.17.0)`.

### Task 3: MyStuff2 import script

**Files:** Create `tools/import_mystuff.py`, `tools/test_import_mystuff.py`, `tools/fixtures/mystuff/` (tiny CSV + 2 small JPEGs + a minimal backup JSON).

**Interfaces:**
- Consumes: app backup format — `{version:1, car, meta, locations, photos:{photoId: 'data:image/jpeg;base64,…'}}`; locations `{id,name,category:'',x:.5,y:.5,icon,color:'',items,children}`; items `{id,name,qty,note:''[,photo]}`; `area:'home'` on top-level home places (Task 1); `meta.trips` shape from Task 4: `[{id,name,icon,entries:[{itemId,qty}]}]`.
- Produces: CLI `python3 -I tools/import_mystuff.py <backup.json> <mystuff_dir> <names.json> <out.json>` printing a Hebrew report (`names.json` = `{"<English name>": "<Hebrew name>"}` for item and place names); functions `place_path(container: str) -> list[str]`, `group_items(rows) -> list[dict]`, `merge(backup: dict, rows, photo_loader) -> (dict, report: dict)`.

- [ ] **Step 1: Write failing tests** (`unittest`):
  - `test_place_path` — `'Garage|Big Folding Box 1|Pegs Storage Bag'` → `['מחסן','Big Folding Box 1','Pegs Storage Bag']`; `'Home|Office'` → `['בית','Office']`; `'Motorcycle'` → `['אופנוע']`; `''` → `['לא משויך']`
  - `test_skips_car_and_sold` — rows with `Car|Trunk` and with `Sold Phase` are absent; counted in `report['skipped_car']`, `report['skipped_sold']`
  - `test_given_goes_to_person` — `Given to='Maya'` → place `['אצל Maya']` (top-level), regardless of container
  - `test_duplicates_merge_to_qty` — two `Folding Chair` rows in the same container → one item `qty:2`
  - `test_existing_data_untouched` — every original location/item/photo of the input backup is unchanged in the output
  - `test_home_roots_are_home` — new top-level places have `area:'home'` and no `zone`; same-named roots are reused, not duplicated
  - `test_names_translated` — item and place names are looked up in `names`; a name missing from `names` keeps the English and is listed in `report['untranslated']`; root names (`מחסן`, `בית`…) are not looked up
  - `test_photo_attached` — imported item has `photo` id present in `photos` as a `data:image/jpeg;base64,` URL
  - `test_draft_lists` — `Car Camping Phase`→`קמפינג משפחתי`, `item bundles` `Motorcycle Camping`→`קמפינג סולו`, `Beach Gear Phase`→`ים`, `Emergency Phase`→`חירום`; car items omitted from drafts and listed in `report['draft_car_omitted']`; entries `qty` = merged qty
- [ ] **Step 2:** `python3 -I -m unittest tools/test_import_mystuff.py` → fail (module missing).
- [ ] **Step 3: Implement.** Stdlib only (`csv` with `utf-8-sig`, `json`, `base64`, `subprocess`). Photo: first path in `item images`; resize with `sips -Z 1280 -s format jpeg -s formatOptions 75 <in> --out <tmp>` (inject `photo_loader` so tests can stub it). Root map `Garage→מחסן, Home→בית, Motorcycle→אופנוע`; unknown roots keep their name. Ids: `uid`-style `loc_imp_<n>`, `it_imp_<n>`, `ph_imp_<n>`. Icons: `מחסן` 🏚️, `בית` 🏠, `אופנוע` 🏍️, `לא משויך` ❓, `אצל …` 🤝, boxes 📦.
- [ ] **Step 4:** Tests pass.
- [ ] **Step 5a:** Write the Hebrew translation table for every distinct item and place name in the real CSV (car and sold rows excluded) into the scratchpad as `names.json` and a readable two-column list; keep brand/model words in Latin. Show it to the user and apply their corrections. Never commit it.
- [ ] **Step 5:** Run on the real files (inputs copied into a fresh scratchpad dir; never write next to the user's originals); out file in the scratchpad. Check: ~178 items, report shows 66 car + 1 sold skipped. Restore it in the local preview (needs Tasks 1–2) and verify the car map is unchanged and home shows מחסן/בית/אופנוע/אצל Maya/לא משויך.
- [ ] **Step 6:** Commit `feat: one-time MyStuff2 import script` (script + tests + fixtures only, fixtures with made-up names; never the user's data or `names.json`). Give the user the output file path and the report.

### Task 4: Trip templates — model

**Files:** Modify `car-inventory/index.html` (model section near `outEntries`).

**Interfaces:**
- Produces:
  - `trips(state) -> Trip[]` (ensures `meta.trips` array); `Trip = {id, name, icon, entries:[{itemId, qty}]}`
  - `findItem(state, itemId) -> {item, location} | null`
  - `tripQty(state, entry) -> number` (clamped to `1…item.qty`)
  - `tripGroups(state, trip) -> [{key, title, area, items:[{item, location, qty, missing}]}]` — home groups first, ordered as places appear in `state.locations` walk; title = top-level name, plus ` · ` + immediate child name when the item is below the top level; one final group `{key:'car', title:'ברכב'}` for car items; `missing = !!item.out` for car items; dead entries skipped
  - `pruneTrips(state) -> boolean` (drops entries whose item no longer exists; called after item/location delete)
  - `setTripItems(state, tripId, itemIds)`, `setTripQty(state, tripId, itemId, qty)`, `duplicateTrip(state, tripId, name) -> Trip`

- [ ] **Step 1: Write failing tests** (`// trips: model`):
  - `trips: groups by place, car last` — fixture home `מחסן`→`Box 1` (chair qty 4), `בית`→`Office` (tent), car `C` (kit, `out` set) → titles `['מחסן · Box 1','בית · Office','ברכב']`, kit `missing:true`
  - `trips: qty clamps to item qty` — entry qty 6 for item qty 4 → `tripQty`=4; after item qty set to 2 → 2
  - `trips: dead entries vanish` — delete the tent item → `tripGroups` has no tent; `pruneTrips` returns true and removes the entry
  - `trips: duplicate copies entries` — `duplicateTrip` → new id, same entries, different array object
- [ ] **Step 2:** Run → fail. **Step 3:** Implement. **Step 4:** Pass.
- [ ] **Step 5:** Commit `feat: trip templates model`.

### Task 5: Trips tab — templates UI (release 2.18.0)

**Files:** Modify `car-inventory/index.html` (`panelHtml`/`renderApp` for `trips`, new `renderTrips()`, `openTripSheet(tripId)`, `openTripPicker(tripId)`); CHANGELOG/README/sw.

**Interfaces:**
- Consumes: Task 4 functions; `hydratePhotos(root, lazy)`; `photoEntries`-style search for the picker.
- Produces: `openTripSheet(tripId)` (Task 6 adds the "יוצאים" button to it).

- [ ] **Step 1: Write failing tests** (`// trips: ui`):
  - `trips: list shows templates with counts` — rows `[data-trip]` with name and `N פריטים`; `＋ רשימה חדשה` row
  - `trips: new list asks for a name and opens it` — create `פיקניק` → `trips(S)` has it, sheet open
  - `trips: sheet groups by place` — `.sec-label` texts equal `tripGroups` titles; car item with `out` shows `חסר`
  - `trips: picker adds selected items` — picker lists items of all areas with search; select two, confirm → entries added (qty 1); already-in-list items pre-checked; unchecking removes
  - `trips: qty stepper clamps` — `+` past item qty stays at max; `−` at 1 stays 1
  - `trips: remove and duplicate` — row remove drops the entry; ⋯ → שכפול → new template `… (עותק)`; ⋯ → מחיקה asks confirm
- [ ] **Step 2:** Fail. **Step 3:** Implement (sheet: header with icon+name editable via ⋯ → שינוי שם; groups as `.group` with item thumb, name, `×qty` stepper; bottom `＋ הוספת ציוד` opens the picker sheet: search field + list rows with checkbox, thumb, name, place path; `הוספה (N)` button). **Step 4:** Pass + visual check on real imported data.
- [ ] **Step 5:** CHANGELOG `## 2.18.0`, README, sw bump. **Step 6:** Commit `feat: trip list templates (2.18.0)`.

### Task 6: Loading ("יוצאים")

**Files:** Modify `car-inventory/index.html` (model + `openTripSheet` + new `openLoadSheet()` + item row/search/photo tag + trips tab banner).

**Interfaces:**
- Produces: `activeTrip(state) -> {tripId, startedAt, checked:{[itemId]:true}} | null`; `startTrip(state, tripId)`; `setLoaded(state, itemId, on)` (home item: set/delete `item.inCar=todayStr()`; car item: only `checked`); `loadProgress(state) -> {done, total}`; `inCarTagHtml(it)` → `<span class="out-tag in-car">ברכב</span>` when `it.inCar`.

- [ ] **Step 1: Write failing tests** (`// trips: loading`):
  - `load: start opens the run` — `יוצאים` on a template → `activeTrip(S).tripId===id`; starting another while one is active asks confirm and is refused on cancel
  - `load: checking a home item marks it in the car` — `inCar===todayStr()`, item stays in its place, row shows `ברכב` tag (location sheet, search results, photo grid)
  - `load: car items are only checked` — no `inCar` on car items; `checked[id]` true
  - `load: progress counts rows` — `loadProgress` `{done:1,total:3}`; header shows `1 מתוך 3`
  - `load: unchecking clears inCar`
  - `load: trips tab shows the active trip on top` — banner with name and progress; tap reopens the load sheet
- [ ] **Step 2–4:** Fail → implement → pass (+ visual check).
- [ ] **Step 5:** Commit `feat: load a trip`.

### Task 7: Unload + leftovers (release 2.19.0)

**Files:** Modify `car-inventory/index.html` (`openUnloadSheet()`, `renderMore` section, `renderStats` tab dot rule unchanged); CHANGELOG/README/sw.

**Interfaces:**
- Consumes: Task 6.
- Produces: `inCarEntries(state) -> [{item, location, path}]` grouped by current place; `returnItem(state, itemId)`; `endTrip(state)` (clears `activeTrip`, keeps remaining `inCar`).

- [ ] **Step 1: Write failing tests** (`// trips: unload`):
  - `unload: groups by the place it returns to` — titles are current place paths, rows `name ×qty`
  - `unload: moved item shows its new place` — move a loaded item to another box → appears under the new place
  - `unload: returning clears inCar`
  - `unload: return-all asks, then ends the trip` — confirm → no `inCar` left, `activeTrip` null
  - `unload: ending with items left keeps them listed under More` — `endTrip` with one left → More has `#incar-sec` with it and a `החזרתי` chip; section absent when none
- [ ] **Step 2–4:** Fail → implement → pass (+ visual check of a full run on real data: start, load, unload).
- [ ] **Step 5:** CHANGELOG `## 2.19.0`, README (נסיעות section, `inCar`/`area`/`meta.trips` in the data notes), sw bump.
- [ ] **Step 6:** Commit `feat: unload after a trip (2.19.0)`. Pushing to main is the user's call.
