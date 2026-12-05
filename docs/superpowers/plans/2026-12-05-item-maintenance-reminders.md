# Item Maintenance Reminders Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Each item can carry an optional maintenance reminder (on/off + every N days) that stays invisible until due, then shows under "עוד" and as a 🔧 next to the item.

**Architecture:** A field on the item (`item.maint`), pure helper functions for dates/due state, UI in the existing inline item editor, a due list at the top of the More tab, and the existing orange More-tab dot extended to cover due reminders.

**Tech Stack:** Single-file vanilla JS app, in-page self-tests (`?test`), run in the built-in browser at http://localhost:8765/?test.

**Spec:** `docs/superpowers/specs/2026-12-05-item-maintenance-reminders-design.md`

## Global Constraints

- Data: `item.maint = { on: boolean, days: number, last: 'YYYY-MM-DD' }`; local calendar days, no times.
- Default days 180; range 1–3650 (clamp, round).
- Due when today ≥ `last + days`. Off ⇒ never due.
- Enable ⇒ `last = today`. Disable keeps `days`. "בוצע" ⇒ `last = today`.
- UI copy: row label "תחזוקה"; "כל [N] ימים"; status "הבאה בעוד N ימים" / "היום" / "באיחור של N ימים"; button "✓ בוצע"; More section "דורש תחזוקה"; old section renamed "הערות תחזוקה".
- Nothing about maintenance is visible for an item before it is due (except inside its own editor).
- Release as 2.7.0; bump `sw.js` VERSION to `car-inventory-v14`; CHANGELOG + README.

## Review Focus

- An item with `maint` but corrupted values (missing `last`, days as string) must not throw; treat as not due until fixed — test in Task 1.
- Month/DST boundaries: `addDays('2026-03-27', 3)` = `'2026-03-30'` (Israel DST change) — test in Task 1.
- Search results show 🔧 for an overdue item — test in Task 2.
- Marking done from the More list re-renders the list and clears the More dot when nothing else is pending — test in Task 3.
- Old backups without `maint` import fine (no field needed) — covered by existing import tests; no change to `validateImport`.

---

### Task 1: Maintenance model

**Files:** Modify `car-inventory/index.html` (helpers next to `walk`/`findLocation` ~line 405; tests inside `runSelfTests`).

**Interfaces — Produces:**
- `MAINT_DEFAULT_DAYS = 180`
- `todayStr(d=new Date()) -> 'YYYY-MM-DD'` (local)
- `addDays(dateStr, n) -> 'YYYY-MM-DD'`
- `daysBetween(aStr, bStr) -> integer` (b − a, calendar days, DST-safe via UTC dates)
- `maintStatus(item, today=todayStr()) -> null | {due:boolean, left:number}`; `left` = days until due (negative = overdue); `null` when off/missing/invalid.
- `setMaint(item, on, today)`, `setMaintDays(item, n)`, `markMaintDone(item, today)`
- `dueMaintItems(locations, today) -> [{item, location, path, overdue}]` sorted by `overdue` desc.

- [ ] Step 1: tests `maint: …` — enable sets last=today & days=180; off ⇒ null; due exactly on day N (left 0, due true); one day before not due; changing days recomputes; done resets; disable keeps days; days clamp (0→1, 99999→3650); invalid maint ⇒ null; `addDays('2026-03-27',3)==='2026-03-30'`; `dueMaintItems` order.
- [ ] Step 2: run `?test` → those fail (functions missing).
- [ ] Step 3: implement.
- [ ] Step 4: run `?test` → all pass.
- [ ] Step 5: commit `feat: maintenance reminder model on items`.

### Task 2: Item editor row and 🔧 marker

**Files:** Modify `itemRowHtml`, its wiring (~line 1640), `renderSearchResults`, CSS.

**Interfaces — Consumes:** Task 1 functions.

- [ ] Step 1: tests — editor of item without maint shows `.mt-row` with a switch `[data-mt-toggle]` and no `[data-mt-days]`; toggling on creates maint (days 180) and shows `[data-mt-days]`, status text, `[data-mt-done]`; overdue item row shows `.it-wrench`, non-due doesn't; search result for overdue item shows `.it-wrench`.
- [ ] Step 2: run → fail.
- [ ] Step 3: implement (switch styled as iOS toggle; days input `inputmode=numeric`, change ⇒ `setMaintDays`; status coloured orange when overdue).
- [ ] Step 4: run → pass; screenshot at 375px light/dark.
- [ ] Step 5: commit `feat: maintenance row in the item editor`.

### Task 3: More tab due list, shared dot, release

**Files:** Modify `renderMore`, `renderStats` (More dot), CSS; `sw.js`; `CHANGELOG.md`; `README.md`.

- [ ] Step 1: tests — with one overdue item and a fresh backup: `.tab-dot` on More; `#maint-due` lists it with path and "באיחור"; tapping its `[data-mt-done]` removes the row, removes `#maint-due`, and the dot disappears; section label "הערות תחזוקה" present; with no overdue items `#maint-due` absent; tapping a due row opens the location with `viewOpenItem` = that item.
- [ ] Step 2: run → fail.
- [ ] Step 3: implement.
- [ ] Step 4: run → pass; screenshot More tab light/dark.
- [ ] Step 5: bump VERSION v14, CHANGELOG 2.7.0, README; commit `feat: due maintenance list under More`.
