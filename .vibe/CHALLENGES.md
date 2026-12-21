# CHALLENGES — ZX (Zabbix → DCIM)
Gate 1 (Fable, 20/12): BLOCK → xử lý trong plan (`/mnt/project-files/zabbix-xormon/challenges-draft.md` C-01…C-10). Xormon (C-05) bỏ theo chủ SP.
- C-01 N:N serial (stack) → D3 `serials_json`, D7. Mẫu thật xác nhận: C9300 cho serial từng thành viên.
- C-02 `RUNNING` / `SOURCE_NAMES` → D8. C-03 S04 không áp. C-04 S16 + chặn S01 khi ghép tên.
- C-06 token exact → D5. C-07 ghép một nơi → D7. C-08 khối lượng → chỉ host trong `deviceGroups`, key lọc. C-09 bỏ tự điền → D9. C-10 bảng chỉ phần mới → D3.
Gate 2 ZX-1 (Fable, 21/12): PASS WITH CONCERNS → sửa trong ZX-1b (sau khi ZX-2 xong, cùng file `devices.py`).
- C-11 [Major] cổng vật lý sai (Sophos ifType 6 cho mọi interface; Po/LAG không nhất quán) → Accepted: bỏ LAG (161, `Po`), tên có `.`, tên ảo dù ifType 6; test sophos = 11, c9500 = 29.
- C-12 [Major] item định danh `lastclock 0` theo chu kỳ heartbeat → Accepted: thiếu serial / model / firmware / ifType thì giữ giá trị dòng cũ cùng hostid; test lượt 2.
- C-13 [Major] response lớn do valuemap mỗi item → Accepted: `selectValueMap` chỉ cho `sensor.` / `cluster.` (gọi riêng), lô host thiết bị 20; test trần.
- C-14 [Minor] nhóm gõ sai im lặng → Accepted: note "Không host nào thuộc nhóm …".
- C-15 [Minor] số đo cũ → Accepted: `measuredAt` theo item sensor; ZX-3 coi số > 24 giờ là "không rõ".
- C-16 [Minor] `sensor.` kéo `.walk` → Accepted: thu về `sensor.psu.status[` / `sensor.fan.status[` / `sensor.temp.status[`.
- C-17 [Minor] D2 nhắc biến `ZABBIX_i_DEVICE_GROUPS` không có → sửa PLAN.
Gate 2 ZX-2 (Fable, 21/12): PASS WITH CONCERNS → Opus sửa ngay (index.py, devices.match, 3 test).
- C-18 [Major] serial Zabbix cũ → S03 crit / S01 sai → Accepted: `serial_rows` bỏ `zbx_device` có `measured_at` > `ZBX_FRESH_HOURS` (24).
- C-19 [Major] ghép tên + sổ trống serial → mất cả S01 lẫn S16 → Accepted: chỉ chặn S01 khi dòng sổ có serial (S16 nhận).
- C-20 [Minor] dòng thành phần (RD-7) làm tên không duy nhất → Accepted: dòng có `parent_id` không vào ghép tên.
- C-21 [Minor] `match` không dùng `serial_alias` → Deferred: giống `_dc_assets` hiện tại; làm khi có ca thật.
- C-22 [Minor] S16 subject `ci` không hiện ở ma trận / Liên thông → Rejected: S16 là lệch của một dòng sổ, hiện ở trang Đối soát + thẻ CI là đủ.
- C-23 [Minor] `service.devices` bỏ family `monitoring` → Deferred: ma trận hướng máy chủ / storage, giữ nguyên có chủ ý.
- C-24 [Minor] rollback pod cũ thêm lại CHECK hẹp → Accepted như tiền lệ `ck_xcheck_rule_v2…v4`; ghi vào mô tả PR "sau rollback phải restart pod mới".
Gate 2 ZX-3 (Fable, 21/12): PASS WITH CONCERNS → Opus sửa ngay.
- C-26 [Major] 409 chỉ bắt "trường không còn đề xuất" → Accepted: body thêm `expect` (giá trị admin đã thấy, chỉ để so), lệch → 409; nút Áp dụng khoá khi chờ.
- C-25 [Major] số đo > 24 giờ vẫn đề xuất / áp được → Accepted: `dc_profile._proposals` rỗng khi thiết bị cũ hoặc dòng sổ `removed`.
- C-27 [Major] model của master đề xuất cho dòng thành viên stack → Accepted: không đề xuất model khi ghép theo member và thiết bị > 1 serial.
- C-28 [Minor] câu "Sổ khớp số đo" sai khi không đề xuất được → Accepted: câu trung tính.
- C-29 [Minor] body toàn tên lạ → 409 → Accepted: 400.
- C-30 [Minor] `_FIELD_MAX` chép `_LIMITS`, lặp lời gọi proposals → Accepted: cắt theo `dc_assets._LIMITS` trong `_proposals` dùng chung GET / POST.
- C-31 [Minor] đổi serial có thể đứt ghép Opex theo serial cũ → Deferred: ghi vào hướng dẫn (đối soát S10–S13 sẽ báo); cảnh báo trong hộp thoại khi có ca thật.
