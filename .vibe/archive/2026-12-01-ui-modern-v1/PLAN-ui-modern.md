# Mục tiêu
Giao diện ICO nhanh hơn, an toàn kiểu, trực quan tương tác hơn — GIỮ không build (chủ sản phẩm 01/12: bước 1 + 2).
# Ngoài phạm vi
Framework có build (Vite / React / Svelte); viết lại toàn bộ view; đổi token / font (MASTER).
# Bước 1 — nền (giữ không build)
- U1 Tải theo trang: ES modules + import map trong index.html; mỗi view là module, router `routes.js` `import()` khi mở trang; các helper dùng chung (`ui.js`,
  `api.js`, `core.js`) thành module export; giữ tương thích hàm toàn cục trong giai đoạn chuyển (shim) để chuyển dần từng view. Đo: số request / KB JS lần tải đầu
  trước / sau (Playwright), LCP / INP (web-vitals tự host trong vendor/).
- U2 Kiểm kiểu: `jsconfig.json` + `// @ts-check` + JSDoc cho api.js / ui.js / core.js trước; CI chạy `tsc --noEmit -p frontend` (TypeScript chỉ ở CI, không vào image).
- U3 Web Components cho widget dùng chung: `ico-table` (sắp / lọc / cuộn ảo), `ico-pill`, `ico-multiselect`, `ico-kpi` — bọc hàm sẵn có, không đổi giao diện.
- U4 CSS: `@layer` (tokens, base, components, pages, modules, shell, marks), nesting, container queries cho thẻ KPI / bảng, `content-visibility` cho trang dài;
  View Transitions khi đổi trang (tôn trọng prefers-reduced-motion).
# Bước 2 — trực quan hoá (chọn cả 4)
- V1 Đồ thị quan hệ CI + tác động (Cytoscape.js tự host): thẻ đối tượng + trang Sổ CI — VM → host → cluster → datastore → storage, hệ thống; bấm nút "tác động" tô
  các CI / hệ thống bị ảnh hưởng (dùng `/api/ci/{id}/impact`).
- V2 Heatmap capacity / nghẽn (Apache ECharts tự host, nạp theo trang): cluster × ngày (% CPU / RAM, ready %), từ metrics rollup.
- V3 Sankey chi phí: Opex / Capex → hệ thống → phòng ban (showback.report).
- V4 Timeline sự cố + thay đổi + cảnh báo trên một trục (ECharts), bấm → thẻ đối tượng.
# Ràng buộc
Thư viện mới tự host ở frontend/vendor (không CDN), ghim phiên bản + giấy phép; màu theo token, 4 mức trạng thái glyph + nhãn; VM kèm IP (quy tắc 9); ui_audit 1440 + 390;
Impeccable hook. Mỗi bước một PR.
# Task (dự kiến — Gate 1 trước khi làm)
U-01 đo hiện trạng + import map + router import() cho 3 view mẫu (shim) · U-02 ts-check + CI · U-03 Web Components · U-04 CSS layer / container / view transitions ·
V-01 Cytoscape đồ thị CI · V-02 ECharts heatmap · V-03 sankey · V-04 timeline.
