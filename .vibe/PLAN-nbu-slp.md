# Mục tiêu
Giả định "chuyển policy ra NAS" gắn đúng disk pool cho bản backup mà job / catalog ghi **tên SLP hoặc tên nhóm storage unit** (không phải tên storage unit),
trên máy chủ NBU có ≥ 2 disk pool (máy 1 pool đã đúng nhờ #262). NetBackup của chủ sản phẩm: **11.0 (Build 0055)** (03/12/2026).

# Ngoài phạm vi
Hiển thị SLP trên giao diện; phân tích nhân bản / bản sao theo SLP; ghi bất cứ gì vào NetBackup.

# Quyết định
- D1 Chỉ thêm 2 lệnh GET (quy tắc 1, ghi CLAUDE.md cùng PR): `GET /config/slps` (có từ API 8.1.2), `GET /storage/storage-unit-groups`
  (chưa xác nhận đường dẫn trong tài liệu — 404 → bỏ qua lặng lẽ, ghi một dòng trong warnings). Đọc trong phiên `collect_dr` hiện có (leader, khoá nguồn).
- D2 Bảng mới `backup_storage_target`: `nbu_key`, `name`, `kind` (`slp`|`group`, CHECK), `disk_pool` (nullable = không xác định), `captured_at`; UNIQUE(nbu_key, name).
  Thay toàn bộ theo nbu_key trong transaction; **lần đọc lỗi hoặc rỗng không xoá dữ liệu cũ**.
- D3 Suy ra pool: SLP = storage unit của thao tác Backup đầu tiên (không phải Duplication / Replication) → pool của unit đó (danh sách storage unit cùng lượt,
  `dr.service.pool_name`); đích của SLP là nhóm → pool của nhóm. Nhóm = pool chung của mọi thành viên; thành viên khác pool / không rõ → NULL (không đoán).
- D4 Dùng: `backup/service._catalog` thêm `unit_pool.setdefault((key, name), pool)` cho target có pool (storage unit thật luôn thắng). Không đổi `offload.simulate`.
- D5 Parser chịu lỗi: thiếu khoá → bỏ dòng; tên trường đọc theo vài dạng (`attributes.slpName|name`, `operations[].operationType|type`, `storageUnit|storage.name`).
  Fixture JSON từ tài liệu API (không bịa) — ghi rõ nguồn; chủ sản phẩm có thể gửi payload thật sau.
- D6 Demo (quy tắc 2): 2 SLP (một trỏ unit demo, một trỏ nhóm) + 1 nhóm, khớp storage unit demo.
- D7 Quyền: tài khoản NBU chỉ đọc cần quyền xem SLP / storage unit group; 401 / 403 → warning "SLP: thiếu quyền …", không hỏng đồng bộ.

# Tiêu chí hoàn thành
- [ ] Test có số: SLP Backup→unit A (pool P2) ⇒ ảnh ghi tên SLP vào P2 trong giả định NAS; nhóm {A(P1), B(P2)} ⇒ không xác định; 404 nhóm ⇒ SLP vẫn đọc;
      lỗi / rỗng ⇒ giữ dữ liệu cũ; storage unit thật cùng tên thắng target.
- [ ] pytest -m "not slow" pass; pyflakes; CLAUDE.md quy tắc 1 + bản đồ code; skill netbackup-api; docs/huong-dan-chi-tiet.md (giả định NAS).

# Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| SLP-01 | client (2 GET + parser) + demo + model/bảng + lưu ở dr.service + dùng ở backup/service._catalog + test + docs | Cao (client nguồn, schema) | todo |
