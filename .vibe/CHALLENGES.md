# CHALLENGES — QP
## Gate 1 (Fable 22/12): PASS WITH CONCERNS
- F1 [Major] ghi chú thiếu quyền cũ còn tới 10 ngày sau khi có quyền → Accepted (D6 + test nhiều ngày bị từ chối).
- F2 [Major] `NotAuthenticated` bị coi là thiếu quyền → Accepted (D7 + test). F3 [Minor] log → Accepted.
- F4 [Minor] tiền tố là hợp đồng ngầm → Accepted: chỉ service ghép tiền tố, client trả chi tiết. Không thêm assert cho chuỗi `blocked`: chuỗi đó không bao giờ vào dòng `*`.
