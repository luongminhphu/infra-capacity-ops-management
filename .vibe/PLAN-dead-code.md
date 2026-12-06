# Mục tiêu
Dọn code chết trong backend (theo bản đồ graphify + grep toàn repo) và tối ưu `data_access._platform()`; hành vi giữ nguyên.

# Ngoài phạm vi
- Hàm chỉ test dùng nhưng có lý do giữ: `invalidate_run_cache` / `invalidate_jobs_cache` (móc test), `scheduler.sync_hardware_sources` (cùng bộ `sync_*`), `proposal_doc.text_of` (ghi rõ "for tests").
- Import đăng ký model ở cuối `models.py`, re-export `pdf_kit` ← `report_pdf` (cố ý).
- 3 file pyflakes 3.11 không đọc được (report_backup / report_license / report_spend): CI 3.12 kiểm.

# Quyết định
- D1: Xoá hàm không ai gọi (kể cả test): `capacity.get_cluster_list` (core.js `getClusterList` vẫn dùng ở web — không phải phép tính, quy tắc 3 không áp), `collectors/locks.busy_sources`, `correlation/service.ips_of_ci`, `dr/service.for_system`, `showback/service.system_month`.
- D2: Xoá `owners/service.assign_auto` (bản ghi từng dòng, đã thay bằng ghi theo lô ở `owners/rules.py`); test seed gán tự động bằng `SystemMember` trực tiếp.
- D3: Xoá `shared/identity.is_virtual_mac` + `VIRTUAL_MAC_PREFIXES` (không code chạy thật nào dùng) + test của nó + nhắc trong CLAUDE.md.
- D4: `_platform()` tra một lần mỗi khoá vCenter trong `_rows_of` (Opus đã sửa, 5 dòng).
- Gate 1 bỏ qua: xoá code đã kiểm bằng grep, không đổi hành vi. Gate 2 bắt buộc (chạm `capacity.py`).

# Tiêu chí hoàn thành
- [ ] `python -m pyflakes` sạch trên mọi file đã sửa
- [ ] grep tên đã xoá trong `backend/ frontend/ CLAUDE.md docs/` = 0 (trừ `getClusterList` của core.js)
- [ ] CI `pytest` xanh (máy local chỉ có Python 3.11, không chạy đủ bộ test)

# Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| DC-1 | Xoá hàm + import chết (D1–D3) | TB | todo |
