# CF-B4: BOM giữ trạng thái khi sửa + thông số không cắt
## Mục tiêu
Sửa Số lượng / Đầu mục / chế độ đếm / tiền tệ ở trang Chuẩn hoá BOM không làm đóng `<details>` đang mở và không mất focus; thông số dài (vd "PowerEdge R760 …") không bị cắt ở 390 và 1440.
## Bối cảnh
- PLAN-critique-fix2.md PR-B; CHALLENGES C-24 (chốt cách: lưu trạng thái rồi khôi phục, không viết lại renderer).
- `frontend/js/views/bom.js`: `renderBomView()` viết lại toàn bộ (gọi từ bomResummarise ~94, onchange ~107-122); input một dòng cho thông số (~66, 73-75), CSS `frontend/css/modules.css` ~386. MASTER §6 (không cắt chữ thiết yếu). Quy tắc 12.
## Phạm vi
- Sửa: `bom.js`, CSS (sửa luật gốc ~386 nếu chỉ BOM dùng, hoặc thêm cuối modules.css).
- KHÔNG: backend, file khác.
## Yêu cầu
1. Trong `renderBomView()` (hoặc wrapper duy nhất của nó): trước khi vẽ lại, ghi chỉ số các `<details>` đang mở (theo khoá ổn định, vd data-attr chỉ số cấu hình) và selector của phần tử đang focus (thuộc tính data-bom-* + giá trị); sau khi vẽ, khôi phục `open` và focus (`focus({preventScroll:true})`), giữ vị trí cuộn.
2. Thông số: đổi input một dòng thành `<textarea rows="1">` tự giãn theo nội dung (một hàm nhỏ đặt chiều cao = scrollHeight khi input / lúc vẽ), có viền như ô sửa được; vẫn dùng `data-bom-sum` + onchange như cũ.
3. Khi cấu hình đổi nhóm do đổi Đầu mục, báo bằng `bomStatus` "Đã chuyển … sang nhóm …" (nếu xác định được dễ dàng; không thì bỏ).
## Tiêu chí
- [ ] Demo :8765 `#/bom` (dùng file mẫu sẵn có trong `backend/tests/fixtures` nếu có BOM Dell .xlsx): mở một `<details>`, đổi Số lượng → vẫn mở, `document.activeElement` là ô vừa sửa.
- [ ] 390 + 1440: ô thông số `scrollWidth <= clientWidth` (không cắt); ui_audit.js sạch; impeccable hook sạch; `node --check`.
