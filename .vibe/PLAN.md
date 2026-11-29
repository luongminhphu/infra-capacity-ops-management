# Mục tiêu
"Diễn tập thảm hoạ ảo" (tính năng 1/3 cho lãnh đạo; thứ tự 1 → 4 → 3). Người dùng chọn tắt một hoặc nhiều host / cluster / datastore / mảng storage / cả một vCenter (site). ICO dựng lại chuỗi đổ: VM nào ngừng, HA khởi động lại được bao nhiêu trên phần còn lại, VM nào phải khôi phục từ backup, hệ thống nào vượt RTO / RPO, mất bao lâu, chi phí hạ tầng ngừng chạy, có vỡ SLA tháng không — và một kịch bản phục hồi từng bước theo mức quan trọng. Có PDF / Excel cho buổi họp lãnh đạo.

# Ngoài phạm vi
- Lưu kịch bản vào DB (v1: kịch bản nằm trên URL, chia sẻ bằng link).
- Thiệt hại kinh doanh (doanh thu mất) — chỉ chi phí hạ tầng từ showback + nguy cơ vỡ SLA.
- Mô phỏng mạng, nguồn điện, DC vật lý; DRS / affinity; vMotion.
- Ghi bất cứ thứ gì vào hạ tầng (quy tắc 1 — tính năng chỉ đọc DB của ICO).
- AI viết chữ (để cho tính năng 3).

# Ràng buộc & quyết định
- D1: Gói mới `backend/app/outage/` — `calc.py` THUẦN (nhận host / VM rows, hệ thống, backup, giá, giả định → kết quả; không DB), `service.py` (nạp dữ liệu một lần, gọi calc), `routers/outage.py`. Tên gói không trùng thư viện chuẩn.
- D2: Không đổi `capacity.py` / `core.js` (quy tắc 3). Kiểm sức chứa sau sự cố bằng `capacity.build_capacity_model` trên host còn sống của từng cluster + `Policy` hiện hành (như `evaluate_ha_headroom`).
- D3: Đầu vào = danh sách mục tiêu `type:key` trên query (`?t=host:<vc>:<host>&t=cluster:<vc>:<name>&t=datastore:<vc>:<name>&t=array:<sourceKey>&t=vcenter:<vc>`), khoá theo dữ liệu snapshot (`vcenterKey` + tên), mảng storage qua `infra.datastore_backing`. GET, `get_current_user`; không ghi DB.
- D4: Mô hình (giả định hiện trên trang, chỉnh được qua tham số, có mặc định):
  - Host chết: VM bật trên đó ngừng. Datastore chết (trực tiếp / do mảng / do site): VM có `datastore` trên đó ngừng và KHÔNG thể HA → phải khôi phục từ backup.
  - HA: VM ngừng do host, cluster có `clusterHa` và còn host sống → xếp khởi động lại theo mức quan trọng (1 → 4, rồi tên VM) cho tới khi vượt `cpu_overcommit_max` hoặc RAM 100 % của host còn sống; phần còn lại "không đủ tài nguyên" → chờ (không tính là khôi phục). Thời gian HA `haRestartMin` (mặc định 5 phút).
  - Khôi phục từ backup: điểm khôi phục mới nhất (`dr` catalog / `backup_image_state`), dung lượng đọc = `readGB` của điểm (thiếu thì `diskUsedGB`), tốc độ = MB/s backup thật của client (BackupJob kbytes / elapsed) nếu có, không thì `restoreMBps` (mặc định 200), `streams` luồng song song (mặc định 4), xếp hàng theo mức quan trọng. Không có bản khôi phục → "không khôi phục được".
  - Mất dữ liệu = thời điểm sự cố − lastBackupAt, so RPO theo mức quan trọng (`parse_rpo` từ ngưỡng backup).
  - RTO mục tiêu theo mức quan trọng: chưa có trong hệ thống → tham số `rto` dạng như RPO, mặc định "4,8,24,72" giờ (ghi rõ "giả định").
  - Chi phí: Σ showback / tháng của VM ngừng ÷ 730 × số giờ ngừng (ghi rõ "chi phí hạ tầng, không phải thiệt hại kinh doanh"). SLA: downtime ước tính so ngân sách phút còn lại của tháng (`events/sla.TARGETS` − downtime đã có) → "vỡ SLA tháng".
- D5: Phạm vi owner (`OwnerScope`): mô phỏng trên toàn hạ tầng (chuỗi đổ không dừng ở ranh giới owner) nhưng chỉ trả hệ thống / VM trong phạm vi.
- D6: Quy tắc 9 (VM kèm IP), 10 (PDF + Excel ở Trung tâm báo cáo + `exports.py`), 5 / 6 (tiếng Việt, 4 mức trạng thái), 7 (escape), 8 / 12 (nạp một lần, không N+1).
- D7: Trang mới ở miền Quy hoạch, cạnh "Mô phỏng capacity": `#/simulate/outage` "Diễn tập thảm hoạ". Phần backup / DR ẩn (ghi chú) khi module backup tắt.

# Tiêu chí hoàn thành (kiểm chứng được)
- [ ] `pytest tests/test_outage.py` — số cụ thể: host chết + HA đủ chỗ / thiếu chỗ (thứ tự theo mức quan trọng), datastore / mảng chết → phải restore, thời gian restore theo luồng, vượt RTO / RPO, chi phí, vỡ SLA, phạm vi owner.
- [ ] `python -m pytest tests -q` pass; `pyflakes` sạch; `test_report_center.py` + `test_owner_access.py` pass.
- [ ] Demo: chọn tắt một cluster demo → trang hiện KPI, dòng thời gian, bảng hệ thống, kịch bản phục hồi; PDF / Excel tải được; ui_audit 1440 + 390 → 0.

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| T-44 | `outage/calc.py` thuần + test số cụ thể | — | Cao (capacity) | todo |
| T-45 | `outage/service.py` + `routers/outage.py` + `report_outage.py` + `excel_outage.py` + `exports.py` | T-44 | Cao (endpoint mới, owner scope) | todo |
| T-46 | Trang `outage.js` (chọn mục tiêu, KPI, biểu đồ dòng thời gian, bảng, kịch bản) + routes + Trung tâm báo cáo + docs | T-45 | TB | todo |
