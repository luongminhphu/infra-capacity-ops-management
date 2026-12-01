# Mục tiêu
Giao diện ICO chuyển trang / tab nhanh hơn (chủ sản phẩm 01/12: chậm nhất khi chuyển trang / tab) và trực quan hơn (4 biểu đồ), giữ không build, giữ global script + CSP.
# Quyết định chủ sản phẩm (01/12/2026, sau Gate 1)
- Bỏ ES modules + import map, Web Components, @layer / nesting (Gate 1 F1–F3, F10, F11). Bước 1 = đo → ts-check → tải nhanh.
- Biểu đồ: THÊM ECharts (tự host, nạp lười) cho heatmap / sankey / timeline; Cytoscape cho đồ thị CI.
- Sankey: thành phần chi phí (CPU / RAM / Disk / Backup / License) → hệ thống → phòng ban, đúng số Showback.
# PR
- PR-A Đo + sửa chuyển trang: script Playwright (đặt trong skill web-layout `scripts/perf_audit.js`) mở mọi route trong `PAGES` ấm / lạnh, ghi thời gian chuyển tab (từ click tới nội dung ổn định), số / thời gian API, long task, lỗi console; báo top 10 chậm; sửa nguyên nhân hàng đầu (API chậm → backend, render chậm → view), đo lại.
- PR-B ts-check: `jsconfig.json` + `// @ts-check` cho api / ui / core / routes, CI ghim TypeScript (npx typescript@x.y.z), `declare` Chart / lucide; test "mọi callIf('…') có định nghĩa ở file nạp ngay hoặc MODULES".
- PR-C Tải nhanh: lucide rút gọn (danh sách icon dùng + test), Chart.js nạp lười, view lá vào MODULES (infra qua uiRequire như spend), `content-visibility` trang dài, helper View Transitions dùng chung.
- PR-D V1 đồ thị CI (Cytoscape lười): backend impact trả `edges` + `ip` theo lô, nút "đã cắt" khi truncated, bảng thay thế, 390 px mặc định bảng.
- PR-E V4 timeline sự cố + thay đổi + cảnh báo (ECharts lười): theme từ token qua `chartPalette()`, bảng "Xem bảng", tooltip escape, NOTICE Apache-2.0.
- PR-F V3 sankey Showback (ECharts).
- PR-G V2 heatmap: chốt nguồn số trước (kind `cluster` trong metrics ghi ở contention.store, hoặc VM / host × giờ của một cluster).
