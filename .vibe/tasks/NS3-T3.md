# NS3-T3: Kế hoạch năm sau theo kỳ dịch vụ (baseline, committed, renewal, refresh, actuals)
## Mục tiêu
`spend/budget_plan.py` tính Opex của năm Y theo phần rơi vào Y: baseline, dòng committed, dòng renewal (chỉ phần kỳ dự kiến rơi vào Y,
thuế suất theo lịch), refresh không còn hoán đổi, actuals theo phần năm.
## Bối cảnh cần biết
- PLAN.md mục "## NS-3": D-NS3-5, D-NS3-6 (đọc hết). CHALLENGES NS-3 F1, F2, F3, N1, N2, N3, N5, N6.
- `backend/app/spend/alloc.py` (đọc kỹ): `year_amounts(db, years, statuses, fsm)` → [(item, {fy: (net, gross)})], `shares(...)`, `pinned`.
  `spend/vat.py`: `rate_on(calendar, d, default)`; `service.vat_calendar(db)`. `shared/money.split`. `budget_plan._next_term`, `renewal_starts`.
- Quy tắc CLAUDE.md: 11 (test số cụ thể cho budget_plan), 12, 8. Skill: `spend-module`.
## Phạm vi
- Được sửa: `backend/app/spend/budget_plan.py`, `backend/tests/test_spend_budget_plan.py` (+ file test mới `test_spend_plan_alloc.py`).
- KHÔNG sửa: report.py / execution.py (task khác song song), alloc.py, models, routers, frontend.
## Yêu cầu chi tiết
1. `baseline(db, year)` Opex = Σ phần năm `year` của `year_amounts(db, [year], OPEX_SPENT, fsm)` (cần cfg / fsm: thêm tham số, sửa nơi gọi
   trong budget_plan.py). by category theo phần năm.
2. `suggest(db, year, cfg)` Opex:
   - committed: mọi khoản `OPEX_SPENT` có phần năm `year` (> 0 hoặc khoản 0 đ có khoá năm) → dòng `source="committed"`, `sourceId` = id,
     `startDate` = max(start, đầu năm), `baseNet` = net phần năm, `grossExact` = gross phần năm, `vatPct` = thuế suất hiệu dụng của phần năm
     (gross/net − 1, 2 số lẻ; net 0 → vat_pct của khoản), `detail` thêm "phần năm" khi khoản có > 1 năm.
   - renewal: CHỈ khoản planned / active, bỏ `billing_cycle == "one_time"`. Các kỳ dự kiến tiếp sau `end_date` (dùng `_next_term` như
     `renewal_starts`, nhưng lấy các kỳ CHỒNG LẤN [ys, ye], không chỉ kỳ bắt đầu trong năm); mỗi kỳ: net kỳ = `amount_net` của khoản, phần
     trong Y chia theo ngày (`money.split` trên [ngày trong Y, ngày ngoài Y]); `baseNet` = Σ phần; `terms` = số kỳ chồng lấn; `startDate` =
     max(đầu kỳ đầu, ys); `vatPct` = `vat.rate_on(calendar, startDate, default)` với default = thuế suất kỳ cuối nếu khoản có kỳ VAT, ngược lại
     `vat_pct` của khoản (shortcut: lịch đổi giữa phần năm không tách — ghi comment `shortcut:`). Không có phần nào → không có dòng.
     `detail` như cũ + "phần năm" khi có kỳ vắt năm.
   - Một khoản có thể có cả committed và renewal.
3. `refresh`: bỏ đoạn hoán đổi renewal ↔ committed (xoá `other` cùng source_id). Dòng `amount_mode == "manual"` mà `base_net` đổi sau
   `_apply_suggestion` → `stale = True` + detail thêm "cơ sở đổi theo kỳ dịch vụ — xem lại số" (đừng để `_apply_suggestion` ghi đè stale về False sau đó).
4. `actuals(db, plan, lines)`: dùng `year_amounts(db, [y], OPEX_SPENT, fsm)` cho `opex_y` (phần năm thay `amount_gross`); renewal theo chuỗi
   = Σ phần năm các khoản kế nhiệm + phần năm của chính khoản nguồn nếu kế hoạch KHÔNG có dòng committed cùng `source_id` (N3); committed = phần năm;
   dòng Áp dụng (APPLIED_SOURCES) giữ cả khoản (`amount_gross`) như cũ; ngoài kế hoạch = phần năm. Capex giữ nguyên.
5. Test (số cụ thể, FY bắt đầu tháng 1):
   - khoản yearly active 01/07/2026–30/06/2027 net 100.000.000 VAT 10 (không kỳ): kế hoạch 2027 có committed 54.547.945 (gross) + renewal
     phần 01/07/2027–31/12/2027 của kỳ 01/07/2027–30/06/2028 (tính số theo `money.split` trên số ngày, ghi số cụ thể vào test) — tổng ≈ 1,0
     năm, không 1,5; refresh hai lần liên tiếp không đổi số dòng / tổng.
   - chuỗi 2 bậc: A renewed → B active: không dự phóng renewal từ A; committed của A chỉ khi A có phần năm.
   - khoản quarterly (01/10/2026–31/12/2026): renewal 2027 = 4 kỳ, terms = 4.
   - lịch VAT 8 % → 10 % từ 01/01/2027: renewal 2027 dùng 10 %.
   - dòng manual đổi cơ sở → stale.
   - actuals: kế hoạch chỉ có renewal(A) (không committed) → dòng renewal nhận cả phần năm của A + của B.
   - sửa test cũ nếu số đổi do quy tắc mới, ghi lý do trong comment.
## Tiêu chí hoàn thành
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests -q -p no:cacheprovider -k "budget_plan or plan_alloc or spend_plan or annual or lifecycle or warranty"` pass
- [ ] pyflakes các file đã sửa sạch
## Ghi chú / bẫy
- `refresh` hiện xử lý "renewed early" bằng hoán đổi — sau thay đổi, dòng renewal của A biến mất tự nhiên khi A thành renewed.
- `_apply_suggestion` đặt `line.stale = False`: đặt stale sau khi gọi nó.
- Không chạy cả bộ test (Opus chạy). venv `/home/user/venv/bin/python`.
