# NS2-T2: kỳ VAT của Opex + lịch thuế suất — backend
## Mục tiêu
Lưu / đọc nhiều kỳ VAT cho một khoản Opex, tổng khoản = tổng kỳ; lịch thuế suất do admin Chi phí khai; route gợi ý kỳ; gia hạn sinh kỳ theo lịch.
## Bối cảnh cần biết
- Quyết định: D-NS2-1 … D-NS2-9 ở `.vibe/PLAN.md` mục "## NS-2" — đọc kỹ từng dòng. Challenge: `.vibe/CHALLENGES.md` mục NS-2 (F1–F5, Q1–Q4, A2).
- Phép tính thuần ĐÃ CÓ: `backend/app/spend/vat.py` (`vat_of`, `rate_on`, `suggest`, `check`, `totals`, `MAX_PERIODS`) + `tests/test_spend_vat.py`. Dùng nó, không viết lại. Kỳ dạng dict {start, end, net, vat_pct, vat, gross}.
- NS-1 (NCC tuỳ chọn) đã nằm trong code hiện tại.
- Quy tắc CLAUDE.md: 4 (schema: bảng mới qua `create_all`; cột mới trên bảng cũ mới cần `additive` — ở đây chỉ bảng mới), 5, 7 (endpoint chọn đúng quyền — module Chi phí dùng `require_spend("viewer"|"editor"|"admin")`), 11, 12, 13 (route `/api` mới có `summary=` tiếng Việt ≤ 80 ký tự, tag đúng; chạy `python backend/scripts/gen_api_client.py` và giữ file sinh ra).
- Skill: `spend-module` (tiền VND số nguyên, audit, bump_version).
## Phạm vi
- Được sửa: `backend/app/spend/models.py` (2 model mới + đăng ký stored_text nếu cần), `backend/app/spend/service.py`, `backend/app/spend/budget_plan.py` (chỉ dòng committed: thêm `"grossExact": o.amount_gross`),
  `backend/app/routers/spend.py` (Opex CRUD / renew / settings / route mới), `backend/app/config_backup/registry.py` (thêm `opex_periods spend_vat_rates` vào nhóm spend),
  `frontend/js/api_client.js` (chỉ qua gen_api_client), test mới `backend/tests/test_spend_vat_periods.py`.
- KHÔNG sửa: frontend view / CSS / tài liệu (task khác), `vat.py` (báo nếu thấy cần đổi), Capex, importer.
## Yêu cầu chi tiết
1. Model `OpexPeriod` bảng `opex_periods`: id, opex_id FK opex_items ondelete CASCADE index, seq int, start_date, end_date, fiscal_year int, amount_net BigInteger, vat_pct Numeric(5,2), amount_vat BigInteger, amount_gross BigInteger.
   CHECK: end_date >= start_date; amount_net >= 0; amount_vat >= 0 AND amount_vat <= amount_net; amount_gross = amount_net + amount_vat; vat_pct 0..100; fiscal_year 2000..2100. UNIQUE(opex_id, seq).
   Model `SpendVatRate` bảng `spend_vat_rates`: id, from_date Date UNIQUE not null, vat_pct Numeric(5,2) CHECK 0..100, basis String(255) nullable, updated_at, updated_by.
2. service:
   - `vat_calendar(db) -> List[(date, Decimal)]` đọc `spend_vat_rates` theo from_date.
   - parse `periods` của payload (list ≤ MAX_PERIODS; mỗi phần tử startDate, endDate, amountNet, vatPct, amountVat tuỳ chọn — bỏ trống thì `vat.vat_of`) bằng `_date` / `_money` sẵn có; lỗi → `_bad` có field `periods`.
   - Trong `apply_fields` (hoặc hàm riêng gọi từ create / update — chọn chỗ gọn nhất, giữ thứ tự với NS-1):
     * body có `periods` không rỗng → `vat.check(..., item.start_date, item.end_date, cfg.fiscal_start_month)`; lỗi → 400; thay toàn bộ kỳ (xoá + thêm, seq 1..n, fiscal_year = `fiscal.fiscal_year(start, fsm)`); `item.amount_net, item.amount_gross, item.vat_pct = vat.totals(...)`.
     * `periods: []` → xoá kỳ, tiền lấy từ body như cũ.
     * không có khoá `periods`, khoản đang có kỳ → BỎ QUA amountNet / vatPct / amountGross của body (giữ tổng từ kỳ); nếu ngày khoản đổi mà kỳ hiện có không còn qua `vat.check` → 400 "Ngày của khoản không còn khớp các kỳ VAT — sửa kỳ".
   - `serialize`: thêm `periods` [{seq, startDate, endDate, fiscalYear, amountNet, vatPct (float), amountVat, amountGross}] (rỗng nếu không có) và `periodsMismatch` (có kỳ mà tổng ≠ tổng khoản). Danh sách Opex: tải kỳ theo lô một truy vấn (không N+1) — xem cách `serialize` được gọi ở routers/spend.py; chỉ cần ở chi tiết thì chỉ trả ở chi tiết, ghi rõ lựa chọn.
   - `snapshot` (audit) thêm danh sách kỳ rút gọn (start, end, net, vat_pct, vat).
   - `renew`: khoản gốc có kỳ → payload kế nhiệm có `periods` = `vat.suggest(start, end, net mới (body amountNet nếu có, ngược lại net gốc), fsm, calendar, default = vat_pct kỳ cuối của khoản gốc)`, bỏ `vatPct` / `amountGross` kế thừa. Khoản gốc không kỳ: như cũ.
   - `delete_opex_children` xoá thêm `OpexPeriod`.
3. Router `routers/spend.py`:
   - `POST /api/spend/opex/periods/suggest` (viewer, summary "Gợi ý kỳ VAT của khoản Opex"): body startDate, endDate, amountNet, vatPct (mặc định); ngày 2000–2100; trả `{"periods": [...]}` dạng như serialize; ValueError của vat.suggest → 400.
   - Lịch thuế suất: `GET /api/spend/vat-rates` (viewer), `PUT /api/spend/vat-rates` (admin Chi phí): body `{"rates": [{fromDate, vatPct, basis}]}` thay cả bảng, ≤ 50 dòng, ngày không trùng, audit before/after. Tên hàm theo quy tắc 13.
4. `budget_plan.suggest` dòng committed: thêm `"grossExact": o.amount_gross` (test: khoản PureStorage có 2 kỳ → dòng committed amount_gross = 1_395_096_220).
5. Test `test_spend_vat_periods.py` (số cụ thể, dùng fixture của `test_spend_opex.py`):
   - tạo khoản 03/09/2026–02/09/2027 với 2 kỳ số NCC → amountNet 1_275_960_000, amountGross 1_395_096_220, periods[1].fiscalYear 2027.
   - PUT không `periods` nhưng có amountNet / vatPct cũ khác → tổng giữ nguyên; PUT `periods: []` → hết kỳ.
   - PUT đổi endDate làm kỳ hở → 400; kỳ vắt năm → 400; amountVat > amountNet → 400.
   - suggest route trả 419_493_699 / 856_466_301 với lịch 8 % (từ 01/07/2025) / 10 % (từ 01/01/2027) đã PUT qua vat-rates.
   - vat-rates: editor PUT → 403; admin PUT 6 mốc có basis dài 200 ký tự → OK, GET trả đủ.
   - gia hạn khoản có kỳ, lịch rỗng → kỳ mới thuế suất = kỳ cuối (10), không phải 9,34; có lịch → theo lịch.
   - xoá khoản → không còn dòng opex_periods.
   - dòng committed kế hoạch = 1_395_096_220.
## Tiêu chí hoàn thành
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests/test_spend_vat.py tests/test_spend_vat_periods.py -q` pass
- [ ] `/home/user/venv/bin/python -m pytest tests -q -k "spend or budget or api_catalog or frontend_api or config_backup or owner_access"` pass
- [ ] pyflakes file .py đã sửa sạch; `python backend/scripts/gen_api_client.py` đã chạy (dùng venv python).
## Ghi chú / bẫy
- Không commit. Không chạy toàn bộ suite (Opus chạy). Báo cáo kèm output lệnh.
- Tiền là int; Decimal cho %; không float trong phép tính.
- `test_every_table_classified_once` (config_backup) sẽ fail nếu quên registry.
