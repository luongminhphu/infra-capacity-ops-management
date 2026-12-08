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
