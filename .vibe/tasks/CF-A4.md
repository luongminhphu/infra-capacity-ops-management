# CF-A4: Kết luận trang Điều hành = capacity + điểm sức khoẻ cluster; bảng đề xuất lọc needsDecision
## Bối cảnh
- PLAN D1, D2 (quyết định chủ sản phẩm Q1: mức xấu nhất mọi mảng); CHALLENGES C-4, C-5. Quy tắc 5, 6 (4 mức glyph + nhãn qua uiPill), 12. Skill `web-layout`.
## Phạm vi
- Được sửa: frontend/js/views/executive.js, frontend/js/views/health_score.js, frontend/css/modules.css (chỉ nếu cần, thêm cuối file).
- KHÔNG: backend (PDF Capacity giữ nguyên), core.js.
## Yêu cầu
1. `renderExecutiveDecisionRegister`: lọc `r.needsDecision` thay cho `priority !== 'info'` (khớp `decision_line` report_pdf.py:1516).
2. Khối kết luận (`renderExecutiveBriefCard` + `hsVerdictNote`): khi đã có `hsState.data`, lấy cluster thuộc vCenter đang chọn (cùng tham số `historyVcenterParam()` mà brief dùng — xem executive.js ~230; cluster có `vcenterKey` hoặc trường tương đương trong /api/health-score — kiểm), mức xấu nhất `uiWorst`. Nếu xấu hơn `brief.health_cls`:
   - tone + pill = mức đó; dòng nhãn "Kết luận chung (capacity + điểm sức khoẻ cluster) · <phạm vi>";
   - headline = "N cluster điểm sức khoẻ <NHÃN MỨC>: <tên cluster xấu nhất> <điểm>/100 — <lý do chính nếu API có (vd hsTop)>"; câu headline capacity cũ thành điểm đầu tiên có tiền tố "Capacity: ";
   - giữ nút "xem bảng điểm".
   Ngược lại (điểm không xấu hơn, hoặc /health-score lỗi / chưa tải): giữ nguyên hiển thị capacity, nhãn "Kết luận capacity"; khi lỗi thêm ghi chú nhỏ "Chưa tải được điểm sức khoẻ".
   Khi `onFresh` vẽ lại điểm thì kết luận cập nhật theo (hàm idempotent: dựng lại từ brief lưu trong biến, không cộng dồn chữ).
3. Sửa comment executive.js:127-129 cho đúng (web có thể nặng hơn PDF Capacity vì gộp điểm sức khoẻ); thêm một dòng `verdict-score` muted: "Báo cáo PDF Điều hành chỉ xét capacity." khi kết luận chung khác mức capacity.
4. Escape mọi tên cluster / lý do (`esc`).
## Tiêu chí hoàn thành
- [ ] `node --check` các file JS; hook Impeccable không báo lỗi thật.
- [ ] Mô tả ngắn cách kiểm thủ công trên demo (#/home/leader): demo có 2 cluster VƯỢT NGƯỠNG điểm sức khoẻ → khối kết luận VƯỢT NGƯỠNG, headline nêu cluster; bảng đề xuất ẩn khi không có needsDecision.
