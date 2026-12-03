# Assessment B — contracts

## CLI scan (source)
- Files: spend_contract.js spend_payment.js payments.js (frontend/js/views/)
- `impeccable detect --json` findings: **0** (exit 0).
- Note: CLI on .js view files only sees static markup strings; empty result is not "clean" — detector does not judge layout.

## Summary
- CLI: 0 · Live total (all routes × 2 viewports): 8 · hscroll: no · console errors: no
- Live rules: undersized-ui-text ×8


## Live scan (CDP, demo server localhost:8765, admin)

### #/contracts @ 1440x900  (landed: #/contracts; title: Hợp đồng — Hợp đồng & thanh toán — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/contracts @ 390x844  (landed: #/contracts; title: Hợp đồng — Hợp đồng & thanh toán — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/contracts/payments @ 1440x900  (landed: #/contracts/payments; title: Đợt thanh toán — Hợp đồng & thanh toán — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 1440 / clientWidth 1440)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))

### #/contracts/payments @ 390x844  (landed: #/contracts/payments; title: Đợt thanh toán — Hợp đồng & thanh toán — Infra Capacity Ops Management)
- Findings: 2
- hscroll: false (scrollWidth 390 / clientWidth 390)
- Console/page errors: none
  - App-shell findings (same on every route): `undersized-ui-text` ×1 `a.rail-item:nth-of-type(1) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor)); `undersized-ui-text` ×1 `a.rail-item:nth-of-type(2) > span.nav-count.rail-count` (10px functional text "99+" (below 11px floor))
