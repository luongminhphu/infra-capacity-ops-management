# P-6b: Sửa Gate 2 của P-6 (Back / Forward toàn app)
## Mục tiêu
Mọi cú chuyển trang do người dùng bấm (menu, tab, Ctrl K, link mã trong view) tạo đúng một mục lịch sử, không mang `?query` cũ, hỏi trước khi bỏ dữ liệu chưa lưu (mọi loại form bẩn); "Ở lại" không làm hỏng stack.
## Bối cảnh cần biết
- Commit P-6: `3ab3a1a` (đọc `git show 3ab3a1a` và brief `.vibe/tasks/P-6.md` trước).
- `.vibe/CHALLENGES.md` mục "Gate 2 P-6": F1–F7, A2 — quyết định đã chốt, làm đúng như ghi.
- Quy tắc CLAUDE.md 12 (một cửa, không vá từng nơi), 13.
## Phạm vi
- Được sửa: `frontend/js/app.js`, `routes.js`, `ui.js`, `views/entity.js`, `views/spend.js`, `views/spend_docs.js`, `views/spend_workspace.js`, `views/executive.js`, `views/solution.js`, view khác chỉ khi đổi `navigateTo(` → `goPage(` hoặc đổi listener `hashchange`; `backend/tests/test_frontend_*.py` (kiểm tĩnh mới).
- KHÔNG sửa: backend app, `spend_quote.js` ngoài việc đổi listener (không thêm liên kết / nút cho Giải pháp & báo giá).
## Yêu cầu chi tiết
1. F1: `goPage(id, opts)` là cửa duy nhất cho chuyển trang do người dùng: `await uiMayLeave()` (không đi nếu từ chối), đóng dialog đang mở, pushState không mang query. Mọi `navigateTo(` trong `views/*.js` đổi sang `goPage(` (grep đếm trước/sau, ~9 nơi). Thêm kiểm tĩnh: `views/*.js` không chứa `navigateTo(` (ngoại lệ ghi lý do).
2. F2 + F6: mỗi mục lịch sử của app có `history.state.idx` (tăng dần, ghi lúc push, giữ ở `replaceState`). "Ở lại" sau Back/Forward → `history.go(idxCũ - idxMới)` với cờ bỏ qua đúng một hashchange; sau link thường / `location.hash =` → `history.back()` cùng cờ. Bỏ `pushState(e.oldURL)`, bỏ timer 50 ms. Chi tiết Tài chính ở < 1024 px (`#spDialog` qua `uiPaneOrDialog`) dùng cùng cơ chế `uiSheet` (push khi mở, Back đóng, đóng bằng nút thì `history.back()`), bỏ nhánh riêng trong hashchange.
3. F3: `uiHasUnsaved()` ở `ui.js` = `uiDirty` + các nguồn đăng ký (`uiRegisterUnsaved(fn)`) — `spend_docs.js` đăng ký `dbIsDirty`, `solution.js` đăng ký `solState.dirty` / `scState.dirty`. `beforeunload` và `uiMayLeave` dùng chung hàm này.
4. F4: router phát `window` event `ico:navigated` (detail: hash) sau khi đã cho đi; listener `hashchange` của `spend.js:~69`, `solution.js:~41`, `entity.js:~122` chuyển sang sự kiện này.
5. F5: đang hỏi thì hashchange sau chỉ ghi nhận; khi trả lời, khôi phục về mục của lần hỏi đầu (bằng `idx`).
6. F7: `uiSheet` push `{uiSheet: <id tăng dần>, idx}`; `popstate` đóng khi id khác sheet đang mở.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `node --check` mọi JS sửa; `cd backend && python -m pytest tests -q -k "frontend or menu or routes or home or report_center"` pass (gồm kiểm tĩnh mới)
- [ ] Demo cổng 8827 (`.claude/skills/web-layout/scripts/run_demo.sh`, seed `seed_spend.py --url`; mật khẩu đọc từ file trong script, KHÔNG in ra) + Playwright, chạy lại ca a–g của P-6 và thêm:
  - h: Capacity → Ctrl K chọn một trang → Back về Capacity.
  - i: `#/budget/opex?q=x` → bấm mã hồ sơ chứng từ → URL không còn `q=x`, Back về Opex.
  - j: form bẩn trong dialog → Ctrl K chọn trang → hỏi; "Ở lại" giữ dữ liệu.
  - k: form bẩn → bấm Back → "Ở lại" → Back lần nữa vẫn hỏi, Forward bị cắt không xảy ra (độ dài `history.length` không tăng).
  - l: Hồ sơ chứng từ đang sửa đoạn → Back → hỏi.
  - m (390 px): mở chi tiết Opex → Back đóng, Back lại về trang trước; mở chi tiết → bấm nút đóng → Back về trang trước (không phải mở lại chi tiết).
  - n: Back hai lần nhanh khi đang hỏi → "Ở lại" → URL khớp màn hình.
- [ ] Báo cáo: file sửa, số `navigateTo(` trước/sau, output lệnh, đường dẫn script / ảnh.
## Ghi chú / bẫy đã biết
- `uiSheet` hiện có ở `ui.js` ~64–97; đọc kỹ trước khi dùng lại.
- Không đổi hành vi `navigateTo` khi gọi từ router (deep link / popstate) — nó không push.
- Hook Impeccable chạy sau mỗi lần sửa file giao diện.
