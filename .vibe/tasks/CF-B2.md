# CF-B2: bảng ngắn thành thẻ ở khổ hẹp
## Mục tiêu
Ở < 600 px, 4 bảng ngắn đọc được không cuộn ngang: Đề xuất cần cho ý kiến (Điều hành), Người dùng (passkey.js ~235), Lưu trữ (retention.js ~37), cluster Dự phóng (planning.js ~31).
## Bối cảnh
- PLAN-critique-fix2.md PR-B; CHALLENGES C-21, C-23. Owner / showback Phân bổ KHÔNG làm (giữ cuộn trong thẻ).
- Dùng `.table-stack` + `data-label` sẵn có (modules.css:1227). Thêm biến thể `.table-stack-prose` cho ô chữ dài: nhãn trên, chữ dưới, căn trái (`display:block`), ô số thứ tự `#` ẩn ở khổ hẹp. Quy tắc 6, 12. Skill `web-layout`.
## Phạm vi
- Sửa: `frontend/js/views/executive.js` (+ `frontend/index.html` ~194 nếu thead ở đó), `passkey.js`, `retention.js`, `planning.js`, `frontend/css/modules.css` (thêm vào cuối, cạnh khối table-stack hoặc cuối file).
- KHÔNG: owners.js, showback.js, bom.js, licensing*, contention.js, lifecycle.js, mốc 599 px chung.
## Yêu cầu
1. Mỗi `<td>` thêm `data-label` (escape) theo tiêu đề cột; bảng thêm `table-stack` (+ `-prose` cho Điều hành).
2. Retention: các nhóm đang là nhiều `<table>` tự co làm cột "Giữ" lệch ở 1440 → dùng `<colgroup>` chung (cùng độ rộng cột) và căn tiêu đề khớp ô.
3. Dự phóng: cột nút không tiêu đề → thêm tiêu đề ẩn trực quan (`sr-only` hoặc lớp có sẵn) "Thao tác".
4. Checkbox / nút trong thead không được nằm trong bảng nào ở đây (kiểm; nếu có thì báo lại thay vì clip).
## Tiêu chí
- [ ] Demo :8765, Playwright 390: 4 bảng không có phần tử con rộng hơn khung thẻ; 1440 giao diện như cũ (chụp trước/sau 1440 cho Điều hành và Lưu trữ, chỉ cột Giữ thẳng hàng hơn).
- [ ] ui_audit.js 1440 + 390 các trang đụng tới; impeccable hook sạch; `node --check`.
