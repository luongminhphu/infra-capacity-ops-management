# P-8c: Đợt thanh toán — % ↔ số tiền cùng một giá trị, tổng so với giá trị HĐ, làm tròn chung (H5, tiền)

## Mục tiêu
Critique H5 (Phòng lỗi) → 4: form đợt (`frontend/js/views/spend_payment.js` ~109–120) có hai ô "% giá trị hợp đồng" và "Hoặc số tiền" độc lập — người dùng không biết ô nào thắng, không thấy tổng các đợt so với giá trị HĐ trước khi lưu. Xong: gõ % thì ô tiền hiện số tự tính (và ngược lại), luôn thấy "Tổng các đợt: X / giá trị HĐ Y (còn Z)", và mọi chỗ chia tiền ở web làm tròn giống `backend/app/spend/payments.py::split` / `share`.

## Bối cảnh cần biết
- Vùng nhạy cảm: **tiền** (VND số nguyên, `shared/money.py`; skill `spend-module`). Rủi ro TB — Opus sẽ Gate 2.
- Quy tắc làm tròn hiện có: `payments.split` (ROUND_HALF_UP trên đồng nguyên, đợt cuối nhận phần dư) — `share(value, w, whole)`; preview JS ở `spend_contract.js::ctPlanDialog` (`Math.floor((v * x + 50) / 100)`) chép tay quy tắc này.
- P-1 đã có `uiMoneyAuto(el, n)` + `data-auto` (một gợi ý tiền tự tính, không hai số mâu thuẫn) — dùng cho ô số tiền tự tính theo %.
- Backend nhận `percent` hoặc `amount` (xem `routers/spend_payments.py` + `spend/payments.py` cách tính khi có percent) — đọc để web hiện ĐÚNG số máy chủ sẽ lưu.
- Quy tắc CLAUDE.md 3-tinh-thần (web và backend cùng kết quả), 11 (logic tiền → test số liệu cụ thể), 12 (một helper, không chép lại), 13.

## Phạm vi
- Được sửa: `frontend/js/views/spend_payment.js`, `spend_contract.js` (thay phép chia chép tay bằng helper chung), `spend.js` (helper `spShare` / `spSplit` dùng chung nếu đặt ở đây), `frontend/css/modules.css` (cuối); test mới `backend/tests/test_spend_split_parity.py`.
- KHÔNG sửa: logic backend `payments.split` / `share` (chỉ đọc; nếu thấy sai thì báo, đừng sửa), `spend_quote.js`.

## Yêu cầu chi tiết
1. Một helper JS thuần (không DOM) `spShare(value, w, whole)` + `spSplit(value, weights)` cho cùng kết quả với `payments.share` / `payments.split` (đọc kỹ cách `share` làm tròn — Decimal, ROUND_HALF_UP). `ctPlanDialog` dùng `spSplit`.
2. Form đợt: gõ % → ô tiền hiện số tự tính bằng `uiMoneyAuto` (đánh dấu tự tính; người dùng gõ tiền thì ô % xoá / hiện "≈ x,xx %" chỉ để đọc — chọn một cách, nhất quán với cách backend ưu tiên trường nào). Không bao giờ để hai ô cùng có giá trị người dùng gõ mà mâu thuẫn.
3. Dòng tổng ngay trên nút lưu: "Tổng các đợt sau khi lưu: X · Giá trị HĐ: Y · Còn lại: Z" (Z âm → `uiPill` mức CẢNH BÁO + chữ "vượt giá trị HĐ"). HĐ chưa có giá trị → chỉ hiện tổng. Số kiểu vi-VN qua helper.
4. Ràng buộc kiểm tại ô: % 0–100 (2 chữ số thập phân), tiền ≥ 0 và ≤ `CT_MAX_MONEY`; lỗi hiện ở ô theo `uiFieldCheck` (không chỉ ở dòng thông báo chung).
5. Test `backend/tests/test_spend_split_parity.py`: chạy helper JS trong Node `vm` (theo mẫu `tests/test_core_js_parity.py`, gom một process) và so với `payments.split` / `share` trên bộ số cụ thể: (1 000 000, 30/70), (999 999 999, 33,33/33,33/33,34), (1, 50/50), (10 000 001, 1/1/1), (999 999 999 999 999, 1/99), giá trị lẻ với % thập phân như form đợt gửi. Skip nếu không có `node` (như mẫu).

## Tiêu chí hoàn thành
- [ ] `node --check` JS sửa; `cd backend && python -m pytest tests -q -k "spend or frontend or split"` pass, test parity mới chạy (không skip) trên máy này.
- [ ] Playwright demo cổng **8850** (đang chạy, đã seed, đừng tắt): mở HĐ có giá trị → thêm đợt 30 % → ô tiền hiện đúng số = `split`; gõ tiền → ô % không còn giá trị gõ mâu thuẫn; tổng vượt giá trị HĐ → dòng tổng cảnh báo; lưu → số đợt máy chủ trả bằng số đã hiện. Ảnh 1440 + 390 ở `$S/p8c/`.
- [ ] Mật khẩu đọc từ `$S/demo_pass` trong script, không in. S = `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad`.

## Ghi chú
- P-8a2 có thể đang sửa `spend.js` (khối `spCodePicker` ~482–620): chỉ thêm helper mới ở chỗ khác trong file, không đụng khối đó.
- Hook Impeccable: lỗi thật thì sửa.
