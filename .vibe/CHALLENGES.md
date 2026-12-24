# CHALLENGES — VP-3 (Gate 1: PASS WITH CONCERNS, 1 Blocker / 4 Major / 2 Minor)
- C-01 [Blocker] CPU sau cắt ≥ 90 % báo giả vì p90 = đỉnh khi mới đo ≤ 9 ngày: Accepted → cần ≥ 10 ngày đo.
- C-02 [Major] Dùng nguồn `contention` kéo theo sự cố, Discord, điểm: Accepted → nguồn riêng `reclaim`, ngoài events và điểm.
- C-03 [Major] Ready / co-stop / balloon tăng không phải do cắt: Accepted → chỉ CPU bận và RAM trong HĐH tính là xấu đi.
- C-04 [Major] Lịch sử limit thưa, balloon chập chờn: Accepted → dấu theo ngày ở `vm_cpu_day.held`, dính 7 ngày.
- C-05 [Major] Vòng đời `perf`: Accepted cả 4 điểm (D7).
- C-06 [Minor] Mất theo dõi snapshot của VM thu hồi cả máy: Accepted → giữ dòng, tiền 0.
- C-07 [Minor] Đếm độ trễ trong SQL; VM trùng tên: Accepted.
- Q1 limit cố định → "gỡ limit" là một bước của kế hoạch nên việc bị chặn có đường ra; mục đang mở quá 45 ngày thì bỏ, chấp nhận. A1 kho lớn hơn `PERF_MAX_VMS`: "chưa so được", chấp nhận. A3 limit đọc từ `extras["config"]` của chính lượt này.
