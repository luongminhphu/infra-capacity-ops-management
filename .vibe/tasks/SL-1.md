# SL-1: Backend — thực hiện ngân sách (lịch thanh toán / đã trả) theo khoản Opex / dự án Capex
## Mục tiêu
Một helper `backend/app/spend/execution.py` dùng chung cho 4 API, có test số liệu cụ thể.
## Bối cảnh
- PLAN: .vibe/PLAN-spend-link.md; quyết định đã chốt ở .vibe/CHALLENGES-spend-link.md (C-69..C-75) — ĐỌC TRƯỚC, chúng thay D1/D2/D4/D6 của PLAN.
- Quy tắc CLAUDE.md: 8, 11, 12 (helper có sẵn: shared/levels.py, không N+1), tiền VND số nguyên. Skill: spend-module.
## Phạm vi
- Được sửa: backend/app/spend/execution.py (mới), backend/app/routers/spend.py (_detail Opex), backend/app/routers/spend_capex.py (_detail), backend/app/routers/spend_contracts.py (_summary/_links/list), backend/app/routers/spend_reports.py (budget_json), backend/app/routers/spend_payments.py (contract_value gọi helper), backend/app/spend/renovation.py (it_money: truy vấn paid gọi helper), backend/tests/test_spend_execution.py (mới).
- KHÔNG sửa: models.py / database.py (không đổi schema), spend/report.py build_budget_report (PDF/Excel giữ nguyên), frontend.
## Yêu cầu
1. `execution.py`:
   - `budgets(db, opex_ids, capex_ids) -> {("opex", id): int, ("capex", id): int}`: Opex = amount_gross; Capex = Σ CapexItem.amount_gross của dự án (một GROUP BY). Thay thân `spend_payments.contract_value` bằng lời gọi helper này (giữ chữ ký & kết quả).
   - `by_line(db, opex_ids, capex_ids) -> {(kind, id): {"budget", "scheduled", "paid", "contracts", "signed", "noSchedule", "level", "note"}}`: scheduled = Σ ContractPayment.amount mọi hợp đồng của khoản; paid = Σ COALESCE(paid_amount, amount) đợt status paid; contracts = số HĐ; signed = số HĐ status signed; noSchedule = số HĐ không có đợt nào. Gom bằng GROUP BY — số truy vấn cố định, không phụ thuộc số khoản. Khoản không có HĐ vẫn có mục (contracts 0).
   - `level(budget, scheduled, paid, contracts, no_schedule) -> (level, note)` thuần, theo thứ tự: paid > budget → ("bad", "Đã trả vượt ngân sách"); scheduled > budget → ("warn", "Lịch thanh toán vượt ngân sách"); contracts == 0 → ("na", "Chưa có hợp đồng"); budget == 0 → ("na", "Chưa có ngân sách"); contracts == no_schedule và paid == 0 → ("na", "Chưa khai đợt thanh toán"); còn lại ("ok", None). Chuỗi mức khớp shared/levels.LEVEL_RANK (+ "na").
   - `by_contract(db, contract_ids) -> {id: {"scheduled", "paid", "payments"}}` một GROUP BY.
   - `totals(entries)` cộng budget/scheduled/paid/contracts/signed/noSchedule + level tổng bằng `level()`.
2. Opex `_detail` (routers/spend.py): `out["execution"] = by_line(...)[("opex", id)]`; mỗi mục `out["contracts"]` thêm `statusLabel` (contracts.STATUS_LABELS), `scheduled`, `paid` (từ by_contract).
3. Capex `_detail` (routers/spend_capex.py): thêm `execution` và `contracts` (cùng dạng Opex, hợp đồng có capex_project_id = dự án).
4. Danh sách hợp đồng (routers/spend_contracts.py): mỗi dòng thêm `scheduled`, `paid` (của hợp đồng) và `linkBudget` (ngân sách khoản gắn) — helper chạy trên id của trang hiện tại, số truy vấn cố định.
5. `budget_json` (routers/spend_reports.py): sau `_build`, gom tập id Opex / dự án Capex có trong các dòng (dòng có `kind` + `code`; tra id theo code bằng một truy vấn mỗi loại) — KHÔNG sửa build_budget_report để PDF/Excel không tính thêm. `out["execution"] = {"totals": totals(...), "byYear": [{fiscalYear, budget, scheduled, paid}]}`; budget = ngân sách ĐẦY ĐỦ của tập khoản (budgetBase), năm = fiscal_year của khoản. Dự án Capex nhiều dòng chỉ tính một lần.
6. `renovation.it_money`: truy vấn paid theo capex (dòng ~510) dùng by_line (giữ kết quả).
## Tiêu chí hoàn thành
- [ ] tests/test_spend_execution.py: (a) level() đủ 6 nhánh với số cụ thể; (b) Opex ngân sách 100.000.000 (gross), HĐ1 đợt 40.000.000 đã trả (paid_amount 39.000.000) + đợt 60.000.000 pending, HĐ2 không đợt → scheduled 100.000.000, paid 39.000.000, contracts 2, noSchedule 1, level ok; (c) Capex 2 hạng mục gross 9.000.000.000 + 1.000.000.000, đã trả 6.000.000.000; budget_json lọc theo loại của hạng mục 1 tỷ → execution.totals.budget = 10.000.000.000 (không nhân đôi, không 1 tỷ), paid 6.000.000.000, level ok; (d) GET /api/spend/opex/{code}, /api/spend/capex/{code}, /api/spend/contracts trả đúng trường mới. Tạo dữ liệu qua API như các test spend sẵn có (tests/test_doc_bundles_api.py::_contract_payment, test về payments).
- [ ] `cd backend && timeout 1500 python -m pytest tests -q -m "not slow" -p no:warnings` pass; `python -m pyflakes` các file đã sửa sạch.
## Bẫy
- Contract tạo qua POST /api/spend/contracts {title, opexCode|capexCode}; đợt qua POST /api/spend/contracts/{code}/payments; đánh dấu đã trả: xem route trong routers/spend_payments.py. Ký (signed) cần final + file ký — trong test có thể không kiểm `signed`, hoặc đặt bằng DB giữ đúng CHECK.
- Không đổi kết quả hiện có của contract_value / it_money.
- Không commit; Opus commit.
