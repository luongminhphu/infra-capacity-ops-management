# CHALLENGES — VP-3 (Gate 1: PASS WITH CONCERNS, 1 Blocker / 4 Major / 2 Minor)
- C-01 [Blocker] CPU sau cắt ≥ 90 % báo giả vì p90 = đỉnh khi mới đo ≤ 9 ngày: Accepted → cần ≥ 10 ngày đo.
- C-02 [Major] Dùng nguồn `contention` kéo theo sự cố, Discord, điểm: Accepted → nguồn riêng `reclaim`, ngoài events và điểm.
- C-03 [Major] Ready / co-stop / balloon tăng không phải do cắt: Accepted → chỉ CPU bận và RAM trong HĐH tính là xấu đi.
- C-04 [Major] Lịch sử limit thưa, balloon chập chờn: Accepted → dấu theo ngày ở `vm_cpu_day.held`, dính 7 ngày.
- C-05 [Major] Vòng đời `perf`: Accepted cả 4 điểm (D7).
- C-06 [Minor] Mất theo dõi snapshot của VM thu hồi cả máy: Accepted → giữ dòng, tiền 0.
- C-07 [Minor] Đếm độ trễ trong SQL; VM trùng tên: Accepted.
- Q1 limit cố định → "gỡ limit" là một bước của kế hoạch nên việc bị chặn có đường ra; mục đang mở quá 45 ngày thì bỏ, chấp nhận. A1 kho lớn hơn `PERF_MAX_VMS`: "chưa so được", chấp nhận. A3 limit đọc từ `extras["config"]` của chính lượt này.
## Gate 2 (PASS WITH CONCERNS, 0 Blocker / 3 Major / 3 Minor)
- C-08 [Major] Đề xuất vCPU bị chặn bị bỏ sau 7 ngày: Accepted → `_collecting` xét cả `cpuHold` (45 ngày) + test.
- C-09 [Major] RAM trả lại một phần vẫn báo xấu vì đỉnh 30 ngày của Zabbix: Accepted → thôi so RAM từ lúc trả lại + test.
- C-10 [Major] Lượt không đọc được cấu hình làm mất chặn: Accepted → lấy limit lưu lần trước ở `cfg_fact_state` + test.
- C-11 [Minor] Quá 30 ngày mục xấu hiện như bình thường: Accepted → "từng xấu đi, đã hết 30 ngày theo dõi".
- C-12 [Minor] VM trùng tên có instanceUuid: Accepted → áp dấu theo ngày.
- C-13 [Minor] Trang Hiệu suất VM đọc kiểm kê hai lần (`showback.report`): Deferred, có sẵn ở Dọn rác, số truy vấn không tăng theo VM (test).
- Q2 đỉnh RAM Zabbix ngay sau khi cắt có thể gợi ý cắt tiếp 1–2 ngày: Deferred, có từ GD.
