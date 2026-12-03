# Assessment B — license

## CLI scan (source)
- Files: licensing.js licensing_assess.js licensing_assets.js licensing_summary.js licensing_whatif.js (frontend/js/views/)
- `impeccable detect --json` findings: **0** (exit 0).
- Note: CLI on .js view files only sees static markup strings; empty result is not "clean" — detector does not judge layout.

## Summary
- CLI: 0 · Live total (all routes × 2 viewports): 43 · hscroll: no · console errors: no
- Live rules: nested-cards ×15, undersized-ui-text ×12, straggler ×8, line-length ×6, side-tab ×2


## Live scan (CDP, demo server localhost:8765, admin)

### #/license @ 1440x900  (landed: #/license; title: Đánh giá & quyền sử dụng — License — Infra Capacity Ops Management)
- Findings: 15
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `p.note-line` — ~186 chars on 2 of 3 rendered lines (aim for <80)
  - `line-length` ×1 — `#licBody > section.table-card:nth-of-type(2) > div.panel-head > div:nth-of-type(1) > p.panel-sub` — ~91 chars on 2 of 3 rendered lines (aim for <80)
  - `straggler` ×1 — `div.sim-card:nth-of-type(1) > ul.lic-list:nth-of-type(1) > li:nth-of-type(4)` — "ceil(core/16)." alone on the last of 2 lines (29% of the measure)
  - `straggler` ×1 — `div.sim-card:nth-of-type(1) > ul.lic-list:nth-of-type(2) > li:nth-of-type(3)` — "công." alone on the last of 4 lines (11% of the measure)
  - `straggler` ×1 — `ul.lic-list:nth-of-type(2) > li:nth-of-type(4)` — "này." alone on the last of 2 lines (8% of the measure)
  - `side-tab` ×1 — `div.sim-card.lic-gap-card` — border-left: 2px + border-radius: 10px
  - `straggler` ×1 — `div.sim-card.lic-gap-card > ul.lic-list > li:nth-of-type(5)` — "minh." alone on the last of 3 lines (10% of the measure)
  - `line-length` ×1 — `section.table-card:nth-of-type(3) > div.panel-head > div > p.panel-sub` — ~97 chars on 3 of 4 rendered lines (aim for <80)
  - `line-length` ×1 — `section.table-card:nth-of-type(4) > div.panel-head > div > p.panel-sub` — ~96 chars on 3 of 4 rendered lines (aim for <80)
  - `nested-cards` ×1 — `details.lic-scope` — Card inside card
  - `nested-cards` ×1 — `#licBody > section.table-card:nth-of-type(2) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `div.planning-panel.lic-editor` — Card inside card (and 1 more)
  - `nested-cards` ×1 — `section.table-card:nth-of-type(4) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/license @ 390x844  (landed: #/license; title: Đánh giá & quyền sử dụng — License — Infra Capacity Ops Management)
- Findings: 11
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `straggler` ×1 — `div.sim-card:nth-of-type(1) > ul.lic-list:nth-of-type(1) > li:nth-of-type(4)` — "ceil(core/16)." alone on the last of 2 lines (29% of the measure)
  - `straggler` ×1 — `div.sim-card:nth-of-type(1) > ul.lic-list:nth-of-type(2) > li:nth-of-type(3)` — "công." alone on the last of 4 lines (11% of the measure)
  - `straggler` ×1 — `ul.lic-list:nth-of-type(2) > li:nth-of-type(4)` — "này." alone on the last of 2 lines (8% of the measure)
  - `side-tab` ×1 — `div.sim-card.lic-gap-card` — border-left: 2px + border-radius: 10px
  - `straggler` ×1 — `div.sim-card.lic-gap-card > ul.lic-list > li:nth-of-type(5)` — "minh." alone on the last of 3 lines (10% of the measure)
  - `nested-cards` ×1 — `details.lic-scope` — Card inside card
  - `nested-cards` ×1 — `#licBody > section.table-card:nth-of-type(2) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `div.planning-panel.lic-editor` — Card inside card (and 1 more)
  - `nested-cards` ×1 — `section.table-card:nth-of-type(4) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/license/whatif @ 1440x900  (landed: #/license/whatif; title: Mô phỏng license — License — Infra Capacity Ops Management)
- Findings: 4
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `#licBody > section.table-card > div.panel-head > div > p.panel-sub` — ~95 chars on 2 of 3 rendered lines (aim for <80)
  - `nested-cards` ×1 — `details.lic-scope` — Card inside card
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/license/whatif @ 390x844  (landed: #/license/whatif; title: Mô phỏng license — License — Infra Capacity Ops Management)
- Findings: 4
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `details.lic-scope` — Card inside card
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `nested-cards` ×1 `section.table-card > div.sim-tabbar` (Card inside card)

### #/license/snapshots @ 1440x900  (landed: #/license/snapshots; title: Ảnh chụp đánh giá — License — Infra Capacity Ops Management)
- Findings: 5
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `#licBody > section.table-card > div.panel-head > div:nth-of-type(1) > p.panel-sub` — ~100 chars on 2 of 3 rendered lines (aim for <80)
  - `nested-cards` ×1 — `details.lic-scope` — Card inside card
  - `nested-cards` ×1 — `#licBody > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/license/snapshots @ 390x844  (landed: #/license/snapshots; title: Ảnh chụp đánh giá — License — Infra Capacity Ops Management)
- Findings: 4
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `details.lic-scope` — Card inside card
  - `nested-cards` ×1 — `#licBody > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))
