# G-1b: Sửa các lỗi Gate 2 của G-1

## Mục tiêu
Cơ chế hỏi "chưa lưu" không bỏ sót thay đổi ở ô ngày / dropzone, và không hỏi sai sau khi đã lưu hoặc ở hộp thoại chỉ xem.

## Bối cảnh
- Findings F1–F4, F6, Q2 ở cuối `.vibe/CHALLENGES.md` (Gate 2 G-1). Đọc từng mục. Chi tiết file:dòng có trong báo cáo Fable, dán dưới đây.
- G-1 đã commit: xem `git show db2d97d -- frontend/js/ui.js`.

## Yêu cầu
1. **F1** — `mark` trong `uiPanelDialog` (ui.js ~228):
   - Chấp nhận cả sự kiện không `isTrusted` khi target là ô ẩn của `uiDateUpgrade` (`input[data-date-on]` hoặc dấu hiệu thật mà `uiDateUpgrade` đặt, đọc code ~1035) và khi target là input file của `uiDropzone` (~317).
   - Setter `.value` do code gọi không được phát sự kiện. Kiểm lại điều đó.
2. **F2** — `spend.js`:
   - Trong nhánh khung (pane) của `spOpenDetail` (~476-480): nếu `#spDialog` đang mở thì `close()`, giống `cpxOpenDetail` ở `spend_capex.js:133`.
   - Bỏ dòng `$('#spDialog').close();` mà G-1 đã thêm trong handler Lưu của `spOpenForm` (~635), nếu sau thay đổi trên nó thành thừa. Phải kiểm cả màn < 1024 px: luồng lưu xong vẫn phải đóng hoặc vẽ lại đúng.
3. **F3**:
   - Thêm `uiMarkClean()` trong `ui.js` (đặt cờ về false, ẩn nhãn).
   - Gọi `uiMarkClean()` trong `spMsg` khi `ok=true` (tìm `function spMsg`).
   - Gọi `uiMarkClean()` ở `owners.js` ~519 sau "Đã lưu mẫu email".
   - Thuộc tính opt-out `data-nodirty` trên ô hoặc vùng chứa: `mark` bỏ qua nếu `t.closest('[data-nodirty]')`. Bỏ qua cả target `!t.isConnected`.
   - Gắn `data-nodirty` cho:
     - select "Khoảng" ở `contention.js` ~149-164;
     - các tick ô lọc `owner_scope.js` ~102-119;
     - các tick / kỳ / hạn ở hộp thoại email rà soát `owners.js` ~408-537;
     - ô tra cứu `#qpQ` ở `spend_quote.js` ~706. Chỉ thêm attribute, không đổi hành vi, không thêm nút / link. Đây là ngoại lệ duy nhất được phép trong `spend_quote.js`.
   - Hộp thoại "Nhập Summarize" `spend_renovation.js` ~616-656: nếu áp dụng xong có `spMsg(…, true)` thì đã được phủ; nếu không có thì gọi `uiMarkClean()` sau khi áp dụng thành công.
   - Chi tiết Opex trong dialog (< 1024 px), tải file lỗi: input file của tải đính kèm gắn `data-nodirty`. Tải file là hành động tức thì, không phải form.
4. **F4** — trong keydown Esc toàn cục (~240-246), không chạy khi có `:popover-open`. Dùng `document.querySelector(':popover-open')` trong `try/catch`, vì trình duyệt cũ không hỗ trợ selector này.
5. **F6** — hộp hỏi "Bỏ các thay đổi này?" phải để focus mặc định vào nút ở lại (Huỷ), không phải "Bỏ thay đổi". Xem `uiConfirm` (~361): nếu đã có tuỳ chọn thì dùng, chưa có thì thêm tuỳ chọn nhỏ, ví dụ `{focusCancel:true}`, và chỉ dùng ở đây.
6. **Q2** — `beforeunload` chỉ hỏi theo `dbIsDirty()` khi trang Hồ sơ chứng từ đang hiển thị, hoặc `spend_docs.js` xoá `dbState.dirty` khi rời trang. Chọn cách nhỏ hơn.

## Phạm vi
- Được sửa: `ui.js`, `spend.js`, `contention.js`, `owner_scope.js`, `owners.js`, `spend_renovation.js`, `spend_docs.js`.
- `spend_quote.js`: CHỈ thêm `data-nodirty` cho `#qpQ`.
- KHÔNG sửa backend.

## Tiêu chí
- [ ] `node --check` mọi file đã sửa.
- [ ] `cd backend && python -m pytest tests -q -k "frontend or markup or api_catalog"` pass.
- [ ] Playwright, demo cổng 8771 + `seed_spend.py`, ở 1440 px, cả 6 tình huống sau phải đúng:
  - (a) Sửa Opex, chỉ đổi Ngày kết thúc (gõ), rồi Esc → hỏi; nút được focus là nút ở lại.
  - (b) Gia hạn Opex → dialog đóng, khung hiện khoản mới, không còn nhãn "chưa lưu".
  - (c) Contention: mở biểu đồ VM, đổi "Khoảng", Esc → đóng ngay. Nếu demo không có dữ liệu nghẽn thì ghi lại.
  - (d) Khung hợp đồng: mở lịch ngày ký, Esc → lịch đóng, focus không nhảy.
  - (e) Lặp lại 5 tình huống của G-1 (Opex gõ chữ / không gõ / Lưu / hộp thoại chỉ xem / Esc khung về list).
  - (f) Kiểm thêm ở 390 px: Sửa Opex, gõ, Lưu → đóng, không hỏi.
- [ ] Tắt demo khi xong, không in mật khẩu.
