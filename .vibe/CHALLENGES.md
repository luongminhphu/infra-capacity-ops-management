# CHALLENGES — OPT
# Gate 1 (23/12): PASS WITH CONCERNS, 0 Blocker
- F1 [Major] pod cũ ghim file cũ dưới URL theo file: Accepted → D7 dùng tham số mới `?h=` (pod cũ trả `no-cache`), test tham số lạ
- F2 [Major] None ở cột có mặc định: Accepted → helper thay bằng mặc định hằng số; mặc định dạng hàm / phía máy chủ thì bỏ khoá như cũ; tiêu chí INSERT ≤ ceil(n / 1000) mỗi vCenter
- F3, F4 [Minor] điều kiện vào trong window, `id` làm tiêu chí phụ khi trùng giờ: Accepted
- F5 [Minor] D9: Accepted (chỉ bắt `Exception`, beat sau mỗi bước, test thứ tự), commit riêng trong OPT-3
- F6 [Minor] câu 503 trung tính, test pickle: Accepted
- F7 [Minor] `heartbeat.py` chưa chắc cắt được vòng: Accepted, thay bằng hook `leader.heartbeat`
- Ngưỡng cứng cỡ vòng import: bỏ khỏi test (dễ gãy, ít lợi); chỉ giữ luật không import router và hai cạnh đã cắt
- Q1 so với hàm cũ trên dữ liệu ngẫu nhiên có đổi tên, import, quanh 17:00 UTC: Accepted, vào test OPT-1
- Q2 uỷ quyền merge: có câu nguyên văn của chủ sản phẩm trong thread (PLAN)
# Gate 2 OPT-1 (23/12): PASS WITH CONCERNS, 0 Blocker / Major
- [Minor] `_alias_cache` không xoá giữa các test → xoá trong conftest. [Minor] thiếu test ClusterAggregate, `_seen_span` → thêm. [Minor] cột mặc định dạng hàm mà None vẫn tách lệnh → giữ, dữ liệu đúng, hiện không gặp.
# Gate 2 OPT-2, OPT-3 (23/12): PASS WITH CONCERNS, 0 Blocker / Major
- [Minor] DB mất kết nối: mỗi vòng thử đủ 15 bước rồi mới dừng → giữ (nhịp tim vẫn đập, bước sau tự hồi khi DB trở lại). [Minor] Excel dùng chung hàng chờ với PDF → giữ ở quy mô này. [Minor] race khởi tạo danh sách bí mật (có từ trước) → sửa trong OPT-3.
