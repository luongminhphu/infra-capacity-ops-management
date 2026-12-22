# CHALLENGES — QP
## Gate 1 (Fable 22/12): PASS WITH CONCERNS
- F1 [Major] ghi chú thiếu quyền cũ còn tới 10 ngày sau khi có quyền → Accepted (D6 + test nhiều ngày bị từ chối).
- F2 [Major] `NotAuthenticated` bị coi là thiếu quyền → Accepted (D7 + test). F3 [Minor] log → Accepted.
- F4 [Minor] tiền tố là hợp đồng ngầm → Accepted: chỉ service ghép tiền tố, client trả chi tiết. Không thêm assert cho chuỗi `blocked`: chuỗi đó không bao giờ vào dòng `*`.

## Gate 2 (Fable 22/12): PASS WITH CONCERNS
- F1 [Major, có từ trước] bấm *Quét ngay* mỗi ngày khi một datastore bị chặn riêng thì lịch thường không chạy → Deferred: chờ dữ liệu thật; PLAN mục Hoãn đã sửa cho đúng.
- F2 [Minor] thử lại sớm đúng một Task sau khi có quyền → chấp nhận (D6). F3 [Minor] tên datastore có thể bị cắt → Accepted: tối đa 3 quyền mỗi đối tượng.
- F4 [Minor] pod cũ lúc rollout không vượt nghỉ với ghi chú mới → tự hết, nêu trong PR. Q1 `NotAuthenticated` lặp lại → chấp nhận: ghi chú datastore vẫn nêu lỗi.
