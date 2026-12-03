# Assessment B — docs

## CLI scan (source)
- Files: reports.js archive.js (frontend/js/views/)
- `impeccable detect --json` findings: **0** (exit 0).
- Note: CLI on .js view files only sees static markup strings; empty result is not "clean" — detector does not judge layout.

## Summary
- CLI: 0 · Live total (all routes × 2 viewports): 12 · hscroll: no · console errors: no
- Live rules: undersized-ui-text ×8, nested-cards ×3, flat-type-hierarchy ×1


## Live scan (CDP, demo server localhost:8765, admin)

### #/docs @ 1440x900  (landed: #/docs; title: Trung tâm báo cáo — Báo cáo — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/docs @ 390x844  (landed: #/docs; title: Trung tâm báo cáo — Báo cáo — Infra Capacity Ops Management)
- Findings: 4
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `flat-type-hierarchy` ×1 — `body` — Role sizes: body 12px, h2 12px, h1 14px (largest adjacent step 1.17:1; target 1.25:1; weight separates heading
  - `nested-cards` ×1 — `section.panel.rpt-group:nth-of-type(2) > div.report-grid > article.report-card:nth-of-type(1) > details.rpt-opts` — Card inside card (and 1 more)
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/docs/archive @ 1440x900  (landed: #/docs/archive; title: Kho báo cáo — Báo cáo — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `#archiveMount > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/docs/archive @ 390x844  (landed: #/docs/archive; title: Kho báo cáo — Báo cáo — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `#archiveMount > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))
