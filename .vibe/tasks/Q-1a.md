# Q-1a: Phép tính Tài chính dùng chung + test số
## Mục tiêu
Gộp các đoạn trùng mà /simplify PR #302 nêu, hành vi và số liệu API giữ nguyên, có test số.
## Bối cảnh cần biết
- PLAN.md D1 (không xoá / đổi tên trường API: `capexPlanned`, `byCategory` của summary GIỮ), D8.
- Quy tắc CLAUDE.md 4, 11 (test số liệu cụ thể — `spend/budget_plan` là logic tính toán), 12.
- Skill: `spend-module`.
## Phạm vi
- Được sửa: `backend/app/spend/fiscal.py`, `spend/execution.py`, `spend/report.py`, `spend/budget_plan.py`, `spend/payments.py`, `routers/spend_contracts.py` (chỉ chỗ dùng budget key), `backend/app/excel_budget_plan.py`, `backend/app/dc_assets.py`, `frontend/js/views/spend_plan.js` (chỉ thay câu so sánh tự dựng bằng `deltaText`), test mới / sửa trong `backend/tests/`.
- KHÔNG sửa: `spend/service.py`, `spend/capex.py`, `routers/spend.py`, `routers/spend_capex.py`, `spend/importer.py`, `frontend/js/views/spend.js`, `spend_report.js`, `ui.js` (task khác đang sửa).
## Yêu cầu chi tiết
1. Trục tháng / quý (D8): `execution.cashflow` (~105-135) và `report._expiry_matrix` (~204-230) cùng ánh xạ tháng → (key, label) (tháng: `f"{m:%Y-%m}"` / `f"T{m.month}/{m.year}"`; quý: `fiscal_quarter`). Thêm một helper trong `fiscal.py` chỉ làm phép ánh xạ (tháng, tháng bắt đầu năm TC, theo quý?) → (key, label, quarterKey) và một helper dãy tháng liên tục. Ngưỡng chuyển quý, cột "Quá hạn" / "Sau", trần cột giữ ở nơi gọi. Test: output `cashflow` và `expiryMatrix` trên dữ liệu test hiện có KHÔNG đổi (các test `tests/test_spend_overview_charts.py` phải pass nguyên).
2. `budget_plan.summary` thêm `deltaText` (chuỗi so sánh Opex / Capex kiểu vi-VN như `report._compare` → `deltaText`, khi kế hoạch không có Capex thì nói rõ "chưa có Capex trong kế hoạch (FY …)" như Excel hiện tại). Đưa `_vn_pct` (report.py:~179) và `_pct` / `_pct_change` trùng nhau về một chỗ dùng chung trong gói `spend` (vd `spend/service.py` KHÔNG được — chọn `spend/fiscal.py` hoặc module nhỏ có sẵn phù hợp; không tạo file "utils" mới nếu đặt được vào file có sẵn). `excel_budget_plan.py` đọc `deltaText` thay vì tự dựng chuỗi; `spend_plan.js` (~116-117, ~147) đọc `deltaText` nếu có, giữ fallback cũ khi thiếu (pod cũ, D1). Test số: một kế hoạch có Capex, một không có → chuỗi đúng vi-VN (`+10,0%`).
3. `payments.budget_key(c)`: key dòng ngân sách của hợp đồng (`("opex", c.opex_id)` hoặc `("capex", c.capex_project_id)`) đang dựng ở `payments.py` (~73, ~87) và `routers/spend_contracts.py` (~154, lambda `key`) → một hàm; `schedule_overs` dùng `contract_value_info(...)[0]` thay vì chép luật giá trị nếu tương đương (đọc kỹ, giữ đúng kết quả).
4. `dc_assets._add_months` → dùng `fiscal.add_months` (xác nhận cùng hành vi ngày cuối tháng / năm nhuận; nếu khác thì giữ và ghi lý do).
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `cd backend && python -m pytest -q -k "spend or budget or dc_asset or overview"` pass
- [ ] test mới cho deltaText + helper trục
- [ ] `python -m pyflakes` các file .py đã sửa; `node --check frontend/js/views/spend_plan.js`
## Ghi chú
- Không commit. Không in biến môi trường hay bí mật.
