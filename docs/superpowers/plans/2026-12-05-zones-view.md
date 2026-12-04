# Zones View Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a second car-map view, "אזורים". It is a schematic of the car's rows and sides. Users switch between it and the existing drawing with a toggle.

**Architecture:**
- Everything lives in `car-inventory/index.html`: CSS in `<style>`, logic in the single `<script>`.
- Each top-level location gets a new `zone` field. `state.meta.zoneRows` holds the rows.
- Pure helpers handle migration and guessing between views. `renderZonesMap()` renders into the same `#car-map` container the drawing uses.
- The existing dialogs (`locationFormHtml`, `openEditDialog`, `openCreateLocationDialog`) gain row, side and size fields.

**Tech Stack:** Vanilla JS/HTML/CSS, no build. Tests are the in-page `runSelfTests()` suite, run via `?test`.

**Spec:** `docs/superpowers/specs/2026-12-05-zones-view-design.md`

## Global Constraints

- The drawing view must not change visibly or behaviourally: pins, drag, pinch/zoom, `CAR_LAYOUT`.
- The driver is always on the **left** of the screen. Zone rows lay out `direction:ltr` inside the RTL UI; text inside cells stays RTL.
- Normal mode has no "שמשה קדמית" text, hides row names, and hides empty rows.
- The view preference lives in localStorage key `car-inventory-ui` as `{view:'drawing'|'zones'}`. It is never exported. Default: `'drawing'`.
- New data rides inside `state`, so backup and restore carry it unchanged.
- All UI copy is Hebrew.
- Bump `VERSION` in `car-inventory/sw.js` to `car-inventory-v9`. Ship as 2.6.0 in `CHANGELOG.md`, together with the unreleased 2.5.0 work already in the working tree.
- Run tests with `python3 -m http.server 8765 --directory car-inventory`, then open `http://localhost:8765/?test`. The header must read `Self-tests: N passed, 0 failed`.

## Review Focus

- **Imported old backup** with no `zoneRows` and no `zone`: every top-level location must land in a row. Task 1 test: `zones: import of legacy backup assigns zones`.
- **A location promoted from a sub-location**, or created any other way without `zone`: it must appear in zones view, not vanish. Task 1 test: `zones: ensureZones heals missing/invalid zone`.
- **A row that is deleted or renamed while locations reference it by id:** deleting must be blocked while occupied, and renaming must keep membership. Task 4 tests.
- **Many locations in one row,** for example 5 in cargo: cells must stay at least 44px tall and tappable, and the car container scrolls instead of overflowing. Task 2 test: `zones: dense row keeps min tap size`.
- **Switching view while in edit mode:** edit mode is kept, and zoom controls show only in drawing view. Task 2 test.

---

### Task 1: Zone data model, migration, guessing

**Files:** Modify `car-inventory/index.html`:
- Add a new block right after `migrateCarLayout` (~line 1015).
- Call the migration in `Store.load` (~570) and `Store.replaceFromImport` (~583).
- Add tests in `runSelfTests`.

**Interfaces — Produces:**
- `ZONE_SIDES = ['driver','center','passenger']`
- `DEFAULT_ZONE_ROWS`: an array of `{id,name}`, in this exact order:
  1. `dash` לוח מחוונים
  2. `front` מושבים קדמיים
  3. `ffeet` רגליים קדמי
  4. `ceiling` תקרה (מבפנים)
  5. `rear` ספסל אחורי
  6. `rfeet` רגליים אחורי
  7. `cargo` תא מטען
  8. `drawer` מגירה
  9. `under` מתחת לרצפה
  10. `roof` גג חיצוני
- `ZONE_ROW_Y`: typical drawing y per default row: `{dash:.40, front:.495, ffeet:.53, ceiling:.595, rear:.66, rfeet:.70, cargo:.79, drawer:.868, under:.90, roof:.50}`
- `ZONE_BY_NAME`: name → `{row,side}`:
  - מושב נהג→front/driver
  - מושב נוסע→front/passenger
  - פנים הרכב - תפזורת→rear/center
  - רשת תקרה→ceiling/center
  - תא מטען (מרכזי)→cargo/center
  - חלונות תא מטען→cargo/center
  - תאי צד בתא מטען→cargo/driver
  - תיק היגיינה→cargo/passenger
  - מגירת תא מטען→drawer/center
  - אזור גלגל רזרבי בתא מטען→under/center
- `zoneFromXY(x, y, rows) -> {row, side, size:'auto'}`:
  - Row by y band: `<.42` dash, `<.58` front, `<.75` rear, `<.88` cargo, else under.
  - If that row id is not in `rows`: use the nearest existing row by index in `DEFAULT_ZONE_ROWS` order, falling back to `rows[rows.length-1]`.
  - Side: `x<.42` driver, `x>.58` passenger, else center.
- `xyFromZone(zone, rows) -> {x, y}`:
  - x is .3, .5 or .7 by side.
  - y is `ZONE_ROW_Y[row]`. For a custom row, y is the average of the nearest neighbours' y values that exist in `ZONE_ROW_Y`, else .6.
- `ensureZones(state) -> boolean`:
  - Creates `meta.zoneRows` from a deep copy of `DEFAULT_ZONE_ROWS` if it is missing.
  - Gives every top-level location without a valid zone one, from `ZONE_BY_NAME` first, else `zoneFromXY`.
  - A valid zone has a row id present and a side in `ZONE_SIDES`. A missing `size` becomes `'auto'`.
  - Returns whether anything changed.
- `migrateZones(state) -> boolean`: if `meta.zonesLayout !== 'zones-1'`, runs `ensureZones` and sets the flag. Returns true when it ran.

- [ ] **Step 1: Write failing tests** in `runSelfTests`, before the photo tests. Use fixture states:
  - `zones: default rows created in order`: after `ensureZones({meta:{},locations:[]})`, `meta.zoneRows.map(r=>r.id).join()==='dash,front,ffeet,ceiling,rear,rfeet,cargo,drawer,under,roof'`.
  - `zones: known names placed by name`: location `מושב נהג` → `{row:'front',side:'driver'}`. `רשת תקרה` → `ceiling/center`. `תאי צד בתא מטען` → `cargo/driver`.
  - `zones: unknown name placed by x/y`: `{name:'X',x:.2,y:.80}` → `cargo/driver`. `{x:.8,y:.45}` → `front/passenger`. `{x:.5,y:.95}` → `under/center`.
  - `zones: migration runs once`: run `migrateZones` and set a zone to `{row:'roof',side:'center',size:'auto'}`. A second `migrateZones` returns false and the zone is unchanged.
  - `zones: import of legacy backup assigns zones`: `Store.replaceFromImport({version:1,meta:{},locations:[{id:'a',name:'מושב נוסע',x:.6,y:.5,children:[],items:[]}]})`. Then `Store.state.locations[0].zone.row==='front'`.
  - `zones: ensureZones heals missing/invalid zone`: a location with `zone:{row:'gone',side:'driver'}` gets a valid row, and returns true.
  - `zones: xyFromZone guesses drawing position`: `xyFromZone({row:'dash',side:'driver'},rows)` → `{x:.3,y:.40}`.
  - `zones: zoneFromXY falls back when row deleted`: with `rows` lacking `dash`, `zoneFromXY(.5,.3,rows).row==='front'`.
- [ ] **Step 2: Run `?test`.** Expected: the new tests fail (`ensureZones is not defined`).
- [ ] **Step 3: Implement** the constants and functions above. Call `migrateZones` next to `migrateCarLayout` in `Store.load`, saving if either migration returns true, and in `replaceFromImport`. Keep `zoneFromXY`'s "nearest existing row" logic as described; that is the one non-obvious algorithm.
- [ ] **Step 4: Run `?test`.** Expected: all pass, 0 failed.
- [ ] **Step 5: Commit** `feat: zone rows data model and migration`.

### Task 2: Zones rendering and the view toggle

**Files:** Modify `car-inventory/index.html`:
- CSS: new `.zones-*` rules next to the `.car-stage` rules (~line 99).
- `panelHtml` (~759): segmented control and conditional zoom controls.
- `renderApp` (~753): pick the renderer.
- `renderCarMap` (~820): delegate.
- A new `renderZonesMap()`.
- Tests.

**Interfaces:**
- Consumes: `ensureZones`, `ZONE_SIDES`, `countItems`, `openLocationView`, `getPath`, `viewLoc`/`viewCurrentId`.
- Produces:
  - `UiPref.get() -> {view}` and `UiPref.set(patch)`, backed by `car-inventory-ui`.
  - `mapView() -> 'drawing'|'zones'`.
  - `renderZonesMap()`.
  - DOM contract:
    - `#view-seg` with buttons `[data-view="drawing"]` and `[data-view="zones"]`.
    - The zones root is `.zones-car`.
    - Each row is `.zrow[data-row=<id>]`, with header `.zrow-name` shown only in edit mode.
    - Each cell is `.zcell[data-id=<locId>]`, with `.zc-count` and, when the location has children, `.zc-grid` containing up to 9 `<i>`.

- [ ] **Step 1: Write failing tests:**
  - `zones: toggle switches view and persists`: click `[data-view="zones"]`. Then `.zones-car` exists, `#viewport .dot` is gone, `UiPref.get().view==='zones'`, and `#z-in` is absent. Click drawing: the dots return.
  - `zones: empty rows hidden in normal mode`: the fixture has locations only in `front` and `cargo`, so exactly 2 `.zrow` render and no `.zrow-name` is visible.
  - `zones: driver cell left of passenger`: in row `front`, the `getBoundingClientRect().left` of the driver cell is less than the passenger cell's.
  - `zones: order inside row is driver, center, passenger`: DOM order of `.zcell` ids in a row with all three sides, created in the order passenger, driver, center.
  - `zones: children shown as mini grid`: a location with 9 children has `.zc-grid i` count 9. One with 12 children still shows 9.
  - `zones: tap opens location`: click `.zcell` → `viewCurrentId===id`. Close the sheet afterwards.
  - `zones: dense row keeps min tap size`: 5 locations in `cargo` → every `.zcell` has `offsetHeight>=44`.
  - `zones: edit mode kept across toggle`: with `App.editMode=true`, toggle to zones and back → still `true`.
  - Restore `UiPref` to its original value at the end of the test.
- [ ] **Step 2: Run `?test`.** Expected: the new tests fail.
- [ ] **Step 3: Implement.**
  - **Segmented control** "ציור | אזורים" at the top of `.map-panel`. Render `.zoom-ctl` only when `mapView()==='drawing'`. The edit hint text in zones view: `✋ מצב עריכה · ＋ להוספת מיקום, ✎ לעריכה, לחיצה על שם שורה לניהול השורות`.
  - **`renderCarMap()`:** if `mapView()==='zones'`, call `renderZonesMap()` and return. Otherwise, the current code is unchanged.
  - **`wireMap()`:** wire zoom and pan only in drawing view.
  - **`renderZonesMap()`:**
    - Call `ensureZones(Store.state)` and `Store.save()` if it returns true (no emit).
    - Build the rounded car outline: a windscreen strip with no text, nothing in front of it.
    - For each row in `meta.zoneRows` order, render the row if it has locations or `App.editMode` is on.
    - Cells are sorted by `ZONE_SIDES` index, then by array order.
    - Cell `flex-grow`: `'s'`=1, `'m'`=1.6, `'l'`=2.4, `'auto'`=`clamp(1, sqrt(countItems)/2, 3)`.
    - Row heights share the available height with `flex-grow` = the max cell weight in the row. Minimum row height 52px; the container uses `overflow-y:auto`.
    - A cell shows icon, name, count badge, `--dot` colour if set, and class `sel` for the open top-level location.
  - **Dark mode:** use the existing tokens `--card`, `--fill`, `--sep`, `--label2`.
- [ ] **Step 4: Run `?test`.** Expected: all pass.
- [ ] **Step 5: Commit** `feat: zones view with drawing/zones toggle`.

### Task 3: Placing locations — ＋ buttons, row/side/size fields

**Files:** Modify `car-inventory/index.html`:
- `locationFormHtml` (~1573)
- `openEditDialog` (~1583)
- `openCreateLocationDialog` (~1625)
- `renderZonesMap` (edit-mode extras)
- Tests.

**Interfaces:**
- Consumes: `xyFromZone`, `zoneFromXY`, `ZONE_SIDES`, `meta.zoneRows`.
- Produces:
  - `zoneFieldsHtml(zone) -> string`, which renders:
    - `#lm-row`, a `<select>` of rows.
    - `#lm-side`, three buttons `[data-side]` with the `.on` class for the selected one: נהג / אמצע / נוסע.
    - `#lm-size`, a `<select>`: auto אוטומטי, s קטן, m בינוני, l רחב.
  - `readZoneFields(modal) -> {row, side, size}`.
  - `openCreateLocationDialog(parentId, presetZone?)`, where `presetZone` is `{row, side}`.
  - DOM: `.zplus[data-row][data-side]` buttons, and `.zc-edit` (✎) on cells.

- [ ] **Step 1: Write failing tests:**
  - `zones: edit mode shows all rows with plus buttons`: in edit mode, `.zrow` count equals `meta.zoneRows.length`. Each row has `.zplus[data-side="driver"]` and `.zplus[data-side="passenger"]`. An empty row also has `[data-side="center"]`.
  - `zones: plus creates location in that row and side`: click `.zplus[data-row="dash"][data-side="driver"]`, set `#lm-name` to `תיבת פיוזים`, click `#lm-create`. The new location has `zone` `{row:'dash',side:'driver',size:'auto'}` and `x===.3`, `y===.40`.
  - `zones: header plus in zones view defaults to first row, center`: the dialog's `#lm-row` value is `dash` and the side `center` is `.on`.
  - `zones: drawing-created location gets guessed zone`: from drawing view, create with no preset. The location gets `x=.5,y=.5` (the existing default) and the zone is `front/center`.
  - `zones: edit dialog moves location`: open via `.zc-edit`, set `#lm-row`=`rear`, choose `[data-side="passenger"]`, set `#lm-size`=`l`, save. The zone is updated, and `x/y` are **unchanged**.
  - `zones: sub-location dialogs have no zone fields`: `openCreateLocationDialog(parentId)` has no `#lm-row`.
- [ ] **Step 2: Run `?test`.** Expected: the new tests fail.
- [ ] **Step 3: Implement.**
  - Zone fields appear only for top-level locations, in both dialogs.
  - On create: zone = the read fields; `x/y` = `xyFromZone` when created from zones view or with a preset. Otherwise `x/y` keep the default and zone = `zoneFromXY`.
  - After a top-level create, keep the current behaviour (`App.tab='map'; App.editMode=true; renderApp()`), which now stays in whatever view is selected.
  - Replace the "גררו אותה למקום הנכון" note with: `אחרי היצירה המיקום יופיע ברכב — אפשר לשנות שורה וצד בעריכה.`
  - In zones edit mode, cells get `.zc-edit` (✎) → `openEditDialog(id)`, with `stopPropagation`. Tapping a cell still opens the location.
- [ ] **Step 4: Run `?test`.** Expected: all pass.
- [ ] **Step 5: Commit** `feat: create and move locations by row and side`.

### Task 4: Row management

**Files:** Modify `car-inventory/index.html`: add pure row helpers near the Task 1 block, wire them in `renderZonesMap`, add tests.

**Interfaces — Produces** (all mutate `state` and return a result):
- `renameZoneRow(state, id, name) -> boolean`. False if the trimmed name is empty.
- `moveZoneRow(state, id, delta) -> boolean`. `delta` is ±1; false at either end.
- `addZoneRow(state, refId, where:'before'|'after', name) -> {id,name}`. Ids are `uid('row')`.
- `deleteZoneRow(state, id) -> boolean`. False if any top-level location has `zone.row===id`.
- UI: tapping `.zrow-name` in edit mode opens `actionSheet(rowName, [...])` with these labels:
  - שינוי שם
  - הזזה קדימה
  - הזזה אחורה
  - שורה חדשה לפני
  - שורה חדשה אחרי
  - מחיקת השורה (danger)

  The name prompts use the existing sheet and dialog style. When delete is blocked, show `confirmDialog`-style info text: `אי אפשר למחוק שורה שיש בה מיקומים. העבירו אותם קודם לשורה אחרת.`

- [ ] **Step 1: Write failing tests:**
  - `rows: rename keeps membership`: rename `cargo` to `תא מטען אחורי`. The location's `zone.row` is still `'cargo'`, and the rendered `.zrow-name` text is updated.
  - `rows: rename rejects empty`: returns false and the name is unchanged.
  - `rows: move forward/back and bounds`: moving `front` by -1 puts it at index 0. Moving index 0 by -1 returns false.
  - `rows: add before/after`: `addZoneRow(state,'rear','after','בגאז׳')` sits at `index(rear)+1`.
  - `rows: delete blocked when occupied`: returns false while a location is in the row, and true once it is empty. Afterwards `ensureZones` reports no orphans.
- [ ] **Step 2: Run `?test`.** Expected: the new tests fail.
- [ ] **Step 3: Implement** the helpers and the action sheet. Every change goes through `Store.mutate`.
- [ ] **Step 4: Run `?test`.** Expected: all pass.
- [ ] **Step 5: Commit** `feat: manage zone rows (rename, reorder, add, delete)`.

### Task 5: Visual verification, docs, release prep

**Files:**
- Modify `car-inventory/sw.js:3`: `car-inventory-v9`.
- `car-inventory/CHANGELOG.md`: add a 2.6.0 entry above the 2.5.0 one.
- `README.md`: in the "רכב" row of the features table, mention the ציור/אזורים toggle and rows. In the data shape, add `"zone": {"row":"front","side":"driver","size":"auto"}` and `"zoneRows"` in `meta`.

- [ ] **Step 1:** Run the server, set the browser to the mobile 375×812 viewport, and open `/` with the real seed data. Screenshot the zones view in normal mode and in edit mode, in light and dark (`colorScheme`). Check each of these:
  - There is no engine bay or windscreen text.
  - The driver is on the left.
  - All 22 locations are readable without zoom.
  - The drawer shows a 3×3 grid.
  - The ceiling net sits between the front seats and the rear bench.
- [ ] **Step 2:** Toggle to the drawing view. Pin drag in edit mode still works: run the same JS pointer-drag check used for the 2.5.0 fix, and expect x/y to change.
- [ ] **Step 3:** Run `?test`. Expected: all pass, 0 failed.
- [ ] **Step 4:** Make the version, CHANGELOG and README edits.
- [ ] **Step 5: Commit** `docs: zones view in README and changelog`.

Publishing (`git push origin HEAD:main`) waits for the user's explicit OK.
