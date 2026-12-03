# Assessment B — security

## CLI scan (source)
- Files: frontend/js/views/config_audit.js, lifecycle.js (frontend/js/views/)
- `impeccable detect --json` findings: **0** (exit 0).
- Note: CLI on .js view files only sees static markup strings; empty result is not "clean" — detector does not judge layout.

## Summary
- CLI: 0 · Live total (all routes × 2 viewports): 79 · hscroll: no · console errors: no
- Live rules: side-tab ×54, nested-cards ×14, undersized-ui-text ×8, line-length ×3


## Live scan (CDP, demo server localhost:8765, admin)

### #/security @ 1440x900  (landed: #/security; title: Lệch cấu hình — Cấu hình & bản vá — Infra Capacity Ops Management)
- Findings: 15
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `side-tab` ×1 — `div.verdict-meta > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `line-length` ×1 — `#configMount > section.panel > div.panel-head > div:nth-of-type(1) > p.panel-sub` — ~95 chars on 2 of 3 rendered lines (aim for <80)
  - `side-tab` ×1 — `div.kpi-cell.is-bad` — div.kpi-cell.is-bad — inset box-shadow 3px stripe on a row or cell (left edge)
  - `side-tab` ×1 — `div.kpi-st > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(1) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(2) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(3) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(4) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(5) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(6) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(7) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(8) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `nested-cards` ×1 — `div.kpi-strip` — Card inside card (and 1 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item.active > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/security @ 390x844  (landed: #/security; title: Lệch cấu hình — Cấu hình & bản vá — Infra Capacity Ops Management)
- Findings: 14
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `side-tab` ×1 — `div.verdict-meta > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `div.kpi-cell.is-bad` — div.kpi-cell.is-bad — inset box-shadow 3px stripe on a row or cell (left edge)
  - `side-tab` ×1 — `div.kpi-st > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(1) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(2) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(3) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(4) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(5) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(6) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(7) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(8) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `nested-cards` ×1 — `div.kpi-strip` — Card inside card (and 1 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item.active > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/security/lifecycle @ 1440x900  (landed: #/security/lifecycle; title: Vòng đời & bản vá — Cấu hình & bản vá — Infra Capacity Ops Management)
- Findings: 26
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `#lifecycleMount > section.panel:nth-of-type(2) > div.panel-head > div:nth-of-type(1) > p.panel-sub` — ~95 chars on 2 of 3 rendered lines (aim for <80)
  - `line-length` ×1 — `section.panel:nth-of-type(4) > p.panel-sub` — ~94 chars on 2 of 2 rendered lines (aim for <80)
  - `side-tab` ×1 — `tr:nth-of-type(29) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(30) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(31) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(32) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(33) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(34) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(35) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(36) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(37) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(38) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(39) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(40) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(3) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(4) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(5) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(6) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `nested-cards` ×1 — `div.kpi-strip` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#lifecycleMount > section.panel:nth-of-type(3) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `section.panel:nth-of-type(4) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#lifecycleMount > section.panel:nth-of-type(5) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `section.panel:nth-of-type(1) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `section.panel:nth-of-type(2) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item.active > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/security/lifecycle @ 390x844  (landed: #/security/lifecycle; title: Vòng đời & bản vá — Cấu hình & bản vá — Infra Capacity Ops Management)
- Findings: 24
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `side-tab` ×1 — `tr:nth-of-type(29) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(30) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(31) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(32) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(33) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(34) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(35) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(36) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(37) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(38) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(39) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(40) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(3) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(4) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(5) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `tr:nth-of-type(6) > td:nth-of-type(1) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `nested-cards` ×1 — `div.kpi-strip` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#lifecycleMount > section.panel:nth-of-type(3) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `section.panel:nth-of-type(4) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#lifecycleMount > section.panel:nth-of-type(5) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `section.panel:nth-of-type(1) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `section.panel:nth-of-type(2) > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item.active > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))
