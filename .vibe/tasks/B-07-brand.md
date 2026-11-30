# B-07: Logo công ty trên thanh bên + màu xanh logo HSC cho nút / điểm nhấn (theo firewall-api-mgmt)
## Mục tiêu
Giao diện web giống dự án firewall-api-mgmt (ảnh người dùng: logo HSC | đường kẻ dọc | "Firewall / Management" ở góc trên thanh bên):
thanh bên hiện logo công ty đã tải lên + vạch ngăn + "Infra Capacity Ops / Management"; nút chính, liên kết, điểm nhấn thương hiệu đổi
từ xanh lơ (cyan) sang xanh logo HSC.
## Tham chiếu
- Bản clone chỉ đọc: `/home/user/luongminhphu/firewall-api-mgmt/frontend` — `index.html:32-42, 83-92` (brand), `styles.css:64-92`
  (`.brand`, `.brand-logo` cao 28 px, `max-width:150px`, `object-fit:contain`, `.brand-divider` 1 × 24 px `--border-strong`),
  `js/pages/branding.js:18-28` (có logo → hiện img + vạch, ẩn biểu tượng mặc định), `theme.css` (thang xanh primary / hover / press /
  primary-text, tint). KHÔNG chép font Fira hay bảng màu nền của firewall — chỉ cách trình bày logo và vai trò màu xanh.
- Màu HSC: logo blue `#074B9B` (`backend/app/excel_style.py:59` NAVY), sb40 `#165AB8` (`report_pdf.py` COLORS primary).
## Quy tắc
- CLAUDE.md quy tắc 6: sửa `frontend/css/tokens.css` + `design-system/ico/MASTER.md` (ghi lý do + nguồn: yêu cầu chủ sản phẩm 30/11,
  đồng bộ firewall-api-mgmt) + `DESIGN.md` + `.impeccable/design.json` trong cùng thay đổi; WCAG 2.2 AA (chữ trắng trên nút ≥ 4,5:1,
  chữ / liên kết xanh trên mọi nền surface ≥ 4,5:1 cả sáng và tối, viền focus ≥ 3:1); 4 mức trạng thái giữ nguyên (không đổi màu trạng thái).
- Skill `web-layout`; hook Impeccable; không hard-code màu ngoài tokens.css.
## Yêu cầu
1. tokens.css: đổi các token thương hiệu đang dùng cyan (`--brand`, `--text-brand`, `--focus-ring`, `--btn-primary-*`, `--field-border-focus`,
   `--selected-bg`, `--brand-tint*`, `--selection-bg`, và thang `--cy*` nếu chỉ dùng cho thương hiệu — grep nơi dùng `--cy` trước) sang
   thang xanh HSC cho cả theme sáng và tối. Sáng: nút `#074B9B` (hover `#165AB8`, press tối hơn), chữ / liên kết `#165AB8` hoặc tối hơn đủ AA.
   Tối: nút `#165AB8` (hover / press theo thang), chữ / liên kết / focus là xanh sáng đủ 4,5:1 trên surface tối (tính tỷ lệ, ghi chú
   `/* x.xx */` như các dòng hiện có). Biểu đồ dùng `chartPalette` — nếu màu đầu của palette là cyan thương hiệu thì đổi theo, giữ phân biệt.
2. Thanh bên (`index.html` `.sidebar-brand`) và màn đăng nhập: thêm `<img class="brand-logo" hidden>` + `<span class="brand-divider" hidden>`
   trước `.brand-text`; có logo → hiện img + vạch, ẩn `.brand-mark`. Nguồn logo: logo màn đăng nhập đã có (`/api/settings/login-logo`,
   `routers/appconfig.py`), nếu chưa có thì logo báo cáo PDF (`settings_page.js` logo công ty) — dùng endpoint sẵn có, không thêm bảng;
   chỉ hiển thị `data:` URL ảnh hợp lệ (đúng cách đang hiển thị ở Cài đặt → Thương hiệu). Cập nhật ngay sau khi tải / xoá logo ở Cài đặt.
   CSS vào cuối `modules.css` (hoặc `marks.css` nếu phải đè shell): logo cao 28 px, `width:auto`, `max-width:150px`, `object-fit:contain`;
   thanh bên thu gọn / 390 px không tràn, tên không bị cắt chữ thiết yếu.
3. Chụp ảnh trước / sau 1440 + 390, sáng + tối (trang chủ + Cài đặt → Thương hiệu + một trang có nút chính), có và không có logo
   (dùng một PNG thử nền trong suốt chữ xanh, không dùng logo thật) vào `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/b07/`.
4. `/impeccable document` (hoặc sửa tay `DESIGN.md` + `.impeccable/design.json` cho khớp token mới).
## Tiêu chí hoàn thành
- [ ] `ui_audit.js --widths 1440,390` (trang chủ, settings, capacity) TỔNG 0; hook Impeccable không báo lỗi thật; bảng tỷ lệ tương phản
      các cặp mới (trong báo cáo) đều ≥ ngưỡng AA.
- [ ] `cd backend && python -m pytest tests/test_frontend_markup.py tests/test_report_center.py -q -p no:warnings` pass; `node --check` file JS sửa.
- [ ] Không commit; tắt demo.
