# K-B: /simplify frontend — trang Tuân thủ (quy tắc 12, giữ giao diện)

Chỉ sửa `frontend/js/views/agents.js`, `frontend/css/modules.css` (khối `.ag-*`). Không commit / stash / checkout. Hook Impeccable: lỗi thật thì sửa.

1. Bỏ `cmpDate` (dùng `uiDateTime(x, 'date')` — đã trả '—' khi rỗng); `uiPill('bad','CẢNH BÁO')` → `uiLevelPill('bad')`.
2. Lớp không có CSS `ag-chip`, `ag-frame`: bỏ. `.ag-spacer` → dùng `src-spacer` sẵn có, xoá luật `.ag-spacer`. Thanh chọn `.ag-pickbar*` → dùng `.sp-pickbar*` sẵn có (kiểm `modules.css` ~1607) và xoá luật `.ag-pickbar*`, giữ hiển thị như cũ ở 1440 (390 theo hành vi `sp-pickbar`).
3. Backend sắp đổi: PUT `/appliance-rules` trả `{ok: true}` (không còn `pendingRebuild`) và `/appliances` không trả `pendingRebuild` → bỏ biến `pending` / nhánh điều kiện hằng; lưu quy tắc luôn hiện "Đã lưu. Áp dụng ở lần dựng sổ CI kế tiếp."; miễn trừ / appliance chỉ `cmpReload()`.
4. Hiệu năng: `redrawTable` và chọn tất cả tính `cmpRows()` một lần rồi truyền cho `cmpTable(rows)`; `uiSetHashParams` của ô tìm vào trong debounce 250 ms; ô tìm tab không khớp (`cmpUq`) có debounce như `cmpQ`; đổi multi-select chỉ `redrawTable()` (+ vẽ lại widget nếu cần), không `full()`; `cmpAgents()` đưa ra ngoài vòng lặp hàng trong `cmpRows`.
5. Không đổi sang `uiKpiStrip` (đổi giao diện thẻ — ngoài phạm vi). Link VM giữ như hiện tại.

Kiểm: `cd backend && python -m pytest tests -q -k "frontend or report_center or api"`; `python scripts/check_api_usage.py`; `node --check frontend/js/views/agents.js`; demo + `ui_audit.js` 1440 + 390 cho `#/conform` 3 tab (ảnh tiền tố `k-` trong scratchpad `agents-ui/`). Báo cáo ngắn.
