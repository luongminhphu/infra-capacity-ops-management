# Gate 1 (03/12/2026) — PASS WITH CONCERNS
- F1 [Major] Chưa biết tên SLP vào từ đâu (catalog / job / policy) → Accepted: spike — xin chủ sản phẩm `unmappedUnits` thật + payload; test đi qua `offload()` với policy storage = SLP, ảnh không có unit.
- F2 [Major] Hình dạng /config/slps đoán → Accepted: payload thật làm fixture; parser nhận `operationList` + `operations`; "có SLP mà 0 operation" = warning.
- F3 [Major] Bảng mới thừa → Accepted: dùng `outage_storage_unit.disk_pool` qua `_note_units` (cho ghi None với tên SLP / nhóm); bỏ D2 / D4.
- F4 [Major] GET mới làm hỏng cả lượt catalog → Accepted: try riêng từng GET sau ảnh + unit; `NetBackupError.status`; test "SLP lỗi, ảnh vẫn lưu"; warning chỉ log (sửa D1 / D7).
- F5 [Major] storage-units không phân trang → Accepted nếu payload thật có `meta.pagination` nhiều trang.
- F6, F7, F8 [Minor] → Accepted: định nghĩa thao tác đích, giới hạn ghi docs + shortcut; pool_name chuẩn hoá trước so; demo có một policy trỏ SLP.
- Q2 nhóm storage unit → tách PR sau nếu đường dẫn không tồn tại.
Trạng thái: chờ dữ liệu thật của chủ sản phẩm (Q1, payload).

## Kết quả spike trên NBU thật (03/12/2026) → HOÃN
- API key của ICO, API version 11.0: `GET /config/slps` 200 — 9 SLP (Protection Plan `SLO_UUID_…_Backup_Only_…`), mỗi SLP 1 thao tác BACKUP → `operationList[].storage.name = "WORM"` (không Duplication / Replication).
- `GET /storage/storage-unit-groups` → 404 (errorCode 8961): bản 11.0 không có API này → bỏ phần nhóm.
- `GET /storage/storage-units` → 2 unit (`WORM`, `non-WORM`), 1 trang (limit 10) → F5 không xảy ra ở đây.
- Cả hai unit trên một disk pool (Backup_Storage) → luật "một disk pool" của #262 đã gắn đúng mọi tên lạ. Không làm tính năng (quy tắc 12: không code chết).
- Làm lại khi: có SLP nhân bản sang pool khác, hoặc NBU có ≥ 2 disk pool. Khi đó: parser `operationList[].storage.name` (thao tác đầu không phải SNAPSHOT / DUPLICATION / REPLICATION / IMPORT), ghi vào `outage_storage_unit` (F3), GET bắt lỗi riêng (F4), tài khoản cần quyền View SLP (lỗi 117 khi thiếu).
