# Assessment B — simulate

## CLI scan (source)
- Files: whatif.js planning.js sizing.js sizing_io.js sizing_report.js sizing_result.js sizing_saved.js outage.js (frontend/js/views/)
- `impeccable detect --json` findings: **0** (exit 0).
- Note: CLI on .js view files only sees static markup strings; empty result is not "clean" — detector does not judge layout.

## Summary
- CLI: 0 · Live total (all routes × 2 viewports): 32 · hscroll: no · console errors: no
- Live rules: undersized-ui-text ×16, nested-cards ×6, flat-type-hierarchy ×3, line-length ×3, side-tab ×2, skipped-heading ×2


## Live scan (CDP, demo server localhost:8765, admin)

### #/simulate @ 1440x900  (landed: #/simulate; title: Mô phỏng capacity — Quy hoạch capacity — Infra Capacity Ops Management)
- Findings: 4
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `side-tab` ×1 — `span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `nested-cards` ×1 — `div.multi-row-item` — Card inside card
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/simulate @ 390x844  (landed: #/simulate; title: Mô phỏng capacity — Quy hoạch capacity — Infra Capacity Ops Management)
- Findings: 5
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `side-tab` ×1 — `span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `flat-type-hierarchy` ×1 — `body` — Role sizes: body 12px, h2 12px, h1 14px (largest adjacent step 1.17:1; target 1.25:1; weight separates heading
  - `nested-cards` ×1 — `#simTabs` — Card inside card (and 1 more)
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/simulate/planning @ 1440x900  (landed: #/simulate/planning; title: Dự phóng tăng trưởng — Quy hoạch capacity — Infra Capacity Ops Managem)
- Findings: 4
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `div.planning-form > p.logo-upload-hint` — ~105 chars on 2 of 3 rendered lines (aim for <80)
  - `skipped-heading` ×1 — `body` — <h1> "Quy hoạch capacity" followed by <h3> "Nội dung báo cáo" (missing h2)
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/simulate/planning @ 390x844  (landed: #/simulate/planning; title: Dự phóng tăng trưởng — Quy hoạch capacity — Infra Capacity Ops Managem)
- Findings: 4
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `flat-type-hierarchy` ×1 — `body` — Role sizes: body 12px, h3 12px, h1 14px (largest adjacent step 1.17:1; target 1.25:1; weight separates heading
  - `skipped-heading` ×1 — `body` — <h1> "Quy hoạch capacity" followed by <h3> "Nội dung báo cáo" (missing h2)
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/simulate/sizing @ 1440x900  (landed: #/simulate/sizing; title: Sizing máy chủ — Quy hoạch capacity — Infra Capacity Ops Management)
- Findings: 6
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `#viewSizing > section.table-card:nth-of-type(2) > div.panel-head > div:nth-of-type(1) > p.panel-sub` — ~96 chars on 2 of 3 rendered lines (aim for <80)
  - `line-length` ×1 — `div.sim-card:nth-of-type(1) > div.panel-head.panel-head-tight > div > p.panel-sub` — ~96 chars on 2 of 2 rendered lines (aim for <80)
  - `nested-cards` ×1 — `#viewSizing > section.table-card:nth-of-type(2) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `div.multi-row-item.sz-profile:nth-of-type(1)` — Card inside card (and 2 more)
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/simulate/sizing @ 390x844  (landed: #/simulate/sizing; title: Sizing máy chủ — Quy hoạch capacity — Infra Capacity Ops Management)
- Findings: 5
- hscroll: false (scrollWidth 390 / clientWidth 390); widest overflowing element: `div.finding-filter-panel.planning-panel.sz-pdf-panel right=503`
- Console/page errors: none
  - `flat-type-hierarchy` ×1 — `body` — Role sizes: body 12px, h2 12px, h3 12px, h1 14px (largest adjacent step 1.17:1; target 1.25:1)
  - `nested-cards` ×1 — `#viewSizing > section.table-card:nth-of-type(2) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `div.multi-row-item.sz-profile:nth-of-type(1)` — Card inside card (and 2 more)
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/simulate/outage @ 1440x900  (landed: #/simulate/outage; title: Mô phỏng sự cố — Quy hoạch capacity — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/simulate/outage @ 390x844  (landed: #/simulate/outage; title: Mô phỏng sự cố — Quy hoạch capacity — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))
