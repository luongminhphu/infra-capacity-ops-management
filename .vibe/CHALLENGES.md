# Challenges: KK
Gate 1 (fable-critic, 26/12): PASS WITH CONCERNS, không Blocker.
- F1 [Major] lấp trang bằng bảng "ngoài sổ" có vùng chết → Accepted: chỉ khung ký không ngắt, lấp bằng dòng kẻ ở Kết luận.
- F2 [Major] biên bản không nói phạm vi thật → Accepted: N trên T, *Kiểm kê một phần*, nhắc ở khung ký, 409 khi id mất.
- F3 [Major] con thiếu cha, nhóm bị cắt → Accepted: khoá nhóm / địa điểm của con theo cha lấy từ sổ đầy đủ; test tập dòng = ids trừ thanh lý.
- F4 [Major] test_pdf_fill → Accepted: thêm variant + lề, chạy test slow trước khi merge.
- F5 [Minor] COUNTIF 0 khi chưa điền → Accepted: ô Chưa kiểm. F6 [Minor] tủ xếp theo số tự nhiên, commit logo riêng → Accepted; tổng SL gồm cả thành phần, ghi "trong đó N thành phần".
- Q1 biên bản một trang → lấp bằng dòng kẻ Kết luận. Q2 archive → False.

---
# Challenges — LK-1
Gate 1 (fable-critic, 25/12): PASS WITH CONCERNS.
- C-01 [Blocker] `locate` so hai số khác nghĩa / khác cửa sổ → Accepted: D6 viết lại, đọc thêm `san_` / `queue_` / `qos_`; đã đối chiếu SDK, đúng như phản biện.
- C-02 [Major] mở rộng link CI đổi gom sự cố / SLA / X04 → Accepted: dời sang LK-4 (D10).
- C-03 [Major] ONTAP từ chối `metric` làm hỏng cả dung lượng → Accepted: đọc lại không có `metric`.
- C-04 [Major] hai mảng cùng NAA → Accepted: `by_naa` là danh sách.
- C-05 [Major] ba con số VM → Accepted: D9, D10.
- C-06 [Minor] None giữ dòng cũ, fallback từng VM, chỉ path con → Accepted.
- C-07 [Minor] RDM / vVol / mount trong guest; FlexVol offline mất dòng cha → chữ trên giao diện nói đúng; FlexVol offline Deferred LK-4.
Gate 2 vòng 1 (fable-critic, 26/12): PASS WITH CONCERNS.
- F1 [Major] test demo FlexVol đỏ sau khi đổi demo → Accepted. F2 [Major] đếm VM chậm cho cả mảng không chậm → Accepted: `slow` xét chặng ở mảng đó. F3 [Major] so trung bình của host với hướng xấu hơn của mảng → Accepted: `latency_ms`.
- F4 [Minor] ONTAP lỗi khác 400, F5 số VM ≠ danh sách, F6 đọc hai lần, F7 lặt vặt → Accepted. Riêng NAA trùng hai mảng: `_match` nay cố định theo nguồn, có thể đổi mảng hiển thị một lần sau deploy → giữ.
- Q1 lệch giờ đo giữa hai phía → chưa đo được ở demo, hai giờ đọc hiện trên thẻ VM. Q2 cắt danh sách ở máy chủ → Rejected: trang cắt 500, số đếm cần đủ.
