# CHALLENGES — VP-2 (Gate 1: PASS WITH CONCERNS, 0 Blocker / 6 Major / 4 Minor)
- C-01 [Major] Đề xuất tăng vCPU từ đỉnh 100 giây: Accepted → D4.4 (nửa giờ có trung vị ≥ 80 %, ≥ 2 nửa giờ / ngày, ≥ 5 ngày; cột `hot_slots`).
- C-02 [Major] Đỉnh RAM HĐH ≥ 90 % báo cả DB / JVM: Accepted một phần → `possible`, câu nhắc owner; vẫn vào nhóm Thiếu vì thiết kế đã duyệt có đề xuất này, xếp sau dấu hiệu mạnh. `active_mb` làm chứng cứ phụ.
- C-03 [Major] Nhóm Thừa lệch Dọn rác: Accepted → một hàm chung `reclaim.rightsizing`; VM không có số đo nghẽn được đếm ở ghi chú.
- C-04 [Major] Lượt LUN bị bỏ đói: Accepted → chạy trước lượt CPU, log thời gian từng lượt. Đo thật trên vCenter: không làm được ở đây, ghi trong PR.
- C-05 [Major] LUN chậm nhất của host là thẻ SD / LUN khác: Accepted → lưu độ trễ từng LUN `naa.` có IO, chỉ dùng LUN của datastore chính của VM.
- C-06 [Major] `hot_since` sai khi deploy / bị cắt: Accepted → chỉ đặt khi thấy chuyển ok → nghẽn.
- C-07…C-10 [Minor] sàn lưu lượng 10.000 gói; numa / snapshot / change chỉ cho VM đang chậm; p95 trên ready thô; thẻ VM chỉ nạp VM đó + VM cùng host, "chưa đủ số đo" thay cho "không thấy": Accepted.
- Q1 hai trang khuyên ngược nhau khi có limit: thêm chú thích trên đề xuất giảm ở trang Hiệu suất; chặn ở VP-3. Q2 limit vẫn tính vào điểm: giữ, nêu trong PR.

## Gate 2 (code): FAIL, 1 Blocker / 2 Major / 5 Minor; sửa hết trừ C-18
- C-11 [Blocker] Hai VM trùng tên làm trang trả 500: Accepted → duyệt từng dòng, cặp trùng ghi "chưa đo được nguyên nhân"; có test.
- C-12 [Major] VM tắt 28 ngày thành 28 ngày đo tải 0 → đề xuất giảm: Accepted → ngày không có tải nào thì không tính; test 2 ngày đo + 27 ngày tắt.
- C-13 [Major] Thiếu số đo limit coi là 0: Accepted → host_cpu chỉ "có thể", không đề xuất tăng vCPU.
- C-14…C-17 [Minor] truy vấn thừa ở thẻ, change_log không cận trên, lời khuyên khi không đo được CPU host, tài liệu mâu thuẫn: Accepted.
- C-18 [Minor] Rollout hai pod xoá `hot_since` một lần: chấp nhận, nêu trong PR.
- A2 vCenter chặn lời gọi > 256 series (KB 301449): Accepted → 5 counter tính mức giữ nguyên lời gọi 50 × 5; counter mới đi lượt riêng 40 × 6, LUN một host / lời gọi, lỗi không mất số cũ.
- Vòng 2: PASS WITH CONCERNS, 0 Blocker / 2 Major, đã sửa: C-19 lượt phụ dừng ở 60 % ngân sách để lượt CPU 60 phút luôn còn phần; C-20 một host bị từ chối không làm mất LUN của host khác.
- /simplify: trùng tên hằng `CT_VIEWS` với trang Hợp đồng (trang đó không chạy được) → tiền tố `ctn`, thêm test tên toàn cục không trùng; tab Capacity đọc `GET /api/contention/summary`. Chưa sửa: mục Hoãn.
- C-21 [Blocker, kiểm lại sau /simplify] Cặp VM trùng tên có co-stop ≥ 3 % lại làm trang 500 vì đề xuất của tên đó lọt vào chẩn đoán: Accepted → `cuts` / `ram` chỉ giữ VM phân biệt được; test hỏng khi bỏ bản sửa.
