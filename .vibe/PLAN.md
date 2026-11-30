# Mục tiêu
"Mô phỏng sự cố" (tính năng 1/3 cho lãnh đạo; thứ tự 1 → 4 → 3). Người dùng chọn tắt một hoặc nhiều host / cluster / datastore / mảng storage / cả một site (vCenter). ICO dựng lại chuỗi đổ: VM nào ngừng, HA khởi động lại được bao nhiêu, VM nào phải khôi phục từ backup và khôi phục về đâu (site dự phòng đã khai), bản backup nào còn sau sự cố (storage unit → site đã khai), hệ thống nào vượt RTO / RPO / SLA, mất bao lâu, chi phí hạ tầng ngừng chạy — và kịch bản phục hồi từng bước theo mức quan trọng. PDF / Excel cho buổi họp lãnh đạo.

# Ngoài phạm vi
- Lưu kịch bản (v1: kịch bản trên URL).
- Thiệt hại kinh doanh — chỉ chi phí hạ tầng (showback) + nguy cơ vỡ SLA.
- Mạng, nguồn điện, DC vật lý; DRS / affinity / restart priority của vSphere (ghi là giả định).
- Đủ danh sách datastore của VM (collector chỉ giữ datastore chính — C-181, tính năng sau).
- Ghi bất cứ gì vào hạ tầng (quy tắc 1); AI.
- Route `/api/owner/*` (cổng Owner).

# Ràng buộc & quyết định
- D1: Gói `backend/app/outage/` — `calc.py` THUẦN (không DB, `now` bắt buộc), `models.py`, `service.py` (nạp một lần), `routers/outage.py`.
- D2: Không đổi `capacity.py` / `core.js`. Sức chứa = `capacity.build_capacity_model` trên host còn sống + `Policy` (CPU VÀ RAM theo `*_overcommit_max`, như `evaluate_ha_headroom`). Test: mục tiêu = host lớn nhất của cluster → kết luận đủ / không đủ trùng `evaluate_ha_headroom.survives` (C-184).
- D3: Mục tiêu trên query `t=<type>:<vc>:<name>` (`split(":", 2)`, tên có `:` vẫn đúng), `t=array:<sourceKey>`, `t=vcenter:<vc>`; datastore dịch tên → `ds_key` bằng helper dùng chung (đưa phép dịch của `showback/service.py:73` thành helper, dùng ở cả hai chỗ). `GET /api/outage`, `get_current_user`; `at=` (ISO) cố định thời điểm sự cố, mặc định = lần đồng bộ mới nhất, trang truyền `at` cho PDF / Excel (C-186).
- D4 Cấu hình (C-179, quyết định người dùng 29/11): 2 bảng mới trong `outage/models.py` (đăng ký cuối `models.py`; bảng mới → `create_all`, không đụng cột cũ):
  - Site = DC gồm NHIỀU vCenter (người dùng 29/11: DC = prod-vcenter8, vcenter8, infra-vcenter; DR = dr-vcenter8) — C-199. Bảng `outage_site` (name PK, `dr_site` nullable FK → outage_site.name, CHECK name <> dr_site) + `outage_site_member` (vcenter_key PK, site FK). vCenter không có dòng member = site riêng mang tên vCenter. Mọi vCenter của site (kể cả infra-vcenter — người dùng 29/11) khôi phục sang `dr_site`.
  - `outage_storage_unit` (nbu_key + name UNIQUE, `location` CHECK `site|array|offsite` nullable = chưa khai, `site` (tên site), array_source_key) — `sync_catalog` upsert tên unit (vị trí NULL) để admin có danh sách (C-196); `site` bắt buộc tên site, `array` bắt buộc array_source_key, `offsite` = cloud / tape / DC khác (an toàn thật) (C-193).
  - `outage_site`: từ chối `dr_site == name` (422); site đích có vCenter khác nền tảng → cảnh báo khi khai (C-195).
  - Admin sửa ở Cài đặt (`require_admin`). Khoá không còn trong `Settings` → calc bỏ qua.
  - Cột mới `backup_image.storage_units` (Text JSON `[[unit, expiresISO|null], …]` bản sao còn hạn, nullable, `additive`, đăng ký `stored_text` + test riêng vì bulk insert không qua kiểm) (C-192). Ghi ở `dr.service.store_restore_images`; backupId đã có trong cửa sổ đọc → UPDATE `storage_units` / `copies` / `expires_at` khi khác (bản sao SLP nhân bản sau) (C-191). Dòng NULL = chưa đọc; `[]` = đã đọc, không có tên unit. Còn dòng NULL của một NBU → lần đồng bộ sau đọc lại cửa sổ 400 ngày một lần cho NBU đó (tự lành cả dòng do pod cũ chèn).
  - Mục tiêu thêm `t=site:<tên>` (mọi vCenter của site); `t=vcenter:<vc>` vẫn có. NBU primary / media server / VCSA không bị tắt (ghi giả định trên trang + PDF; khai vị trí NBU primary = Deferred).
- D5 Mô hình (thay D4 cũ):
  - Trạng thái mỗi VM bật bị ảnh hưởng (loại trừ nhau): `ha` (khởi động lại tự động) · `restore_local` (khôi phục trên host / datastore còn sống cùng site) · `restore_dr` (khôi phục sang site dự phòng) · `wait_repair` (không có nơi chạy / không đủ tài nguyên / HA không rõ → chờ sửa, ngừng = `repairHours`) · `lost` (không còn bản khôi phục nào sau sự cố). VM tắt sẵn trên datastore chết → danh sách "cần khôi phục dữ liệu", không downtime / SLA / chi phí (C-187).
  - Host ngừng → VM ngừng. Datastore ngừng (trực tiếp / do mảng / do site; datastore cục bộ `host_count == 1` của host chết cũng ngừng) → VM không HA được. Host chỉ tính sức chứa khi `status == connected`. `clusterHa is None` (Proxmox / Nutanix / dữ liệu cũ) → tham số `haUnknown=assume_on|assume_off`, mặc định `assume_on` cho Nutanix, `assume_off` khác; hiện rõ (C-184). VM datastore `UNKNOWN` → dòng riêng "không rõ datastore", không coi là an toàn (C-181).
  - Xếp chỗ (HA, rồi restore_local, rồi restore_dr) theo mức quan trọng 1 → 4, VM "Chưa có owner" sau cùng, rồi tên VM; MỘT sổ sức chứa chung cho cả ba pha (CPU / RAM theo Policy từng cluster, `free_gb` datastore còn sống; restore cần dung lượng = disk đã dùng), khởi đầu = host sống − VM đang chạy (C-195). Đích restore_dr = các vCenter của `dr_site` của site chứa VM, chỉ một bước (DR cũng chết → wait_repair, không bắc cầu). Chọn đích tất định: cluster còn nhiều RAM nhất (theo Policy), datastore `free_gb` lớn nhất có host của cluster đó, hoà thì theo tên.
  - Bản khôi phục sau sự cố: image còn khi có ít nhất một bản sao còn hạn tại `at` (lọc theo hạn từng copy) trên storage unit không nằm trong vùng bị tắt; site chết kéo theo mảng mà mọi datastore nó làm nền thuộc các vCenter của site đó (`datastore_backing`) (C-193). Image mất → đánh dấu `expired=True` rồi gọi `dr.rules.restore_points`, lấy điểm `restorable` mới nhất (chuỗi Full / Incr gãy đúng như DR) (C-194). Catalog đọc theo lô bằng hàm mới (hoặc mở rộng `_catalog`) trả cả `storage_units`; không dùng `backup_image_state`; storage unit chưa khai vị trí hoặc image NULL → tính là còn NHƯNG đếm "giả định vị trí backup" và cảnh báo trên trang / PDF khi mục tiêu là site hoặc mảng. Ghép VM ↔ client theo `vm_client_keys`; client key khớp > 1 VM trong toàn snapshot → "mơ hồ", không tính được bảo vệ (C-183). Một truy vấn `BackupImage` theo lô cho tập VM cần restore (không gọi `client_detail` từng VM).
  - Thời gian: HA = `haRestartMin` (5). Restore = Σ GB đọc của điểm khôi phục mới nhất còn lại (thiếu thì `diskUsedGB`) / `restoreMBps` toàn cục, `streams` luồng song song (4), hàng đợi theo thứ tự xếp chỗ. `restoreMBps` mặc định = trung vị MB/s job FULL thành công ≥ 10 GB, kẹp [20, 1000], ghi "suy từ tốc độ backup"; không có thì 200. Hiện `lastDrill.rtoMinutes` của hệ thống cạnh kết quả làm đối chứng (C-182).
  - Mất dữ liệu (chỉ VM restore) = `at` − thời điểm bản khôi phục dùng được, so RPO (`parse_rpo`). HA = 0.
  - RTO mục tiêu: tham số `rto` (mặc định "4,8,24,72" giờ, ghi "giả định"). SLA: ngừng ước tính so ngân sách phút còn của tháng (`sla` TARGETS − downtime đã có). Mỗi hệ thống MỘT cột kết luận = mức xấu nhất của RTO / RPO / SLA + lý do (C-190).
  - Chi phí = Σ showback / tháng của VM ngừng ÷ 730 × giờ ngừng (ghi "chi phí hạ tầng, không phải thiệt hại kinh doanh").
- D5b `at` kẹp trong [lần đồng bộ mới nhất, now] (C-197).
- D6 Phạm vi owner (C-185): tính trên toàn hạ tầng; mọi con số trả về (KPI, dòng thời gian, chi phí, kịch bản) tính lại trên VM / hệ thống trong phạm vi; danh sách mục tiêu theo `osc.footprint()`; nhóm "Chưa có owner" chỉ hiện khi không lọc owner. Test: tổng khi lọc = tổng các dòng trả về.
- D7 Nạp dữ liệu một lần (C-188): snapshot `get_latest_combined` + `showback.service.report(with_basis=False)` (hệ thống + chi phí từng VM) + `datastore_backing` + datastore state + catalog theo lô; truyền xuống calc.
- D8 Tên & chỗ (C-189): trang "Mô phỏng sự cố" `#/simulate/outage` cạnh "Mô phỏng capacity". Kịch bản "Mất 1 host" ở whatif.js thêm link "Xem chuỗi đổ đầy đủ"; panel "Tác động" của thẻ CI host / cluster / datastore / mảng thêm nút mở trang với `t=` điền sẵn. Không sửa `impact.walk`.
- D9 Quy tắc 9 (VM kèm IP), 10 (PDF + Excel ở Trung tâm báo cáo + `exports.py`), 5 / 6, 7 (escape), 8 / 12.

# Tiêu chí hoàn thành
- [ ] `pytest tests/test_outage.py` với số cụ thể: HA đủ / thiếu chỗ (thứ tự mức quan trọng); trùng `evaluate_ha_headroom`; cluster chết hết host → `wait_repair` với `repairHours`; datastore / mảng chết → restore_local; site chết + site dự phòng → restore_dr, thiếu sức chứa → wait_repair; storage unit cùng site → `lost`, có bản WORM ở site khác → còn; client mơ hồ; tên có `:`; VM tắt; HA không rõ; thời gian restore theo luồng; RTO / RPO / SLA một cột; chi phí; phạm vi owner (tổng = dòng).
- [ ] Test schema: cột `backup_image.storage_units` có trong `additive`, store ghi đúng; bảng cấu hình CRUD admin (403 cho non-admin); `test_owner_access` pass.
- [ ] `python -m pytest tests -q` pass; pyflakes sạch; `test_report_center.py` pass.
- [ ] Demo: tắt một cluster / một site demo → KPI, dòng thời gian, bảng hệ thống, kịch bản; PDF / Excel; ui_audit 1440 + 390 → 0.

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| T-44 | Schema + ghi: `outage/models.py` 2 bảng, `backup_image.storage_units` (additive, store + UPDATE + đọc lại 400 ngày, upsert tên unit), `seed_demo` site map + vị trí 2 unit demo | — | Cao (schema, backup) | todo |
| T-45a | `outage/calc.py` thuần: mục tiêu → VM ngừng, xếp chỗ 3 pha (sổ chung), bản khôi phục còn (qua `restore_points`), 5 trạng thái + test | T-44 | Cao (capacity) | todo |
| T-45b | `calc.py`: thời gian (HA, hàng đợi restore), mất dữ liệu, RTO / RPO / SLA một cột, chi phí, dòng thời gian, kịch bản + test | T-45a | Cao | todo |
| T-46 | `outage/service.py` (nạp một lần, helper datastore tên → ds_key dùng chung với showback) + `routers/outage.py` (mô phỏng + cấu hình admin) + test phạm vi owner / quyền | T-45b | Cao (endpoint) | todo |
| T-47 | `report_outage.py` + `excel_outage.py` + `exports.py` + Trung tâm báo cáo | T-46 | TB | todo |
| T-48 | Trang `outage.js` + cấu hình ở Cài đặt + link từ whatif / thẻ CI + routes + docs | T-46 | TB | todo |
