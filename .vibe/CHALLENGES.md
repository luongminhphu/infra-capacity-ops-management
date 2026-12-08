# CHALLENGES — Hoãn §6 (F3)
## Gate 1 (08/12): BLOCK Q-5, còn lại PASS WITH CONCERNS
- F1 [Blocker] undo hợp đồng / đợt không định nghĩa được "chưa đụng" → Accepted: chỉ Opex + Capex (D2).
- F2 [Major] nhập sửa dữ liệu ngoài lô (kế nhiệm, Opex sinh từ Capex) → Accepted: trả tiền nhiệm, Capex chỉ xoá khi Opex sinh ra còn managed (D2).
- F3 [Major] chặn thiếu, logic xoá trong router → Accepted: Q-5a tách hàm xoá, guard thêm (D2).
- F4 [Major] race / quyền từng dòng → Accepted: khoá nhập + bump expected=1 + kiểm created_by / created_at từng dòng (D2).
- F5 [Major] Q-4 không có test hành vi → Accepted: hoãn (D5).
- F6 [Major] Q-1 / Q-3 quá to → Accepted: tách Q-1a/b, Q-3a/b/c, Q-6a/b; FieldError giữ chỗ cũ, bỏ cache picker (D6).
- F7 [Major] bulk vs luật PUT → Accepted (D4).
- F8 [Minor] D3 → Accepted: bỏ, giữ Hoãn + câu hỏi chủ SP.
- F9 [Minor] uiChart theo theme → Accepted (D7), rủi ro Q-2 lên TB.
- F10 [Minor] trục khác ngưỡng → Accepted (D8).
- Q2 hoàn tác sau khi rời trang → "Lần nhập gần đây của tôi (24 giờ)" (D2). Q3 nhắc hạn đã gửi → giữ lại. Q4 NCC + lỗ mã → chấp nhận như D20, ghi docs.
## Gate 2 Q-5a + Q-5b (08/12): BLOCK (sửa nhỏ)
- F1 [Blocker] undo xoá Opex có file đính kèm (tải file không bump version; nhánh Capex để SpendFile mồ côi) → Accepted → Q-5c: guard file ở nhánh undo.
- F2 [Major] tiền nhiệm cùng lô bị giữ còn `renewed` không kế nhiệm → Accepted → Q-5c: sau vòng xoá, dòng cùng lô còn `renewed` mất kế nhiệm trả về trạng thái theo ngày.
- F3 [Minor] audit LIKE từng dòng khi giữ khoá → Accepted → Q-5c: đọc audit renew 24 giờ một lần.
- F4 [Minor] thiếu test, nút hiện khi nhập 0 mục → Accepted → Q-5c. Audit từng dòng không mang source: Rejected (dòng tổng đủ truy vết).
- Q1 dòng kế hoạch năm sau trỏ mềm tới id đã xoá → Q-5c kiểm bằng test (refresh có tự bỏ không); Q2 editor hoàn tác Capex đã duyệt → ghi rõ trong docs.
- Q-5c done: guard file, tiền nhiệm cùng lô về planned / active theo ngày, audit đọc một lần, Q1 kế hoạch năm sau tự dọn (dòng sửa tay → stale).

## Gate 2 Q-6a1 + Q-5c (vòng 2) — PASS WITH CONCERNS
- F1 [Major] bulk loại / TT chi phí / người phụ trách trên Opex sinh từ Capex còn `is_managed` bị `capex._apply_plan` ghi đè; email bulk vẫn bị hoàn tác Capex xoá → Accepted → Q-6c: 409 nêu mã khi lô có khoản `is_managed` và `set` chứa `categoryId` / `costCenterId` / `ownerName` ("sửa ở dự án Capex"); hoàn tác Capex giữ dự án khi Opex sinh ra có `row_version > 1`.
- F2 [Minor] kiểm file đính kèm trước vòng lặp → Accepted → Q-6c: kiểm trong savepoint (file trả từ `delete_opex` ≠ rỗng → 409), nhánh Capex kiểm trong `work()`.
- F3 [Minor] hoàn tác xoá nhắc hạn `pending` → Accepted → Q-6c: `pending` / `unknown` cũng tính là đã nhắc.
- F4 [Minor] id không phải số → 500, giá trị không phải chuỗi được lưu → Accepted → Q-6c: helper chung bắt lỗi → 400; bulk chỉ nhận str / int / None.
- F5 [Minor] thứ tự khoá không xác định → Accepted → Q-6c: `order_by(OpexItem.id)`; deadlock còn lại chấp nhận.
- A3 loại đã ngừng: Deferred (PUT đơn lẻ cùng hành vi; xử lý cùng lúc nếu form có lọc `active`).
