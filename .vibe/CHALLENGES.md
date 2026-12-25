# CHALLENGES — NH
Gate 1 (hai lượt): 0 Blocker / 9 Major / 10 Minor, đều Accepted, đã vào D1–D9 của PLAN.
## Gate 2 lượt 1 (fable-critic, 25/12): PASS WITH CONCERNS, 0 Blocker / 1 Major / 5 Minor
- F1 [Major] phần sau của tin dài lỗi mà dòng vẫn ghi `sent`: Accepted, đã sửa → chỉ các dòng chưa ai nhận ở lại `failed` và gửi lại (mọi kênh, cả email); test.
- F2 loạt tin đầu sau nâng cấp: ghi trong hướng dẫn; bỏ qua hàng loạt Deferred.
- F3 nhãn thiết bị đã rời DC, Opex dự kiến không bị ẩn: Accepted, đã sửa.
- F4 dựng cả danh sách để kiểm một ref: Rejected, bấm hiếm, bảng nhỏ.
- F5 “lúc hạn là” chỉ hiện khi hạn đã dời; F6 encode service tag trong link; A3 thêm test quyền: Accepted, đã sửa.
- Q1 Opex bảo hành tự im vẫn *Đang hiệu lực*, Kế hoạch năm sau có thể vẫn đề xuất: Deferred, cần chủ sản phẩm chọn.
## Gate 2 lượt 2: PASS
- N1 hai dòng giống hệt nhau có thể gửi lặp, N2 thiếu test gửi một phần: Accepted, đã sửa.
## /simplify
Đã sửa: một dạng dữ liệu “bỏ qua”, `dc_assets.kept_without_cover` dùng chung 3 nơi, xoá license thì xoá luôn dấu bỏ qua (`renewals.forget`), dựng tin trước commit, bỏ hàm một dòng, hộp thoại lý do dùng chung.
Chưa sửa: `ops_alerts` có bộ chia tin và `TEAMS_LIMIT` riêng; `_dell` đọc cả danh sách máy OME rồi lọc bằng Python.
## /security-review
Không có lỗi High / Medium.
