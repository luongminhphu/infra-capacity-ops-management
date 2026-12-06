# CF-B1: dòng số tiền vi-VN dưới ô nhập tiền
## Mục tiêu
Ô nhập tiền (type=number, hàng tỷ) hiện ngay bên dưới một dòng chữ sống "= 1.250.000.000 đ · ≈ 1,25 tỷ đ" để không gõ thừa / thiếu số 0. Không đổi cách đọc giá trị hay payload.
## Bối cảnh
- PLAN-critique-fix2.md mục PR-B; CHALLENGES C-17, C-22 (KHÔNG làm ô ẩn / format trong ô: đã loại vì PUT mỗi phím + sai khi dán).
- Quy tắc 5, 6 (MASTER §4 số vi-VN, §6 ô cùng hàng thẳng hàng), 12. Skill `web-layout`.
## Phạm vi
- Sửa: `frontend/js/ui.js` (helper), `frontend/css/modules.css` (cuối file, 1–3 luật nếu cần), thêm thuộc tính `data-money` vào ô tiền ở `frontend/js/views/spend.js` (432, 434, 494), `spend_capex.js` (216, 221), `spend_plan.js` (121, 274, 280), `spend_payment.js` (53, 80), `spend_renovation.js` (~530), `spend_report.js` (~82-83), `spend_quote.js` (ô tiền nếu có).
- KHÔNG: backend, showback.js (task khác), đổi type / name / id / listener của ô.
## Yêu cầu
1. Trong ui.js: một listener `input` uỷ quyền trên `document` cho `input[data-money]` + hàm vẽ dòng gợi ý; dòng là phần tử `<small class="money-hint" aria-live="polite">` chèn ngay sau ô (tạo lần đầu), id liên kết qua `aria-describedby`. Cũng vẽ khi ô được render có sẵn giá trị (dùng MutationObserver sẵn có cạnh uiDateUpgrade, hoặc vẽ lười khi focus — chọn cách ít code, nhưng giá trị có sẵn lúc mở form sửa phải hiện).
2. Nội dung: rỗng → không hiện; số hợp lệ ≥ 0 → `= ${uiNumber(n)} đ` + (≥ 1e6 → ` · ≈ ${uiNumber(n/1e6,…)} triệu đ`, ≥ 1e9 → `≈ … tỷ đ`) dùng helper số vi-VN có sẵn (uiNumber / uiMoney), không tự format. Số âm / không hợp lệ (`el.validity.badInput`) → "Số tiền không hợp lệ" kiểu cảnh báo (token màu sẵn có).
3. Không làm lệch hàng ô trong `form-grid-aligned` (dòng nằm trong `.field`, dưới ô).
## Tiêu chí
- [ ] `node --check` các file JS đã sửa; impeccable hook sạch.
- [ ] Demo (skill web-layout run_demo.sh đang chạy ở :8765): mở form Thêm khoản Opex, gõ 1250000000 vào Trước VAT → thấy "= 1.250.000.000 đ · ≈ 1,25 tỷ đ"; mở sửa khoản có sẵn → dòng hiện ngay. ui_audit.js 1440 + 390 trang spend không lệch hàng / cuộn ngang.
- [ ] `cd backend && python -m pytest tests/test_report_center.py -q` pass.
