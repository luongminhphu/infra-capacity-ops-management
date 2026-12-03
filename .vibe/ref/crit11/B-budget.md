# Assessment B — budget

## CLI scan (source)
- Files: spend.js spend_capex.js spend_plan.js spend_report.js spend_import.js (frontend/js/views/)
- `impeccable detect --json` findings: **0** (exit 0).
- Note: CLI on .js view files only sees static markup strings; empty result is not "clean" — detector does not judge layout.

## Summary
- CLI: 0 · Live total (all routes × 2 viewports): 20 · hscroll: no · console errors: no
- Live rules: undersized-ui-text ×16, nested-cards ×4


## Live scan (CDP, demo server localhost:8765, admin)

### #/budget @ 1440x900  (landed: #/budget; title: Tổng quan ngân sách — Ngân sách — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/budget @ 390x844  (landed: #/budget; title: Tổng quan ngân sách — Ngân sách — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/budget/opex @ 1440x900  (landed: #/budget/opex; title: Opex — Ngân sách — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/budget/opex @ 390x844  (landed: #/budget/opex; title: Opex — Ngân sách — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/budget/capex @ 1440x900  (landed: #/budget/capex; title: Capex — Ngân sách — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `#spendMount > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/budget/capex @ 390x844  (landed: #/budget/capex; title: Capex — Ngân sách — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `#spendMount > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/budget/plan @ 1440x900  (landed: #/budget/plan; title: Ngân sách năm sau — Ngân sách — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `#spendMount > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/budget/plan @ 390x844  (landed: #/budget/plan; title: Ngân sách năm sau — Ngân sách — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `#spendMount > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))
