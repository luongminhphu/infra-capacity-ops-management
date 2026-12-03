# Assessment B — settings

## CLI scan (source)
- Files: sources.js admin.js retention.js spend_admin.js ai.js + frontend/js/settings_page.js (frontend/js/views/)
- `impeccable detect --json` findings: **0** (exit 0).
- Note: CLI on .js view files only sees static markup strings; empty result is not "clean" — detector does not judge layout.

## Summary
- CLI: 0 · Live total (all routes × 2 viewports): 111 · hscroll: no · console errors: no
- Live rules: undersized-ui-text ×52, nested-cards ×22, side-tab ×16, line-length ×9, flat-type-hierarchy ×4, skipped-heading ×4, em-dash-overuse ×2, straggler ×1, edge-flush-cards ×1


## Live scan (CDP, demo server localhost:8765, admin)

### #/settings @ 1440x900  (landed: #/settings; title: Tiêu chí & ngưỡng — Cài đặt — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings @ 390x844  (landed: #/settings; title: Tiêu chí & ngưỡng — Cài đặt — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `straggler` ×1 — `p.criteria-hint` — "giá'." alone on the last of 6 lines (8% of the measure)
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/backup @ 1440x900  (landed: #/settings/backup; title: Ngưỡng backup — Cài đặt — Infra Capacity Ops Management)
- Findings: 4
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `section.table-card:nth-of-type(1) > div.insight-box` — ~175 chars on 2 of 3 rendered lines (aim for <80)
  - `nested-cards` ×1 — `section.table-card:nth-of-type(1) > div.insight-box` — Card inside card
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/backup @ 390x844  (landed: #/settings/backup; title: Ngưỡng backup — Cài đặt — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `section.table-card:nth-of-type(1) > div.insight-box` — Card inside card
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/alerts @ 1440x900  (landed: #/settings/alerts; title: Cảnh báo — Cài đặt — Infra Capacity Ops Management)
- Findings: 15
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(5) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(6) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(16) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(17) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(25) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(34) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(35) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(36) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `flat-type-hierarchy` ×1 — `body` — Role sizes: body 12px, h3 13px, h1 16px (largest adjacent step 1.23:1; target 1.25:1; weight separates heading
  - `skipped-heading` ×1 — `body` — <h1> "Cài đặt" followed by <h3> "Site" (missing h2)
  - `nested-cards` ×1 — `#alertRulesMount > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#ocVc0 > summary.ms-sum` — Card inside card (and 1 more)
  - `nested-cards` ×1 — `#outageConfigMount > div.table-scroll:nth-of-type(3)` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/alerts @ 390x844  (landed: #/settings/alerts; title: Cảnh báo — Cài đặt — Infra Capacity Ops Management)
- Findings: 15
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(5) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(6) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(16) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(17) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(25) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(34) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(35) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `side-tab` ×1 — `li.xc-rule:nth-of-type(36) > span:nth-of-type(2) > span.pill.bad` — span.pill.bad — inset box-shadow 3px stripe (left) — **likely FP (MASTER: pill/nav accent)**
  - `flat-type-hierarchy` ×1 — `body` — Role sizes: body 12px, h3 13px, h1 14px (largest adjacent step 1.08:1; target 1.25:1; weight separates heading
  - `skipped-heading` ×1 — `body` — <h1> "Cài đặt" followed by <h3> "Site" (missing h2)
  - `nested-cards` ×1 — `#alertRulesMount > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#ocVc0 > summary.ms-sum` — Card inside card (and 1 more)
  - `nested-cards` ×1 — `#outageConfigMount > div.table-scroll:nth-of-type(3)` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/spend @ 1440x900  (landed: #/settings/spend; title: Chi phí & nhắc hạn — Cài đặt — Infra Capacity Ops Management)
- Findings: 6
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `#spAdminMount > div.sp-settings-grid > div:nth-of-type(1) > p.panel-sub:nth-of-type(1)` — ~88 chars on 2 of 3 rendered lines (aim for <80)
  - `line-length` ×1 — `#ppAdminMount > div.sp-settings-grid:nth-of-type(1) > div:nth-of-type(2) > p.panel-sub` — ~91 chars on 2 of 3 rendered lines (aim for <80)
  - `flat-type-hierarchy` ×1 — `body` — Role sizes: body 12px, h4 13px, h5 13px, h1 16px (largest adjacent step 1.23:1; target 1.25:1; weight separate
  - `skipped-heading` ×1 — `body` — <h1> "Cài đặt" followed by <h4> "Năm tài chính & mốc nhắc" (missing h2)
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/spend @ 390x844  (landed: #/settings/spend; title: Chi phí & nhắc hạn — Cài đặt — Infra Capacity Ops Management)
- Findings: 5
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `flat-type-hierarchy` ×1 — `body` — Role sizes: body 12px, h4 13px, h5 13px, h1 14px (largest adjacent step 1.08:1; target 1.25:1; weight separate
  - `skipped-heading` ×1 — `body` — <h1> "Cài đặt" followed by <h4> "Năm tài chính & mốc nhắc" (missing h2)
  - `edge-flush-cards` ×1 — `div.sp-span-all > div.table-scroll.table-scroll-flat` — 9 cards flush against the right edge of div.table-scroll.table-scroll-flat at rest (-10px gap, e.g. input)
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/sources @ 1440x900  (landed: #/settings/sources; title: Nguồn dữ liệu — Cài đặt — Infra Capacity Ops Management)
- Findings: 4
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `#sourcesPanel > div.panel-head > div:nth-of-type(1) > p.panel-sub` — ~98 chars on 2 of 3 rendered lines (aim for <80)
  - `line-length` ×1 — `div.panel-head.src-orphans-head > div > p.panel-sub` — ~96 chars on 2 of 3 rendered lines (aim for <80)
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/sources @ 390x844  (landed: #/settings/sources; title: Nguồn dữ liệu — Cài đặt — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/features @ 1440x900  (landed: #/settings/features; title: Tính năng — Cài đặt — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/features @ 390x844  (landed: #/settings/features; title: Tính năng — Cài đặt — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/ai @ 1440x900  (landed: #/settings/ai; title: AI & MCP — Cài đặt — Infra Capacity Ops Management)
- Findings: 7
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `#aiPanel > div.panel-head > div > p.panel-sub` — ~103 chars on 2 of 3 rendered lines (aim for <80)
  - `line-length` ×1 — `#mcpPanel > div.panel-head > div > p.panel-sub` — ~98 chars on 2 of 3 rendered lines (aim for <80)
  - `em-dash-overuse` ×1 — `body` — 19 em-dashes in body text
  - `nested-cards` ×1 — `#aiSettingsMount > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#mcpConfigForm` — Card inside card
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/ai @ 390x844  (landed: #/settings/ai; title: AI & MCP — Cài đặt — Infra Capacity Ops Management)
- Findings: 5
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `em-dash-overuse` ×1 — `body` — 19 em-dashes in body text
  - `nested-cards` ×1 — `#aiSettingsMount > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - `nested-cards` ×1 — `#mcpConfigForm` — Card inside card
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/retention @ 1440x900  (landed: #/settings/retention; title: Lưu trữ dữ liệu — Cài đặt — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/retention @ 390x844  (landed: #/settings/retention; title: Lưu trữ dữ liệu — Cài đặt — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/owners @ 1440x900  (landed: #/settings/owners; title: Gán owner tự động — Cài đặt — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `#ownerSettingsMount > div.table-scroll:nth-of-type(4)` — Card inside card (and 1 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/owners @ 390x844  (landed: #/settings/owners; title: Gán owner tự động — Cài đặt — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `#ownerSettingsMount > div.table-scroll:nth-of-type(4)` — Card inside card (and 1 more) — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/reviews @ 1440x900  (landed: #/settings/reviews; title: Rà soát owner — Cài đặt — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `#reviewSettingsMount > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/reviews @ 390x844  (landed: #/settings/reviews; title: Rà soát owner — Cài đặt — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `#reviewSettingsMount > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/users @ 1440x900  (landed: #/settings/users; title: Người dùng & quyền — Cài đặt — Infra Capacity Ops Management)
- Findings: 4
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `#usersSettingsMount > p.panel-sub` — ~101 chars on 3 of 4 rendered lines (aim for <80)
  - `nested-cards` ×1 — `#usersSettingsMount > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/users @ 390x844  (landed: #/settings/users; title: Người dùng & quyền — Cài đặt — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `#usersSettingsMount > div.table-scroll` — Card inside card — **likely FP (MASTER: table-scroll/kpi-strip in panel)**
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/auth @ 1440x900  (landed: #/settings/auth; title: Đăng nhập & bảo mật — Cài đặt — Infra Capacity Ops Management)
- Findings: 3
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `line-length` ×1 — `#authPanel > div.panel-head > div > p.panel-sub` — ~96 chars on 2 of 3 rendered lines (aim for <80)
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/auth @ 390x844  (landed: #/settings/auth; title: Đăng nhập & bảo mật — Cài đặt — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/brand @ 1440x900  (landed: #/settings/brand; title: Thương hiệu — Cài đặt — Infra Capacity Ops Management)
- Findings: 4
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - `nested-cards` ×1 — `#logoUploadPreview` — Card inside card
  - `nested-cards` ×1 — `#loginLogoPanel > div.logo-slot > div.logo-upload-preview` — Card inside card
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/settings/brand @ 390x844  (landed: #/settings/brand; title: Thương hiệu — Cài đặt — Infra Capacity Ops Management)
- Findings: 4
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - `nested-cards` ×1 — `#logoUploadPreview` — Card inside card
  - `nested-cards` ×1 — `#loginLogoPanel > div.logo-slot > div.logo-upload-preview` — Card inside card
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))
