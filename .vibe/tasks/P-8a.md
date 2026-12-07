# P-8a: Không ô nào phải gõ mã — chọn khoản / dự án / hợp đồng từ danh sách thật (H5, H6)

## Mục tiêu
Critique H5 / H6: "gắn HĐ phải gõ mã". Mọi ô nhận mã Opex / Capex / Hợp đồng ở Tài chính trở thành ô chọn có tìm (gõ tên hoặc mã đều ra), giá trị gửi lên vẫn là mã như cũ.

## Bối cảnh cần biết
- PLAN.md D1 (một helper chung), D2. Quy tắc CLAUDE.md 5, 6 (MASTER §6: nhãn một dòng, không placeholder làm nhãn), 7 (escape), 12, 13 (gọi API qua `api.*`).
- Chỗ đã biết:
  - `spend_proposal.js:164` `opexCodes` (nhiều mã, phân cách), `:165` `capexCode` — form Nhập tờ trình.
  - `spend_proposal.js:222` `#ppContract` + `ppContractList` — gắn hợp đồng vào tờ trình.
  - `spend_contract.js:156` `code` (`data-field="opexCode capexCode"`, `list="ctCodeList"`) — mã Opex / Capex của hợp đồng.
- Đã có: `<datalist>` ở vài chỗ (chỉ gợi ý, vẫn gõ tự do, hiển thị khác nhau giữa trình duyệt, không hiện tên ở Safari / điện thoại); `uiMultiSelect` (`ui.js:1427`, chọn nhiều có tìm — dùng cho bộ lọc). Kiểm `uiMultiSelect` có dùng được cho chọn nhiều mã Opex không trước khi viết mới.
- Skill `web-layout`, `spend-module`.

## Phạm vi
- Được sửa: `frontend/js/views/spend_proposal.js`, `spend_contract.js`, `spend.js` (helper chung `spCodePicker` nếu cần), `frontend/js/ui.js` (chỉ nếu helper hợp đặt ở đây), `frontend/css/modules.css` (cuối). Backend chỉ khi thiếu endpoint danh sách gọn (mã + tên + trạng thái) — ưu tiên dùng dữ liệu đã có (`spState.meta`, `api.spend.*` sẵn có).
- KHÔNG sửa: `spend_quote.js` (Giải pháp & báo giá — không thêm liên kết / nút), `spend_report.js`.

## Yêu cầu chi tiết
1. Một helper chung (vd `spCodePicker({ name, kinds: ['opex','capex'] | ['contract'], multiple, value })`): ô gõ để lọc theo mã hoặc tên, danh sách bên dưới hiện "MÃ · tên · trạng thái", chọn bằng chuột / ↑↓ Enter, Esc đóng; giá trị thật ở ô ẩn `name=` (giữ tên field cũ để `uiFieldError` / server không đổi — chú ý `data-field` của `spend_contract.js:156`). Chọn nhiều thì hiện chip có nút bỏ.
   - Chỉ cho chọn mục có trong danh sách; gõ mã đúng nguyên văn rồi rời ô vẫn nhận (để người quen gõ mã không bị chặn).
   - Danh sách lọc theo quyền / trạng thái hợp lệ như logic hiện tại (vd hợp đồng gắn được), không nới rộng.
   - A11y: `role="combobox"`, `aria-expanded`, `aria-controls`, `role="listbox"`/`option`, `aria-activedescendant`.
2. Thay 3 chỗ trên (và chỗ tương tự grep thấy trong phạm vi) bằng helper. Bỏ `<datalist>` mã cũ không còn dùng.
3. Escape mọi tên / mã đưa vào HTML.

## Tiêu chí hoàn thành
- [ ] `node --check` JS sửa; `cd backend && python -m pytest tests -q -k "frontend or spend or report_center"` pass (`test_frontend_api_usage.py` — không gọi `/api/` trực tiếp).
- [ ] Playwright demo 1440 + 390: (a) Nhập tờ trình chọn 2 khoản Opex bằng gõ tên → lưu → tờ trình gắn đúng 2 mã; (b) gắn hợp đồng vào tờ trình bằng chọn; (c) tạo hợp đồng chọn Opex bằng tên; (d) bàn phím ↑↓ Enter Esc chạy; (e) lỗi máy chủ trên field vẫn hiện ở đúng ô (`uiFieldError`).
- [ ] `ui_audit.js` 1440 + 390 các hộp thoại / trang đã sửa: hscroll 0, rowsOff 0, clipped 0.
- [ ] Tắt demo. Báo cáo kèm danh sách ô đã đổi.

## Ghi chú / bẫy đã biết
- S = `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad`; demo `.claude/skills/web-layout/scripts/run_demo.sh <cổng>` (vd 8846), seed bằng `$S/f15b_seed.js`; mật khẩu đọc từ `$S/demo_pass` trong script, không in.
- `uiMarkDirty` / `uiRegisterUnsaved` (P-6c): chọn / bỏ mục trong picker phải phát sự kiện `input` / `change` trên ô ẩn để form tính là đã sửa.
- Hook Impeccable: lỗi thật thì sửa. Không `navigateTo(` / `history.*` trong view.
