# CHALLENGES — AD

## Gate 1 (22/12): PASS WITH CONCERNS, nhận hết
- F1 job restore / copy lẫn vào → chỉ `category = backup`, FULL / còn lại qua `backup_kind()`.
- F2 việc lớn hằng tháng → nền 125 ngày, lớn thứ hai cả nền, trung vị 28 đêm cuối.
- F3 bản Incremental sau vài đêm lỗi → chia cho số đêm từ bản thành công trước, tính cả bản Full (≤ 7).
- F4 một ngày tăng không phải tốc độ → `bad` chỉ khi ngày kế tiếp còn tăng ≥ nửa; hướng dẫn ghi rõ tin “Đã hết”.
- F5 đổi dung lượng datastore → bỏ ngày đó. F6 khoá có ngày + mức, alertKey có ngày.
- F7 khoá giữa các pod qua `jobruns.timed(anywhere=True)`; kết quả ghi độ nhạy, lệch thì không hiện; preview giữ 6 giờ; cộng job trong SQL.
- F8 đọc thẳng `metric_rollups.last`. F9 xét 4 ngày. F10 bật mà chưa quét → rỗng; quá 6 giờ → raise.
- Q1 ngưỡng phải nhìn trên số thật qua bảng thử trước khi bật.

## Gate 2 (22/12): PASS WITH CONCERNS, nhận hết
- F1 kết quả lệch độ nhạy = rỗng → tin "Đã hết" giả → đang bật mà không có kết quả đúng độ nhạy, còn mới thì raise (thay F10 Gate 1). Tắt = hết mọi mục, có chủ ý.
- F2 tăng nhiều ngày liền thành nếp → các ngày bất thường liền kề không vào nền (≤ 7 ngày), chung một `since` làm khoá.
- F3 ngày chạy dở làm tốc độ thấp → lấy ít nhất tốc độ ngày trước. F4 tiêu đề ghi tổng thật + số đêm. F5 đêm 0 KB là đêm có chạy.
- F6 điểm thô đọc 3 cửa sổ 6 giờ; đo truy vấn metrics trên PostgreSQL. F7 đã sửa.
- Q2 sàn % ở datastore rất lớn (50 TB → 1,5 TB ở mức Cao): để chủ SP nhìn bảng thử trên số thật rồi quyết.
