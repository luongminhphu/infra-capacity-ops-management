# CHALLENGES — DB
## Gate 1 vòng 1 (Fable 20/12): BLOCK → đã xử lý trong PLAN.md

## C-01 [Blocker] Thưa còn 1 run/ngày làm lệch hệ số dùng thật Kế hoạch năm sau (itsm/annual.py _used, cửa sổ 7 ngày ở mốc 90/180 ngày)
- Quyết định: Accepted → D1 giữ run tốt đầu tiên mỗi khung 6 giờ VN (4 run/ngày, có giờ làm việc) + test fulfilment_items trước/sau thưa.
## C-02 [Major] Chấm lúc bàn giao / X07 / mốc xuất hiện VM đổi sau 14 ngày
- Quyết định: Accepted một phần → khung 6 giờ giảm sai lệch; phần còn lại chấp nhận và ghi tài liệu.
## C-03 [Major] hourly 30 ngày trùng mép cửa sổ dự báo 30 ngày → nhảy tầng giờ/ngày (đã chạy chứng minh)
- Quyết định: Accepted → mặc định 45, min 35, test _tier có lỗ.
## C-04 [Major] Lần đầu purge_metrics xoá ~11 triệu dòng không ngân sách, giữ vòng poll
- Quyết định: Accepted → ngân sách + more như purge_snapshots.
## C-05 [Major] D5 bỏ index: lợi ích chưa chứng minh trên PG16, bẫy rollout (pod cũ dựng lại, không guard)
- Quyết định: Deferred → Hoãn đến khi T-00 cho thấy > 1 GB.
## C-06 [Major] alert_key cố định theo mức → lên 90 % không báo lại
- Quyết định: Accepted → mục tổng CSDL mức crit có key riêng db|total|crit.
## C-07 [Major] Ngưỡng GB tuyệt đối báo mãi sau thưa (file không co); dead tuple không đo phình; thiếu chỗ lưu số đo
- Quyết định: Accepted → chỉ % volume admin khai + tăng trưởng + dự báo; đổi tên "autovacuum chậm"; lưu bytes + dead vào metrics kind db mỗi ngày.
## C-08 [Minor] Chi tiết D1 (mốc đầu ngày VN, captured_at, run import, months=0, chọn bằng Python, willDelete, mất lịch sử lỗi)
- Quyết định: Accepted toàn bộ vào D1.
## C-09 [Minor] ai_runs đã được ai_platform.alert_if_needed dọn
- Quyết định: Accepted → D3 chỉ report_archive.
## C-10 [Minor] Khoá cài đặt ngoài sao lưu cấu hình; bước đo riêng; mức tối thiểu quy tắc; enum Hỏi ICO
- Quyết định: Accepted → retention.alert.*, bước dbsize trước retention, quy tắc mặc định warn, chạy test MCP.
## Câu hỏi mở → T-00 + thẻ cho chủ sản phẩm
- Q1 bật thưa mặc định? → Chủ sản phẩm: BẬT, giữ 4 lần đọc/ngày (20/12). Q2 số VM / chu kỳ poll thật? Q3 PG dùng PVC riêng hay chung (WAL, DB khác)?

## Gate 1 vòng 2 (Fable 22/12, sau T-00): PASS WITH CONCERNS
- C-11 [Major] tắt thưa bằng env phụ thuộc thứ tự ConfigMap → image (`:latest`, pod restart kéo code mới, dọn ngay vòng đầu) → Accepted: D8 hai cách tắt (app_settings trước merge; ConfigMap thật trước merge), key tường minh, test env 0.
- C-12 [Major] `snapshot_runs` không có `captured_at` → Accepted: khung theo `started_at`, test run vắt ranh khung.
- C-13 [Minor] `scan` dùng mốc `now − N` khác mốc đầu ngày VN → Accepted: `scan` dùng cùng hàm chọn run, test willDelete = số purge xoá.
- C-14 [Minor] env số rỗng / "20Gi" làm crash; 20 GiB cao hơn chỗ dùng thật (WAL) → Accepted: DB_VOLUME_GB str parse khoan dung, mẫu 19, Inbox in GB đang dùng.
- C-15 [Minor] 0 hiện "Không dọn" dễ hiểu ngược; counter chung → Accepted: counter `thinned_runs`, nhãn "Không thưa" (T-04).
- Q1 lượt đầu "xem trước rồi mới xoá" → Rejected: thêm cơ chế; thay bằng D8 (số dòng + cách tắt trong PR, chủ SP quyết lúc duyệt).
