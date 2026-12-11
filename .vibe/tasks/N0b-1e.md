# N0b-1e: Sửa Gate 2 milestone N0b (G4-F1…F9)
## Mục tiêu
Sửa các finding đã Accepted ở `.vibe/CHALLENGES.md` mục "Gate 2 milestone N0b". Hành vi khác giữ nguyên.
## Bối cảnh
- Đọc mục đó và dòng NB-F1. Quy tắc CLAUDE.md 7, 8, 11, 12.
- File: `backend/app/flex/collector.py`, `flex/service.py`, `backup/diagnose.py`, `inbox.py`, `frontend/js/views/backup_appliance.js`; test `tests/test_flex*.py`, `tests/test_backup_diagnose_flex.py`.
- KHÔNG sửa: schema / models, `flex/client.py`, `flex/parse.py`.
## Yêu cầu
1. **G4-F1** (`collector.py`):
   - linh kiện không có dòng cũ cùng (node, type, id), kể cả khi node mới tạo hoặc nguồn đồng bộ lần đầu, mà mức không ok → `state_since = None`;
   - mức ok → mức không ok trên dòng đã có → `now`;
   - đổi giữa hai mức không ok (bad ↔ crit) → giữ `state_since` cũ.
   - Test đi qua `store` ba lượt: có Disk lỗi → node vắng → node quay lại; kết quả `state_since is None` và bằng chứng diagnose là `current_only` với chữ "không rõ thời điểm".
2. **G4-F2** (`diagnose.py`): tách `type` thành token chữ thường theo ký tự không phải chữ / số.
   - Có token trong `{fan, power, psu, temperature, thermal}` → không gắn nhóm nào.
   - Còn lại, khớp nhóm khi có token bằng đúng một từ trong danh sách: storage `{disk, disks, drive, enclosure, raid, controller, storage, shelf}`; client `{network, nic, fc, fibre, fibrechannel, hba, adapter, port, ports, interface}`.
   - Test bảng: Enclosure Fan / Enclosure Power / Fan Controller → không; Support / Transport / Mechanical → không; Fibre Channel / HBA → client; Disk / RAID Controller → storage.
3. **G4-F3**:
   - bỏ bằng chứng "Node … không phản hồi" và khoá `responding` trong `diagnose_hw` nếu không còn dùng;
   - `hwError` chỉ thêm khi có `since` và `since ≤ lastAt + slack` của cụm. Chữ: "Không đọc được sức khoẻ phần cứng node X (mã …) từ … — lỗi phần cứng có thể không hiện".
   - Sửa test tương ứng: cụm `window` không còn bằng chứng flex nào.
4. **G4-F7**:
   - bỏ linh kiện có `since > lastAt + slack`;
   - bằng chứng `matched` có `measuredAt = iso(since)`;
   - `_diagnosis` của cụm `persistent` (khi `persist_days is not None`) → bằng chứng flex luôn `current_only`, truyền cờ vào `_flex_evidence`.
5. **G4-F4** (`flex/service._concurrent_jobs`):
   - nền = các job lỗi trong `[start − 14 ngày, start)`; nạp job từ `start − 14 ngày`, không từ `since − 14 ngày`;
   - nếu job cũ nhất của nguồn NBU (một truy vấn `min(end_time)` hoặc helper sẵn có) mới hơn `start − 14 ngày` → `baselinePerDay = None`;
   - JS (`backup_appliance.js`) hiện "chưa đủ lịch sử để so mức nền" khi `null`.
   - Test: `since` 200 ngày trước → không nạp job cũ hơn 21 ngày (patch `_load_jobs` kiểm tham số); nguồn có lịch sử 5 ngày → `None`.
6. **G4-F5**:
   - trên trang, `n.error` một mình không tạo issue và không nâng mức node. Hiện như ghi chú trong node: `lastError` + giờ, giống Inbox G3-F5;
   - `inbox.flex_items` import và dùng `STALE_HOURS` / `HW_OLD_DAYS` từ `flex/service.py`, không để số cứng.
7. **G4-F6**: một helper `state_text(c)` = `state or status or "lỗi"` trong `flex/service.py`, dùng ở tiêu đề / tóm tắt issue và trong bằng chứng diagnose (`diagnose_hw` điền sẵn `state` đã qua helper).
8. **G4-F9**:
   - không thêm nhận định dự báo đầy khi mức dung lượng đã `crit`;
   - `capacity_level` nhận % đã làm tròn 1 chữ số ở mọi nơi gọi (trang + Inbox): 89,96 → 90,0 → `bad`; khi đó hiển thị và mức khớp nhau.
   - Test số cụ thể: 89,94 → `warn`; 89,96 → `bad`.
9. **G4-F8**: chỉ thêm "theo node" vào câu `limits` của `issue()`.
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_flex*.py tests/test_backup_diagnose*.py tests/test_capacity_report.py -q -p no:cacheprovider` pass.
- [ ] Toàn bộ suite: `python -m pytest tests -q -p no:cacheprovider --deselect "tests/test_pdf_fill.py::test_pdf_fill[backup-pdf]"`. Báo nguyên văn dòng tổng kết.
- [ ] `python -m pyflakes` sạch cho các file .py đã sửa; `node --check frontend/js/views/backup_appliance.js` pass.
## Bẫy
- Giờ trong DB là naive UTC.
- Không chạy git stash / checkout / commit. Không in biến môi trường.
