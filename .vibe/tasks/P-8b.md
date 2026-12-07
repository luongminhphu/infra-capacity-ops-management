# P-8b: Ctrl K có "Gần đây" (hồ sơ Tài chính) + thao tác Tài chính (H6)

## Mục tiêu
Critique H6 (Nhận diện) → 4: mở Ctrl K khi chưa gõ thấy ngay các hồ sơ Tài chính vừa mở; gõ "tạo …" / "thêm …" ra đủ thao tác Tài chính thường dùng.

## Bối cảnh cần biết
- PLAN.md D1, D2. Quy tắc CLAUDE.md 5, 7 (escape), 12, 13 (gọi API qua `api.*`; lưu tuỳ chọn qua `uiPref`).
- Palette ở `frontend/js/views/entity.js` ~600–705: `PAL_TYPE`, `PAL_ACTIONS` (có lọc `feature` / `role` qua `spendRoleOk` / `navItemVisible`), `palPages`, `palActions`, `openPalette`, `palShow`, `palQuery`, `palKeys`, `palGo`. Tìm máy chủ ở `backend/app/routers/entities.py::search` (đã trả opex / capex…).
- `uiPref` (ui.js) lưu tuỳ chọn trên server theo user — dùng cho danh sách "Gần đây" (không dùng localStorage cho dữ liệu cần theo user giữa máy).
- **Không** thêm liên kết / thao tác cho Giải pháp & báo giá (quyết định chủ sản phẩm). Action "Tạo gói báo giá" đã có sẵn thì để nguyên, không thêm cái mới; "Gần đây" không ghi gói báo giá.

## Phạm vi
- Được sửa: `frontend/js/views/entity.js` (palette), `frontend/js/views/spend*.js` (TRỪ `spend_quote.js`) chỉ để gọi một hàm ghi "Gần đây" khi mở chi tiết, `frontend/js/ui.js` nếu cần helper nhỏ, `frontend/css/modules.css` (cuối).
- Backend chỉ nếu `uiPref` cần khoá mới được khai (kiểm `routers/home.py` `/api/me/prefs` có giới hạn khoá / kích thước không) — kèm test.
- KHÔNG sửa: `spend_quote.js`, `spend_report.js`.

## Yêu cầu chi tiết
1. Ghi "Gần đây": khi mở chi tiết Opex, Capex, Hợp đồng, Tờ trình, Đợt thanh toán, Hồ sơ chứng từ, Hồ sơ khoản chi → ghi `{type, code, title}` đầu danh sách (khử trùng theo type+code, tối đa 8) qua `uiPref`. Một hàm chung (vd `spRecent(type, code, title)` trong `spend.js`), gọi ở chỗ mở chi tiết đã có — không gọi API thêm mỗi lần (ghi gộp / debounce theo cách `uiPref` sẵn có).
2. Palette, ô trống: nhóm "Gần đây" (tối đa 8) trên cùng; chỉ hiện khi module `spend` bật và user có quyền xem Tài chính (`spendRoleOk('viewer')`); bấm → mở đúng hồ sơ (dùng link / `goPage` như các mục opex hiện có, không `navigateTo(`). Mục đã bị xoá: mở ra trang báo không tìm thấy như hiện nay — chấp nhận, không gọi API kiểm trước.
3. Thêm vào `PAL_ACTIONS` (lọc `feature: 'spend'`, `role: 'editor'` như mẫu): Tạo dự án Capex, Thêm hợp đồng, Soạn tờ trình, Nhập Excel (Opex / Capex / Hợp đồng nếu là một hộp thoại chung thì một mục), Tạo hồ sơ chứng từ, Mở Tổng quan ngân sách (page). Dùng hàm mở form sẵn có (grep `spOpenForm`, `cpx…OpenForm`, `ctOpen…`, `ppOpenCreate`, import, doc bundle upload).
4. Escape mọi title / code vào HTML.

## Tiêu chí hoàn thành
- [ ] `node --check` JS sửa; `cd backend && python -m pytest tests -q -k "frontend or spend or home or report_center"` pass.
- [ ] Playwright demo: mở 2 chi tiết Opex + 1 hợp đồng → reload → Ctrl K (ô trống) hiện 3 mục "Gần đây" đúng thứ tự mới nhất trước; Enter mở đúng hồ sơ; gõ "hợp đồng" ra thao tác "Thêm hợp đồng" và chạy mở đúng form; user role viewer không thấy thao tác tạo.
- [ ] `ui_audit.js` không cần (palette là hộp thoại) — chụp palette 1440 + 390 vào `$S/p8b/`.
- [ ] Tắt demo.

## Ghi chú / bẫy đã biết
- S = `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad`; demo đang chạy cổng **8850** đã seed (dùng luôn, đừng tắt nó khi xong — Opus dùng tiếp); mật khẩu đọc từ `$S/demo_pass` trong script, không in.
- Chi phí / BOM nạp qua `uiRequire('spend')` — action phải `uiRequire('spend').then(...)` như mẫu dòng 607.
- Hook Impeccable: lỗi thật thì sửa. Không `navigateTo(` / `history.*` trong view.
