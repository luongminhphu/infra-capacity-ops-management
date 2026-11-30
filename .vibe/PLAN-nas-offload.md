# Mục tiêu
Backup → Lưu trữ backup: giả định "chuyển backup của 1 hoặc nhiều policy ra NAS riêng" → ước tính kho backup chính (disk pool / storage
unit) giảm bao nhiêu, trình bày as-is / to-be (dung lượng đang dùng, %, tăng / ngày, số ngày tới ngưỡng high-water) và NAS cần bao nhiêu.

# Ngoài phạm vi
Lưu kịch bản; xuất PDF / Excel (v1 chỉ web); giả định chi phí NAS; thay đổi gì trên NetBackup (chỉ đọc, quy tắc 1).

# Dữ liệu sẵn có (đã đọc)
- `dr/models.BackupImage`: mọi image còn hạn (nạp 400 ngày), `policy`, `kbytes` (dữ liệu logic trước dedup), `storage_units` JSON
  `[[unit, expiresISO|null], …]` các bản sao còn sống, `nbu_key`.
- `backup/analysis.analyze`: `storage` rows (usedTB / totalTB / highWaterPct / growthTBPerDay / daysToFull theo `metrics.linear_forecast`),
  jobs trong kỳ (policyName, kbytes) → tốc độ ghi mỗi policy.

# Quyết định (sau Gate 1 — CHALLENGES-nas-offload.md)
- D1 Phép tính thuần `backup/offload.py::simulate(pools, units, images, selected, now)` + đọc DB ở `backup/service.offload(db, server, selected)`:
  một truy vấn tuple `BackupImage (nbu_key, policy, kbytes, storage_units)` lọc `nbu_key` trong SQL, cùng dòng storage (disk pool) đã có —
  KHÔNG gọi `build_summary_inputs`, không dùng job. Endpoint `GET /api/backup/offload?server=&policy=<nbuKey>|<tên>&policy=…` (tham số lặp,
  không CSV), `get_current_user` + feature backup, KHÔNG lọc Owner (kho dùng chung; ghi trên khối).
- D2 Nối unit → pool: cột nullable `disk_pool` trên `outage_storage_unit` (additive), ghi ở `dr/service._note_units` (cả dòng đã có) từ
  `parse_storage_unit` (`diskPool`); demo đã có `stu-msdp-01 → msdp-pool-01`. Gom logic theo pool; khử trùng (image, pool); lọc theo hạn TỪNG
  bản sao trong JSON (≥ now, null = không hết hạn). Unit không có pool (tape / cloud / basic) → "không có số dung lượng".
- D3 Hệ số giảm: pool không phải MSDP / PureDisk (theo `storageType`) → 1. MSDP → KHOẢNG: thấp = logic × (used ÷ Σ logic còn sống của pool),
  cao = min(logic, used). `coveragePct` = Σ logic có pool ÷ Σ logic mọi image còn sống của server; < 80 % → cảnh báo rõ (không kẹp im lặng).
  Hệ số theo policy (`dedupRatio` của job) → Deferred: chưa xác minh trên NBU thật.
- D4 Tăng / ngày to-be = growth × (1 − tỷ lệ logic của policy chọn trên pool) (ước tính); growth None / ≤ 0 → "chưa đủ lịch sử / không tăng",
  không tính to-be growth; daysToFull to-be theo high-water.
- D5 Giải phóng theo thời gian: đổi đích chỉ áp cho backup mới → trả mức giải phóng sau 30 / 90 / 365 ngày và khi hết retention (cộng theo hạn
  từng bản sao) + phần không bao giờ tự giải phóng (hạn null). Mặc định chuyển mọi bản sao ở mọi pool, ghi rõ giả định; chọn pool → v2.
- D6 NAS cần = logic còn sống của policy chọn (một bản, không dedup) và × hệ số MSDP (nếu NAS dedup tương đương) + tăng ròng 12 tháng theo D4.
- D7 UI (tab Lưu trữ backup): chọn policy (`uiMultiSelect`, mỗi policy kèm logic còn sống), bảng as-is → to-be mỗi pool (used, %, mức theo
  ngưỡng storage hiện có, tăng / ngày, ngày tới high-water; MSDP hiện khoảng), dòng giải phóng theo mốc, thẻ NAS cần, coverage + giả định.
  Không lưu, không xuất (v1).

# Tiêu chí hoàn thành
- [ ] Test số liệu: pool MSDP 100 TB gồm 2 unit, used 80 TB, logic 200 TB, policy A 50 TB → khoảng giảm 20–50 TB (thấp × 0,4; cao = min(50, 80));
  growth 1 TB/ngày → 0,75; AdvancedDisk hệ số 1; copy hết hạn trên pool A / còn trên pool B; hai copy cùng pool đếm một lần; policy trùng tên
  hai primary tách nhau; growth ≤ 0 → không tính; coverage < 80 % → cảnh báo; giải phóng theo mốc 30 / 90 / 365 / null.
- [ ] Route quyền + owner scope; UI audit 1440 + 390 TỔNG 0; `python -m pytest tests -q` pass.

# Bổ sung của chủ sản phẩm (30/11)
- D8 Estimate luôn có ba số: **trước dedup** (logic còn sống), **sau dedup** (vật lý trên pool; MSDP = khoảng thấp–cao, non-MSDP = trước dedup)
  và **%** (tỷ lệ dedup x:1, % giảm của pool theo logic và theo used, % dùng trước / sau) — cho từng policy chọn, tổng, mỗi pool as-is / to-be và
  NAS cần. Backend trả sẵn (một nguồn số); test số liệu: pool logic 200 TB / used 80 TB → 2,5:1; policy A 50 TB trước dedup → sau 20–50 TB,
  giảm 25 % logic và 20 TB = 25 % used.

# Mở rộng (chủ sản phẩm 30/11 — "không thấy chỗ nhập thông tin What-if")
- D9 Tab riêng **"Giả định"** trên thanh tab Backup & DR (sau "Lưu trữ backup"); khối hiện tại chuyển sang tab này (xoá khỏi tab Lưu trữ,
  để một lối tắt "Mở Giả định NAS"). Form nhập rõ ràng ở đầu trang (nhãn một dòng, MASTER §6), nút **Tính**; kết quả as-is / to-be bên dưới.
- D10 Ô nhập: (1) Policy (chọn nhiều, như cũ); (2) Disk pool chuyển đi (chọn nhiều, mặc định mọi pool có dữ liệu của policy chọn — chỉ trừ
  ở pool được chọn; bản sao ở pool không chọn giữ nguyên); (3) Dung lượng NAS dự kiến (TB, tuỳ chọn) → đủ / thiếu + NAS đầy sau bao lâu;
  (4) Tỷ lệ dedup / nén của NAS (x:1, ≥ 1, mặc định 1 = không dedup) → NAS cần = logic ÷ tỷ lệ; (5) Ngày bắt đầu chuyển (mặc định hôm nay,
  ≥ hôm nay, ≤ +365) → mốc giải phóng tính từ ngày bắt đầu; (6) Tăng trưởng dữ liệu %/năm (tuỳ chọn; trống = theo xu hướng / catalog như
  hiện nay) → áp cho tăng / ngày của policy chọn (NAS) và phần còn lại (kho chính).
- D11 Backend nhận đúng các tham số này (validate ở router: số dương, khoảng hợp lý, pool thuộc server), một nguồn số; báo cáo PDF / Excel
  nhận cùng bộ tham số (nút xuất ở tab mang tham số đang nhập; Trung tâm báo cáo giữ ô policy như cũ — các tham số khác mặc định).
