# P1d-1a: `uiSpark` dùng chung + sparkline ở Điểm sức khoẻ, KPI 12 tháng, thẻ mảng lưu trữ
## Mục tiêu
Một helper sparkline SVG ở `frontend/js/ui.js` thay `hsSpark` (health_score.js), dùng ở 3 chỗ.
## Bối cảnh cần biết
- Quyết định: D-d2, D-d3, D-d5 trong .vibe/PLAN.md (mục "P1d — kế hoạch chi tiết"). Challenge F12 (null, min/max theo chuỗi).
- Quy tắc CLAUDE.md: 5 (UI tiếng Việt), 6 (màu từ token, WCAG AA; chữ / số vi-VN qua `uiNumber`), 12 (không chép lại, xoá `hsSpark`), 13 (gọi API chỉ qua `api.*`).
- Skill: `web-layout`.
## Phạm vi
- Được sửa: `frontend/js/ui.js`, `frontend/js/views/health_score.js`, `frontend/js/views/sla.js` (KPI 12 tháng, `renderKpi…` ~dòng 87–120), `frontend/js/views/infra.js` (CHỈ phần thẻ mảng lưu trữ / storage arrays), cuối `frontend/css/modules.css` nếu cần.
- KHÔNG sửa: backend, hàm render danh sách / khung chi tiết khác, `core.js`.
## Yêu cầu chi tiết
1. `uiSpark(values, { label, w = 90, h = 22, digits = 1, unit = '' })`: `values` = mảng số (null / undefined / NaN bị bỏ qua nhưng giữ vị trí x theo index); < 2 điểm hợp lệ → `<span class="muted-sub">—</span>`. min / max tính trên chính chuỗi (min == max → đường giữa). `stroke="currentColor"`, `role="img"`, `aria-label` = `${label}: ${đầu} → ${cuối}` (số qua `uiNumber`, kèm unit), label được escape. Điểm cuối có một chấm tròn nhỏ r=2 cùng màu.
2. health_score.js: xoá `hsSpark`, gọi `uiSpark(trend.map(p => p[1]), { label: 'Xu hướng 90 ngày' })` — trước đây thang 0–100 cố định; giữ thang cố định 0–100 cho điểm sức khoẻ bằng tuỳ chọn `{ min: 0, max: 100 }` (thêm hai tuỳ chọn này vào uiSpark).
3. sla.js KPI 12 tháng: cột "Xu hướng" hiện `uiSpark(r.vals, {label: r.label, unit})` cạnh tag ↗/↘ hiện có (giữ tag).
4. infra.js thẻ mảng lưu trữ (Sức khoẻ → Mảng lưu trữ): mỗi thẻ thêm sparkline % dùng từ `api.infra.storageHistory(sourceKey, …)` (đọc router `backend/app/routers/infra.py:53` để biết tham số / dạng trả về; chọn khoảng 30 ngày nếu có tham số). Gọi sau khi thẻ đã vẽ, lỗi / không đủ dữ liệu thì để "—", không chặn trang. Nếu một nguồn có nhiều mảng, gọi một lần mỗi nguồn và chia cho các thẻ.
## Tiêu chí hoàn thành
- [ ] `grep -rn hsSpark frontend/js` rỗng.
- [ ] `cd backend && /tmp/claude-0/venv/bin/python -m pytest tests/test_frontend_api_usage.py tests/test_api_catalog.py -q` pass.
- [ ] `node --check` từng file JS đã sửa.
- [ ] Báo cáo: diff tóm tắt + output lệnh.
## Ghi chú / bẫy
- Hook Impeccable chạy sau mỗi lần sửa file giao diện: lỗi thật thì sửa, không tắt hook.
- Không dùng màu hard-code.
