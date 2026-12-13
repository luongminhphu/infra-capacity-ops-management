# P1c-3e: So sánh báo giá + Quản lý dự án: bàn làm việc có URL, Back về danh sách
## Mục tiêu
Mở một gói báo giá (`#/procure/quotes`) hoặc một dự án (`#/procure/renovations`) đổi URL thành `?code=<mã>` (+ `&tab=` cho gói báo giá), Back của trình duyệt / điện thoại về danh sách, link sâu mở đúng gói / dự án, và điểm gõ ở form đánh giá NCC / form hạng mục không mất im lặng.
## Bối cảnh cần biết
- PLAN.md "PLAN P1" D6 (bàn làm việc giữ toàn chiều rộng: có tab hoặc form nhập nhiều dòng là nội dung chính), D7. CHALLENGES.md "Gate 1 P1c-3" F4, Q3.
- Hiện tại: `renderQuotesPage` / `renderRenovationsPage` mở lại `qtState.current` / `rnState.current` nếu có (spend_quote.js ~178, spend_renovation.js ~20), nên Back về URL danh sách vẫn hiện gói — **URL phải là nguồn duy nhất**: đầu hàm `render*Page` đọc `code` từ `uiHashParams()`; có code → mở chi tiết (không nạp danh sách); không có → đặt `current = null` và vẽ danh sách.
- `spend.js::spOpenLink` hiện mở `BG-` (qtOpen) và `CTVP-` / `DAIT-` (rnOpen) qua `SP_LINK_RE`; sau thay đổi này hai trang tự đọc `?code=` nên bỏ hai nhánh đó khỏi `spOpenLink` (tránh mở hai lần). Kiểm link Inbox / agenda / Ctrl+K / email trỏ tới mã BG / CTVP / DAIT ở đâu (grep frontend + backend: `spend-quotes`, `spend-renovations`, `procure/quotes`, `procure/renovations`) và chắc chúng mang `?code=` trên đúng route; route cũ `#/spend-quotes?code=` vẫn phải chạy (PATH_ALIASES đã có hay không — kiểm).
- Router: đổi `?` trong hash đi qua `hashchange` → `navigateTo` (app.js ~420), đã hỏi khi `uiHasUnsaved()`. `uiSetHashParams` dùng replaceState (không render lại) — dùng cho `tab`.
- `ui.js`: `uiRegisterUnsaved(isDirty, clear)` (~453), `uiTrackDirty(root)` (~431), `uiHasUnsaved` / `uiMayLeave`.
- Quy tắc CLAUDE.md 5, 6 (web-layout), 12, 13. Skill: web-layout, spend-module.
## Phạm vi
- Được sửa: `frontend/js/views/spend_quote.js` (chỉ phần So sánh báo giá), `spend_renovation.js`, `spend.js` (chỉ `spOpenLink`), `.claude/skills/web-layout/scripts/` (thêm một kịch bản Playwright nhỏ `workbench_audit.js` hoặc mở rộng detail_audit — chọn cách gọn), `frontend/css/modules.css` cuối file nếu cần.
- KHÔNG sửa: backend, ui.js, app.js, trang spend khác (NCC, Opex…).
## Yêu cầu chi tiết
1. Bấm dòng / Enter trên danh sách gói → `location.hash = '#/procure/quotes?code=<mã>'` (một mục lịch sử). Tương tự dự án `#/procure/renovations?code=<mã>`. Nút "Danh sách gói" / "back" trong chi tiết → `history.back()` nếu mục trước là danh sách cùng trang, ngược lại `location.hash` về danh sách (không để hai mục trùng). Gợi ý: kiểm `history.state` / so `document.referrer` không dùng được — cách đơn giản: luôn `location.hash = <list>` là chấp nhận được nếu Back sau đó không quay lại gói (kiểm thực tế, chọn cách đúng và ghi lý do).
2. Đổi tab gói báo giá → `uiSetHashParams({ tab })`; vào trang với `?tab=eval` mở đúng tab; tab không hợp lệ → `quotes`.
3. Tạo gói mới / sửa xong → điều hướng tới `?code=` của gói. Xoá gói / dự án, hoặc `qtOpen` / `rnOpen` lỗi (404 / 403) → báo lỗi và về URL danh sách (không để mục lịch sử `?code=<đã xoá>` mở lại gói).
4. `spend_renovation.js` ~123 (nút sang gói báo giá): thay mẹo `qtState.current = …` bằng `location.hash = '#/procure/quotes?code=<mã>'`.
5. Chặn chưa lưu: form đánh giá NCC (`#qtCrit` điểm / trọng số, `#qtEval` kết luận) và form hạng mục / ô nhập inline của dự án (đọc `spend_renovation.js` để tìm) đăng ký `uiRegisterUnsaved` (hoặc `uiTrackDirty` nếu phù hợp) để Back / đổi trang / đổi tab / bấm "Danh sách" hỏi trước khi bỏ. Lưu thành công thì xoá cờ. Control lưu ngay có `data-nodirty`. Đổi tab trong cùng gói khi có điểm chưa lưu: hỏi (`uiMayLeave`).
6. Bỏ chú thích cũ "keeps its full-width page" nếu sai; comment một dòng nêu D6.
7. Kịch bản Playwright (cần demo đã seed theo P1c-3-0: run_demo.sh + seed): ở 1440 và 390: (a) bấm gói đầu → URL có `?code=`; (b) Back → URL danh sách và danh sách hiện, không phải gói; (c) vào thẳng `#/procure/quotes?code=<mã>&tab=eval` sau reload → đúng gói, đúng tab; (d) gõ một điểm ở tab Đánh giá rồi Back → hộp hỏi `#uiConfirm` hiện, chọn ở lại thì vẫn ở gói và điểm còn; (e) cùng (a)(b)(c) cho dự án. In bảng pass / FAIL, exit 1 khi FAIL.
## Tiêu chí hoàn thành (dán output)
- [ ] `node --check` các file đã sửa.
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests/test_frontend_markup.py tests/test_frontend_api_usage.py tests/test_frontend_links.py tests/test_frontend_navigation.py tests/test_report_center.py -q -p no:warnings` pass.
- [ ] Kịch bản Playwright ở mục 7: mọi ca pass (dán bảng).
- [ ] `node .claude/skills/web-layout/scripts/ui_audit.js` cho `#/procure/quotes`, `#/procure/quotes?code=…`, `#/procure/renovations`, `#/procure/renovations?code=…` ở 1440 + 390: 0 finding (xem SKILL.md web-layout cách chạy).
- [ ] Hook Impeccable không báo lỗi mới.
## Bẫy
Không git stash / checkout / commit, không in biến môi trường. Python: `/home/user/venv/bin/python` (PATH=/home/user/venv/bin:$PATH cho run_demo.sh). Tắt demo server đúng PID mình bật. Mã gói / dự án là dữ liệu: escape khi đưa vào HTML; không `encodeURIComponent` thủ công cho tham số path của api (quy tắc 13) — hash thì dùng URLSearchParams / `uiSetHashParams`.
