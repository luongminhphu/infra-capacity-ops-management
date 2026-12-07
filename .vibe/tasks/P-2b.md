# P-2b: Tổng quan ngân sách "So với năm nay" so cùng loại (H2)
## Mục tiêu
Câu đầu trang, thẻ KPI, PDF, Excel và bản tin AI của Tổng quan ngân sách so FY sau với FY này **Opex với Opex, Capex với Capex**, giống cách P-2 đã làm cho Ngân sách năm sau (commit `4f0aff0`, `spend/budget_plan.py::summary`). Không còn "-100%" khi FY sau chưa có Capex.
## Bối cảnh cần biết
- PLAN.md D3 (logic tiền → test số liệu cụ thể, quy tắc 11). Xem `git show 4f0aff0` để dùng cùng cách diễn đạt.
- `backend/app/spend/report.py` ~dòng 209–275: `compare` (`deltaPct` theo tổng) và `headline`.
- Nơi đọc: `report_spend.py:51-68`, `excel_spend.py:50-53`, `ai_tasks.py:123-125`, `frontend/js/views/spend_report.js:~204-223`.
- Quy tắc CLAUDE.md 5, 10 (số liệu giống nhau ở mọi nơi xuất), 11, 12. Skill `spend-module`, `pdf-report`, `hsc-design-system`.
## Phạm vi
- Được sửa: `backend/app/spend/report.py`, `report_spend.py`, `excel_spend.py`, `ai_tasks.py` (chỉ dữ kiện `compare`), `frontend/js/views/spend_report.js`, test trong `backend/tests/` (file test báo cáo chi phí có sẵn hoặc file mới `test_spend_report_compare.py`).
- KHÔNG sửa: `ui.js`, `api.js`, `spend.js`, `spend_capex.js`, `spend_contract.js`, `spend_payment.js`, `main.py`, routers (task khác đang sửa).
## Yêu cầu chi tiết
1. `compare` thêm `deltaOpexPct` (Opex FY sau so Opex FY này) và `deltaCapexPct` — chỉ tính khi Capex FY sau > 0, ngược lại None. Giữ `deltaPct` (bản cũ còn đọc trong lúc rollout).
2. `headline` khi có cả hai năm: "Ngân sách FY N+1: <Opex> Opex (<±x,x>% so với FY N); <Capex> Capex (<±y,y>%)." hoặc "…; chưa có Capex (FY N: <số>)." — số tiền qua `service.money_vn`, phần trăm dấu phẩy thập phân. Ca "chưa có gì cho FY N+1" giữ nguyên.
3. Thẻ "So với năm nay" ở web / PDF / Excel ghi "Opex ±x,x%" và "· Capex ±y,y%" hoặc "· chưa có Capex"; tô `warn` theo Opex > 10% như cũ. Bản tin AI nhận `chenh_opex_pct`, `chenh_capex_pct` (giữ `chenh_pct`).
4. Test số liệu cụ thể (DB SQLite như các test spend khác): (a) FY này Opex 1.000.000.000 + Capex 500.000.000, FY sau Opex 1.100.000.000 + Capex 0 → `deltaOpexPct == 10.0`, `deltaCapexPct is None`, headline chứa "chưa có Capex"; (b) FY sau Capex 250.000.000 → `deltaCapexPct == -50.0`; (c) PDF và Excel build không lỗi và chứa chuỗi "Opex +10,0%" (PDF đọc bằng pdfplumber nếu test báo cáo hiện có làm vậy, không thì chỉ Excel + headline).
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `cd backend && python -m pytest tests -q -k "spend_report or report_center or spend and compare or ai_tasks"` pass + test mới
- [ ] `python -m pyflakes` mọi .py sửa; `node --check frontend/js/views/spend_report.js`
- [ ] Demo cổng 8831 (`.claude/skills/web-layout/scripts/run_demo.sh`, seed `seed_spend.py --url`; mật khẩu đọc từ file trong script, KHÔNG in ra): `#/budget` câu đầu trang và thẻ đúng dạng mới, không còn "-100%"; ảnh 1440 + 390 trong scratchpad.
- [ ] Báo cáo: file sửa, output lệnh, câu đầu trang thật đọc được.
## Ghi chú / bẫy đã biết
- Opex của FY sau thường mới là dự kiến; không đổi tập trạng thái đang được tính.
- Hook Impeccable chạy sau mỗi lần sửa file giao diện.
