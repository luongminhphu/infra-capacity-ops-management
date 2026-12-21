> **Uỷ quyền chủ SP 21/12 00:00 (thẻ quyết định):** DX-13, DX-4, DX-5, DX-9, DX-6 tự merge. Bước RK dưới đây **chưa** có uỷ quyền merge: PR chờ chủ SP duyệt.

# PLAN RK — Gọn trang Sơ đồ & tủ (21/12, từ /impeccable critique, chủ SP chọn "Sơ đồ & tủ (P2)")
## Mục tiêu
Trang `#/dcim/racks` nói đúng tủ xấu nhất và lý do, chỉ tô ô KPI khi có vấn đề, ít nút trước bản vẽ, không panel lồng panel. Chỉ frontend, hành vi giữ nguyên.
## Ngoài phạm vi
Backend / số liệu (`racks/calc.py`, `service.py`), PDF / Excel, khung chi tiết tủ, hai vấn đề P1 (Trang chủ / Sự cố), thống nhất 3 kiểu nút chọn đoạn (P2 khác).
## Quyết định
- D1 Câu kết luận: tủ xấu nhất (đã sắp worst-first) + chiều đạt đúng mức đó (U / công suất / tải trọng, kèm %), "Thêm N rack ở mức theo dõi trở lên" khi còn. Pill = `d.worst` = mức tủ xấu nhất → khớp câu.
- D2 Lưới KPI chỉ khi có vấn đề: luôn có ô *Rack* (thêm U trống); bỏ ô *Rack từ THEO DÕI* (trùng kết luận); các ô khác chỉ hiện khi khác 0 (chỗ giữ: chỉ khi quá / sắp hết hạn).
- D3 Thanh nút trang: giữ *Thêm rack* (admin); Mẫu thiết bị, Nhập từ Excel, PDF, Excel, Bản vẽ mặt tủ, Tải lại vào `uiMoreMenu`. Nút khu vực (Thêm / Sửa / Xoá) vào một `uiMoreMenu` cạnh ô chọn khu vực.
- D4 Sơ đồ khu vực bỏ lớp `panel` (đang lồng trong panel của `uiListPage`), ngăn bằng nét kẻ trên.
## Tiêu chí hoàn thành
- [x] DEMO 1440 / 390 sáng + tối: kết luận nêu tên tủ, không ô KPI giá trị 0 (trừ Rack), bản vẽ lên cao hơn (trước: 870 px / 1462 px), không cuộn ngang, không lỗi console.
- [x] `ui_audit.js` dcim/racks 1440 + 390 không lỗi mới; `python -m pytest tests -q` pass (test giao diện: report center, api usage) — 3340 passed, 7 skipped.
## Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| RK-1 | D1–D4 trong `racks.js` + `modules.css` (Opus tự làm: một file JS, vài chỗ) | Thấp | done |
## Hoãn
- F5 `uiMoreMenu` trả focus về nút ⋯ sau khi mục mở hộp thoại (dùng chung 6 nơi) — làm khi rà bàn phím toàn app.
