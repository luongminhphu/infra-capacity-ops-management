# P1d-1b: ServiceDesk — cột nhóm VM theo tháng (12 tháng)
## Mục tiêu
Panel "Thống kê 12 tháng" ở Quy hoạch → Nhu cầu hạ tầng (`itsm.js::itsmStatsHtml`) có biểu đồ cột nhóm số VM theo tháng cho 3 loại (cấp mới / nâng cấp / xoá VM), giữ bảng hiện có.
## Bối cảnh cần biết
- D-d1, D-d2, D-d3 (.vibe/PLAN.md mục P1d); Challenge Gate 1 P1d F12: `byMonth` chỉ có tháng có yêu cầu → tự điền đủ 12 tháng (từ `s.since` tới tháng hiện tại) bằng 0; cột NHÓM, không chồng.
- Quy tắc: 5, 6 (màu `chartSeriesColor(i)`, số vi-VN), 12, 13. Skill `web-layout`.
- Chart.js qua `uiChart(canvas, () => config)` (config dạng hàm để đổi theme); “Xem bảng” tự động do `uiChartTablePlugin` — vì panel đã có bảng tháng, đặt `plugins: { icoDataTable: false }` và giữ bảng hiện có làm bảng thay thế (đặt bảng trong `<details class="chart-table"><summary>Xem bảng</summary>…` ngay dưới canvas). Xem cách trang khác dùng uiChart (ví dụ `views/executive.js` chartExecTrend) và destroy chart cũ khi render lại (`destroyChart` / handle `.destroy()`).
## Phạm vi
- Được sửa: `frontend/js/views/itsm.js` (chỉ `itsmStatsHtml` + chỗ gọi vẽ chart sau khi mount), cuối `frontend/css/modules.css` nếu cần (chiều cao khung canvas; tái dùng class có sẵn như `.infra-chart` nếu hợp).
- KHÔNG sửa: hàm render danh sách / khung chi tiết của itsm.js (P1c-3 sẽ đụng), backend.
## Yêu cầu chi tiết
1. `panel-sub` thêm câu hỏi: "Mỗi tháng tạo, nâng cấp, xoá bao nhiêu VM?".
2. Nhãn trục X `mm/yyyy`; giá trị = `m[k].vms` (đọc `itsmKindCell` / backend `itsm/process.py::stats` để chắc tên trường); tooltip số vi-VN.
3. Không có yêu cầu nào trong 12 tháng → không vẽ canvas, giữ uiEmptyRow hiện có.
## Tiêu chí hoàn thành
- [ ] `node --check frontend/js/views/itsm.js`; `cd backend && /tmp/claude-0/venv/bin/python -m pytest tests/test_frontend_api_usage.py -q` pass.
- [ ] Báo cáo diff + output.
## Ghi chú
- Hook Impeccable: lỗi thật thì sửa. Một task khác có thể đang sửa modules.css: đọc lại ngay trước khi sửa, chỉ thêm khối mới ở cuối.
