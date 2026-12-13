# TL-10b: View — sửa Gate 2 + /simplify theo helper mới
## Bối cảnh: CHALLENGES "TL" (G2-F1…F9, Q1, Q2, dòng /simplify); TL-10a đã đổi helper (đọc ui.js thật: `uiDuration`, `uiTimelineHtml({table,note,read,legend,levels,changeTag})`, `uiTimelineDraw` opts `bucket`, `fit`, `describedBy`, nhóm cộng `n`/`followed`, uiEChart tự dispose). Quy tắc 6, 7, 9, 12, 13.
## Phạm vi: `frontend/js/views/{incidents,entity,rollout,sla,backup_diagnose,backup_appliance,lifecycle}.js`, `frontend/css/modules.css` (chỉ phần liên quan). Không backend.
## Yêu cầu
1. Mọi chỗ gọi `uiTimelineHtml` sang object; câu cách đọc đưa vào `read` (bỏ `[data-tl-read]` tự gỡ ở V1/V2; V5/Flex/V6 chuyển câu cách đọc khỏi `note`); bỏ tự gán aria-describedby ở view (dùng `describedBy`).
2. Dispose: bỏ các dòng "dispose nếu có rồi null" thừa nhờ uiEChart; giữ dispose khi rời trang / đóng `<details>`; thống nhất `destroy()`. backup_diagnose: bỏ `bkdTlClear` thừa (chỉ giữ chỗ cần), không `delete` lệch `bkDestroyCharts`.
3. `incDuration` → dùng `uiDuration` (giữ "chưa có" nếu nơi gọi cần); `bkdSpan` xoá, backup_appliance dùng `uiDuration`.
4. V1 (G2-F1, F8): `opts.bucket = tl.bucketMinutes*6e4`; trục `min` = đầu bucket đầu (`Date.parse(tl.points[0].t)` hoặc since làm tròn xuống bucket), `max` = max(until, đầu bucket cuối + bucket); câu cách đọc khi bucket ngày ghi "ngày theo giờ Việt Nam"; tooltip dùng tiện ích helper (không tự viết '+ 1 giờ' / 'cả ngày').
5. Timeline 30 ngày Sự cố (G2-F3): làn "Thay đổi" lấy từ `chg.timeline.points` (điểm đếm, mỗi điểm `n`, gộp mọi làn của server thành một làn, `bucket` theo server), làn "Sự cố" từng sự cố như cũ; bỏ `since` / ghi chú cắt 1.000 cho chart (bảng vẫn từ items + ghi chú cắt nếu `truncated`); trục mặc định 30 ngày. Cache dữ liệu timeline 30 ngày trong `incState` (không gọi lại khi đổi bộ lọc danh sách; làm mới khi đổi Owner / đồng bộ — theo cách `incState.stats` đang làm). `incTimelinePanelHtml` trả `{html, pts}` thay vì ghi `incState.tl`.
6. V2 (Q1, Q2, G2-F6): trục bao mọi sự kiện + thay đổi (`fit` hoặc min/max tường minh có Mở − 1 giờ); chú giải dải "Xử lý (từ lúc mở)".
7. V4 (G2-F4): bỏ đếm cặp hiện tại; thay bằng "<k> cửa sổ chưa kết thúc trùng giờ trên cùng phạm vi" — chỉ cửa sổ `endsAt > now`, cùng `scope` + `scopeId` (khoá thật — kiểm tên trường trong response), hoặc một bên phạm vi Toàn bộ; k = 0 → bỏ vế.
8. V5 (G2-F9): mốc lỗi đầu / cuối = `d.timeline[0]` / phần tử cuối, không so chuỗi; trục `fit`.
9. rollout: nhóm đợt một lần trong `roDetailHtml`, truyền cho `roGridHtml`; "bắt đầu sớm nhất" một hàm dùng chung (sửa `roWaveSpan` dùng min thật); `roDm` → `uiDateTime(d,'date').slice(0,5)`; sla.js số ngày tương tự.
10. lifecycle: lọc `lcMatch` một lần, truyền cho timeline và bảng.
## Tiêu chí
- [ ] `node --check` mọi file sửa; `cd backend && .venv/bin/python -m pytest tests/test_frontend_api_usage.py -q`; grep `bkdSpan|data-tl-read|incState.tl =` không còn.
- [ ] DEMO (PATH=backend/.venv/bin:$PATH run_demo.sh, cổng riêng) Playwright 1440 + 390 sáng + tối, và 1100: `#/incidents`, `#/incidents/changes` (days 7 và 30), một sự cố, `#/incidents/rollout` (tạo kế hoạch nếu chưa có), `#/incidents/maintenance` (tạo cửa sổ), `#/backup/diagnose` (mở / đóng / mở lại cụm, xem ngày cũ), `#/backup/appliance`, `#/security/lifecycle`; console sạch; `ui_audit.js` 0 lỗi; đếm instance sau 10 lần chọn sự cố. Ảnh ghi đè `.vibe/shots/tl*-…`.
