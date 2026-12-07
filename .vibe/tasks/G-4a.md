# G-4a: Giải thích thuật ngữ và trạng thái rỗng — Ngân sách

## Mục tiêu
Người mới dùng trang Ngân sách (Opex, Capex, Kế hoạch năm sau, Nhập Excel) hiểu được thuật ngữ và biết vì sao một nút bị khoá mà không cần hỏi ai.

## Bối cảnh
- Đặc tả: dòng G-4a trong `.vibe/GAP.md` §3. Phải đọc dòng đó.
- Helper có sẵn trong `ui.js` (chỉ đọc, KHÔNG sửa `ui.js`): `uiInfo`, `data-tip`, `.field-help`, `uiEmpty`, `uiDropzone`, `data-open-guide`.
- Công thức KPI "Sắp hết hạn" / "Quá hạn" phải khớp backend: đọc trong `backend/app/spend/service.py` / `routers/spend.py`, không đoán.
- Văn phong tiếng Việt ngắn, có dấu (CLAUDE.md quy tắc 5, MASTER §6). Nhãn một dòng; giải thích đặt trong ⓘ.
- Agent khác đang sửa `ui.js`, `spend_docs.js`, `modules.css`. KHÔNG đụng các file đó. CSS mới nếu có thì ghi vào báo cáo để tôi gộp.

## Phạm vi
- Được sửa: `frontend/js/views/spend.js`, `spend_capex.js`, `spend_plan.js`, `spend_import.js`.
- KHÔNG sửa: `ui.js`, `modules.css`, `spend_docs.js`, backend, `spend_quote.js`.

## Tiêu chí
- [ ] `node --check`.
- [ ] `cd backend && python -m pytest tests -q -k "frontend or markup or api_catalog"` pass.
- [ ] Đủ ⓘ theo danh sách G-4a; lý do khoá nút hiện thành chữ cạnh nút; trạng thái rỗng nêu 2–3 bước; bỏ "vai trò của bạn" khỏi KPI.
- [ ] Nhập Excel dùng `uiDropzone`, nếu chưa dùng.
- [ ] Chạy `ui_audit.js` ở 1440 và 390 px cho `budget/opex`, `budget/capex`, `budget/plan`, `budget/import` (đúng route trong `routes.js`). Chạy demo cổng 8769 + `seed_spend.py`; tổng 0. Tắt demo khi xong.
