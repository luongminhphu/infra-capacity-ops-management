## Gate 1 Blobstore pha 4 (05/12/2026) — PASS WITH CONCERNS
- F1 Major cột NULL + object lỗi → PDF rỗng 200 → Accepted: `read_or` ném lại BlobError gốc khi fallback trả None; Kho báo cáo / báo cáo tháng → 503 (hoặc 404 / 410 theo mã hiện có); test.
- F2 Major D1 không cờ, pod bản trước chưa chắc có read_or → Accepted phương án khuyến nghị: **bỏ D1** (luôn ghi kép như hiện nay); chỉ D3 làm rỗng sau khi đọc lại + so sha, sau cờ `BLOB_DB_RELEASE` **tắt mặc định**, tài liệu "bật sau khi mọi pod chạy bản này".
- F3 Major tín hiệu remaining → Accepted: hàm đếm theo yêu cầu (dòng chưa chép theo `_todo` + dòng còn byte trong cột), đưa vào `blob.check` / Inbox `storage_blob` sẵn có (không trang mới); tài liệu xử lý dòng fs hỏng trước khi gỡ PVC.
- F4 Major backup → Accepted: D7 thêm điều kiện bật cờ (diễn tập khôi phục PVC RustFS, snapshot kho ≥ lịch DB, pg_dump cuối còn byte); đổi endpoint = chép bucket + chờ missing = 0; nâng mức Inbox `missing` khi cờ bật.
- F5 Minor → Accepted: trần byte dùng lại max_bytes; truy vấn chỉ id / key / sha với `IS NOT NULL`; tick trả kết quả khi làm rỗng; bỏ qua khi cột còn NOT NULL (SQLite cũ); overlay `$patch: delete`, không emptyDir; sửa comment RWX.
- Q1 trạng thái production chưa rõ → cờ tắt mặc định làm pha 4 vô hại tới khi người vận hành bật. Q2 không viết đường nạp lại; tài liệu.

# Gate 2 (BS4-1)
## G2-F1 [Major] release coi sự cố kho như dòng hỏng → Accepted: chỉ BlobNotFound / BlobCorrupt vào _BAD; BlobError khác dừng lượt (test outage).
## G2-F2 [Major] lỗi đọc PDF đốt MAX_ATTEMPTS báo cáo tháng → Accepted: chỉ ghi `error`, giữ status / attempts, vòng sau thử lại.
## G2-F3 [Minor] UPDATE không điều kiện status → Accepted cùng F2 (lọc status pending / failed, không đổi status).
## G2-F4 [Minor] toCopy / inDb cũ tới 24 giờ → Accepted: lượt có copied / released ghi lại pending vào blob.check.
## G2-F5 [Minor] inspector mỗi tick → Rejected: 2 truy vấn catalog khi cờ bật, không đáng thêm cache.
- Rủi ro cấu hình (đổi bucket / endpoint, quay về fs sau khi làm rỗng; rollback image cũ) → ghi vào docs.
