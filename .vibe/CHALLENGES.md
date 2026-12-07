# CHALLENGES — Tài chính PR3 (critique 29 → ≥ 36)
PR2 (#301) đã gom vào `HISTORY.md`; bản đầy đủ `git show 398720b:.vibe/CHALLENGES.md`.

## Gate 1 PR3 (PASS WITH CONCERNS)
- F1 Major P-6 gốc là cả app `replaceState` → Accepted: push ở cú bấm `data-nav-link` (cờ popstate, giữ `history.state.uiSheet`, không mang `?query` sang trang khác), gộp G1-F5 (`hashchange` hỏi `uiMayLeave`); rủi ro Cao; kiểm Playwright 3 trang ngoài Tài chính + sheet 390. Chủ sản phẩm đồng ý đổi Back toàn app (07/12).
- F2 Major race ở `routes.js` → Accepted vào P-6: `get` ưu tiên `pending`, `set` xoá `pending`, `syncNavState` sau khi áp; spend + infra.
- F3 Major P-7 → Accepted: một `_bad(msg, field=None)` dùng chung (`spend/errors.py`), danh sách hữu hạn (ngày kết thúc < bắt đầu, số tiền, mã trùng, mã không tồn tại) trên Opex / Capex / HĐ / Đợt; handler chỉ `RequestValidationError`, 422 tự raise giữ nguyên; ô theo `name` = khoá API, không thấy ô thì dòng lỗi khung như cũ; lỗi máy chủ qua `setCustomValidity`, xoá khi gõ lại.
- F4 Major P-2 → Accepted: sửa trong `budget_plan.summary` (trường mới `deltaOpexPct` / `deltaCapexPct`, giữ `deltaPct` một bản), `byCategory` so cùng loại, Capex chỉ so khi có dòng `kind=capex`, Excel đọc cùng trường + "trong trần" chỉ khi có trần; test 3 ca. Tổng quan "So với năm nay" → P-2b (trang + PDF + Excel + bản tin AI cùng trường).
- F5 Major P-3a → Accepted: `spOnce` kiểm form theo `data-validate`, không theo class (đóng Q2); dòng đầu khung 3 trạng thái: làm được / "Chờ <vai trò>: <việc>" / đã xong; Tờ trình / Hồ sơ / Đợt: bước kế theo trạng thái của chính hồ sơ, một bảng mỗi loại ở JS (không phải chuỗi workflow).
- F6 Major vá triệu chứng → Accepted: PLAN thêm bảng "mức 4 nghĩa là gì"; trước P-10 agent rà bảng đó 9 trang × 2 khổ; lỗi dạng lặp thành kiểm tĩnh (tiền tố tiêu đề lặp, heading nhảy cấp, ô gõ mã không danh sách); P-10 tối đa 2 vòng. Đích giữ ≥ 36, chặn dưới H4 ≥ 3.
- F7 Major thứ tự → Accepted: P-3a → P-1 → P-7 → P-5 → P-3b → P-4a → P-4b → P-9; P-2 / P-6 song song; P-8 tách 8a picker mọi ô gõ mã (select / combobox thật, không datalist) / 8b Ctrl K / 8c đợt %.
- F8 Minor → Accepted: "Gần đây" = pref server mới trong `_clean_prefs` + test, chỉ hồ sơ Tài chính, lọc quyền khi hiện; đợt % dùng chung cách làm tròn với `ctPlanSave` (đợt cuối nhận phần dư), test 30/30/40 % của 1.000.000.001 đ.
- F9 Minor → Accepted: không đổi phép đếm; đổi nhãn ("Hết hạn trong 12 tháng" / "Sắp hết hạn ≤ N ngày").
- Q4 dao động critique → Deferred (tốn 2 lượt chấm; P-10 chấm dual-agent như cũ).
- A1–A4 → ghi vào brief P-1 / P-9 / P-3a (xác định đúng phần tử trước khi sửa; Hướng dẫn hỏng ở `spend-item`; nhãn "Chỉ điền dữ liệu" đổi động từ).
