# NS3-T4: Nhãn, tờ trình VAT nhiều thuế suất, ô FY ở form, test sao lưu, tài liệu
## Mục tiêu
Hoàn tất phần hiển thị / tài liệu của NS-3 (D-NS3-1 phần form, D-NS3-6 ghi chú trang, D-NS3-7, D-NS3-8).
## Bối cảnh cần biết
- PLAN.md mục "## NS-3" (D-NS3-1, D-NS3-6, D-NS3-7, D-NS3-8), CHALLENGES NS-3 F2, F5.
- Backend NS-3 đã xong ở `spend/alloc.py`, `spend/report.py`, `spend/budget_plan.py` (không sửa logic tính ở các file này).
- Quy tắc CLAUDE.md: 5 (UI tiếng Việt có dấu, ngắn), 6 (MASTER §6, `uiNote`), 7 (escape), 11, 12, 13 (frontend chỉ qua `api.*`).
- Skill: `spend-module`, `web-layout`.
## Phạm vi
- Được sửa: `backend/app/routers/spend_proposals.py`, `frontend/js/views/spend_plan.js`, `frontend/js/views/spend.js` (chỉ form Opex, ô FY),
  `backend/app/excel_budget_plan.py` (chỉ thêm ghi chú), test mới `backend/tests/test_spend_ns3_misc.py`, `docs/huong-dan-chi-tiet.md`.
- KHÔNG sửa: alloc.py, report.py, execution.py, budget_plan.py, models, các test khác.
## Yêu cầu chi tiết
1. Tờ trình (`spend_proposals.py`, payload `khoan_opex` ~dòng 442): thêm `vat_text` cho mỗi khoản: khoản có kỳ VAT → các thuế suất khác nhau
   theo thứ tự kỳ, dạng "8 % · 10 %" (số vi-VN, bỏ ",00": 8 → "8", 8,5 → "8,5"); không kỳ → "10 %" từ `vat_pct`. Nạp kỳ của mọi khoản một truy
   vấn (`OpexPeriod.opex_id.in_(...)`). Giữ `vat_pct` cũ (mẫu tờ trình của người dùng có thể đang dùng). Nếu có chỗ mặc định / tài liệu liệt kê
   trường của tờ trình (tìm "nha_cung_cap" trong repo, cả docs) thì thêm `vat_text` vào đó.
2. Trang Kế hoạch so với thực tế (`spend_plan.js`, chỗ hiện `p.actuals`): thêm một `uiNote` (một câu): "Thực tế tính theo kỳ dịch vụ — phần
   của khoản rơi vào năm. Kế hoạch duyệt trước 17/12/2026 tính cả kỳ gia hạn." Dòng có `detail` chứa "phần năm" đã tự hiện chữ đó — không thêm gì.
   Excel kế hoạch (`excel_budget_plan.py`): nếu có sheet / khối thực tế, thêm một dòng ghi chú cùng nội dung (dùng helper `excel_style` sẵn có).
3. Form Opex (`spend.js`, `spOpenForm`): khi ô ngày bắt đầu đổi, nếu ô FY đang bằng năm tài chính suy ra từ ngày bắt đầu CŨ thì xoá ô FY
   (để server tự tính lại) — tránh "ghim" năm ngoài ý (F5). Năm tài chính suy ra cần tháng bắt đầu năm: tìm trong state của module
   (vd `spState.meta.settings.fiscalStartMonth` — kiểm tên thật). Ngày đến từ `uiDateUpgrade` (ô ẩn giữ ISO, phát change).
4. Test `test_spend_ns3_misc.py`:
   - tờ trình: khoản có 2 kỳ (8 %, 10 % — payload kỳ như `tests/test_spend_vat_periods.py`) → `vat_text` "8 % · 10 %"; khoản thường "10 %".
     Tìm cách test lấy payload tờ trình trong `tests/test_spend_proposals.py`.
   - sao lưu cấu hình (xem `tests/test_config_backup*.py` để biết cách xuất / khôi phục): (a) xuất → khôi phục khoản có kỳ giữ nguyên kỳ;
     (b) khôi phục một bản sao lưu cũ KHÔNG có bảng `opex_periods` / `spend_vat_rates` trong file không lỗi, khoản vẫn còn.
5. `docs/huong-dan-chi-tiet.md`, mục Chi phí (gần đoạn "Kỳ VAT" của NS-2): đoạn ngắn "Phân bổ theo năm tài chính": ngân sách năm tính theo kỳ
   dịch vụ; khoản có kỳ = tổng kỳ của năm; khoản chưa tách kỳ chia theo số ngày; năm tài chính nhập tay khác năm của ngày bắt đầu → cả khoản vào
   năm đó; đổi tháng bắt đầu năm tài chính làm đổi phân bổ; Kế hoạch năm sau: dòng "Đã ghi nhận" = phần năm của khoản hiện có, dòng "Gia hạn" =
   phần năm của kỳ dự kiến, thuế suất theo lịch; lịch thanh toán / đã trả trên báo cáo phân theo tỷ lệ phần năm; ghi chú về kế hoạch duyệt trước
   17/12/2026. Văn phong ngắn, tiếng Việt có dấu.
## Tiêu chí hoàn thành
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests -q -p no:cacheprovider -W ignore -k "ns3_misc or proposal or config_backup or frontend_api"` pass
- [ ] pyflakes file .py đã sửa; `node --check` spend.js, spend_plan.js
## Ghi chú / bẫy
- Hook Impeccable chạy sau mỗi lần sửa file giao diện: lỗi thật thì sửa.
- Không chạy cả bộ test. venv `/home/user/venv/bin/python`. Không commit.
