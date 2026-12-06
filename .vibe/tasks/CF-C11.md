# CF-C11: Hồ sơ chứng từ — sửa Gate 2 (C-45, C-47, C-49 F5, F6)
## Phạm vi: frontend/js/views/spend_docs.js (+ cuối modules.css nếu cần). Không đổi backend.
## Yêu cầu
1. C-45 `dbSave`: sau khi lưu liên kết, chỉ PUT `/items` khi danh sách tài liệu thực sự khác `dbState.cur.items` (so sánh nội dung như đang làm với links, không dùng `dbState.dirty`). Lưu xong gọi `dbShow` lại để khối "Gắn vào hồ sơ đợt thanh toán" hiện ngay khi đủ điều kiện.
2. C-47 `dbLinkPicker`: KHÔNG thêm khi `change`. Có nút nhỏ "Thêm" cạnh ô Đối tượng (btn-secondary btn-sm), bấm mới thêm; chỉ vẽ lại danh sách chip (không vẽ lại các select), giữ Loại / Hợp đồng đã chọn, đặt ô Đối tượng về "— Chọn —" và focus lại ô đó. Hộp thoại Tải lên dùng cùng hành vi. Vẫn một nút Lưu ở chi tiết.
3. F5: khi links khác `cur.links` hiện dòng nhỏ "Chưa lưu" cạnh chip (field-help); `dbOpen` khi đang dirty → uiConfirm "Bỏ thay đổi chưa lưu?"; vòng poll khi analyzing không vẽ lại khung nếu dirty.
4. F6: bước links ok nhưng items lỗi → thông báo "Đã lưu liên kết; tài liệu chưa lưu: <lỗi>" và `dbReloadList()`.
## Tiêu chí: node --check; npx --yes -p typescript@5.6.3 tsc -p frontend/jsconfig.json; cd backend && python -m pytest tests -q -k "doc_bundle or spend_docs" pass. Không commit.
