# P1d-2a: Heatmap lỗi backup (client × ngày) trong Chẩn đoán lỗi
## Mục tiêu
`diagnose_report` trả thêm khoá `heatmap`; trang Backup → Chẩn đoán lỗi vẽ heatmap ECharts client × ngày 14 ngày, cùng nguồn số với cột "14 ngày gần nhất".
## Bối cảnh cần biết
- Quyết định: D-d1, D-d2, D-d4 trong .vibe/PLAN.md (mục P1d). Challenge Gate 1 P1d F1–F3, Q2 trong .vibe/CHALLENGES.md — đọc kỹ.
- Quy tắc CLAUDE.md: 8 (không N+1), 9 (VM / client kèm IP), 11 (test có số cụ thể), 12, 13, 5, 6.
- Skill: `netbackup-api`, `web-layout`.
- Mẫu heatmap: `frontend/js/views/contention.js::ctHmDraw` (uiEChart, `<details class="chart-table">`, ≤ 480 px chỉ bảng, ▲ trên ô vượt ngưỡng).
## Phạm vi
- Được sửa: `backend/app/backup/diagnose.py`, `backend/app/backup/service.py` (`diagnose_report`), test mới `backend/tests/test_backup_heatmap.py`, `frontend/js/views/backup_diagnose.js`, cuối `frontend/css/modules.css` nếu cần.
- KHÔNG sửa: route mới, SQL mới, `analysis.py`, PDF / Excel chẩn đoán, các trang backup khác.
## Yêu cầu chi tiết
1. `diagnose.py`: hàm thuần `heatmap(jobs, day, owner_clients=None, top=30)`. Dùng ĐÚNG `_units(jobs)` (leaf job, đã kết thúc, bỏ lỗi đã retry OK) và cùng cách bucket ngày VN theo endTime như `_history`; cửa sổ = `BASELINE_DAYS` ngày kết thúc ở `day` (cùng danh sách ngày `_history` trả). Hàng = (`nbuKey`, `_ck(j)`), tên hiển thị = clientName của job gần nhất. Lọc `owner_clients` (nếu không None) TRƯỚC, rồi sắp theo (số lỗi ngày `day` giảm, tổng 14 ngày giảm, tên tăng) và cắt `top`. Trả `{days:[iso...], rows:[{nbuKey, client, total, today}], values:[[rowIdx, dayIdx, n] chỉ n>0], clientsTotal, otherFailed}`.
2. `service.diagnose_report`: `out["heatmap"] = dg.heatmap(jobs, day, owner_clients=owner)`; gắn IP cho rows bằng `vm_ip.attach(db, rows, vm_key="client", vc_key=None)` (gộp vào lời gọi attach hiện có nếu được, không gọi hai lần cho cùng dòng). Khi lọc owner, `heatmap["scopeNote"]` = câu tiếng Việt nói cột 14 ngày phía trên vẫn tính toàn hạ tầng.
3. Test `test_backup_heatmap.py` (hàm thuần, job dựng tay, số cụ thể): job cha (có con) không tính; lỗi có retry OK trong RETRY_WINDOW không tính; job bắt đầu 23:30 kết thúc lỗi 00:30 giờ VN rơi vào ngày sau; owner lọc trước top (client của owner ngoài top-N toàn cục vẫn hiện); tổng mỗi cột (top đủ lớn, không owner) == `history[i].failed` của `diagnose(...)` cùng ngày; `clientsTotal` / `otherFailed` đúng; cùng client trên 2 nbuKey là 2 hàng. Đọc `_units`, `_history`, `_ck`, `RETRY_WINDOW` trước khi viết test.
4. `backup_diagnose.js`: panel "Client lỗi theo ngày" ngay dưới cột 14 ngày; `panel-sub` = câu hỏi: "Client nào lỗi lặp lại trong 14 ngày, và ngày đang xem có client mới lỗi không?"; trục Y = client (kèm tên server NBU khi có >1 nbuKey), trục X = ngày dd/mm; màu `p.seq` theo n; cột ngày đang xem có viền / nhãn đậm; tooltip qua `tipText` (client, IP, ngày, số lỗi). Bấm ô → chuyển trang chẩn đoán sang ngày đó (dùng đúng cơ chế đổi ngày trang đang có). `<details class="chart-table">` bảng: Client · IP · từng ngày? → không: bảng Client · IP · Lỗi ngày đang xem · Tổng 14 ngày. Dòng chú thích nếu `otherFailed > 0`: "Còn N client khác với M lần lỗi không hiện." Hiện `scopeNote` nếu có. Không có lỗi → `uiNote`.
## Tiêu chí hoàn thành
- [ ] `cd backend && /tmp/claude-0/venv/bin/python -m pytest tests/test_backup_heatmap.py tests -k "diagnose or heatmap" -q` pass.
- [ ] `/tmp/claude-0/venv/bin/python -m pyflakes backend/app/backup/diagnose.py backend/app/backup/service.py backend/tests/test_backup_heatmap.py` sạch.
- [ ] `node --check frontend/js/views/backup_diagnose.js`; `pytest tests/test_frontend_api_usage.py -q` pass.
- [ ] Báo cáo: diff tóm tắt + output lệnh.
## Ghi chú / bẫy
- Không chạm NetBackup (chỉ đọc DB qua dữ liệu đã có). Escape mọi chuỗi (tên client từ NBU).
- Hook Impeccable chạy sau khi sửa file giao diện: lỗi thật thì sửa.
- Một task khác đang sửa song song `ui.js`, `health_score.js`, `sla.js`, `infra.js`: không đụng các file này. Nếu thêm CSS, chỉ thêm khối mới ở cuối modules.css với tiền tố `.bd-hm`.
