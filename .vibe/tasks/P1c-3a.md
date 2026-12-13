# P1c-3a: OME · Ransomware · Rollout — trang đổi theo `?id=` → danh sách + khung phải / sheet
## Mục tiêu
Ba trang hiện thay cả mount bằng trang chi tiết khi có `?s=&d=` / `?id=`. Đổi sang mẫu chuẩn P1c (MASTER §6): một card `uiListPage` gồm thanh lọc + `.hm-split.hm-sheet` (danh sách `.hm-rows` role listbox bên trái, `.hm-detail` bên phải ≥ 1024 px, sheet toàn màn < 1024 px), link sâu giữ nguyên dạng.
Làm theo thứ tự trong lời gọi (mỗi lời gọi có thể chỉ một trang): **OME** → **Ransomware** → **Rollout**.
## Bối cảnh cần biết
- PLAN.md "PLAN P1" D3, D7 (link sâu ngoài danh sách: khung vẫn hiện mục, không dòng nào chọn, `uiOutOfList` + nút "Xoá lọc"; khung không có ô gõ inline). CHALLENGES.md "Gate 1 P1c-3" F1, F2 (đua kết quả fetch: dùng số thứ tự seq, chỉ ghi khung khi khoá còn là khoá đang chọn), F5, F9; "Gate 2 P1c-2" F1–F3 (đóng sheet điện thoại xoá tham số, vẽ lại không mở lại sheet, `uiSheetKeep`).
- Mẫu tham chiếu đã chuẩn: `frontend/js/views/racks.js` (rkRender / rkDetail / bind), `dc_assets.js`, `dr.js`. Helper ở `frontend/js/ui.js` dòng 35–320: `uiListPage`, `uiListBar`, `uiDetailHead`, `uiDetailActions`, `uiDl`, `uiSheetBar`, `uiSheet`, `uiSheetKeep`, `uiSelHash`, `uiListPick`, `uiRevealSplit`, `uiListKeys`, `uiListSelect`, `uiFocusDetail`, `uiOutOfList` (P1c-3-0), `uiLevelCmp`, `uiRowLevel`. Không sửa ui.js; thiếu helper thì dừng và báo.
- Chi tiết các trang này nạp bất đồng bộ theo khoá (`api.hardware.server(…)`, `api.ransomware.one(id)`, `api.rollout.planDetail(id)`): mỗi lần mở tăng seq; kết quả về muộn của khoá cũ bị bỏ. Đổi dòng ở 1440 px không render lại danh sách (chỉ `uiListSelect` + khung), không đổi scrollTop.
- Quy tắc CLAUDE.md: 5, 6 (web-layout; trạng thái 4 mức glyph + nhãn; dòng `hm-r` ghi chữ mức), 7 (escape), 9 (VM kèm IP nếu khung liệt kê VM), 12 (xoá code trang chi tiết cũ không dùng, không chép lại), 13 (chỉ `api.*`). Skill: web-layout.
## Từng trang
### OME — `frontend/js/views/hardware.js`, route list `#/health/servers`, link sâu `#/hardware?s=<nguồn>&d=<id>` (Inbox `backend/app/inbox.py` ~763, thẻ máy chủ entity) và có thể `#/health/servers?s=&d=`
- Danh sách: mỗi máy một dòng (glyph + chữ mức, tên, service tag · model, 1 dòng phụ lý do / bảo hành). Sắp mức xấu nhất trước. Bộ lọc giữ (status / model / days / q, `uiListBar` + select). Hiện 1.000 dòng đầu như cũ.
- Khung: nội dung `hwDetailHtml` hiện tại (đầu khung đổi sang `uiDetailHead` + `uiDetailActions`, bỏ nút "Danh sách máy chủ"), bảng rộng nằm trong `.table-scroll`. Link "Mở thẻ máy chủ" (entity) nếu đã có.
- Chọn dòng ghi `?s=&d=` bằng `uiSelHash`; split `data-sel-param="s,d"`. Kiểm `#/hardware?s=&d=` (route id `hardware`, app.js luôn navigateTo khi id === 'hardware') vẫn mở đúng máy trên trang danh sách (hoặc chuyển hash sang route danh sách bằng replaceState — chọn cách đơn giản, đúng, ghi lý do). Máy ngoài bộ lọc / ngoài 1.000 dòng → D7.
### Ransomware — `ransomware.js`, `#/security/ransomware?id=N`
- Danh sách hệ thống (mức chung + điểm khôi phục / chống lây ngắn + lý do chính). Sắp xếp hiện tại theo cột (`applySort`) → bỏ, dùng mức xấu nhất trước rồi điểm. Khung = `rwDetailHtml` (bỏ link "← Mọi hệ thống", đầu khung chuẩn). Dùng dữ liệu danh sách đã nạp nếu có (như hiện tại), không có thì `api.ransomware.one(id)` (D7).
- File PDF / Excel giữ ở toolbar card.
### Rollout — `rollout.js`, `#/incidents/rollout?id=N`
- Danh sách kế hoạch (trạng thái = `uiTag` + `lv-na` vì không phải mức; tiến độ ngắn). Form "Lập kế hoạch" + xem trước giữ ở trang (dưới card, như hiện tại `#roForm`), không vào khung.
- Khung = `roDetailHtml` (đầu chuẩn, hành động PDF / Excel / Đóng / Xoá trong `uiDetailActions`, phá huỷ cuối). Select "Đánh dấu…" lưu ngay → `data-nodirty`. Sau đánh dấu / mở cửa sổ / đóng: nạp lại khung của kế hoạch đó (seq), và cập nhật dòng danh sách (vẽ lại danh sách bọc `uiSheetKeep`). Xoá: về danh sách, xoá `?id=` (điện thoại: đóng sheet đúng lịch sử). Tạo xong: chọn kế hoạch mới (`?id=`).
## Phạm vi
- Được sửa: `frontend/js/views/hardware.js`, `ransomware.js`, `rollout.js`; `frontend/css/modules.css` (cuối file, chỉ khi cần; xoá CSS không còn dùng của trang chi tiết cũ); `.claude/skills/web-layout/scripts/detail_audit.js` (thêm 3 dòng PAGES, có `outHash` cho OME và Ransomware nếu dựng được mục ngoài lọc); `docs/huong-dan-chi-tiet.md` (câu mô tả cách mở chi tiết của 3 trang, nếu có).
- KHÔNG sửa: backend, ui.js, app.js, trang khác.
## Tiêu chí hoàn thành (dán output thật)
- [ ] `node --check` 3 file.
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests/test_frontend_markup.py tests/test_frontend_api_usage.py tests/test_frontend_links.py tests/test_frontend_navigation.py tests/test_report_center.py -q -p no:warnings` pass.
- [ ] Demo (run_demo.sh + seed của P1c-3-0): `ICO_PASS=… node .claude/skills/web-layout/scripts/detail_audit.js --only '<3 hash>'` → không FAIL, không SKIP (dán bảng). Thêm cả các trang cũ một lần cuối để chắc không vỡ (`node detail_audit.js` toàn bộ).
- [ ] `ui_audit.js` 1440 + 390 cho 3 trang (danh sách + một `?id=`): 0 finding; ảnh vào `.vibe/shots/p1c3a-*`.
- [ ] Hook Impeccable không báo lỗi mới.
## Bẫy
- Không git stash / checkout / commit, không in biến môi trường. Python `/home/user/venv/bin/python`; `PATH=/home/user/venv/bin:$PATH` cho run_demo.sh. Tắt demo server đúng PID.
- `uiSetHashParams` trực tiếp khi mở chi tiết làm sheet điện thoại tự mở lại khi vẽ lại → dùng `uiSelHash(params, open)`.
- Vẽ lại cả mount khi lọc / tải lại → bọc `uiSheetKeep(mount)`.
- Bảng trong khung: `.table-scroll` có `role="region" tabindex="0" aria-label`.
