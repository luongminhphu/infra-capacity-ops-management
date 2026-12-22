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

## Gate 2 T-01 (Fable 22/12): PASS WITH CONCERNS — không có ca xoá nhầm
- C-16 [Minor] F1 xem trước `snapshots_full` đếm cả run phần tháng xoá, báo số khi `months=0` → Accepted: `thin_victims(floor=)` + `scan` trả 0 khi tháng tắt; test backlog > 6 tháng.
- C-17 [Minor] F2 counter dòng 6 tháng gộp cả run bị thưa → Accepted: counter `aged_runs`.
- C-18 [Minor] F3 override hỏng quay về 14 = bật thưa → Accepted: riêng `snapshots_full` override không đọc được / ngoài khoảng = 0 + warning; test 5 giá trị.
- C-19 [Minor] F4 "Dọn ngay" hết ngân sách chờ tới mai; `more` của metrics đè `more` snapshot → Accepted: `run_now` bỏ `more` của metrics, đặt `_last_purge=None` khi còn; T-04 hiện "còn dữ liệu, lượt sau dọn tiếp".
- C-20 [Minor] F5 rows / oldest / dung lượng của dòng thưa trùng dòng tháng → Accepted: None (UI "—").
- C-21 [Minor] F6 test `>=` → Deferred: DB test dùng chung, đếm theo nguồn đã `==` (406); thêm test backlog + ngân sách ở C-16.
- Q1 run "ok" rỗng làm đại diện khung → Accepted: ưu tiên run có dòng `cluster_aggregates` trong khung (`thin_keep(full=)`), test.
- A1 (poll 5 phút × 20 nguồn → xem trước timeout) / A2 (`max(id)`, có từ trước) / A3 (số vòng lượt đầu) → ghi PR; HSC poll 60 phút, ~25 run/ngày/nguồn.

## Gate 2 T-02 (Fable 22/12): PASS WITH CONCERNS
- C-22 [Minor] F1 đổi `snapshots` 0 → N bật thưa mà 409 không đếm → Accepted: PUT đếm thêm `snapshots_full` theo tháng sắp lưu (`scan(months=)`), test.
- C-23 [Minor] F2 `report_archive` còn dọn trong `save()` → Rejected sửa: giữ cả hai (trùng thì rowcount 0); ghi PR.
- C-24 [Minor] F3 test `_tier` không phụ thuộc 45 → Accepted: 40 ngày giờ + purge + `_tier`; env < 35 kẹp lên 35.
- C-25 [Minor] F4 `_last_purge=None` chỉ ở pod nhận request → Accepted ghi PR (HSC 1 replica); T-04 hiện "còn dữ liệu".
- C-26 [Minor] F5 env hourly < 35 không chặn / log lặp / chữ 90 ngày → Accepted: kẹp 35, warning một lần mỗi giá trị, docstring; docs ở T-04.

## Gate 2 T-03 (Fable 22/12): PASS WITH CONCERNS
- C-27 [Major] F1 đo hỏng → im lặng trên số cũ → Accepted: mục `db|stale` (bad) khi lần đo thô gần nhất > 48 giờ; test.
- C-28 [Minor] F2 `measuredAt` = đầu bucket ngày → Accepted: lấy `max(MetricPoint.at)` thô; test qua `rollup`.
- C-29 [Minor] F3 điều kiện 5 báo thoáng qua sau khi dừng / một lượt `more` → Accepted: bỏ qua khi job không chạy gì 48 giờ; nhánh `more` cần lượt ok cũ ≥ 48 giờ; test.
- C-30 [Minor] F4 lên crit kèm "Đã hết" mức cũ → Accepted ghi tài liệu (hệ quả C-06).
- C-31 [Minor] F5 Compose không truyền DB_VOLUME_GB / SNAPSHOT_* → Accepted: thêm 3 biến vào docker-compose.yml.
- C-32 [Minor] F6 test không qua rollup; bảng mới top 15 báo trễ ~7 ngày → Accepted (test C-28) + ghi tài liệu.
- Q1 `db|novolume` warn đi ra kênh ngày đầu → Rejected đổi: một lần nhắc khai, tự hết khi khai; ghi PR (ConfigMap HSC cần thêm `DB_VOLUME_GB`).
- A1 `measure()` chưa chạy trên PG thật → ghi PR: kiểm `job_runs` dbsize + khung trên trang sau deploy.
