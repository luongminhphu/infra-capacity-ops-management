# P1c-3f: Sửa Gate 2 vòng 1 + gom helper chung cho các trang P1c-3
## Mục tiêu
Sửa F2–F6 của CHALLENGES.md "Gate 2 P1c-3 vòng 1" trên mọi trang đã đổi ở P1c-3 (hardware.js, ransomware.js, rollout.js, itsm.js, owners.js, capacity.js phần Phát hiện, spend_quote.js, spend_renovation.js), và đưa phần lặp về helper chung trong `frontend/js/ui.js`. Hành vi giữ nguyên trừ chỗ sửa lỗi.
## Bối cảnh
- Đọc CHALLENGES.md "Gate 2 P1c-3 vòng 1" (từng finding có file:dòng + hướng xử lý), PLAN.md D3 / D6 / D7, `.vibe/tasks/P1c-3a.md`.
- ui.js đã sửa (Opus): `uiSheetKeep(mount)` trả `keep(still = false)`; `still = true` khi khung hiện mục ngoài danh sách (D7); khi không còn gì hiện, helper `history.back()` + xoá tham số chọn qua `uiHist.clearSel`. spend.js `spOpenLink` đã điều hướng BG / CTVP / DAIT.
## Yêu cầu
1. F2: mọi trang vẽ dòng với `aria-selected` đúng theo khoá đang chọn ngay trong HTML; ca D7 gọi `keep(true)`. Kiểm "Xoá lọc" trong sheet điện thoại: sheet vẫn mở, không entry lịch sử thừa.
2. F3: rollout xoá → bỏ `popstate` + `setTimeout(600)`; đặt sel rỗng rồi vẽ lại (helper tự back + xoá `?id=`). Màn rộng: chọn dòng đầu.
3. F4: bỏ tham số `fromList` của `qtGoWorkbench`; `qtListIdx` đặt theo sự kiện `ico:navigated` (xem app.js `uiNavigated(from)` gửi gì): vào `?code=` từ đúng path danh sách không `code=` → `idx - 1`, ngược lại `null`. Gói và dự án mỗi trang một biến (hoặc khoá theo path).
4. F5: `qtEvalApplySuggestion` bật `qtDirty`; checkbox so sánh của dự án (`data-rn-hist` / `data-rn-same` / `data-rn-similar`) và các `run()` vẽ lại: hỏi `uiMayLeave()` trước khi vẽ lại khi `rnDirty`, từ chối thì trả checkbox về trạng thái cũ.
5. F6: thêm vào ui.js (cạnh `uiListPick` / `uiSheetKeep`) tối đa hai helper nhỏ, comment tiếng Anh một dòng:
   - debounce ô tìm giữ con trỏ (hiện chép ở `hardware.js` / `ransomware.js` / `rollout.js` và có thể `itsm.js` / `owners.js`): dùng ở mọi trang P1c-3; các view cũ khác có cùng dòng thì **không** đổi trong task này (ghi số chỗ còn lại vào báo cáo).
   - (tuỳ) phần chung của `xxOpen` (seq → uiListSelect → uiSelHash → out-of-list → uiSheet → bar + loading → fetch → kiểm seq) nếu gom được gọn và đọc dễ hơn; không được thì bỏ và nói lý do.
   Xoá trường chết `roState.seq`, `rwState.seq` và mọi biến / hàm không còn ai dùng (`python` không cần; JS: grep).
6. Audit: `detail_audit.js` thêm kiểm điện thoại cho trang có thao tác lưu ngay trong sheet (rollout "Đánh dấu…": sheet vẫn mở sau khi đánh dấu) và cho cột (i): bấm "Xoá lọc" trong sheet → sheet vẫn mở, `history.length` không tăng quá 1. `workbench_audit.js`: thêm ca bấm nút "Danh sách" (về danh sách đúng trang, kể cả sau khi đi Ctrl+K sang trang kia) và ca bấm `data-sp-ref` mã BG từ hồ sơ NCC.
## Phạm vi
Được sửa: các file view nêu trên, `frontend/js/ui.js` (chỉ thêm helper), `detail_audit.js`, `workbench_audit.js`, `modules.css` cuối. KHÔNG: backend, app.js, core.js.
## Tiêu chí (dán output)
- [ ] `node --check` mọi file sửa.
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests/test_frontend_markup.py tests/test_frontend_api_usage.py tests/test_frontend_links.py tests/test_frontend_navigation.py tests/test_report_center.py -q -p no:warnings` pass.
- [ ] Demo cổng 8765 (run_demo.sh + seed_demo.py + seed_spend.py): `detail_audit.js` toàn bộ: 0 FAIL, 0 SKIP; `workbench_audit.js`: mọi ca pass; `ui_audit.js` 1440 + 390 các trang P1c-3: 0 finding.
## Bẫy
Không git stash / checkout / commit, không in biến môi trường. Tắt demo theo PID.
7. `#/capacity/compliance` phải pass trên demo mới (seed_demo đặt ngưỡng ở P1c-3d); FAIL ở bước phone-sheet khi chỉ 1 dòng: nút "Dòng sau" disabled là đúng — audit phải SKIP thay vì FAIL khi < 2 dòng (kiểm detail_audit).
