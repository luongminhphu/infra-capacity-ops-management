# G-4b: Giải thích thuật ngữ và trạng thái rỗng — Hợp đồng & chứng từ

## Mục tiêu
Trang Hợp đồng, Đợt thanh toán, Tờ trình và Hồ sơ chứng từ dùng từ dễ hiểu, có ⓘ cho thuật ngữ, và ghi lý do nút bị khoá bằng chữ.

## Bối cảnh
- Đặc tả: dòng G-4b trong `.vibe/GAP.md` §3. Phải đọc.
- Cách làm mẫu: G-4a vừa làm xong ở `spend.js`, `spend_capex.js`, `spend_plan.js`. Xem `git show HEAD~1 -- frontend/js/views/spend_capex.js` để làm giống: KPI `tip`, `data-tip`, `.field-help`, rỗng 3 bước + `data-open-guide`.
- Chỉ dùng helper có sẵn trong `ui.js`, KHÔNG sửa `ui.js`.
- Quy tắc "Chưa đến bước thanh toán": hợp đồng đã ký, HOẶC hợp đồng có đợt đã nộp / đã trả (`backend/app/spend/payments.py::reached`). Ghi đúng ý này trong ⓘ.
- Đổi nhãn "Đã chốt (Final)" thành "Bản chốt" ở mọi chỗ hiển thị trong các file được sửa. KHÔNG đổi giá trị enum / API.
- Trong câu chữ thì viết "NCC" thành "nhà cung cấp"; cột bảng hẹp thì giữ "NCC".

## Phạm vi
- Được sửa: `spend_contract.js`, `spend_payment.js`, `payments.js`, `spend_proposal.js`, `spend_docs.js` (trong `frontend/js/views/`).
- KHÔNG sửa: `ui.js`, `spend.js`, CSS, backend, `spend_quote.js`.
- Nếu backend trả nhãn "Đã chốt (Final)" thì ghi lại trong báo cáo, không sửa backend.

## Tiêu chí
- [ ] `node --check` từng file đã sửa.
- [ ] `cd backend && python -m pytest tests -q -k "frontend or markup or api_catalog or spend"` pass.
- [ ] `ui_audit.js` 1440,390 cho `contracts,contracts/payments,procure/proposals,docbundles` tổng 0. Chạy trên demo cổng 8770 sau `seed_spend.py`. Tắt demo khi xong, không in mật khẩu.
