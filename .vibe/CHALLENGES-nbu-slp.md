# Gate 1 (03/12/2026) — PASS WITH CONCERNS
- F1 [Major] Chưa biết tên SLP vào từ đâu (catalog / job / policy) → Accepted: spike — xin chủ sản phẩm `unmappedUnits` thật + payload; test đi qua `offload()` với policy storage = SLP, ảnh không có unit.
- F2 [Major] Hình dạng /config/slps đoán → Accepted: payload thật làm fixture; parser nhận `operationList` + `operations`; "có SLP mà 0 operation" = warning.
- F3 [Major] Bảng mới thừa → Accepted: dùng `outage_storage_unit.disk_pool` qua `_note_units` (cho ghi None với tên SLP / nhóm); bỏ D2 / D4.
- F4 [Major] GET mới làm hỏng cả lượt catalog → Accepted: try riêng từng GET sau ảnh + unit; `NetBackupError.status`; test "SLP lỗi, ảnh vẫn lưu"; warning chỉ log (sửa D1 / D7).
- F5 [Major] storage-units không phân trang → Accepted nếu payload thật có `meta.pagination` nhiều trang.
- F6, F7, F8 [Minor] → Accepted: định nghĩa thao tác đích, giới hạn ghi docs + shortcut; pool_name chuẩn hoá trước so; demo có một policy trỏ SLP.
- Q2 nhóm storage unit → tách PR sau nếu đường dẫn không tồn tại.
Trạng thái: chờ dữ liệu thật của chủ sản phẩm (Q1, payload).
