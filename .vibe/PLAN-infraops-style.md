> Giữ tên: được `design-system/ico/MASTER.md` trích dẫn. Gỡ khi MASTER thôi trích dẫn.
# Mục tiêu
ICO dùng UI/UX, font, màu, hiệu ứng của dự án infra-ops (`luongminhphu/infra-ops`, `docs/design-system.md`,
`frontend/src/core/styles/tokens.css`, `core/layout/AppShell.tsx`, `core/ui/*`): sáng và tĩnh, nét kẻ mảnh, một màu nhấn xanh logo
#074B9B, Inter + JetBrains Mono, icon rail + menu con, theme system / sáng / tối. Chủ sản phẩm chọn (02/12/2026): **toàn bộ một lượt**,
theme **theo hệ điều hành**, **giữ 4 mức ICO lấy màu infra-ops**, thứ tự: merge nhóm B → style infra-ops → nhóm C critique.

# Ngoài phạm vi
- Báo cáo PDF / Excel (giữ HSC — quy tắc 6).
- Chuyển ICO sang React / Tailwind / build step (ICO giữ JS thuần, CSP `script-src 'self'`).
- Đổi bộ từ trạng thái (giữ AN TOÀN / THEO DÕI / CẢNH BÁO / VƯỢT NGƯỠNG + glyph).
- Playbook / "Việc của tôi" của infra-ops (khác sản phẩm) — Trang chủ ICO giữ Inbox.

# Ràng buộc & quyết định
- D1 Token: giữ tên token ngữ nghĩa ICO (`--bg-app`, `--text-primary`, `--status-*`, `--btn-*`…) để 2.700 dòng CSS + JS không phải đổi;
  chỉ thay giá trị theo infra-ops: paper / surface / surface-2 / line / line-strong / control-border / primary / primary-soft / focus /
  rail; trạng thái: ok = done (#166534 / #4ADE80), warn = waiting (#92400E / #FBBF24), crit = failed (#B91C1C / #F87171), bad = cam mới
  (sáng ~#C2410C, tối ~#FB923C — kiểm 4,5:1 chữ / 3:1 glyph trên surface & -soft). Bóng `shadow-card` chỉ ở theme sáng. Radius 4 / 6 / 10 / pill.
- D2 Theme: 3 trạng thái system / sáng / tối. Không có lựa chọn → theo `prefers-color-scheme` (cả khi chưa chạy JS: `<html>` không
  đặt `data-theme`, CSS dùng `@media (prefers-color-scheme)` + `[data-theme]` ghi đè). JS đọc/ghi lựa chọn (`uiPref` / localStorage như hiện tại).
  Mọi chỗ JS đang đọc `data-theme` (ui.js:103, 597, core.js:674, app.js:325) chuyển qua một helper `uiTheme()` trả theme thực tế.
- D3 Font: Inter Variable (subset `vietnamese` + `latin`, woff2 tự host `frontend/vendor/inter-<ver>/` + LICENSE OFL) thay Be Vietnam Pro;
  JetBrains Mono giữ (đã có) — chỉ cho mã / serial / IP / số máy. Thang chữ infra-ops 12 / 13 / 14 / 16 / 20 / 28. Xoá vendor Be Vietnam Pro.
- D4 Vỏ app: icon rail 76 px = nhóm của `MENU` (Vận hành / Quy hoạch / Danh mục / Tài chính + Hệ thống ở đáy), menu con 220 px = các
  mục của nhóm đang mở (badge Inbox giữ), tab trong trang giữ nguyên. < 1024 px menu con thành dải cuộn ngang dưới topbar; < 640 px rail
  thành thanh tab đáy 56 px. Topbar 48 px: tìm (Ctrl K), chip nguồn, đồng bộ, theme, tài khoản. Skip link, `nav` / `main`, focus h1 khi đổi
  trang. `routes.js` vẫn là bảng route duy nhất (thêm icon cho nhóm nếu thiếu).
- D5 Component theo infra-ops, giữ API hàm `ui*` hiện có (không đổi nơi gọi trừ khi cần):
  ô ngày `uiDateInput` dd/MM/yyyy (gõ được, trả ISO) thay 29 ô `type=date`; hộp thoại dùng `<dialog>` native + `showModal()` nếu
  `uiPanelDialog` chưa dùng; bảng: header dính, nút sort trong `th`, `aria-sort` chỉ ở cột đang sort, dòng 36 px; 4 trạng thái
  loading (skeleton `role=status`) / empty / error (`role=alert` + Thử lại) / success (toast cùng động từ với nút); KPI chỉ tô màu khi
  có vấn đề (viền nhấn + màu trạng thái). Pill trạng thái bo tròn.
- D6 Hiệu ứng: chuyển màu 150 ms, không gradient, không card-in-card, tắt hết khi `prefers-reduced-motion`.
- D7 Biểu đồ: series theo infra-ops (`--series-1` xanh, `--series-2` cam) + mở rộng s3 / s4 / thang tuần tự cho ICO, kiểm bằng dataviz
  validator trên surface sáng & tối; không dùng màu trạng thái cho series.
- D8 Tài liệu: MASTER (ghi nguồn = infra-ops design-system, quyết định chủ sản phẩm 02/12/2026), `DESIGN.md`, `.impeccable/design.json`
  (`/impeccable document`), `CLAUDE.md` quy tắc 6 (Be Vietnam Pro → Inter; “Phòng máy” → infra-ops), `docs/huong-dan-chi-tiet.md` nếu có mục giao diện.

# Tiêu chí hoàn thành
- [ ] `npx -y -p typescript@5.6.3 tsc -p frontend/jsconfig.json` sạch; `python -m pytest tests -q -m "not slow"` pass.
- [ ] Kiểm tương phản: script tính tỷ lệ WCAG cho mọi cặp token (chữ ≥ 4,5, glyph / viền ô / focus ≥ 3) ở sáng + tối — kết quả ghi vào PR.
- [ ] `ui_audit.js` toàn bộ trang ở 1440 + 390, `--theme light` và `--theme dark`: hscroll 0, không tăng lỗi so với trước.
- [ ] Không còn `Be Vietnam Pro` trong frontend; không còn `type="date"` trong frontend.
- [ ] Ảnh trước / sau 1440 + 390 cho Trang chủ, Capacity, Backup, một form, một hộp thoại.
- [ ] Không JS nào đọc `data-theme` trực tiếp ngoài helper.

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| IS-01 | Token + font + theme system (tokens.css, base.css, index.html, helper theme, vendor Inter, xoá Be Vietnam Pro) + kiểm tương phản | — | Cao (mọi trang) | todo |
| IS-02 | Vỏ app: rail + menu con + dải phone + thanh tab đáy + topbar 48 px (index.html, app.js, shell.css, routes.js icon nhóm) | IS-01 | Cao | todo |
| IS-03 | Component (sau IS-02): `uiDateInput` + thay 29 ô ngày; dialog native; bảng (sticky, aria-sort, 36 px); skeleton / error / toast; KPI nhấn; pill | IS-01 | TB | todo |
| IS-04 | Biểu đồ (sau IS-02): series + tuần tự theo infra-ops, kiểm dataviz; Chart.js / ECharts / Cytoscape đọc token | IS-01 | TB | todo |
| IS-05 | Tài liệu: MASTER, DESIGN.md, design.json, CLAUDE.md quy tắc 6, hướng dẫn | IS-01..04 | Thấp | todo |
| IS-06 | Rà toàn app: ui_audit 2 theme × 2 khổ, sửa lệch, ảnh trước / sau | IS-01..05 | TB | todo |
PR: một PR cho cả đợt (chủ sản phẩm chọn "toàn bộ một lượt"), commit theo task.

# Sau Gate 1 (xem CHALLENGES-infraops-style.md)
- D2 thay bằng C-2 (theme-init.js đặt data-theme; server nhận `system`). D1 trạng thái theo C-3. D4 theo C-5. D5 bỏ dialog native, ô ngày theo C-7. Thang chữ 14 px (C-8).
- Tiêu chí audit: 1440 / 1280 / 1024 / 390 × sáng / tối, gồm owner portal; chạy sau mỗi commit IS-01, IS-02.
