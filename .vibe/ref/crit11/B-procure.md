# Assessment B — procure

## CLI scan (source)
- Files: spend_quote.js spend_proposal.js spend_renovation.js (frontend/js/views/)
- `impeccable detect --json` findings: **0** (exit 0).
- Note: CLI on .js view files only sees static markup strings; empty result is not "clean" — detector does not judge layout.

## Summary
- CLI: 0 · Live total (all routes × 2 viewports): 28 · hscroll: no · console errors: no
- Live rules: undersized-ui-text ×20, nested-cards ×8


## Live scan (CDP, demo server localhost:8765, admin)

### #/procure @ 1440x900  (landed: #/procure; title: Nhà cung cấp — Mua sắm — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `#spendMount > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/procure @ 390x844  (landed: #/procure; title: Nhà cung cấp — Mua sắm — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `#spendMount > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/procure/quotes @ 1440x900  (landed: #/procure/quotes; title: So sánh báo giá — Mua sắm — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/procure/quotes @ 390x844  (landed: #/procure/quotes; title: So sánh báo giá — Mua sắm — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/procure/layouts @ 1440x900  (landed: #/procure/layouts; title: Mẫu báo giá đã học — Mua sắm — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `#spendMount > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/procure/layouts @ 390x844  (landed: #/procure/layouts; title: Mẫu báo giá đã học — Mua sắm — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `#spendMount > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/procure/proposals @ 1440x900  (landed: #/procure/proposals; title: Tờ trình — Mua sắm — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `#spendMount > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/procure/proposals @ 390x844  (landed: #/procure/proposals; title: Tờ trình — Mua sắm — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `section.table-card > div.insight-box` — Card inside card (and 1 more)
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/procure/renovations @ 1440x900  (landed: #/procure/renovations; title: Quản lý dự án — Mua sắm — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `#spendMount > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/procure/renovations @ 390x844  (landed: #/procure/renovations; title: Quản lý dự án — Mua sắm — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `#spendMount > section.table-card > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))
