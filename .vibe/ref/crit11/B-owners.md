# Assessment B — owners

## CLI scan (source)
- Files: owners.js showback.js (frontend/js/views/)
- `impeccable detect --json` findings: **0** (exit 0).
- Note: CLI on .js view files only sees static markup strings; empty result is not "clean" — detector does not judge layout.

## Summary
- CLI: 0 · Live total (all routes × 2 viewports): 31 · hscroll: no · console errors: no
- Live rules: undersized-ui-text ×16, nested-cards ×13, line-length ×2


## Live scan (CDP, demo server localhost:8765, admin)

### #/owners @ 1440x900  (landed: #/owners; title: Hệ thống — Hệ thống & Owner — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `#ownersMount > section.panel > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/owners @ 390x844  (landed: #/owners; title: Hệ thống — Hệ thống & Owner — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `#ownersMount > section.panel > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/owners/unowned @ 1440x900  (landed: #/owners/unowned; title: VM chưa có owner — Hệ thống & Owner — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `#ownersMount > section.panel > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/owners/unowned @ 390x844  (landed: #/owners/unowned; title: VM chưa có owner — Hệ thống & Owner — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 390 / clientWidth 390); widest overflowing element: `div.ms-pop right=420`
- Console/page errors: none
  - `nested-cards` ×1 — `#ownersMount > section.panel > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/owners/showback @ 1440x900  (landed: #/owners/showback; title: Chi phí theo hệ thống — Hệ thống & Owner — Infra Capacity Ops Manageme)
- Findings: 6
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `#showbackMount > section.panel:nth-of-type(1) > div.panel-head > div:nth-of-type(1) > p.panel-sub` — ~96 chars on 2 of 3 rendered lines (aim for <80)
  - `line-length` ×1 — `section.panel:nth-of-type(4) > p.panel-sub` — ~98 chars on 2 of 3 rendered lines (aim for <80)
  - `nested-cards` ×1 — `div.kpi-strip` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#showbackMount > section.panel:nth-of-type(3) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/owners/showback @ 390x844  (landed: #/owners/showback; title: Chi phí theo hệ thống — Hệ thống & Owner — Infra Capacity Ops Manageme)
- Findings: 5
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `div.kpi-strip` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `details.chart-table > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#showbackMount > section.panel:nth-of-type(3) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/owners/reclaim @ 1440x900  (landed: #/owners/reclaim; title: Thu hồi tài nguyên — Hệ thống & Owner — Infra Capacity Ops Management)
- Findings: 4
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `section.panel:nth-of-type(1) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `section.panel:nth-of-type(2) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/owners/reclaim @ 390x844  (landed: #/owners/reclaim; title: Thu hồi tài nguyên — Hệ thống & Owner — Infra Capacity Ops Management)
- Findings: 4
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `section.panel:nth-of-type(1) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `section.panel:nth-of-type(2) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))
