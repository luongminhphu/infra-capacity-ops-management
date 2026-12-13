# P1c-3b: Yêu cầu ServiceDesk (`#/demand?id=`) → danh sách + khung phải / sheet; duyệt phiếu = form #spDialog
## Mục tiêu
Tab "Yêu cầu ServiceDesk" (`frontend/js/views/itsm.js`, `itsmState.sub === 'requests'`) hiện thay cả mount bằng trang chi tiết khi có `?id=`. Đổi sang mẫu chuẩn P1c như P1c-3a đã làm cho OME / Ransomware / Rollout (đọc code đã đổi ở `hardware.js`, `ransomware.js`, `rollout.js` để làm **giống hệt** cách đó).
## Bối cảnh cần biết
- Đọc `.vibe/tasks/P1c-3a.md` (bối cảnh, helper, bẫy — áp dụng y nguyên) và PLAN.md D3, D7; CHALLENGES.md "Gate 1 P1c-3" F1 (link sâu ngoài danh sách: bộ lọc mặc định `status=review`, còn link từ thẻ VM / Đối soát cấp mới / Nhu cầu năm sau thường là phiếu đã duyệt → **D7 bắt buộc**), F6 (khung không có ô gõ inline).
- iframe nội dung gốc giữ nguyên `sandbox=""` + `srcdoc` đã escape (quy tắc 7) — không thêm quyền sandbox nào.
- Các link nội bộ khác trỏ `#/demand?id=` (grep `demand?id` cả frontend + backend) phải còn mở đúng phiếu.
## Yêu cầu chi tiết
1. Card `uiListPage` (verdict `itsmListVerdict` đứng trước, KPI / thống kê / dự án / chất lượng đọc nằm sau card). Thanh lọc giữ Trạng thái / Loại / Tìm (`uiListBar` + select). Dòng: trạng thái (`uiTag` + `lv-na`: đây là trạng thái quy trình, không phải mức; "Chờ duyệt" có thể dùng `lv-warn` nếu MASTER §6 cho — kiểm và ghi lý do), tiêu đề, `#mã · loại · người yêu cầu · ngày`. Mới nhất trước như hiện tại.
2. Khung (chỉ đọc): đầu `uiDetailHead` (tiêu đề phiếu, dòng phụ `#mã · template · người yêu cầu`, pill/tag trạng thái), `uiDl` dự án / hệ thống / VM (VM kèm IP — quy tắc 9), bảng "Tài nguyên đọc được" chỉ đọc trong `.table-scroll`, "Nội dung gốc" iframe (xếp dọc trong khung, không `sr-two`), nhãn chưa biết (select gán nhãn lưu ngay → `data-nodirty`, giữ cho admin). `uiDetailActions`: "Mở trên ServiceDesk" (link ngoài, `rel="noopener noreferrer"`), và cho admin khi phiếu chưa duyệt: "Duyệt…" (mở form), "Bỏ qua" (`uiConfirm` rồi gọi review skip).
3. Form "Duyệt yêu cầu #…" mở bằng `uiPanelDialog` (#spDialog, như form ở các trang spend / owners): select Loại yêu cầu + bảng ô nhập dòng (+ "Thêm dòng") đúng như `itsmDetailHtml` hiện có, nút Huỷ / Duyệt. Gõ rồi đóng → hỏi (cơ chế chung của #spDialog: kiểm `uiMayCloseDialog` đã áp chưa; nếu cần đăng ký dirty thì theo cách các form spend làm). Duyệt xong: đóng dialog, nạp lại khung phiếu + dòng danh sách (bọc `uiSheetKeep`), lỗi hiện trong dialog.
4. Chọn dòng ghi `?id=` bằng `uiSelHash`; split `data-sel-param="id"`; link sâu / ngoài lọc như P1c-3a (D7 + `uiOutOfList` → "Xoá lọc" đặt status = `all`... hoặc bỏ lọc về mặc định chứa phiếu; chọn cách hợp lý, ghi lý do). Phiếu không tồn tại (404) → báo ngắn trong khung, xoá `?id=`.
5. Xoá code trang chi tiết cũ (`data-itsm-back`, nhánh `if (id)` thay mount). `itsmBind` giữ cho tab khác (annual / provision) không vỡ.
6. `detail_audit.js`: thêm dòng `['#/demand', '#itsmList .hm-row' (tên thực tế), '<detail>', 'id', true, '<outHash tới phiếu status parsed>']`.
## Phạm vi
- Được sửa: `frontend/js/views/itsm.js` (phần requests), `frontend/css/modules.css` cuối file, `.claude/skills/web-layout/scripts/detail_audit.js` (thêm dòng), `docs/huong-dan-chi-tiet.md` (câu mô tả cách mở / duyệt phiếu).
- KHÔNG sửa: backend, ui.js, app.js, file view khác.
## Tiêu chí hoàn thành (dán output)
- [ ] `node --check frontend/js/views/itsm.js`
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests/test_frontend_markup.py tests/test_frontend_api_usage.py tests/test_frontend_links.py tests/test_frontend_navigation.py tests/test_itsm*.py -q -p no:warnings` pass.
- [ ] Demo cổng 8765 + `seed_demo.py`: `detail_audit.js --only '#/demand'` mọi cột pass (gồm (i) ngoài list), không SKIP.
- [ ] Playwright tay (in kết quả): ở 1440 admin bấm "Duyệt…", sửa một ô, bấm Esc → hỏi; Duyệt thật một phiếu → phiếu đổi trạng thái trong danh sách.
- [ ] `ui_audit.js` 1440 + 390 cho `#/demand` và `#/demand?id=<một phiếu>`: 0 finding; ảnh `.vibe/shots/p1c3b-*`.
- [ ] Hook Impeccable không báo lỗi mới.
## Bẫy
Như P1c-3a. Thêm: `srcdoc` phải giữ `esc()`; không đặt `allow-*` vào sandbox. Tắt demo server đúng PID.
