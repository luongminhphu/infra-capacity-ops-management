# Q-3a: Ô chọn mã Opex / Capex tìm phía server khi danh sách vượt trần
## Mục tiêu
`spCodePicker` (frontend/js/views/spend.js) không còn cắt lặng lẽ ở 200 dòng: khi danh sách tải sẵn chưa đủ (`total > items.length`), gõ vào ô sẽ hỏi server (`q`) và hiện kết quả khớp.
## Bối cảnh cần biết
- PLAN.md D6; `spCodeLists(kinds)` ~spend.js:669 gọi `api.spend.listOpex({query:{size:200…}})` + `listProjects`; `spCodePicker` / `spCodeInit` / `spCodeFill` / `spFold` cùng file. Người dùng: Hợp đồng (tạo), Tờ trình (tạo / nhập), Quản lý dự án (form).
- Quy tắc 13 (gọi API chỉ qua `api.*`), 7 (escape), 6 + skill `web-layout` (390 px). Hook Impeccable chạy sau khi sửa file giao diện.
## Phạm vi
- Được sửa: `frontend/js/views/spend.js` (chỉ khối code picker), `frontend/css/modules.css` (cuối file, nếu cần); nếu endpoint list Opex / Capex chưa nhận `q` thì báo lại, KHÔNG tự sửa backend.
- KHÔNG sửa: `spend_quote.js`, `ui.js`, `spend_report.js`, `spend_plan.js`, backend.
## Yêu cầu chi tiết
1. Kiểm `api.spend.listOpex` / `api.spendCapex.listProjects` đã nhận `q` (đọc `frontend/js/api_client.js` + router). 
2. Khi danh sách của một loại bị cắt: gõ ≥ 2 ký tự → debounce 250 ms → gọi server với `q`, size nhỏ (vd 20), gộp với kết quả lọc cục bộ, bỏ trùng; đang tải hiện "Đang tìm…"; lỗi mạng hiện một dòng, không ném. Không bị cắt thì giữ lọc cục bộ như cũ (không gọi thêm API).
3. Giữ hành vi bàn phím / chọn / giá trị trả ra hiện có.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `node --check frontend/js/views/spend.js`
- [ ] `cd backend && python -m pytest -q -k "frontend or api_usage or spend"` pass
- [ ] Playwright trên demo: tạm cho size nhỏ trong DevTools không cần — dùng route mock (page.route) trả `total` lớn hơn `items` để kiểm nhánh server; chụp 390 px không tràn
## Ghi chú
- Demo: `.claude/skills/web-layout/scripts/run_demo.sh <cổng>` (chạy cổng riêng, tắt khi xong). Probe chặn mọi request ghi trừ login.
- Không commit. Không in biến môi trường hay bí mật.
