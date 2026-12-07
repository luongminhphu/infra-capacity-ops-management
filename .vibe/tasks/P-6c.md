# P-6c: Sửa Gate 2 vòng 2 của Back / Forward
## Mục tiêu
Đóng các lỗ còn lại sau P-6b: dữ liệu Hồ sơ chứng từ sửa bằng click không mất khi đóng / Back trên điện thoại; lịch sử đúng sau reload và khi có mục thiếu `idx`; từ chối rời trang không làm mất dialog / selection.
## Bối cảnh cần biết
- Commit `b608aa3` (P-6b) — đọc `git show b608aa3` trước.
- `.vibe/CHALLENGES.md` mục "Gate 2 P-6b vòng 2" — quyết định đã chốt, làm đúng như ghi.
- Script chứng minh của Fable trong scratchpad `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/fable_g2b.js`, `fable_g2c.js`, `fable_g2d.js`; script ca a–n: `p6b.js`.
## Phạm vi
- Được sửa: `frontend/js/ui.js`, `app.js`, `views/spend_docs.js`, `views/spend.js`, `views/owner_portal.js`, `backend/tests/test_frontend_navigation.py`.
- KHÔNG sửa: backend app, `routes.js`.
## Yêu cầu chi tiết
1. `uiMarkDirty(root)` cạnh `uiTrackDirty`: đánh dấu dialog bẩn khi `root` nằm trong `#spDialog`. Gọi từ mọi sửa bằng click của `spend_docs.js` (cắt / nối trang `dbCut`, đổi loại, liên kết…). `uiRegisterUnsaved(dbIsDirty, <hàm xoá trạng thái dirty của db>)`.
2. `uiHist.sheet` khởi tạo từ `history.state?.uiSheet` (hoặc lớn hơn) để id không lặp sau reload.
3. `owner_portal.js`: mọi `history.replaceState(null, …)` → `uiReplaceHash`. Trong hashchange: nếu là bước lịch sử tới mục không có `idx`, "Ở lại" không dùng `history.go(stable - idx)` đoán hướng (gán idx cho mục đó bằng replaceState rồi giữ nguyên trang hiện có, hoặc cách đơn giản nhất mà đúng — ghi lại).
4. Popstate và hashchange không cùng gọi `uiRestore()` cho một câu trả lời "Ở lại".
5. Bỏ `spCloseDialog()` / `$('#spDialog').close()` đứng trước `goPage` ở `spend.js` (~63), `spend_docs.js` (~139, ~227); `dbState.selected` chỉ đổi khi `goPage` trả true.
6. Kiểm tĩnh: `views/*.js` không gọi `history.pushState` / `history.replaceState` (ngoại lệ ghi lý do trong test).
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `node --check` mọi JS sửa; `cd backend && python -m pytest tests -q -k "frontend or menu or routes or home or report_center or owner"` pass
- [ ] Demo cổng 8830 (mật khẩu đọc từ file trong script, KHÔNG in ra) + Playwright: chạy lại `p6b.js` (a–n) và các ca của Fable: (F1) 390 px Hồ sơ chứng từ → bấm vạch cắt → × → hỏi; "Ở lại" giữ vạch cắt; Back cũng hỏi; "Bỏ" → `uiHasUnsaved()` false. (F2) Hôm nay → mở việc → reload → mở việc → "Về danh sách việc" một lần đóng. (F3) `#/owner/review/<id>` (nếu demo có) hoặc mục không idx giả bằng `history.replaceState(null…)` → goPage → form bẩn → Back → "Ở lại" → hash khớp trang hiển thị. (5) Từ chối khi bấm mã từ chi tiết Opex bẩn → dialog vẫn mở.
- [ ] Báo cáo: file sửa, output lệnh, kết quả từng ca.
## Ghi chú / bẫy đã biết
- Không đổi `uiMayCloseDialog` sang `uiHasUnsaved()` (desktop hỏi nhầm).
- Hook Impeccable chạy sau mỗi lần sửa file giao diện.
