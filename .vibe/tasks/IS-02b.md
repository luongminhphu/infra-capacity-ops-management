# IS-02b: Sửa Gate 2 của theme + vỏ app
## Mục tiêu
Làm đúng các mục C-9 … C-16 và A1 trong `.vibe/CHALLENGES-infraops-style.md` (đọc kỹ, mỗi mục có file:line).
## Phạm vi
Được sửa: frontend/index.html, frontend/js/app.js, frontend/js/core.js, frontend/js/ui.js (theme observer / toggle state), frontend/js/theme-init.js, frontend/js/views/home.js (badge), frontend/js/views/entity.js, frontend/js/views/admin.js (đổi id brand), frontend/css/base.css, pages.css, shell.css.
## Tiêu chí hoàn thành
- [ ] tsc sạch; `cd backend && python -m pytest tests -q -k "frontend or markup or home or report_center"` pass.
- [ ] Playwright (demo cổng 8794): bàn phím mở Tài khoản → Phím tắt → Esc → `document.activeElement.id === 'btnAccount'`; Ctrl+click mục menu con không đổi trang hiện tại; nhóm Trang chủ không còn `#pageTabs` hiển thị ở 1440 / 390; badge rail không đè icon (ảnh 1440 sáng `.vibe/shots/IS-02b-rail.png`); đổi `emulateMedia({colorScheme})` khi đang system → biểu đồ Chart.js ở Capacity vẽ lại (màu trục đổi).
- [ ] ui_audit 1440,1024,390 × sáng / tối toàn bộ trang: TỔNG vẫn 0.
## Ghi chú
Không commit. Tắt demo theo pid. Hook Impeccable chạy sau mỗi sửa giao diện.
