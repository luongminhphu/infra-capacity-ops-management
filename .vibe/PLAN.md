# PLAN AD — Phát hiện bất thường (22/12/2026)

> Bước AD **chưa** có uỷ quyền merge: PR chờ chủ SP duyệt. Chủ SP chọn qua thẻ 22/12.

## Mục tiêu
ICO tự học mức tăng bình thường của từng datastore, mảng storage, client backup và đưa vào Inbox khi tăng lệch hẳn, dù chưa chạm ngưỡng.
Admin xem trước "14 ngày qua sẽ có bao nhiêu cảnh báo" theo từng độ nhạy rồi mới bật.

## Hiện trạng
- Datastore / mảng: ngưỡng % cố định + `linear_forecast` 30 ngày. Backup: RPO, lỗi, pool; không so dung lượng với chính client.
- Số có sẵn: `metrics` kind `datastore` / `array` (usedGB, capacityGB; giờ ≥ 35 ngày), `backup_jobs.kbytes` (183 ngày), `vm_snapshots` (datastore, disk_used_gb).

## Ngoài phạm vi
Độ trễ / IOPS / CPU, giảm đột ngột, trang riêng, báo cáo PDF / Excel, AI, kho sự kiện / điểm sức khoẻ, thêm lời gọi tới nguồn.

## Quyết định
- D1 Một module `backend/app/anomaly.py`: phần thuần (`daily_growth`, `spike`, `replay`) + đọc DB (`load`, `scan`, `maybe_scan`, `preview`). Không bảng mới, không cột mới.
- D2 "Ngày vận hành" = 12:00 → 12:00 giờ VN (như `backup.schedule.backup_day`): job đêm không bị cắt đôi. Tăng của ngày = mẫu cuối trước mốc cuối − mẫu cuối trước mốc đầu;
  mẫu phải cách mốc ≤ 6 giờ, dung lượng hai mốc lệch > 1 % thì bỏ ngày đó, không thì ngày đó là None. Ngày đang chạy lấy mẫu mới nhất.
- D3 Nền = 28 ngày trước ngày xét, cần ≥ 14 ngày có số. Bất thường khi tăng ≥ max(trung vị + k × 1,4826 × MAD, giá trị lớn thứ hai của nền × 1,2, sàn GB, sàn % dung lượng).
  Lớn thứ hai: một lần tăng cũ không che lần sau; lặp ≥ 2 lần trong 28 ngày = nếp thường.
- D4 Backup: tổng kbytes job lá thành công (status 0 / 1) theo (NBU, client, FULL / còn lại, đêm). Chỉ job `category = backup`. Đêm không FULL chia cho số đêm từ bản thành công trước (≤ 7). Nền 125 ngày của đúng loại (trung vị 28 đêm cuối, lớn thứ hai cả 125 ngày), cần ≥ 4 FULL / ≥ 10 loại khác.
  Bất thường khi ≥ r × trung vị, ≥ 1,2 × lớn thứ hai và hơn trung vị ≥ sàn GB.
- D5 Độ nhạy: low k 8, r 5, 200 GB, 10 % · medium k 6, r 3, 100 GB, 5 % · high k 4, r 2, 50 GB, 3 % (mảng: % chia đôi). Mặc định **tắt**; `app_settings` `anomaly.sensitivity`.
- D6 Xét 4 ngày vận hành gần nhất (cuối tuần không trôi mất). Datastore / mảng tự hết khi đã trả lại ≥ nửa phần tăng. Mỗi đối tượng một mục (ngày tăng lớn nhất).
- D7 Mức: THEO DÕI; CẢNH BÁO khi ngày kế tiếp vẫn tăng ≥ nửa và theo tốc độ đó đầy ≤ 3 ngày (datastore / mảng), hoặc backup không FULL ≥ 10 × trung vị ("kiểm tra mã hoá hàng loạt"). Không bao giờ VƯỢT NGƯỠNG: là dấu hiệu, không phải sự cố.
- D8 Nguồn Inbox `anomaly` đọc kết quả quét lưu ở `cache_entry` khoá `anomaly`; leader quét mỗi giờ ngay trước bước `alerts` (`jobruns.timed("anomaly")`). Kết quả > 6 giờ → provider raise ("không rõ", không báo "Đã hết").
  Không vào `events.SOURCES` (như `runway`: dấu hiệu ≠ sự cố). `alert_rules`: mặc định tắt, mức `bad`.
- D9 Bằng chứng datastore: tối đa 5 VM có datastore chính ở đó tăng `disk_used_gb` nhiều nhất / mới xuất hiện, so run mới nhất với run cuối trước mốc đầu; chỉ chạy cho datastore bất thường. VM có `entity` → IP tự gắn (quy tắc 9).
- D10 API `GET /api/settings/anomaly` (độ nhạy + đếm 14 ngày theo 3 mức + tối đa 10 ví dụ mức vừa), `PUT` (admin, audit log) quét lại ngay + `inbox.invalidate()`. Giao diện: khung ở Cài đặt → Cảnh báo.

## Tiêu chí hoàn thành
- [ ] Test số cụ thể: tăng đều 10 GB / ngày rồi 2.000 GB → một mục; nhảy hằng tuần → không; tăng qua nửa đêm → một ngày; thiếu nền → không; dọn xong → hết; mảng.
- [ ] Test backup: INCR 20 GB → 200 GB có mục `bad`; FULL so với FULL; job cha không cộng đôi; job lỗi không tính.
- [ ] Test tắt = không mục, không quét; kết quả cũ > 6 giờ → raise; API admin / 403; đếm preview; bằng chứng VM có IP.
- [ ] `pytest tests -q`, pyflakes, `gen_api_client.py`, `ui_audit.js` 1440 + 390.

## Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| T-01 | `anomaly.py` + Inbox + leader + alert_rules + API + test (Opus tự làm: một module) | — | TB (endpoint mới) | review |
| T-02 | Khung cài đặt + hướng dẫn + CLAUDE.md | T-01 | Thấp | review |
