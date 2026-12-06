# CF-B5: Lưu đơn giá showback an toàn
## Mục tiêu
Form đơn giá ở Chi phí theo hệ thống phân biệt giá đã lưu cho năm với giá mặc định, hỏi trước khi ghi đè, báo đã lưu, chặn số âm.
## Bối cảnh
- PLAN-critique-fix2.md PR-B; CHALLENGES C-20. Skill `spend-module` (tiền VND số nguyên). Quy tắc 5, 7, 11, 12.
- `backend/app/showback/service.py::prices()` trộn giá lưu với `REVIEW_UNIT_COST_*` / 0; `save_prices` blank = xoá dòng. Router `backend/app/routers/showback.py` PUT `/prices/{year}`. Frontend `frontend/js/views/showback.js` ~101-160.
## Phạm vi
- Sửa: `showback/service.py` (thêm `saved` vào dict prices — KHÔNG đổi các khoá giá cũ vì calc / report / PDF đọc chúng; kiểm mọi nơi lặp qua `prices` dict, ví dụ `for k, v in prices.items()`, để khoá mới không phá chúng — nếu có thì trả `saved` ở cấp report thay vì trong prices), `showback.js`, test trong `backend/tests/` (file test showback sẵn có).
- KHÔNG: schema, ui.js, quyền.
## Yêu cầu
1. Backend: danh sách khoá đã lưu của năm (`vcpu`, `ram_gb`, `backup_gb`, `win_vm`, `disk_gb|<tier>`) có trong response GET `/showback` và PUT. Test: năm chưa lưu → `saved == []`, giá vCPU = mặc định; lưu vcpu → `saved == ['vcpu']`.
2. Frontend: ô chưa lưu → `value=""`, placeholder = giá mặc định đang áp dụng dạng vi-VN ("Mặc định 150.000") hoặc "Chưa nhập" khi mặc định 0; ô đã lưu → giá trị. Thêm `data-money` cho ô (helper task khác sẽ hiện dòng vi-VN; thuộc tính vô hại nếu chưa có), `type="number" min="0" step="1"`.
3. Bấm Lưu: số âm / không hợp lệ → `uiRangeError` trên ô, không gửi. Có ít nhất một khoá đã lưu sắp bị đổi / xoá → `uiConfirm("Ghi đè đơn giá năm X?…")`. Xong → `uiSetStatus` (hoặc cơ chế báo sẵn có ở trang) "Đã lưu đơn giá năm X". Giữ nút "Nhập đơn giá" focus vào ô vCPU.
## Tiêu chí
- [ ] `cd backend && python -m pytest tests -q -k showback` pass (có test mới với số cụ thể).
- [ ] `python -m pyflakes` file .py đã sửa; `node --check frontend/js/views/showback.js`.
- [ ] Demo :8765 trang `#/owners/showback`: ô trống có placeholder mặc định; nhập -5 → báo lỗi, không PUT.
