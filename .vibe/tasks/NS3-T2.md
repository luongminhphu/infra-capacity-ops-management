# NS3-T2: Báo cáo ngân sách + execution theo phần năm tài chính
## Mục tiêu
Báo cáo ngân sách (`spend/report.py::_rows` / `build_budget_report`) tính Opex theo phần rơi vào từng năm tài chính (một dòng mỗi
(khoản, năm)), và `execution.for_report` không vỡ khi một khoản có hai dòng.
## Bối cảnh cần biết
- PLAN.md mục "## NS-3": D-NS3-2, D-NS3-3, D-NS3-4. CHALLENGES NS-3 F4, F6, N4.
- `backend/app/spend/alloc.py` đã có (đọc kỹ): `year_amounts(db, years, statuses, fsm, query=None)` → [(item, {fy: (net, gross)})] gồm MỌI
  năm của khoản; `shares(...)`, `item_shares(item, periods, fsm)`. Chia tiền: `shared/money.split`.
- Quy tắc CLAUDE.md: 5 (tiếng Việt UI), 8 (không N+1, lọc trong SQL), 10 (báo cáo dùng chung một nguồn số web / PDF / Excel), 11 (test số cụ thể), 12.
- Skill: `spend-module`.
## Phạm vi
- Được sửa: `backend/app/spend/report.py`, `backend/app/spend/execution.py`, `backend/app/report_spend.py`, `backend/app/excel_spend.py`,
  `frontend/js/views/spend_report.js`, test mới `backend/tests/test_spend_report_alloc.py` (và sửa test báo cáo cũ nếu số đổi do chia theo ngày — ghi rõ vì sao).
- KHÔNG sửa: `spend/budget_plan.py` (task khác đang sửa song song), `alloc.py` (báo Opus nếu cần), routers, models.
## Yêu cầu chi tiết
1. `_rows` khi `f["fiscalYears"]` không None: Opex lấy bằng `alloc.year_amounts(db, fiscalYears, opexStatuses, fsm, query=<query có các bộ lọc
   category / vendor / costCenter / expiry như cũ>)`; mỗi năm trong bộ lọc mà khoản có phần → một dòng: `fiscalYear` = năm đó, `amountNet` /
   `amountGross` = phần năm, thêm `itemGross` (cả khoản) và `split` (bool: khoản có > 1 năm). Bộ lọc `amountMin/Max` so với `itemGross`.
   Khi `fiscalYears` None (danh sách sắp hết hạn) giữ như cũ: cả khoản, một dòng, `itemGross` = `amountGross`, `split` False.
   Cần `fiscal_start_month`: thêm tham số cfg / fsm cho `_rows` (gọi từ `build_budget_report` đã có cfg). Capex giữ nguyên (thêm `itemGross` = amountGross, `split` False).
2. Đếm "khoản" theo mã khác nhau: `fromCapex.count`, mọi số "N khoản" khác trong build (vd planned next / `planned_next`) — tìm trong report.py.
   `totals.count` / byCategory.count / topVendors.count ghi "dòng" thì giữ.
3. `execution.for_report`: gộp theo (kind, code) một lần. `byYear.scheduled / paid`: khoản chỉ có một dòng như cũ; khoản chia năm → phân
   scheduled / paid của khoản theo tỷ lệ phần gross của MỌI năm của khoản (`money.split`), rồi chỉ giữ các năm có trong rows. Để có tỷ lệ của
   mọi năm, rows của Opex mang thêm `yearShares` ({fy: gross} — từ `year_amounts`) hoặc cách tương đương không truy vấn lại. `totals` như cũ (cả khoản).
   `budget` của byYear = tổng `amountGross` các dòng năm đó (phần năm) — kiểm chỗ dùng `byYear` ở report.py (khoảng dòng 330–337) cho khớp.
4. Chú thích ở trang / PDF / Excel nói "theo năm của khoản, không theo ngày trả" (tìm chuỗi tương tự trong spend_report.js, report_spend.py,
   excel_spend.py) → đổi thành "phân theo phần năm của khoản". Dòng / cột tiền Opex chia năm ghi "phần năm" (vd tag nhỏ cạnh mã ở bảng chi tiết
   web, cột Excel "Cả khoản (đ)" = itemGross). Giữ escape (`esc()`), số vi-VN qua helper sẵn có.
5. Test `test_spend_report_alloc.py` (API hoặc gọi `build_budget_report` với DB test, xem cách test_spend_report*.py dựng dữ liệu):
   - khoản PureStorage có 2 kỳ (dùng payload kỳ như `tests/test_spend_vat_periods.py` P1/P2) + lọc FY 2026, 2027 → 2 dòng 456.828.120 / 938.268.100,
     byYear opex 2026 / 2027 đúng, `fromCapex`/đếm khoản không đếm đôi.
   - khoản không kỳ 01/07/2026–30/06/2027 net 100.000.000 VAT 10 → 55.452.055 / 54.547.945 (số trong tests/test_spend_alloc.py).
   - bộ lọc amountMin 1.000.000.000 giữ cả hai dòng PureStorage (so với cả khoản).
   - execution byYear: một đợt thanh toán đã trả của PureStorage phân theo tỷ lệ 2 năm, Σ byYear.paid = paid của khoản.
## Tiêu chí hoàn thành
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests -q -p no:cacheprovider -k "spend_report or report_center or spend_alloc or execution"` pass
- [ ] `/home/user/venv/bin/python -m pyflakes` các file .py đã sửa sạch; `node --check frontend/js/views/spend_report.js`
## Ghi chú / bẫy
- Đừng gọi alloc hai lần cho cùng bộ lọc; `_rows` thứ hai (hết hạn) không cần alloc.
- Python venv: `/home/user/venv/bin/python`. Không chạy cả bộ test (16 phút) — Opus chạy.
