# Q-5c: Sửa Gate 2 của hoàn tác nhập (file đính kèm, chuỗi gia hạn trong lô, audit một lần, test)
## Mục tiêu
Hoàn tác lần nhập không bao giờ xoá file người khác tải lên và không để khoản kẹt "Đã gia hạn" không kế nhiệm.
## Bối cảnh cần biết
- `.vibe/CHALLENGES.md` mục "Gate 2 Q-5a + Q-5b" (F1–F4, Q1, Q2) — đọc kỹ; PLAN.md D2.
- Code: `backend/app/spend/importer.py` (`undo`, `_renew_status_before`, `_own_batch`), `service.delete_opex`, `capex.delete_project` / `capex._delete_opex`, `routers/spend.py::upload_attachment` (không bump version), `OpexAttachment` / `SpendFile` ở `spend/models.py`, `frontend/js/views/spend_import.js`.
- Quy tắc CLAUDE.md 8 / 12 (không N+1), 11 (test số). Skill `spend-module`.
## Phạm vi
- Được sửa: `backend/app/spend/importer.py`, `backend/tests/test_spend_import_undo.py`, `frontend/js/views/spend_import.js`, `docs/huong-dan-chi-tiet.md` (đoạn "Hoàn tác lần nhập").
- KHÔNG sửa: route xoá admin / `service.delete_opex` / `capex.delete_project` (hành vi admin giữ nguyên) — guard đặt trong nhánh undo; `spend_report.js`, `ui.js`, CSS (task khác đang sửa).
## Yêu cầu chi tiết
1. F1: trước khi xoá một Opex trong undo: có `OpexAttachment` → giữ "Đã có file đính kèm — giữ lại." Capex: dự án mà Opex sinh ra có file đính kèm → giữ dự án cùng lý do. Kiểm bằng một truy vấn gom cho cả lô (không N+1).
2. F2: sau vòng xoá Opex, mọi dòng CÙNG LÔ còn lại có `status == "renewed"` mà không còn kế nhiệm (không Opex nào `renewed_from_id` trỏ tới) → trả về trạng thái theo ngày giống cách importer suy khi preview (đọc code preview: active nếu đang trong kỳ, planned nếu chưa bắt đầu, …), `bump_version` + audit `spend.opex.renew.undo`. Ghi lý do chọn.
3. F3: `_renew_status_before` → đọc một lần mọi audit `spend.opex.renew` trong 24 giờ (hoặc theo danh sách `newCode` của lô bằng một truy vấn) thành dict `newCode → status trước`.
4. F4: nút "Hoàn tác lần nhập" chỉ hiện khi `batch` và có mục đã tạo (`created` không rỗng — đọc tên trường thật trong response).
5. Q1: test nhập Opex → `budget_plan.refresh` (đọc API thật của `spend/budget_plan.py`) → undo → refresh lại / mở summary: dòng kế hoạch trỏ id đã xoá có tự biến mất hoặc không làm lỗi không. Nếu treo / lỗi: báo lại (không tự sửa budget_plan.py), ghi kết quả.
6. Docs: thêm một câu: người nhập (Biên tập) hoàn tác được cả dự án Capex Đã duyệt kèm Opex sinh ra nếu chưa ai đụng; file đính kèm giữ khoản lại.
7. Test số (thêm vào `test_spend_import_undo.py`): file đính kèm của người khác → khoản giữ, `SpendFile` còn; Capex có Opex sinh ra có file → giữ dự án; chuỗi 2 kỳ trong lô, kỳ đầu có DocLink → kỳ sau xoá, kỳ đầu về trạng thái theo ngày (không `renewed`); nhắc hạn `sent` → giữ; tiền nhiệm ngoài lô ban đầu `planned` → về `planned`.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `cd backend && python -m pytest -q tests/test_spend_import_undo.py tests/test_spend_import.py tests/test_spend_opex.py tests/test_spend_capex.py tests/test_spend_budget_plan.py` pass
- [ ] `python -m pyflakes backend/app/spend/importer.py`; `node --check frontend/js/views/spend_import.js`
## Ghi chú
- Coder khác sửa song song file ngoài phạm vi; không git stash / checkout. Không commit. Không in biến môi trường / bí mật.
