# DB-T04: Khung "Cảnh báo dung lượng" + tài liệu
## Mục tiêu
Trang Cài đặt → Lưu trữ dữ liệu (`frontend/js/views/retention.js`) có khung "Cảnh báo dung lượng CSDL" dùng API T-03, các dòng
thưa lịch sử hiện đúng (C-15, C-20, C-19); `docs/huong-dan-chi-tiet.md` cập nhật theo D1–D9.
## Bối cảnh cần biết
- PLAN.md D1–D9; CHALLENGES.md C-15, C-19, C-20, C-22, C-25, C-26.
- API (đã có, sinh trong `frontend/js/api_client.js`): `api.retention.getAlerts()` → `{settings:{volumeGb, warnPct, badPct, critPct,
  tableGrowthPct, tableMinMb}, envVolumeGb, measuredAt, totalBytes, volumeBytes, pct, tables:[{name,bytes,deadPct}], history:[{at,bytes}], items}`;
  `api.retention.updateAlerts({ body })` (camelCase như trên; `volumeGb: null` = theo biến môi trường; 422 kèm thông điệp tiếng Việt).
  `api.retention.getRetention()` item `snapshots_full`: `rows` / `oldest` / `sizeBytes` = null, `value` 0 = không thưa.
- Counters của lần dọn gần nhất chưa trả `more` cho UI; KHÔNG sửa backend trừ khi thật cần (nếu cần: thêm `lastPurgeMore` vào
  `retention_policy.report` item, đọc `counters.get("more")` — một dòng — và test).
- Quy tắc CLAUDE.md: 5 (tiếng Việt có dấu), 6 (MASTER §4 số vi-VN qua `uiNumber` / `uiBytes`, §6 form: nhãn một dòng tên + đơn vị, ô thẳng
  hàng, không cuộn ngang 390 px; 4 mức trạng thái glyph + nhãn qua `uiPill`), 7 (escape), 12 (dùng helper sẵn có, CSS thêm vào cuối
  `frontend/css/modules.css`), 13 (chỉ gọi `api.*`).
- Skill: `web-layout` (chạy `scripts/run_demo.sh` + `scripts/ui_audit.js` ở 1440 và 390 px). Hook Impeccable chạy sau mỗi lần sửa file
  giao diện: lỗi thật thì sửa.
## Phạm vi
- Được sửa: `frontend/js/views/retention.js`, `frontend/css/modules.css` (cuối file), `frontend/index.html` (chỉ nếu cần mount mới
  trong khối `#retentionMount`), `docs/huong-dan-chi-tiet.md`, (tuỳ) `backend/app/retention_policy.py` + test cho `lastPurgeMore`.
- KHÔNG sửa: `api_client.js` bằng tay, `db_health.py`, models, `core.js`.
## Yêu cầu chi tiết
1. Bảng hiện có:
   - dòng `snapshots_full`: Số dòng / Dung lượng / Cũ nhất hiện `—` (null); `value` 0 hoặc `disabled` → cột "Sẽ xoá" hiện "Không thưa" (không phải "Không dọn").
   - Nếu có `lastPurgeMore` thì cột Dọn gần nhất thêm dòng phụ "còn dữ liệu, lượt sau dọn tiếp".
2. Khung "Cảnh báo dung lượng CSDL" (đặt TRÊN bảng, dưới đoạn mô tả):
   - Số: đang dùng (`uiBytes(totalBytes)`), dung lượng volume (`volumeBytes`, ghi nguồn: "đặt ở đây" hoặc "theo DB_VOLUME_GB"),
     mức % kèm `uiPill` theo ngưỡng (≥ crit VƯỢT NGƯỠNG, ≥ bad CẢNH BÁO, ≥ warn THEO DÕI, còn lại AN TOÀN), lần đo gần nhất.
     Chưa có số đo (`measuredAt` null) → `uiNote` "Chưa có số đo. ICO đo một lần mỗi ngày trên PostgreSQL."
   - Biểu đồ đường `history` 90 ngày (GB) với đường ngang tại crit % × volume nếu có volume — dùng helper biểu đồ sẵn có của app
     (tìm cách các view khác vẽ đường thời gian, ví dụ biểu đồ datastore 30 ngày ở `infra.js`; không thêm thư viện). < 2 điểm → không vẽ.
   - Bảng top bảng: tên, dung lượng, % dòng chết (`uiNumber(...,1)` + " %").
   - Danh sách `items` (cùng nội dung mục Inbox: mức + tiêu đề + chi tiết), không có → "Không có cảnh báo".
   - Form ngưỡng (admin): Dung lượng volume (GiB) — ô trống = theo biến môi trường (placeholder hiện `envVolumeGb` nếu có);
     Theo dõi (%), Cảnh báo (%), Vượt ngưỡng (%), Bảng tăng nhanh (%), Bảng tối thiểu (MB). Nút Lưu ngưỡng; chỉ gửi ô đã đổi;
     lỗi 422 hiện qua `uiSetStatus`. Lưu xong tải lại khung.
   - Ghi chú một dòng: "Dung lượng file chỉ giảm sau VACUUM FULL / pg_repack chạy tay (xem hướng dẫn)."
3. `docs/huong-dan-chi-tiet.md` mục "Cài đặt → Lưu trữ dữ liệu":
   - bảng: thêm dòng "Lịch sử kiểm kê giữ đủ mọi lần đọc" 14 ngày, 0 – 60 (0 = không thưa; cũ hơn giữ 1 lần đọc mỗi khung 6 giờ giờ VN,
     ưu tiên lần đọc có dữ liệu cluster), "Số đo gộp theo giờ" 45 ngày 35 – 730, "Cảnh báo Sophos Central" 13 tháng 1 – 120;
   - đoạn thưa: hệ quả (biểu đồ / kế hoạch năm sau / chấm phiếu cấp VM X07 chỉ còn độ mịn 6 giờ sau 14 ngày; xoá không lấy lại được;
     hai cách tắt: đặt 0 trên trang, hoặc `SNAPSHOT_FULL_DAYS=0` trong ConfigMap trước khi cập nhật image; giá trị đặt tay hỏng = tắt);
   - đoạn cảnh báo dung lượng: đo mỗi ngày, 5 điều kiện (%, dự báo, bảng tăng nhanh, autovacuum chậm, job dọn không chạy / dọn không hết),
     `DB_VOLUME_GB`, nguồn Inbox "Cơ sở dữ liệu" và kênh cảnh báo qua Cài đặt → Cảnh báo;
   - hướng dẫn VACUUM FULL làm tay (kubectl exec vào pod `ico-postgres-0`, `psql`; VACUUM FULL khoá bảng — chạy giờ thấp điểm, cần chỗ
     trống ≈ kích thước bảng; ưu tiên `pg_repack` nếu đã cài; ví dụ `VACUUM (FULL, ANALYZE) vm_snapshots;`), không đưa mật khẩu;
   - sửa "theo giờ 90 ngày" thành 45 ngày ở mục Sức khoẻ hạ tầng (khoảng dòng 1286) và chỗ khác còn ghi 90 ngày cho số đo giờ; ghi biểu đồ
     46–90 ngày nay dùng trung bình ngày (đỉnh bị làm phẳng).
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests -q -W ignore -p no:cacheprovider -k "frontend_api or api_catalog or retention or report_center"` pass
- [ ] `node backend/scripts/check_api_usage.py` hoặc test tương ứng sạch (không `/api/` trong view)
- [ ] ui_audit 1440 + 390 px trên trang `#/settings/retention` (hoặc route đúng của tab) không lệch hàng / cắt chữ / cuộn ngang; báo kết quả
- [ ] Ảnh chụp 1440 + 390 lưu ở `.vibe/shots/` (không commit) và nêu đường dẫn
## Ghi chú
- Demo chạy SQLite nên `measuredAt` null: khung phải hiển thị gọn ở trạng thái này. Để soát giao diện có số, có thể chèn tạm vài
  `metric_points` kind `db` vào DB demo (không commit script).
- Không commit.
