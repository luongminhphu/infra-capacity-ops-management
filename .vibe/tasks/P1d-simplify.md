# P1d-simplify: sửa điểm /simplify (hành vi giữ nguyên)
## Mục tiêu
Gọn code P1d theo quy tắc 12, không đổi hành vi nhìn thấy (trừ thống nhất định dạng % nói dưới).
## Phạm vi
ui.js, views/{backup.js, backup_diagnose.js, contention.js (chỉ dòng đọc --bg-elevated), infra.js, itsm.js, hardware.js}, frontend/css/modules.css, backend/app/backup/{diagnose.py, service.py}, backend/tests/test_backup_heatmap.py.
## Yêu cầu
1. ui.js: handle của `uiEChart` có thêm `destroy()` = `dispose()`; `uiEChart.draw` và `uiChart` onTheme tự dispose / destroy khi `!el.isConnected` (biểu đồ bị bỏ lại khi rời trang không giữ observer). `chartPalette()` thêm `bg` (= `--bg-elevated`); tooltip trong `uiEChart` và `bkdHeatDraw` / `ctHmDraw` dùng `p.bg` thay getComputedStyle riêng.
2. backup.js: bỏ ngoại lệ `st.diag.hm` trong `bkDestroyCharts` — heatmap lưu vào nơi vòng lặp chung đã destroy (ví dụ `st.charts.hm`), `bkdHeatDraw` không dispose hai nơi. Thêm `bkdSetDay(day)` dùng chung cho listener `#bkdDay` và click ô heatmap. `multi` / `dm` / `lbl` tính một lần (helper nhỏ); `max` của visualMap tính ngoài build.
3. diagnose.py: helper `_window(day)` dùng chung `_history` và `heatmap`; trong `heatmap` giữ dict `total[k]` cộng trong vòng lặp thay `sum(...)` lặp lại; `heatmap.scopeNote` đặt trong `diagnose()` (cạnh scopeNote hiện có, cùng câu tiếng Việt hiện ở service.py) → service.py chỉ còn một khối `if owner is not None`. Test giữ nguyên số, chạy lại.
4. infra.js: `infraSize` → dùng `uiBytes(gb * 1024 ** 3)` (đọc uiBytes để chắc đơn vị) hoặc nếu khác định dạng mong muốn thì một helper; định dạng % một helper duy nhất (`fmtPct` của core.js nếu khớp '85,0%', có kiểm null) dùng ở 3 chỗ (không còn ' %' có dấu cách); `tmList` khai trong `infraState` hoặc `infraDatastores` trả `{html, list}`; bỏ dispose trùng (giữ một nơi).
5. itsm.js: tháng hiện tại theo `uiTodayVn().slice(0,7)`; nếu `itsmPvMonths` dùng lại được thì dùng chung một helper; `months` + `by` dựng một lần cho cả bảng và biểu đồ. Options Chart.js qua `uiChartBase(pal, …)` (ui.js) như capacity.js.
6. hardware.js: helper `qIdx(iso)`; hằng tên cho chỉ số cột "Sau 2 năm" / "Không rõ"; options qua `uiChartBase`.
7. modules.css: `.bd-hm` và `.ds-tm-chart` (cùng luật) gộp thành một class dùng cho cả hai view.
## Tiêu chí
- [ ] `cd backend && /tmp/claude-0/venv/bin/python -m pytest tests/test_backup_heatmap.py tests/test_backup_diagnose.py tests/test_backup_diagnose_api.py tests/test_backup_diagnose_flex.py tests/test_frontend_api_usage.py -q` pass; pyflakes diagnose.py service.py sạch; `node --check` mọi JS sửa.
- [ ] Báo cáo diff + output; điểm nào bỏ qua thì nói lý do.
## Ghi chú
Bộ pytest đầy đủ có thể đang chạy nền: không chạy cả bộ. Hook Impeccable: lỗi thật thì sửa.
