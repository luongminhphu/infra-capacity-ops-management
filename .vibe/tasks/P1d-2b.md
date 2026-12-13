# P1d-2b: Treemap datastore + máy Dell hết bảo hành theo quý + MASTER / docs
## Mục tiêu
(1) Trang Sức khoẻ hạ tầng → Datastore có treemap dung lượng (diện tích = capacity, màu = mức) trong `<details>` mặc định đóng. (2) Trang Máy chủ Dell (OME) có biểu đồ cột số máy hết bảo hành Dell theo quý. (3) MASTER §8 U-05 thêm treemap; docs.
## Bối cảnh cần biết
- D-d1, D-d2, D-d6 (.vibe/PLAN.md mục P1d); Challenge Gate 1 P1d F11, F12, Q3 (.vibe/CHALLENGES.md).
- Quy tắc: 5, 6 (MASTER §8: ECharts chỉ ngoại lệ U-05, “Xem bảng”, ≤ 480 px chỉ bảng, glyph + nhãn mức), 12, 13. Skill `web-layout`.
- Mẫu ECharts: `frontend/js/views/contention.js::ctHmDraw` (uiEChart, tipText, `<details class="chart-table">`, narrow → chỉ bảng). Helper màu: `chartPalette()`, `chartAlpha()` ở ui.js; glyph / nhãn mức: `UI_LEVELS`, `uiPill` / `uiLevelPill` ở ui.js (xem glyph trong CSS `.pill` hoặc chỗ định nghĩa glyph để dùng ký tự cho nhãn ECharts).
- Kiểm bản ECharts vendor (`frontend/vendor/echarts-5.5.1.min.js`) có series `treemap` (grep chuỗi "treemap"). Nếu bản build không có treemap: DỪNG và báo lại, không tải bản khác.
## Phạm vi
- Được sửa: `frontend/js/views/infra.js` (chỉ phần trang Datastore: thêm panel treemap, không đổi danh sách / khung chi tiết), `frontend/js/views/hardware.js` (chỉ thêm panel biểu đồ ở trang danh sách, không đổi hàm render danh sách / chi tiết), cuối `frontend/css/modules.css`, `design-system/ico/MASTER.md` §8 (dòng U-05: thêm treemap, nguồn: chủ SP 12/12 P1 D5), `DESIGN.md` nếu có nhắc danh sách loại ECharts của U-05, `docs/huong-dan-chi-tiet.md` (một đoạn ngắn ở mục Datastore, Máy chủ Dell, Chẩn đoán lỗi backup (heatmap client × ngày, cùng số với cột 14 ngày, top 30, bấm ô đổi ngày), Nhu cầu hạ tầng (cột theo tháng), KPI 12 tháng (sparkline)).
- KHÔNG sửa: backend, ui.js, các view khác.
## Yêu cầu chi tiết
1. Treemap: dữ liệu = đúng danh sách datastore đang hiển thị sau bộ lọc của trang (dùng mảng đã lọc trang đang có, không gọi API mới). Ô: diện tích = capacityGB (đọc tên trường thật trong infra.js / `routers/infra.py`), nền `chartAlpha(màu mức, 0.25)` (ok/warn/bad/crit từ palette; mức không rõ → `p.other`), viền `p.divider`, nhãn màu `p.text`: `glyph tên\nxx,x %`. Ô < 1 % tổng capacity gộp thành một ô “Khác (N datastore)” mức = mức xấu nhất trong nhóm. Nhóm cấp 1 theo vCenter nếu > 1 vCenter, ngược lại phẳng. Tooltip `tipText`: tên, vCenter, dung lượng / đã dùng (GB/TB vi-VN), %, mức. Bấm ô (không phải Khác) → chọn datastore đó trong danh sách bằng đúng hàm chọn dòng trang đang dùng. `<details class="ds-tm">` mặc định đóng, summary "Bản đồ dung lượng"; câu hỏi `panel-sub`: "Datastore nào chiếm nhiều dung lượng và đang đầy?". Chỉ khởi tạo ECharts khi mở details (sự kiện `toggle`), dispose khi render lại. Bảng thay thế trong `<details class="chart-table">`: Datastore · vCenter · Dung lượng · % dùng · Mức (uiLevelPill), sắp theo dung lượng giảm. ≤ 480 px: chỉ bảng.
2. Bảo hành theo quý (hardware.js): dữ liệu từ danh sách `/api/hardware` trang đã tải (trường `warranty.dellEnd`, xem `backend/app/hardware/service.py:184-201`). Cột: "Đã hết" (dellEnd < hôm nay), 8 quý tới `Qn/yyyy`, "Không rõ" (không có dữ liệu bảo hành). Chart.js cột qua `uiChart(canvas, () => config)`; "Đã hết" màu `p.crit`? — KHÔNG: màu chuỗi duy nhất `chartSeriesColor(0)`, riêng "Không rõ" `p.other`; mức nói bằng chữ trong `panel-sub`. Câu hỏi: "Bao nhiêu máy hết bảo hành Dell trong 2 năm tới, quý nào dồn nhiều?". Xem bảng tự động (uiChartTablePlugin). Không có máy → không vẽ.
## Tiêu chí hoàn thành
- [ ] `node --check` infra.js, hardware.js; `cd backend && /tmp/claude-0/venv/bin/python -m pytest tests/test_frontend_api_usage.py tests/test_frontend_links.py -q` pass (bỏ file không tồn tại).
- [ ] Báo cáo diff + output; ghi rõ ECharts vendor có treemap hay không.
## Ghi chú
- Escape mọi tên từ vCenter / OME (tipText đã escape; nhãn ECharts là text, không HTML).
- Hook Impeccable: lỗi thật thì sửa, không tắt.
