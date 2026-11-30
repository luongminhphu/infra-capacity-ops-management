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

# Quyết định
- D1 Phép tính thuần `backup/offload.py::simulate(units, images, jobs, policies, days)` (rule 11 test số liệu), gọi qua
  `backup/service` một lần đọc; endpoint `GET /api/backup/offload?policies=a,b&server=&days=` (`get_current_user`, feature backup, OwnerScope
  như các route backup khác — kiểm cách route backup lọc owner).
- D2 Mỗi storage unit: logic còn sống của policy p trên unit u = Σ kbytes image có bản sao còn sống trên u (hết hạn ≥ now).
  Hệ số giảm (dedup / nén) của unit = used vật lý ÷ Σ logic mọi image trên unit (kẹp 0,02–1; thiếu catalog → 1 và ghi "chưa đọc catalog").
  Giảm được = logic của các policy chọn × hệ số (ước tính trung bình — dedup giữa policy không tách được: nêu rõ).
- D3 Tăng / ngày: tốc độ hiện tại (growthTBPerDay) − phần của policy chọn = Σ kbytes job thành công của policy trong kỳ ÷ số ngày × hệ số ×
  (tỷ lệ job của policy ghi vào unit đó — dùng image `storage_units` của job; không xác định được thì chia theo tỷ lệ logic). To-be daysToFull =
  (high-water × total − used_to_be) ÷ growth_to_be (≤ 0 hoặc không tăng → "không chạm ngưỡng").
- D4 NAS cần: dữ liệu logic giữ lại của policy chọn (một bản, bản sao dài nhất) + tăng trong 12 tháng theo tốc độ kỳ; hiển thị cả "nếu NAS
  không dedup" (logic) và "nếu NAS dedup như kho hiện tại" (× hệ số).
- D5 UI: khối "Giả định chuyển policy ra NAS" trong tab Lưu trữ backup: chọn policy (`uiMultiSelect`, kèm dung lượng logic mỗi policy để chọn
  có cơ sở), bảng as-is → to-be mỗi storage unit + hình `svg_as_is_to_be`-tương đương web (thanh % trước / sau, mức 4 chữ AN TOÀN … theo
  ngưỡng storage hiện có), thẻ NAS cần, ghi chú giả định. Không lưu.
# Tiêu chí hoàn thành
- [ ] Test số liệu: unit 100 TB, used 80 TB, logic 200 TB (hệ số 0,4), policy A logic 50 TB → giảm 20 TB → 60 TB / 60 %; tăng 1 TB/ngày, A
  0,25 → 0,75; daysToFull đúng; image hết hạn / ở unit khác không tính; NAS cần đúng; không catalog → hệ số 1 + cảnh báo.
- [ ] Route quyền + owner scope; UI audit 1440 + 390 TỔNG 0; `python -m pytest tests -q` pass.
