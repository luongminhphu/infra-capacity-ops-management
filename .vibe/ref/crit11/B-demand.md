# Assessment B — demand

## CLI scan (source)
- Files: itsm.js (frontend/js/views/)
- `impeccable detect --json` findings: **0** (exit 0).
- Note: CLI on .js view files only sees static markup strings; empty result is not "clean" — detector does not judge layout.

## Summary
- CLI: 0 · Live total (all routes × 2 viewports): 73 · hscroll: no · console errors: no
- Live rules: side-tab ×30, nested-cards ×22, undersized-ui-text ×16, line-length ×3, em-dash-overuse ×2


## Live scan (CDP, demo server localhost:8765, admin)

### #/demand @ 1440x900  (landed: #/demand; title: Yêu cầu ServiceDesk — Nhu cầu hạ tầng — Infra Capacity Ops Management)
- Findings: 8
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `section.panel:nth-of-type(1) > p.panel-sub` — ~97 chars on 2 of 3 rendered lines (aim for <80)
  - `line-length` ×1 — `section.panel:nth-of-type(3) > p.panel-sub` — ~96 chars on 2 of 3 rendered lines (aim for <80)
  - `nested-cards` ×1 — `#itsmMount > div > section.panel > div.kpi-strip` — Card inside card (and 1 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#itsmMount > section.panel:nth-of-type(1) > div.kpi-strip` — Card inside card (and 1 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `section.panel:nth-of-type(2) > div.kpi-strip` — Card inside card (and 1 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#itsmMount > section.panel:nth-of-type(3) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/demand @ 390x844  (landed: #/demand; title: Yêu cầu ServiceDesk — Nhu cầu hạ tầng — Infra Capacity Ops Management)
- Findings: 6
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `#itsmMount > div > section.panel > div.kpi-strip` — Card inside card (and 1 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#itsmMount > section.panel:nth-of-type(1) > div.kpi-strip` — Card inside card (and 1 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `section.panel:nth-of-type(2) > div.kpi-strip` — Card inside card (and 1 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#itsmMount > section.panel:nth-of-type(3) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/demand/annual @ 1440x900  (landed: #/demand/annual; title: Tổng kết năm — Nhu cầu hạ tầng — Infra Capacity Ops Management)
- Findings: 4
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `div.kpi-strip` — Card inside card (and 4 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#itsmMount > section.panel:nth-of-type(3) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/demand/annual @ 390x844  (landed: #/demand/annual; title: Tổng kết năm — Nhu cầu hạ tầng — Infra Capacity Ops Management)
- Findings: 4
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `div.kpi-strip` — Card inside card (and 4 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#itsmMount > section.panel:nth-of-type(3) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/demand/plan @ 1440x900  (landed: #/demand/plan; title: Nhu cầu năm sau — Nhu cầu hạ tầng — Infra Capacity Ops Management)
- Findings: 6
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `div.kpi-strip` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#itsmMount > section.panel:nth-of-type(3) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `section.panel:nth-of-type(4) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#itsmMount > section.panel:nth-of-type(5) > div.table-scroll:nth-of-type(2)` — Card inside card (and 1 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/demand/plan @ 390x844  (landed: #/demand/plan; title: Nhu cầu năm sau — Nhu cầu hạ tầng — Infra Capacity Ops Management)
- Findings: 6
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `div.kpi-strip` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#itsmMount > section.panel:nth-of-type(3) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `section.panel:nth-of-type(4) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#itsmMount > section.panel:nth-of-type(5) > div.table-scroll:nth-of-type(2)` — Card inside card (and 1 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/demand/provision @ 1440x900  (landed: #/demand/provision; title: Đối soát cấp mới — Nhu cầu hạ tầng — Infra Capacity Ops Management)
- Findings: 33
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `#itsmMount > section.panel > div.panel-head > div:nth-of-type(1) > p.panel-sub` — ~95 chars on 2 of 3 rendered lines (aim for <80)
  - `side-tab` ×1 — `div.kpi-cell.pv-card:nth-of-type(3) > div.kpi-l > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `div.kpi-cell.pv-card:nth-of-type(4) > div.kpi-l > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(2) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(5) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(6) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(7) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(8) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(9) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(10) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(11) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(12) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(13) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(14) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(15) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(16) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(17) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(18) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(19) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(20) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(21) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(22) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(23) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(24) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(25) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(26) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(27) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(28) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr.infra-row:nth-of-type(29) > td:nth-of-type(4) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `em-dash-overuse` ×1 — `body` — 25 em-dashes in body text
  - `nested-cards` ×1 — `div.kpi-strip` — Card inside card (and 1 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/demand/provision @ 390x844  (landed: #/demand/provision; title: Đối soát cấp mới — Nhu cầu hạ tầng — Infra Capacity Ops Management)
- Findings: 6
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `side-tab` ×1 — `div.kpi-cell.pv-card:nth-of-type(3) > div.kpi-l > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `div.kpi-cell.pv-card:nth-of-type(4) > div.kpi-l > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `em-dash-overuse` ×1 — `body` — 25 em-dashes in body text
  - `nested-cards` ×1 — `div.kpi-strip` — Card inside card (and 1 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))
