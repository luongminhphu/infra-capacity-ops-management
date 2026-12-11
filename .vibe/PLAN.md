> **Uỷ quyền chủ SP 10/12:** mỗi bước lớn (PLAN 2, N0, N1…N6) xong + kiểm chứng (pytest, /simplify, security review) thì tự tạo PR và merge vào main, không cần hỏi lại.

# LỘ TRÌNH SAU PLAN 2 (chủ SP 10/12: làm tuần tự 1 → 6, mỗi tính năng một PR, xong thì merge)
| # | Tính năng | Ghi chú | Trạng thái |
|---|---|---|---|
| N0 | Chẩn đoán backup Veritas (chủ SP 10/12): vì sao job failed nhiều trong ngày — đầy disk volume / đầy phân vùng log / lỗi phần cứng / nguyên nhân khác; số đo biểu hiện; AI phân tích sâu qua ai_platform + Masker. Quyết định: phần cứng = **Flex Appliance** (đọc Flex Appliance Console, tài khoản chỉ đọc → ngoại lệ chỉ đọc mới vào quy tắc 1); log **chỉ qua API** (NetBackup job try-logs, disk volumes, Flex Console cảnh báo / phần cứng / dung lượng) — không SSH, không syslog, không Elastic; làm **ngay sau PLAN 2**, trước N1. Bước đầu: spike xác minh API Flex Console thật (tài liệu Veritas), không đoán endpoint. **Giao diện (chủ SP 10/12):** mục con riêng trong Backup (vd `#/backup/appliance`, “Flex Appliance”): sơ đồ đồ hoạ phần cứng (mặt trước / sau node + shelf: ổ đĩa, PSU, quạt, NIC / HBA — mỗi bộ phận tô theo 4 mức + glyph, bấm để xem chi tiết), trạng thái health, lỗi đang mở, capacity (disk pool / volume / phân vùng log, xu hướng + dự báo đầy); khối nhận định tổng hợp; deep dive từng lỗi / sự cố (dòng thời gian, số đo biểu hiện, job bị ảnh hưởng, nguyên nhân khả dĩ + bằng chứng, AI phân tích, việc cần làm). Sơ đồ vẽ bằng SVG/HTML từ dữ liệu (không ảnh hãng); báo cáo PDF / Excel vào Trung tâm báo cáo (quy tắc 10) | | done (PR #318, #319) |
| N1 | Kiểm tra trước thay đổi (host / datastore / cluster → hệ thống & owner bị ảnh hưởng, N+1, VM chưa backup gần đây, sự cố mở / bảo trì trùng, nháp thông báo + mở cửa sổ bảo trì) | ghép cmdb/impact, capacity N+1, dr RPO, owners, events/sla | doing |
| N2 | Kế hoạch nâng cấp firmware / bản vá theo đợt (OME baseline, VMSA, EoGS → thứ tự host theo cluster giữ N+1, khớp cửa sổ bảo trì, runbook, theo dõi) | | todo |
| N3 | Điểm sẵn sàng chống ransomware theo hệ thống (WORM, RPO, diễn tập, Sophos, PMP, SSH/Shell) + bằng chứng ISO | | todo |
| N4 | Rà soát quyền quản trị vCenter (chỉ đọc AuthorizationManager) → ngoại lệ chỉ đọc mới vào quy tắc 1 | | todo |
| N5 | Điện & chỗ trong rack (OME power chỉ đọc + Thiết bị DC) → ngoại lệ chỉ đọc mới vào quy tắc 1 | | todo |
| N6 | "Lần trước xử lý thế nào?" (sự cố / thay đổi / phiếu SDP tương tự trên CI, AI tóm tắt qua ai_platform + Masker) | | todo |

# PLAN N1 — Kiểm tra trước thay đổi (11/12, đang làm)

## Mục tiêu
Trước khi bảo trì một host / datastore / cluster, người vận hành mở một trang cho biết ngay: VM nào bị ảnh hưởng (kèm IP) và thuộc hệ thống / owner nào; cluster còn N+1 không; VM nào chưa có bản backup khôi phục được trong RPO; sự cố đang mở và cửa sổ bảo trì trùng; kết luận Sẵn sàng / Cần xem lại / Không nên làm. Từ đó tải nháp email cho owner (.eml, không gửi) và mở cửa sổ bảo trì. Có PDF / Excel “biên bản kiểm tra” cho CAB.

## Ngoài phạm vi
Không gửi email (chỉ nháp .eml như rà soát owner). Không gọi hạ tầng (chỉ đọc DB). Không lập lịch nhiều đợt (đó là N2). Datastore phụ của VM (builder chỉ có datastore chính) — ghi giới hạn.

## Quyết định (sau Gate 1 — CHALLENGES N1-F1…F10)
- D1: mục tiêu dùng chuỗi của Mô phỏng sự cố `host|cluster|datastore:<vc>:<name>` (`outage.calc.parse_target`); khung giờ `from`/`to` (mặc định ngày mai 22:00–02:00 VN, ≤ 14 ngày). Snapshot `include_import=False`.
- D2 (F1): KHÔNG dùng `outage.run` (câu hỏi “host chết”). VM bị ảnh hưởng = `outage.calc.affected` (thuần). Sức chứa = `capacity.build_capacity_model(host còn lại, VM bật của cluster, policy)`; host còn lại = host của cluster − mục tiêu − host không connected − host `HostHealthState.maintenance`; mục tiêu cluster (vá lần lượt) = trừ thêm host lớn nhất trong số còn lại; cluster 1 host / 0 host còn lại → crit “không có chỗ chuyển VM”. Thêm kiểm VM bật lớn nhất (RAM) ≤ RAM host lớn nhất còn lại. HA / DRS tắt hoặc không rõ = dòng thông tin (“phải vMotion tay”), không phải crit. VM chỉ nằm trên datastore local của host mục tiêu = warn “phải tắt trong lúc bảo trì”. Mục tiêu datastore: không áp sức chứa. Không đụng `capacity.py` / `core.js`.
- D3 (F2, F3): `dr.service.vm_backups(db, vm_rows)` trả mỗi VM 4 trạng thái: `ok` (trong RPO) / `late` (quá RPO) / `none` (không có bản trong catalog) / `ambiguous` (khoá client trùng nhiều VM). Ngưỡng = RPO theo mức quan trọng (hệ thống active), VM không hệ thống → mức 3 nhưng `none` của VM không hệ thống vẫn tính “Cần xem lại”. `dr.report` dùng lại helper. Không khai báo nguồn NetBackup → “không kiểm” (ghi rõ, không tính); khai báo mà lỗi / stale (`source_status`) → “không kiểm được” = trần Cần xem lại.
- D4: `owners.service.systems_of_vms(db, ci_ids)` một join, chỉ hệ thống active (A2).
- D5 (F4): sự cố / sự kiện mở trên CI bị ảnh hưởng (lô theo `impact.CHUNK`). Chỉ nhóm nguồn khả dụng `health, alarm, hardware, storage, datastore, flex, backup, vcenter` trên mục tiêu / host / datastore với mức crit → Không nên làm; còn lại → liệt kê, bad/crit = Cần xem lại. Ẩn nguồn theo tính năng.
- D6 (F5): sửa `sla.ci_cover` theo `member_of` (cluster → host → VM). Chấp nhận hồi tố cho cửa sổ cluster cũ (người tạo đã có ý phủ cluster); ghi docs (SLA live có thể khác PDF tháng đã lưu). Test `muted_alert_keys` với cửa sổ cluster. Trang hiện “cảnh báo của N host / M VM sẽ bị giữ im” trước nút mở cửa sổ.
- D7: kết luận lấy mức xấu nhất của các dòng lý do: crit → Không nên làm; warn/bad hoặc “không kiểm được” → Cần xem lại; còn lại Sẵn sàng. Có dòng “số liệu tính đến <giờ snapshot>” (Q4); snapshot vCenter của mục tiêu cũ > 24 giờ so với now, hoặc không tìm thấy CI mục tiêu → “không kiểm được”.
- D8 (F6, F10, Q1; sửa 11/12): nháp thông báo dùng mẫu cố định trong code (không thêm kind vào `OwnerMailTemplate` → không đổi CHECK / schema; người gửi sửa nháp trong Outlook). Tách dựng .eml chung trong `mail_drafts` (đính kèm tuỳ chọn, rà soát giữ nguyên). Một .eml mỗi owner: To owner, Cc deputy + `support_emails`; .zip khi nhiều; audit action riêng `prechange.mail_drafts.download`. Mở cửa sổ dùng lại `POST /api/maintenance` (scope ci, CI mục tiêu). Đếm “N VM / M hệ thống không có người nhận”.
- D9 (F7): xem trang / PDF / Excel `get_current_user`; trang KHÔNG áp bộ lọc owner (một dòng ghi rõ) — kết luận và người nhận luôn trên toàn bộ VM bị ảnh hưởng. Nháp email + mở cửa sổ `require_owner_admin` + audit.
- D10 (F8): tab “Kiểm tra trước thay đổi” ở Vận hành → Sự cố & thay đổi (`#/incidents/prechange?t=&from=&to=`), nút trên thẻ host / datastore / cluster. Cửa sổ scope ci = CI mục tiêu chồng khung giờ = “cửa sổ của thay đổi này” (không là lý do, ẩn nút mở).
- D11: PDF / Excel vào Trung tâm báo cáo nhóm Sức khoẻ & cấu hình hạ tầng, `feature` None; phần backup tự ẩn khi tắt module backup (A3).
- D12 (F9): mục tiêu datastore: `DatastoreState.vm_count` > số VM tìm thấy (nếu nguồn có điền) → dòng “N VM khác có đĩa trên datastore này” = Cần xem lại.

## Tiêu chí hoàn thành
- [ ] `pytest tests -q` pass; test số cụ thể: sức chứa host / cluster (host đang bảo trì bị trừ, HA tắt không crit, VM lớn nhất không vừa), backup 4 trạng thái, cửa sổ cluster phủ VM + muted keys, kết luận + “không kiểm được”, CHECK v2.
- [ ] `test_report_center`, `test_api_catalog`, `test_frontend_api_usage`, `test_owner_access` pass.
- [ ] `ui_audit.js` trang mới 1440 + 390 px sáng / tối: 0 lỗi.
- [ ] Nháp .eml: `X-Unsent: 1`, To owner / Cc deputy + support, danh sách VM có IP.

## Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| N1-1 | Helper: `systems_of_vms`, `dr.vm_backups` 4 trạng thái (+ dr.report dùng lại), `sla.ci_cover` theo member_of, sự cố / sự kiện mở theo CI; test | — | TB | done |
| N1-2a | `prechange/` calc + service + `GET /api/prechange` + test | N1-1 | TB | done |
| N1-2b | nháp email (mẫu cố định, tách .eml) `GET /api/prechange/mail-drafts` + test | N1-2a | Cao (auth, email) | doing |
| N1-3 | Trang + nút thẻ + routes + api client + docs | N1-2 | TB | todo |
| N1-4 | PDF / Excel + Trung tâm báo cáo | N1-2 | Thấp | todo |

# PLAN N0 — Chẩn đoán backup Veritas + Flex Appliance (10/12, đang làm; sau Gate 1 tách N0a / N0b — CHALLENGES N0-F1…F11)

Spike: `.vibe/ref/flex-api-spike.md`. Hai PR, mỗi PR tự chạy được:
- **N0a** — Backup → **Chẩn đoán lỗi** (`#/backup/diagnose`): vì sao job lỗi trong ngày, chỉ từ NetBackup (không nguồn mới).
- **N0b** — Backup → **Flex Appliance** (`#/backup/appliance`): nguồn `flex`, sơ đồ phần cứng, capacity, deep dive; `diagnose` nhận thêm linh kiện Flex.

## Quyết định
- N0-D1: Flex xác thực bằng personal API token dán sẵn (`X-Auth-Token`), chỉ GET, whitelist regex trong `flex.py::get` (F10); đọc `exp` của JWT để báo hạn (F9). Không ngoại lệ POST.
- N0-D2 (F1–F3): `backup/diagnose.py` thuần. Đơn vị = leaf job (`analysis._leaf_jobs`), đếm client phân biệt; nhóm nguyên nhân = `status_codes.GROUPS` + `GROUP_ACTION` (không bảng mới).
  “Chẩn đoán” = cụm (ngày VN × nhóm × phạm vi media server / storage unit) vượt mức nền 14 ngày trước (≥ 2× trung bình và ≥ 5 leaf job) hoặc ≥ 3 client cùng phạm vi trong 2 giờ; còn lại = “lỗi rải rác”.
  Bằng chứng khớp **phạm vi + thời gian**: job → storage unit → pool (storage unit snapshot), snapshot pool gần `endTime` nhất (± 2 chu kỳ poll); mọi bằng chứng có `measuredAt`.
  Độ tin cậy 3 bậc: `matched` (phạm vi + thời gian) / `code_only` (chỉ mã lỗi) / `current_only` (trạng thái hiện tại, không chắc lúc lỗi). Test ca âm: pool đầy nhưng job lỗi ở storage unit khác → không kết luận đầy pool.
  Id chẩn đoán = `shared/codes.fnv_code(ngày|nhóm|phạm vi)` (không bảng lưu). Tên gọi “Chẩn đoán”, không “Sự cố” (F11).
- N0-D3 (F8): volume lấy từ `diskVolumes[]` của `/storage/disk-pools` đang đọc sẵn (thêm vào snapshot), **không** gọi `disk-volumes` (tránh proxy password).
- N0-D4 (F6): đọc dịch vụ host (`/config/hosts`, `/admin/hosts/{uuid}/services`) **hoãn** — spec config chưa xác minh; xét lại ở N0b. “nbpem dừng → không có job mới” phát hiện qua tuân thủ lịch (`backup/schedule.py`) — hoãn, ghi Hoãn.
- N0-D5 (F7): try-log nền, sau khi commit job: leaf job lỗi 24 giờ, một job đại diện / cụm (mã × storage unit), ≤ 15 job / lượt, bỏ job đã có; lưu dòng severity ≥ WARNING + 20 dòng cuối, ≤ 8 KB / job; giữ 14 ngày; 403 / 404 → warning “thiếu quyền / không hỗ trợ try-logs”, không hỏng sync; trần byte cho `NetBackupClient._read`.
- N0-D6 (F7): tác vụ AI `backup_diagnose` **mặc định tắt**; chỉ gửi kết quả luật + dòng log đã cắt; thêm media server / storage unit / pool / policy vào tên che của `Masker`.
- N0-D7 (F11): danh sách client bị ảnh hưởng có IP (`vm_ip.attach(vc_key=None)`), theo bộ lọc Owner như các trang bk khác.
- N0-D8 (F4): N0b vẽ lưới theo dữ liệu (enclosure → type → component theo thứ tự trả về, không khẳng định slot), giữ `properties` khoá–giá trị; 404 → `hardware=None` (Flex < 5.0), 403 → lỗi nguồn; lỗi một node không xoá node khác. Xin chủ SP phiên bản Flex + mẫu JSON `health/hardware` (yêu cầu dữ liệu, không chặn N0a).

## Tiêu chí hoàn thành N0a
- [ ] Test `diagnose` số liệu cụ thể: (a) 40 leaf job lỗi 129 trên SU `stu-a` → pool `dp-a` 97 % > HWM 95 lúc 01:30 → nhóm storage, `matched`; (b) cùng nhưng job ở `stu-b` → không gán pool `dp-a`; (c) 3 client lỗi 58 lẻ / ngày, nền 14 ngày tương đương → “rải rác”, không chẩn đoán; (d) retry + job cha không phồng số; (e) id ổn định giữa hai lần gọi.
- [ ] Test client: try-log parser cắt dòng / 8 KB, trần 15 job, 403 → warning; pool giữ `volumes`; demo có try-log + volume.
- [ ] Trang `#/backup/diagnose` demo 1440 / 390 px; PDF / Excel ở Trung tâm báo cáo; `api_client.js` sinh lại; `python -m pytest tests -q` pass.

## Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| N0a-1 | NBU: `volumes` trong snapshot pool + try-log nền (client, bảng `backup_try_log`, demo, retention, config_backup registry) | — | Cao (client nguồn, schema) | done |
| N0a-2 | `backup/diagnose.py` + `diagnose_report` (một nguồn số) + test số liệu | N0a-1 | TB | done |
| N0a-3 | Router + api_client + tab Chẩn đoán lỗi + AI `backup_diagnose` (tắt) + Masker + PDF / Excel + Trung tâm báo cáo + docs | N0a-2 | TB | done |
| N0a-4…7 | Giao diện, 14 ngày, Gate 2 (M-F1…F8), /simplify + rà soát bảo mật | N0a-3 | TB | done |
| N0b-1 | Flex: client + parser + models + collector + demo + kind `flex` (sources, routers/sources, source_status, orphans, config_backup registry, `_source_names`, sources.js) + CLAUDE.md quy tắc 1 | N0a merge | Cao | todo |
| N0b-2 | Trang Flex Appliance (lưới phần cứng SVG, capacity, nhận định, deep dive) + diagnose nhận linh kiện + PDF / Excel | N0b-1 | TB | todo |

## Kế hoạch N0b (11/12, sau merge PR #318) — Backup → Flex Appliance
Giả định (chưa có mẫu thật, ghi rõ): Flex ≥ 5.0, base `https://<console>/api`, port 443; schema theo spec [F50]–[F70]. Parser khoan dung (trường thiếu → None), test bằng fixture dựng từ schema; xin chủ SP mẫu `health/hardware` để thay fixture (không chặn).

**N0b-1 — nguồn `flex` (rủi ro Cao: client nguồn, schema)**
- Gói `backend/app/flex/`: `client.py` (`storage/http.JsonClient`, `allow` = chỉ GET; `get` kiểm path theo whitelist regex: `/v1/nodes`, `/v1/nodes/{n}`, `/v1/nodes/{n}/health/hardware` (`include=all`), `/v1/nodes/{n}/health/services` (cấm `live`), `/v3/storage` (`include=enclosures`), `/v3/instances`; header `X-Auth-Token` = personal API token (`secrets_box`); đọc `exp` của JWT không kiểm chữ ký → `tokenExpiresAt`), `parse.py` thuần (node, linh kiện = enclosure × type × component, `state` → 4 mức: OK→ok, Failed/Critical→crit, Degraded/Warning/Missing→bad, khác→warn; `properties` giữ ≤ 32 cặp khoá–giá trị chuỗi ≤ 255), `models.py` (`flex_source_state`, `flex_node` (thay theo nguồn), `flex_component` (thay theo nguồn: nguồn, node, enclosure, loại, id, state, status, level, props_json), `flex_storage`), `collector.py` (thay theo nguồn trong một transaction; 404 hardware → `hardware=None` = Flex < 5.0; 403 → lỗi nguồn giữ dữ liệu cũ; lỗi một node không xoá node khác), `demo_generator.py` (1 appliance 5360 + 1 shelf, 1 PSU Failed + 1 ổ Degraded, instance NetBackupMedia có hostname = media server demo).
- (Gate 1: xem CHALLENGES NB-F1…F9 — các quyết định ở đó thay thế chỗ mâu thuẫn bên dưới.)
- Đấu nối: kind `flex` trong `sources.py` (`Settings.flex()`), `routers/sources.py` (test kết nối), `scheduler._sync_flex_task` (leader, khoá theo nguồn), `source_status` nhóm Backup, `orphans.py`, `config_backup/registry.py` (bảng trạng thái EXCLUDED), `ai_platform._source_names` (hostname node / instance), form `sources.js`; CLAUDE.md quy tắc 1 + bản đồ code.
- Inbox nguồn `flex` (linh kiện ≠ ok, token sắp hết hạn ≤ 14 ngày) → `events.SOURCES` để có sự kiện / sự cố / timeline sẵn có (không viết timeline riêng); `alert_rules` nguồn `flex`.

**N0b-2a — trang `#/backup/appliance`**
- `flex/service.py` `report(db, source=None, osc)` = một nguồn số cho trang / PDF / Excel: appliance → node → lưới linh kiện (thứ tự trả về, không khẳng định slot), mức tổng (`shared/levels.worst`), capacity (Flex `/v3/storage` + disk pool NBU của instance media server ghép theo hostname qua `shared/identity.short_name`), nhận định luật (đếm lỗi theo loại, token hạn, Flex < 5.0, capacity ≥ HWM), danh sách “vấn đề” (linh kiện lỗi + sự kiện mở `ops_event_open` nguồn `flex`) với deep dive: dòng thời gian (`events` của CI / alertKey), số đo, job bị ảnh hưởng (leaf job lỗi trên media server của node trong cửa sổ sự kiện, client có IP), việc cần làm theo loại linh kiện.
- `routers/flex.py` `/api/flex`, `/api/flex/issues/{key}` (`get_current_user`, `require_feature("backup")`), `gen_api_client.py`; `frontend/js/views/backup_appliance.js` (SVG lưới: mỗi linh kiện ô 4 mức + glyph + nhãn, bấm → khung chi tiết; responsive 390 px), routes.js tab `bk-appliance`.
**N0b-2b — báo cáo + chẩn đoán + AI**
- `report_flex.py`, `excel_flex.py`, `exports.py`, thẻ Trung tâm báo cáo, `reports.js`, docs.
- `backup/diagnose`: cụm có phạm vi = media server là instance Flex và node có linh kiện ≠ ok (hoặc sự kiện flex mở trong cửa sổ) → bằng chứng `hardware` (`matched` khi thời gian khớp, `current_only` khi chỉ trạng thái hiện tại).
- AI deep dive: dùng lại tác vụ `backup_diagnose` (mặc định tắt) với facts của issue — không thêm tác vụ mới.

Tiêu chí: test parser với fixture theo schema (3 loại linh kiện, thiếu trường, 404 / 403), test path whitelist từ chối mọi path / phương thức khác (gồm `live=`, `/v1/login`, `/v1/tokens`), test collector thay theo nguồn + lỗi một node, test service số liệu (mức tổng, ghép media server, job bị ảnh hưởng), pytest toàn bộ, ui_audit 1440 / 390.

| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| N0b-1a | flex: client / parse / models / collector / demo + test (NB-F2/F4/F7/F8) | — | Cao | todo |
| N0b-1b | Đấu nối nguồn: sources / routers/sources / scheduler / source_status / orphans / registry / `_source_names` / sources.js / CLAUDE.md quy tắc 1, metrics capacity | N0b-1a | Cao | todo |
| N0b-1c | Inbox nguồn flex (một mục / node) + events SOURCES / SOURCE_FEATURE / monthly / profile / alert_rules (NB-F3/F6) | N0b-1b | TB | todo |
| N0b-2a | Service + API + trang Flex Appliance (lưới, capacity + dự báo, deep dive) | N0b-1c | TB | todo |
| N0b-2b | PDF / Excel / Trung tâm báo cáo / docs | N0b-2a | Thấp | done |
| N0b-2c | Bằng chứng phần cứng trong chẩn đoán + AI (NB-F1, Gate 2 riêng) | N0b-2a | Cao | done |

## Hoãn (N0)
- Dịch vụ host NBU (spec `/config/hosts` chưa đọc) — làm khi spike config.yaml xong (N0b).
- “Không có job mới từ HH:MM” qua tuân thủ lịch — sau N0a, khi chẩn đoán đã ổn.
- Phân vùng `/log` Flex — chỉ khi PromQL thật có `node_filesystem_*`.
- /simplify chưa làm (N0a): cache chung trang / PDF / Excel / AI (TTL theo lần sync), đọc try-log song song, cận trên `_load_jobs`, sinh `OWNER_SCOPED_PATHS` từ api_catalog, bảng khả năng header theo tab Backup.
- Hạn token Flex trong Lịch việc (`routers/home.py` agenda chỉ đọc `DataSource.credential_expires`) — Inbox đã có; làm khi gom nhắc hạn chứng thực về một helper.

# PLAN 2 — Sao lưu & khôi phục cấu hình (10/12, đang làm; PLAN "ICO tự mô tả" bên dưới tạm dừng sau PR #316)

## Mục tiêu
Cài đặt → Sao lưu & khôi phục: tải một file chứa toàn bộ cấu hình, phân loại, tài khoản và dữ liệu Chi phí; nạp file đó vào bản cài mới (hệ thống khác) để không phải làm lại.

## Quyết định chủ SP (10/12)
- B-D1: có mật khẩu / API key, mã hoá lại bằng mật khẩu file do người xuất đặt (không dùng SECRETS_KEY của bản cài). Không nhập mật khẩu file khi khôi phục → bỏ phần bí mật, phần còn lại vẫn khôi phục.
- B-D2: phạm vi = cấu hình + phân loại + tài khoản & quyền + dữ liệu Chi phí & Hợp đồng (kể cả file đính kèm). Không gồm dữ liệu thu thập / lịch sử / log.
- B-D3: khôi phục = ghi đè toàn bộ các nhóm có trong file (vẫn hiện xem trước số dòng trước khi xác nhận).

## Quyết định chủ SP sau Gate 1 (10/12)
- B-D9: bản mới chạy ngay — giữ trạng thái bật / tắt của nguồn, kênh, báo cáo tháng như trong file (BF4: vẫn chép spend_reminder_log để không gửi lại nhắc hạn).
- B-D10: đích luôn là bản cài trống → khôi phục từ chối nếu đích đã có dữ liệu ở bảng registry (ngoài dòng seed), trừ khi tick "Tôi hiểu sẽ ghi đè".
- B-D11: file đính kèm qua giao diện, chia phần: xuất thành nhiều gói ≤ 25 MB (tự đủ, khoá theo sha256), khôi phục tải lên từng gói tuần tự; idempotent.

## Thiết kế (sau Gate 1, xem CHALLENGES BF1–BF12)
- Gói `backend/app/config_backup/`: `registry.py` (nhóm → bảng, cách ghi: replace / upsert theo khoá tự nhiên; tiền tố app_settings sao lưu / không), `export.py`, `restore.py`, `crypto.py`, `attachments.py`, `relink.py`.
- File cấu hình `.zip`: `manifest.json` (format = 1, ngày, nhóm, số dòng, sha256, salt, HMAC), `tables/<bảng>.json`, `secrets.enc` (mọi cột `secrets_box._columns()` đã giải mã + `users.password_hash`), giới hạn zip riêng.
- Ghi: xoá theo reversed(sorted_tables) / chèn theo sorted_tables bằng Core insert, giữ id, setval; users upsert theo username (BF1); bí mật mã hoá lại bằng khoá đích; khoá advisory "maintenance" mà vòng leader bỏ qua (BF7).
- Không trong registry: dữ liệu thu thập, log, audit_log, passkey / token / invite, khoá trạng thái app_settings.

## Tiêu chí hoàn thành
- [ ] Test registry: mọi bảng Base.metadata có phân loại; mọi FK từ bảng ngoài registry vào bảng replace bị chặn; mọi hằng khoá AppSetting thuộc một tiền tố đã khai.
- [ ] Test vòng tròn SQLite: xuất → DB trống (đã seed) → khôi phục → bảng registry bằng nhau, bí mật giải mã đúng; ca sai mật khẩu (từ chối), ca bỏ bí mật (giữ bí mật đích, bỏ kênh webhook), ca đích có dữ liệu (từ chối trừ khi xác nhận), ca file format lớn hơn (từ chối), zip lạ / sha256 sai / bảng ngoài registry (từ chối, không ghi gì).
- [ ] Đính kèm: xuất N gói, khôi phục từng gói, blob đọc lại đúng sha256 trên backend đích; gói lặp lại không nhân đôi.
- [ ] Gán lại VM: chạy hai lần cho cùng kết quả, báo dòng không khớp.
- [ ] Trang Cài đặt → Sao lưu & khôi phục chạy 1440 / 390 px; `python -m pytest tests -q` pass.

## Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| B1 | registry + test phân loại / FK / tiền tố app_settings (83 bảng sao lưu, 89 loại trừ) | — | TB | done |
| B2 | xuất file cấu hình + crypto + gói đính kèm (API admin) | B1 | Cao (bí mật) | done |
| B3 | khôi phục cấu hình: kiểm, xem trước, ghi trong transaction, users upsert, bí mật, sequence, khoá maintenance, audit | B2 | Cao (ghi toàn DB) | done |
| B4 | khôi phục đính kèm theo gói + gán lại VM | B3 | Cao | done |
| B5 | giao diện Cài đặt → Sao lưu & khôi phục + api_client + docs | B4 | TB | done |

---

# PLAN — ICO tự mô tả: bản kê module, hợp đồng thực thể, MCP kiến trúc (10/12)

Thiết kế: `docs/design/ico-architecture-model.md` (đọc trước).

# Mục tiêu
AI và người nhìn được toàn bộ ICO (module, dữ liệu, liên thông, mức dùng) qua MCP, đề xuất theo khối; test chặn phân mảnh tái phát.
Lần này chỉ làm nền K1 + K2 (không đổi hành vi); K3–K6 là lộ trình, mỗi đợt một PR sau.

# Ngoài phạm vi
- K3–K6 (gộp đường ghép, thực thể dùng chung, gắn tín hiệu mồ côi, dẫn xuất danh sách frontend).
- Trang giao diện "Kiến trúc" (chỉ MCP + CLI lần này).

# Ràng buộc & quyết định (sau Gate 1, xem CHALLENGES F1–F12)
- D1: `modules.py` chỉ giữ key / label / domain / feature; thành viên khai bằng trường `module` tại registry sẵn có (F1).
- D2: bảng → module theo tiền tố tên bảng, file phẳng theo tiền tố tên file; module nền tảng ≤ 25 % (F2).
- D3: không có job `linkage`; số mới vào `kpi.compute` sau spike K3a (F3, F4).
- D4: phần tĩnh sinh bằng `python -m app.archmap` → `docs/design/ico-archmap.json` (commit); MCP 3 tool, công tắc `archTools` mặc định tắt, admin, chỉ siêu dữ liệu / số (F10, F11).
- D5: usage theo route / module, cửa sổ thật 30 ngày, finding nhãn measured / declared (F5, F6).
- D6 (chủ SP 10/12): tận dụng = số nơi đọc mỗi bảng + số route có lượt gọi đọc bảng + số đường ghép mỗi cặp thực thể.
- D7 (chủ SP 10/12): bật ngay bộ đếm lượt mở trang (bảng `page_views` mới, không ghi người dùng) → task K1c.
- D9 (chủ SP 10/12): app chỉ có MỘT người dùng (chủ SP); cho đếm Ctrl+K mở rồi đóng không chọn (không lưu chữ gõ). → bỏ vai / holdout nhiều người / ẩn n<5 (F13, F14, F20 rút gọn): bộ việc = câu hỏi của chính chủ SP, tree test người = chủ SP làm một lần.
- D8 (chủ SP 10/12): K3a có lệnh chỉ đọc chạy trên production, chủ SP gửi lại số đếm.

# Tiêu chí hoàn thành
- [ ] K0: tool MCP lọc được nguồn monitoring / std_agents và job dr / score / kpi…
- [ ] `test_module_manifest.py`: mọi tag / export / nguồn Inbox / sự kiện / page / job có `module` trỏ tới key tồn tại; mọi bảng gán được module
- [ ] Spike K3a: danh sách VM lệch giữa `protected_by` và `vm_client_keys` trên demo (+ lệnh chạy production)
- [ ] `archmap` sinh file ổn định, test chặn lệch; 3 tool + prompt chạy trên demo, test không lộ email / IP / tên CI
- [ ] `python -m pytest tests -q` pass

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| K0 | FAMILIES / JOBS của MCP lấy từ nguồn thật | — | Thấp | done |
| K1a | spike: gán 57 tag + 171 bảng vào ~25 module, báo phân bố (.vibe/ref/module-spike.md: 25 module, platform 12,4 % route / 11,7 % bảng) | — | Thấp | done |
| K1c | bộ đếm lượt mở trang (bảng + route + app.js) | — | Cao (schema) | done (Gate 2 → K1d) |
| K1d | thay `page_view` bằng `page_flow(day, from, to, via, views)`, via tường minh, Ctrl+K không chọn, sửa Gate 2 K1c | — | Cao (schema) | done |
| K1b | modules.py + trường `module` ở registry + test | K1a | TB | todo |
| K3a | spike so 2 matcher VM ↔ backup client (chờ số production) | — | Thấp | review |
| K2 | archmap CLI + JSON + mcp_arch 3 tool + prompt + eval | K1b | Cao (MCP) | todo |
| U1 | archmap phần UI (menu, trang, liên kết, cú bấm) + tool `ico_arch_ui` | K2 | TB | todo |
| U3 | `ux-tasks.json` 3 vai, việc từ lời người dùng, holdout, chế độ người làm, tree test lộ từng tầng + prompt `ico_ux_review` (F13–F15, F19) | U1 | TB | todo |
| U4 | Ctrl+K không dấu + khớp từng từ (`uiFold` / `uiMatchWords`); `kw` sau khi có dữ liệu | — | Thấp | done |
| U5 | đề xuất MENU mới: holdout + người thật + ≥ 30 ngày page_flow, ≤ 5 mục / đợt, chủ SP duyệt | U3 | TB | todo |
| (hoãn) | hợp đồng `Column.info` + test cột (cần spike F7) | K2 | TB | hoãn |

# Hoãn (rà soát 07/12/2026 — nguồn duy nhất cho việc hoãn; làm xong thì xoá dòng)

Nguồn: `.vibe/HISTORY.md` (G1–G25 + mục "Mở" theo tính năng), `.vibe/CHALLENGES.md` (Deferred), `.vibe/GAP.md` §5. Chỉ đọc code ở HEAD `2fa5de5`
(+ thay đổi đang chờ của PR2 Tài chính). Mã mục: `G*` = Mở chung; tiền tố theo mục HISTORY (`TS` Tổng hợp tài sản, `R` Review Đ1–Đ4,
`P` Đ3 hiệu năng, `F` Đ5, `CS` Capacity + Sizing, `DS` Để sau 29/11, `O` Mô phỏng sự cố, `BC` Báo cáo viết lại, `RO` Rà soát owner theo đợt,
`MS` Hồ sơ mua sắm, `NAS`, `EP` Endpoint, `UM` ui-modern, `PJ` Quản lý dự án, `IS` infra-ops, `DB` Hồ sơ chứng từ, `S3`, `BL` Rà soát tồn đọng,
`CF` Critique 06/12, `SD` Excel VM so kỳ, `NS` Ngân sách ↔ Hợp đồng) + số thứ tự trong "Mở"; `CH-*` CHALLENGES; `GAP-*` GAP §5.

## Hoãn §1. Đếm theo loại

| Loại | Số mục |
|---|---|
| Đã xong | 4 |
| Lỗi thời | 3 |
| Trùng (PLAN / GAP / mục khác) | 6 |
| Cần chủ sản phẩm quyết | 29 |
| Cần dữ liệu thật / môi trường | 21 |
| Làm được | 47 |
| **Tổng** | **110** (HISTORY 103 · CHALLENGES 5 — gồm Q2 · GAP §5 2) |

Ghi chú: CHALLENGES có 4 mục Deferred còn treo (C-04, C-16, A2, F5) + Q2 đã chuyển F-03 (đã xong), không phải 3.

## Hoãn §2. Bảng đầy đủ

Cỡ S ≈ một lần gọi coder ≤ 3 file; M ≈ 2–3 task; L ≈ cả PR. Rủi ro Cao = vùng nhạy cảm `.claude/cowork.md`. "Sau PR2" = sửa file Tài chính.

| Mã | Tóm tắt | Loại | Bằng chứng / ghi chú |
|---|---|---|---|
| G1 | Độ phủ job vs catalog backup | Dữ liệu | §5 |
| G2 | Catalog > 30k ảnh / 400 ngày | Dữ liệu | §5 |
| G3 | dedupRatio theo job | Dữ liệu | §5 |
| G4 | Phân bố MB/s restore | Dữ liệu | §5 |
| G5 | Tỷ lệ phủ owner + backup | Dữ liệu | §5 |
| G6 | Cache tính sẵn Q-02 (chờ p95) | Dữ liệu | §5 |
| G7 | pg_trgm tìm nội dung file (> ~20k file) | Dữ liệu | §5 |
| G8 | SLP NetBackup | Dữ liệu | NBU 11.0 không có API storage-unit-groups; §5 |
| G9 | License assess bỏ quyền hết hạn (`valid_to`) | Chủ SP | `licensing/assess.py` không đọc `valid_to` (chỉ `inventory.py:84` trả ra). Q1 |
| G10 | PDF danh mục dự án | Chủ SP | QĐ cũ "danh mục chỉ Excel". Q7 |
| G11 | Bộ lọc so sánh dự án xuống file xuất (D30) | Chủ SP | Q7 |
| G12 | Chi phí backup / capacity bằng tiền trong báo cáo | Chủ SP | Q4 |
| G13 | Vị trí NBU primary / VCSA trong Mô phỏng sự cố | Chủ SP | Q5 |
| G14 | Đẩy lại cấu hình mua sắm sau duyệt | Chủ SP | `procurement/dossier.py:14-15` chỉ cảnh báo. Q8 |
| G15 | License VMware tách Opex / Capex | Chủ SP | F11 giữ 1 dòng Capex. Q1 |
| G16 | Kịch bản Sizing chia sẻ lộ đơn giá / khách hàng (C-129) | Chủ SP | `routers/sizing_scenarios.py:28-29` không che theo quyền Chi phí. Q3 |
| G17 | PVE ≤ 8: `VM.Monitor` gồm cả guest-exec | Chủ SP | Đã cảnh báo ở `hypervisors/proxmox.py:10,334`, docs `huong-dan-chi-tiet.md:2713`. Q6 |
| G18 | Bật lọc so sánh tải lại cả chi tiết dự án | Chủ SP | Đổi hành vi trang dự án. Q7 |
| G19 | Collector đủ datastore cho VM nhiều datastore | Làm được · L · Cao | `vcenter/client.py:360-361` chỉ lấy `datastore[0]`; outage `calc.py:5` dùng `dsKey` chính. Gói G |
| G20 | Dọn dữ liệu bằng tay xếp hàng cho leader | Làm được · S · TB | `routers/retention.py:99-107` chạy thread ở pod nhận request, khoá `_bg` theo process. Gói E |
| G21 | Cài đặt lưu trữ về mặc định khi PUT null | Làm được · S · Thấp | `RetentionUpdate.values: Dict[str, int]` (`routers/retention.py:25-27`) không nhận null. Gói E |
| G22 | Chạy song song 2 truy vấn XDR | Làm được · S · Cao | `endpoint/sophos.py:205` gọi `_xdr` tuần tự (quy tắc 1). Gói E |
| G23 | CFG- single-flight (Ctrl K) | Làm được · S · Thấp | `services/entities.py:39-50` `_cached` không khoá theo tên khi dựng; `:155` `baseline.report`. Gói B |
| G24 | Cờ tabs Trang chủ trong MENU | Làm được · S · Thấp | `app.js:73` `isTabsMode` suy từ `!g.label && 1 entry`. Gói A |
| G25 | Sheet "Thêm" dùng chung menu tài khoản | Làm được · S · Thấp | `index.html:98-105` chép `#acctMenu` `:122-128` qua `data-proxy`. Gói A |
| TS-1 | `valid_to` trong assess VMware / WS | Trùng | = G9 |
| TS-2 | Đổi tên helper bỏ gạch dưới | Làm được · S · Cao | `licensing/summary.py:22` import `_entitlements/_load_inventory/_rules`; `:77` `assess_mod._ent_cores`. Gói D |
| TS-3 | Coverage Sophos theo P01 | Lỗi thời | Cả P01 (`correlation/index.py:111-112`) lẫn summary (`licensing/summary.py:112`) nay dùng chung `ep_vm_match` (E-00…E-04) |
| TS-4 | Gaps license khi tắt lọc theo chuỗi | Làm được · S · Cao | `licensing/summary.py:183` lọc `"entitlement"` / `"quyền sử dụng"` trong chữ. Gói D |
| TS-5 | XDR đúng tài liệu Sophos; role Read-Only gọi được XDR? | Dữ liệu | Tenant thật; §5 |
| TS-6 | ARP engine khi chỉ cài client tools | Dữ liệu | Tenant thật; §5 |
| TS-7 | Khoá `(source_key, endpoint_id)`; host import platform None | Làm được · S · Cao | `licensing/summary.py:111-114` `alive_ids` chỉ theo `endpoint_id`; platform None = VMware (`assess.py:94`, `summary.py:56`) — hỏi Q1. Gói D |
| R-1 | O1-pref nhớ bộ lọc phía server | Chủ SP | Bộ lọc chỉ trên URL. Q9 |
| R-2 | Palette Ctrl K lỗi mạng khi đã có kết quả cục bộ | Làm được · S · Thấp | `entity.js:671` nuốt lỗi khi `local.length`. Gói A |
| R-3 | Khoá `grp\|` đổi khi nhóm đổi | Chủ SP | `inbox.py:1141` khoá gồm mọi khoá thành viên → ack / hoãn nhóm mất khi thêm VM. Q10 |
| R-4 | Người nhận sự cố lọc theo vai trò từng người | Chủ SP | `events/service.py:514-518` trả mọi user. Q11 |
| R-5 | Hai resolver CI lệch (CiResolver đoán tên) | Làm được · S · TB | `events/service.py:44-57` lấy match đầu khi thiếu vCenter; `inbox.py:1087-1106` đòi duy nhất. Gói B |
| R-6 | Sự cố xcheck Chi phí thấy bởi mọi user | Chủ SP | `_hidden_sources` chỉ theo công tắc tính năng (`events/service.py:360-363`). Q11 |
| R-7 | KPI trong báo cáo Vận hành (chưa lọc owner) | Chủ SP | C-39 đã bỏ KPI khỏi báo cáo; `events/report.py:19-36` không có KPI. Q12 |
| R-8 | `sla._load` không lọc nguồn ẩn | Làm được · S · Thấp | `events/sla.py:196-198` không `notin_(hidden)`. Gói B |
| R-9 | Test nhánh hàng cũ `maybe_read_vcsa`, TLS test xoá bảng | Làm được · S · Thấp | Chỉ test, `tests/test_dr.py`, test TLS. Gói B |
| R-10 | VM trên máy chủ OME thiếu id hệ thống; CI retired chưa thử | Làm được · S · Thấp | `hardware/service.py:93` chỉ gán `code`. Phần retired: thêm CI retired vào demo / test. Gói B |
| P-1 | `changes.listing` 1.000 dòng / 421 KB | Dữ liệu | Đo p95 `/api/changes` trên prod trước khi phân trang; §5 |
| P-2 | Nhánh PostgreSQL khoá build chưa chạy thật | Dữ liệu | §5 |
| P-3 | `since` / nhãn vCenter trong cache history lệch tới lần sync sau | Làm được · S · Thấp | `history.py:383-387` khoá cache không gồm lần đồng bộ mới nhất. Gói B |
| F-1 | `plan_cluster` tra trend theo tên | Làm được · S · Cao | `planning.py:210` `.get(name)` (quy tắc 3). Gói D |
| F-2 | Runway: span theo chiều, test không mock, nhấp nháy mức | Làm được · S · TB | `inbox.py:859-891`. Gói D |
| F-3 | X06 nhánh đổi cấu hình (`VmReconfiguredEvent.configSpec`) | Dữ liệu | vCenter thật; §5 |
| F-4 | Kiểm X06 trên vCenter thật | Dữ liệu | §5 |
| F-5 | `_DOTTED` che nhầm số có đơn vị (12.5GB) | Làm được · S · Cao | `mcp_infra.py:36,43` (có chữ → che). Gói C |
| F-6 | Path URL sau credential | Đã xong | `mcp_infra.py:35` `_URL` che cả `scheme://user:pass@host/path`; thêm 1 test khoá hành vi (gói C1) |
| F-7 | `HwDeviceState.service_tag` vào `_source_names` | Làm được · S · Cao | `ai_platform.py:274` chỉ `HwDeviceState.name`. Gói C |
| F-8 | Tag `mask_infra` (log) khác tag hạ tầng (Masker) | Làm được · S · Cao | `observability.py:122-132` `_tag` riêng vs `Masker._token`. Gói C |
| CS-1 | C-129 kịch bản chia sẻ lộ đơn giá | Trùng | = G16 |
| DS-1 | C-170 PDF Sizing đầy đủ tô nền dòng recommended khi noFit | Làm được · S · Thấp | `report_sizing_full.py:338,356,710` tô theo `recommended`, không xét `sizing.no_fit` (khác `:301`). Gói D |
| DS-2 | C-178 nhãn trạng thái qua biến còn sót | Chủ SP | planning.js, dc_assets.js `caseLabel`, entity.js `statusLabel`, spPill / bkPill. Q13 |
| O-1 | Lưu kịch bản Mô phỏng sự cố | Chủ SP | v1 chỉ URL; lưu = bảng mới (quy tắc 4). Q5 |
| O-2 | Mạng / điện / DC vật lý, DRS / affinity / restart priority | Chủ SP | Không có nguồn dữ liệu; đề xuất đóng như giới hạn đã ghi docs. Q5 |
| BC-1 | `cap` thẻ đề xuất mặc định 8 | Dữ liệu | Số production; §5 |
| BC-2 | Nhãn web Điều hành "Mã đối soát", "Compliance" | Làm được · S · Thấp | `executive.js:46,221,243` chưa theo bộ chữ R-01. Gói A |
| BC-3 | Điểm sức khoẻ vào brief PDF Điều hành | Làm được · M · TB | Không `report_*.py` nào dùng `healthscore`. Gói F |
| RO-1 | Rollback bản cũ khi đã có kỳ theo đợt | Lỗi thời | Đã phát hành từ 30/11, nhiều bản sau (#2xx–#300); rollback về trước V-01 không còn là kịch bản |
| RO-2 | Kiểm `period_label LIKE '%/%'` trên production | Dữ liệu | §5 |
| MS-1 | Khớp "Power Edge" vs "PowerEdge" | Đã xong | `spend/prices.py:79-98`: `_key` bỏ dấu cách nên khớp đúng; SQL lọc lỏng theo `head` chỉ là hiệu năng |
| MS-2 | Viền nút primary nền tối 2,63 : 1 | Làm được · S · Thấp | Đo lại bằng `.vibe/ref/contrast.py`; WCAG 1.4.11 có thể không áp (nền nút đã đủ). Gói A |
| NAS-1 | Q1–Q2, A1–A3 offload trên NBU thật | Dữ liệu | §5 |
| NAS-2 | SLP-01 | Trùng | = G8 |
| EP-1 | Sửa gốc nếu job `cmdb` lỗi trên prod | Dữ liệu | §5 |
| UM-1 | Q-02 tính sẵn ở leader + `shared/cache.py` | Trùng | = G6 |
| UM-2 | VM có hai `hosted_on`: entity khác report | Làm được · S · TB | `services/entities.py` vs builder; chọn một quy tắc. Gói F |
| UM-3 | `apiCached` chưa có test tự động | Làm được · S · Thấp | Gói A |
| UM-4 | `settings/spend` lười tải khối admin ít dùng | Làm được · M · TB | `spend_admin.js` — sau PR2. Gói I |
| PJ-1 | Tiến độ nạp lùi trích chữ file (Q2) | Làm được · S · TB | Sau PR2. Gói I |
| PJ-2 | Loại dự án cấu hình được | Chủ SP | `kind` renovation / it cố định. Q7 |
| PJ-3 | /simplify dự án: suy status từ phase, `set_phase`, gộp truy vấn mốc, bỏ UPDATE thứ hai | Làm được · M · Cao | Bỏ cột status = 2 bản phát hành (quy tắc 4). Sau PR2. Gói I |
| IS-1 | /simplify style: observer ô ngày / thuộc tính | Lỗi thời | Đã quyết bỏ qua có lý do (C-17 infraops) |
| IS-2 | Critique 11 mục nhóm E / F còn "todo" | Dữ liệu | Chạy lại `/impeccable critique` trên demo cho License, Owner, Ngân sách, Mua sắm, Hợp đồng, Cài đặt, Quy hoạch, Sizing; §5 |
| DB-1 | Giữ cách chia khi sửa metadata (`doc_bundles.save_items`) | Làm được · S · TB | Sau PR2. Gói I |
| DB-2 | N+1 `dbHydrate` | Làm được · S · Thấp | `spend_docs.js` — sau PR2 (G-1 sửa cùng file). Gói I |
| S3-1 | Xoá cột `report_archive.content` / `monthly_report_run.pdf` | Dữ liệu | Chỉ làm sau khi prod đã chạy pha 4 (`BLOB_DB_RELEASE`) + so sha; rồi S · Cao (quy tắc 4); §5 |
| S3-2 | Spike RustFS thật (init job xoay khoá) | Dữ liệu | §5 |
| S3-3 | /simplify blobstore (7 điểm) | Làm được · M · TB | `shared/blobstore.py`, `blob_jobs.py`. Gói E |
| BL-1 | Link Nhật ký thay đổi `?ci=` từ thẻ đối tượng | Làm được · S · Thấp | `entity.js:156` dùng `q=<tên>`; `incidents.js:380` đã đọc `ci`. Gói A |
| CF-1 | Owner + showback Phân bổ 390 px vẫn `.table-scroll` | Làm được · S · Thấp | Gói A |
| CF-2 | BOM giữ chữ đang gõ dở khi response về | Làm được · S · Thấp | `bom.js`. Gói A |
| CF-3 | Giá showback mặc định theo biến môi trường (C-30 Q1) | Chủ SP | Q4 |
| CF-4 | Bất đối xứng thang đo trong / ngoài cluster | Chủ SP | Đã hỏi, chưa trả lời. Q14 |
| CF-5 | /simplify PR-C1 (openTotal, mức datastore lưu sẵn, `typeof sourceStatusCache`, lớp chặn thẻ cũ entity.js) | Làm được · M · TB | `openTotal` ở `routers/spend_payments.py` → sau PR2; phần còn lại gói F |
| CF-6 | /simplify PR-C2 (guard chưa lưu, menu Khác `popover`, nhánh `PAGE_TAB_GROUPS`) | Trùng | Guard = PLAN G-1; menu Khác = G25; nhánh tabs = G24 |
| SD-1 | Luồng chỉ bản nháp email (chưa có kỳ) không có mốc so | Chủ SP | Q9b |
| SD-2 | PDF VM theo hệ thống chưa có so sánh | Làm được · M · TB | `report_systems.py` + `owners/inventory.build(compare=True)` sẵn. Gói F |
| SD-3 | /simplify: `_chunks` chép, hook style `_write_rows`, gộp `_prev_decisions`, `signals_dict` | Làm được · S · Thấp | `itsm/fulfil.py:192`, `cmdb/registry.py:27`, `owners/review.py:171`. Gói F |
| NS-1 | PDF / Excel tổng quan ngân sách chưa có số thực hiện (C-75) | Làm được · M · TB | Sau PR2. Gói H |
| NS-2 | Hợp đồng nhiều năm / gia hạn trong số thực hiện (C-72) | Chủ SP | Q2 |
| NS-3 | Gộp menu Tài chính | Chủ SP | `routes.js:225-231` 3 mục Ngân sách / Mua sắm / Hợp đồng. Q2 |
| NS-4 | Inbox "dòng dừng ở bước quá N ngày" | Chủ SP | Cần N + vai trò nhận. Q2 |
| NS-5 | FK báo giá thắng ↔ hợp đồng | Chủ SP | Trái "không thêm liên kết Giải pháp & báo giá" (PLAN). Q2 |
| NS-6 | Gộp 3 kho file | Chủ SP | L, schema. Q2 |
| NS-7 | Đợt legacy-paid không tick bù checklist (C-95) | Làm được · S · TB | Sau PR2. Gói H |
| NS-8 | Gói Opex → hợp đồng bị chặn khi đã có HĐ cùng nhà cung cấp | Chủ SP | Q2 |
| NS-9 | Capex detail gọi cả `by_line` + `for_lines` | Làm được · S · Thấp | `routers/spend_capex.py:180-181`. Sau PR2. Gói H |
| NS-10 | HĐ nhập nháp 0 phiên bản → bước kế vẫn "Mở hợp đồng" | Đã xong | `spend/workflow.py:39-40` → "Tải bản v1" |
| NS-11 | Khung hợp đồng / `contract_ref` — kiểm khi đóng PR2 | Trùng | PLAN D13 + F-16 |
| CH-C04 | Nhập Excel giá trị hợp đồng | Làm được · S · TB | `spend/importer.py` không có `value_amount`. Sau PR2 (X-2 cùng file). Gói H |
| CH-C16 | `/steps` tải dòng thừa, `_detail` ~12 truy vấn | Làm được · S · Thấp | Gộp với NS-9. Gói H |
| CH-A2 | Hồ sơ > 50 liên kết | Làm được · S · Thấp | `spend/doc_bundles.py:482` từ chối > 50. Gói H |
| CH-F5 | `ppOpenCreate` chỉ lấy 200 Opex | Làm được · S · Thấp | `spend_proposal.js:67` `size: 200`. Gói H |
| CH-Q2 | Cycle tạo đợt quá hạn cho kỳ đã qua | Đã xong | `spend_contract.js:367` (F-03) — tính vào "Đã xong", không đếm vào 3 mục treo |
| GAP-1 | Xoá mềm thật (`deleted_at` 6 bảng) | Chủ SP | X-1 xoá trễ 8 giây là xấp xỉ. Q2 |
| GAP-2 | "Soạn bằng AI" không dừng được | Làm được · M · TB | Chạy nền như phân tích hồ sơ (`doc_bundles.claim_analysis`); tối thiểu: ghi chú trong hộp thoại. Sau PR2. Gói H |


## Hoãn §3. Câu hỏi cho chủ sản phẩm

1. **License** (G9, G15, TS-7): (a) ô "Hết hạn" của quyền sử dụng = hết quyền dùng hay chỉ hết SA? Phương án: bỏ khỏi assess khi `valid_to < hôm nay` / giữ và chỉ cảnh báo. Đề xuất: đếm production `owned AND valid_to < now()` trước; nếu là SA → giữ + cảnh báo. (b) License VMware cho host mới: 1 dòng Capex (hiện tại) / tách Capex năm đầu + Opex gia hạn. Đề xuất: giữ 1 Capex, thêm dòng Opex gia hạn năm sau khi là thuê bao. (c) Host nhập tay (platform None) có tính license VMware? Đề xuất: có (như hiện tại), ghi docs.
2. **Tài chính sau PR2** (NS-2…NS-6, NS-8, GAP-1): (a) số thực hiện của HĐ nhiều năm: phân bổ theo năm tài chính của đợt / theo năm ký — đề xuất theo ngày trả của đợt; (b) gộp 3 mục menu Ngân sách / Mua sắm / Hợp đồng thành một "Tài chính"? — đề xuất chờ critique sau PR2; (c) Inbox dòng dừng một bước > N ngày: N = 14? gửi người phụ trách dòng; (d) FK báo giá thắng ↔ hợp đồng: giữ ngoài phạm vi (đề xuất) hay mở; (e) gộp 3 kho file: đề xuất không làm (L, schema, lợi ít); (f) cho tạo HĐ thứ hai cùng nhà cung cấp từ gói Opex: đề xuất cho, kèm cảnh báo; (g) xoá mềm thật hay xoá trễ 8 giây (X-1): đề xuất X-1 + audit đủ để khôi phục tay.
3. **Kịch bản Sizing chia sẻ** (G16): người không có quyền Chi phí xem kịch bản người khác chia sẻ → (a) ẩn đơn giá + tên khách hàng (đề xuất), (b) chặn chia sẻ kịch bản có giá, (c) giữ nguyên.
4. **Tiền trong báo cáo** (G12, CF-3): (a) thêm chi phí backup / capacity (showback) vào PDF Capacity / Backup? đề xuất: một dòng tổng ở PDF Điều hành, chi tiết ở Chi phí theo hệ thống; (b) giá showback mặc định từ biến môi trường hay bắt buộc nhập ở trang đơn giá — đề xuất bắt buộc nhập, biến môi trường chỉ cho demo.
5. **Mô phỏng sự cố** (G13, O-1, O-2): (a) khai vị trí NBU primary / VCSA theo site (bảng `outage_site_member` thêm loại) — đề xuất có, cỡ M; (b) lưu kịch bản (bảng mới) hay giữ URL — đề xuất giữ URL + nút "Chép link"; (c) đóng mục mạng / điện / DRS như giới hạn đã ghi — đề xuất đóng.
6. **Proxmox PVE ≤ 8** (G17): cho bật guest agent khi chỉ có `VM.Monitor` (gồm guest-exec)? Phương án: cho kèm cảnh báo (hiện tại) / chặn với PVE ≤ 8. Đề xuất: giữ, thêm xác nhận admin khi bật.
7. **Quản lý dự án** (G10, G11, G18, PJ-2): PDF danh mục dự án; bộ lọc so sánh xuống file xuất; bật lọc so sánh tải lại chi tiết; loại dự án cấu hình được. Đề xuất: làm G11 (bộ lọc xuống Excel, S), giữ còn lại.
8. **Mua sắm** (G14): cấu hình chuẩn đổi sau khi duyệt → tự đẩy lại hay chỉ cảnh báo (hiện tại). Đề xuất: giữ cảnh báo + nút "Cập nhật theo cấu hình mới" do người bấm.
9. **Bộ lọc / rà soát owner** (R-1, SD-1): (a) nhớ bộ lọc phía server (uiPref) cho mọi trang như G-5 của Tài chính? đề xuất: có, sau G-5; (b) luồng chỉ dùng bản nháp email: lấy lần xuất bản nháp gần nhất làm mốc so? đề xuất: không, giữ "Chưa có kỳ rà soát trước".
10. **Inbox nhóm** (R-3): ack / hoãn một nhóm có còn hiệu lực khi nhóm thêm đối tượng mới? Đề xuất: không (đối tượng mới đáng xem lại) → đóng mục.
11. **Sự cố theo quyền người dùng** (R-4, R-6): sự cố nguồn xcheck quy tắc Opex chỉ hiện / chỉ giao cho người có quyền Chi phí? Đề xuất: có — lọc theo `correlation.service.visible` của từng user (S, auth → Cao).
12. **KPI trong báo cáo Vận hành** (R-7): thêm KPI 12 tháng chỉ khi không lọc owner (ghi "toàn tổ chức")? Đề xuất: có.
13. **Nhãn trạng thái qua biến** (DS-2): ép mọi nhãn trạng thái về 4 chữ MASTER kể cả nhãn nghiệp vụ (caseLabel, spPill, bkPill)? Đề xuất: chỉ mức trạng thái; nhãn nghiệp vụ chuyển sang `uiTag`.
14. **Thang đo trong / ngoài cluster** (CF-4): mục ngoài cluster có bị chặn ở CẢNH BÁO trong kết luận Điều hành? Đề xuất: không chặn (mức xấu nhất thật).

## Hoãn §4. Gói PR

Quy ước: mỗi task ≤ 3–5 file, một lần gọi `sonnet-coder`. PR2 Tài chính đang sửa `spend*.js`, `spend/*.py`, `routers/spend*.py`, `routes.js`,
`modules.css` → gói đụng các file này xếp **sau PR2**.

### Gói B — Sự cố / Inbox / SLA (TB, Gate 2 sau B1) — 4 task, không trùng PR2
- B1 R-5: một resolver CI dùng chung (`events/service.py` CiResolver ↔ `inbox.py::_resolve_ci`; tên trùng thiếu vCenter → None ở cả hai) + test.
- B2 R-8 + R-9: `sla._load` lọc `_hidden_sources`; test nhánh hàng cũ `maybe_read_vcsa`, TLS test không xoá bảng dùng chung.
- B3 G23 + P-3: `services/entities._cached` single-flight theo tên (lock theo khoá); khoá cache history gồm id lần đồng bộ mới nhất.
- B4 R-10: `hardware/service.py` thêm `systemId`; thêm CI retired vào demo / test thẻ CI.

### Gói C — Che tên gửi AI / MCP (Cao: gửi ra ngoài; Gate 1 + 2) — 3 task
- C1 F-5 + F-6: `_DOTTED` không che số có đơn vị (`12.5GB`, `7.0U3`?) — chỉ che khi có ≥ 2 nhãn chứa chữ; test URL có credential.
- C2 F-7: `HwDeviceState.service_tag` vào `ai_platform._source_names` + test.
- C3 F-8: `observability.mask_infra` dùng cùng hàm tag với `Masker` (HMAC khoá máy chủ) + test cùng tên → cùng tag.

### Gói D — Số liệu capacity / license / sizing (Cao: quy tắc 3, `licensing/`; Gate 1 + 2) — 4 task
- D1 F-1: `planning.plan_cluster` tra trend theo `(vcenterKey, cluster)`; test 2 vCenter cùng tên cluster (skill `capacity-math`).
- D2 F-2: runway — span theo chiều cpu / ram, test không mock, chống nhấp nháy mức (`inbox.py` runway). Sau B1 (cùng `inbox.py`).
- D3 TS-2 + TS-4 + TS-7: helper licensing thành public; gaps mang cờ `kind` thay lọc chữ; khoá `(source_key, endpoint_id)`. Áp Q1(c).
- D4 DS-1: `report_sizing_full.py` không tô nền dòng recommended khi `no_fit` (Thấp).

### Gói E — Nguồn & tác vụ nền (E1 Cao quy tắc 1, Gate 2) — 4 task
- E1 G22: `sophos.Client.software` khởi chạy 2 run XDR rồi poll chung (không thêm đường POST mới — vẫn `queries/runs`); demo + test.
- E2 G20: dọn tay → ghi yêu cầu vào `job_runs` / `app_settings`, leader nhận ở vòng poll; khoá liên pod (advisory). Cùng file với E3.
- E3 G21: `values: Dict[str, Optional[int]]`, null = xoá dòng `app_settings` (về mặc định) + nút "Về mặc định" ở `retention.js`.
- E4 S3-3: /simplify blobstore (hook xoá trong `delete_chunked`, `staged_put`, đọc kết quả check từ `job_runs`, bỏ đọc lại sau put…).

### Gói A — Vỏ app & UI nhỏ (Thấp; **sau PR2** vì `routes.js`, `modules.css`) — 5 task
- A1 G24 (+ nhánh `PAGE_TAB_GROUPS` của CF-6): cờ `tabs: true` trên MENU; `renderSubNav` / `markNav` một nhánh (`routes.js`, `app.js`).
- A2 G25 (+ menu "Khác" `popover`): một nguồn markup cho mục tài khoản (`index.html`, `app.js`, `shell.css`). Sau A1.
- A3 R-2 + BL-1: palette báo lỗi mạng cả khi có kết quả cục bộ; thẻ đối tượng link `changes?ci=<id>` (`entity.js`).
- A4 CF-1 + CF-2 + MS-2: Owner / showback Phân bổ 390 px không cuộn ngang; BOM giữ chữ đang gõ; đo lại tương phản viền nút primary tối.
- A5 BC-2 + UM-3: chữ Điều hành theo bộ chữ R-01 (`executive.js`); test `apiCached` (xoá khi 401 / đăng nhập).
- Kiểm: `ui_audit.js` 1440 + 390.

### Gói F — Báo cáo & owner (TB) — 4 task
- F1 BC-3: điểm sức khoẻ vào brief PDF Điều hành (một nguồn số `healthscore.service`), giữ độ lấp ≥ 85 % (`tests/pdf_fill.py`).
- F2 SD-2: PDF "VM theo hệ thống" có so sánh kỳ trước (`report_systems.py`).
- F3 SD-3: `_chunks` về `shared/`, hook style dòng trong `excel_style._write_rows`, gộp `review._prev_decisions`, `ReviewItem.signals_dict`.
- F4 UM-2 + CF-5 (phần không Tài chính): một quy tắc `hosted_on` cho entity / report; kết luận Điều hành bỏ `typeof sourceStatusCache`; gom lớp chặn thẻ cũ entity.js. (Mức datastore lưu sẵn lúc đồng bộ = schema → tách task Cao nếu làm.)

### Gói H — Tài chính còn lại (**sau PR2**; TB) — 5 task
- H1 CH-C04: cột "Giá trị hợp đồng" trong nhập Excel → `value_amount` (cùng luật C-03 / C-19) + test số. Trước / cùng X-2 (cùng `importer.py`).
- H2 CH-C16 + NS-9 + CF-5 `openTotal`: bỏ truy vấn thừa `/steps`, Capex detail dùng một lần dựng, `openTotal` một nguồn; test số truy vấn.
- H3 CH-A2 + CH-F5: liên kết hồ sơ > 50 (phân trang / nâng trần có kiểm); `ppOpenCreate` tìm Opex qua `q` thay `size: 200`.
- H4 NS-1 + NS-7: số thực hiện trong PDF / Excel tổng quan ngân sách (quy tắc 10, một nguồn `execution`); tick bù checklist đợt legacy-paid.
- H5 GAP-2: "Soạn bằng AI" chạy nền + Huỷ (mẫu `claim_analysis`); qua `ai_platform.run` (Cao nếu đụng `ai_platform`).

### Gói I — Hồ sơ chứng từ / dự án / cài đặt Chi phí (**sau PR2**; PJ-3 Cao quy tắc 4) — 4 task
- I1 DB-1 + DB-2: `save_items` giữ cách chia khi chỉ sửa metadata; `dbHydrate` một lời gọi.
- I2 PJ-1: tiến độ nạp lùi trích chữ file (job_runs / trang dự án).
- I3 PJ-3: helper `set_phase`, gộp truy vấn mốc Inbox + agenda, bỏ UPDATE thứ hai; bỏ dùng cột `status` (xoá cột ở bản phát hành sau).
- I4 UM-4: `settings/spend` lười tải khối admin.

### Gói G — Collector đủ datastore (L, Cao: quy tắc 1 + 4; Gate 1 + 2) — 4 task
- G1 `vcenter/client.build_rows` trả `datastores` (mọi ref, cùng PropertyCollector) + `demo_generator` + Proxmox / Nutanix (quy tắc 2).
- G2 lưu danh sách vào snapshot (cột additive nullable, `ensure_schema`) — không đổi `datastore` cũ.
- G3 `outage/calc.py` + `infra.datastore_backing` / showback dùng đủ datastore; test VM 2 datastore.
- G4 thẻ VM / Excel hiện đủ datastore.

### Thứ tự đề xuất (giá trị / rủi ro)
1. **B** (sửa đúng sự cố / SLA, rủi ro TB, không trùng PR2) — làm ngay song song PR2.
2. **C** (che tên gửi AI — bảo mật, nhỏ).
3. **D** (số liệu sai khi nhiều vCenter; D2 sau B1).
4. **E** (E1 sau khi có tenant Sophos thật để thử càng tốt).
5. **F**.
6. **A**, **H**, **I** — sau khi PR2 merge (H trước I; H1 trước X-2 của GAP).
7. **G** — lớn nhất; làm khi có thời gian Gate đủ, sau D.
Gói chờ câu trả lời: D3 cần Q1(c); H cần Q2 cho phần ngoài danh sách; R-4 / R-6 thành task (Cao) khi Q11 = có.

## Hoãn §5. Mục cần dữ liệu thật / môi trường

| Mã | Cần | Cách lấy |
|---|---|---|
| G1 | Độ phủ job vs catalog | SQL prod: đếm client có job trong 35 ngày vs có `backup_image_state`; so `backup/analysis._coverage` |
| G2 | Catalog > 30k ảnh / 400 ngày | `SELECT count(*) FROM backup_image`; đo thời gian `dr.service.sync_catalog` trong `job_runs` |
| G3 | dedupRatio theo job | NBU thật: `GET /admin/jobs` lấy `dedupRatio` mẫu 30 ngày; xem có theo job hay chỉ theo pool |
| G4 | Phân bố MB/s restore | SQL prod: phân vị MB/s FULL ≥ 10 GB (`restoreMBps`), so kẹp [20, 1000] |
| G5 | Phủ owner + backup | `GET /api/systems/coverage` + tỷ lệ VM có client backup trên prod |
| G6 | p95 trang nặng | `observability` histogram / `app_logs` p95 theo route trên prod; > 1 s mới làm Q-02 |
| G7 | Số file dự án | `SELECT count(*) FROM project_documents`; > 20k → pg_trgm |
| G8 / NAS-2 | SLP | Chờ NBU ≥ 2 disk pool hoặc SLP nhân bản; `GET /storage/storage-units` + policy SLP |
| TS-5, TS-6 | Sophos XDR | Tenant thật, role Read-Only: chạy `collect_software`; đối chiếu tài liệu XDR Data Lake; máy chỉ cài client tools |
| P-1 | `/api/changes` | p95 + kích thước response trên prod (7 / 90 ngày) |
| P-2 | Khoá build PostgreSQL | Chạy pytest với `DATABASE_URL` PostgreSQL 16 (compose) hoặc 2 pod staging |
| F-3, F-4 | X06 | vCenter thật: lấy mẫu `VmReconfiguredEvent.configSpec`, `VmClonedEvent` từ `change_log`; kiểm X06 7 ngày |
| BC-1 | `cap` thẻ đề xuất | Đếm số đề xuất / cluster trên prod (PDF Điều hành) |
| RO-2 | Nhãn kỳ có "/" | `SELECT period_label FROM review_campaigns WHERE period_label LIKE '%/%' AND parent_id IS NULL` |
| NAS-1 | Offload Q1–Q2, A1–A3 | NBU thật: disk pool, MSDP stats |
| EP-1 | Job `cmdb` | `job_runs` prod: lỗi `cmdb` / `xcheck` 30 ngày |
| IS-2 | Critique E / F | `scripts/run_demo.sh` + `/impeccable critique` các trang nhóm E / F; so `git show b79dfa9:.vibe/ref/crit11/A-<mục>.md` |
| S3-1 | Pha 4 trên prod | Xác nhận `BLOB_DB_RELEASE` đã bật, check sha sạch, cột đã rỗng; xong → task xoá cột (S, Cao) |
| S3-2 | RustFS thật | Compose profile `s3`, chạy init job 2 lần với khoá mới |

### Hoãn từ PR2 (Gate 2 G-1)
- G1-F5 Back / hashchange đóng form dở không hỏi (`app.js:358`) — cần chặn điều hướng async; làm cùng gói A.
- G1-Q1 Ô nhập trong khung chi tiết không theo dõi "chưa lưu" — hiện lưu ngay khi bấm; xem lại nếu khung có form chờ nút.
- G1-F1b Nút thêm / xoá dòng (thiết bị Opex, dòng báo giá, nhóm dự án) không bật cờ "chưa lưu".
- G1-X Đi từ `#/spend-opex` sang `#/capacity/contention` bằng hash, trang Nghẽn không hiện dòng 15 s (reload thì có) — chưa điều tra, có thể có từ trước.
- G6-X Trang Hợp đồng tự mở dòng đầu theo thứ tự API, không theo nhóm hiển thị (`uiShowFirst`).

### S-1 (spike, 07/12) — lệnh ngược đã có (G-3 chỉ dùng những lệnh này)
- Opex Ngừng → `reactivate` (approver). Đợt Nộp → `reopen` (approver). Đợt Đã trả → `unpay` (admin).
- Capex Duyệt → về nháp, Đóng → `in_progress` (approver, cùng route status). Kế hoạch Gửi duyệt → `return` (approver). Tờ trình Không duyệt → `reopen` (editor).
- Không có lệnh ngược (KHÔNG tự thêm — hỏi chủ sản phẩm): hợp đồng đàm phán / chốt / ký; tờ trình đã trình / đã duyệt; Opex xác nhận / gia hạn; Capex triển khai; kế hoạch đã duyệt / đã áp dụng.
- G2-X Capex / hợp đồng / đợt chưa truyền `reopen` cho `spMsg` → 409 chưa có nút "Mở bản mới nhất"; trùng `id=spDialogMsg` (`ui.js:51` / `:208`).
- G40-Q2 → **D19** (chủ sản phẩm 07/12): editor được xoá các dòng chính mình nhập. X-2 vẫn PR riêng (cần mã lô `import_batch`, quy tắc 4) cùng X-9.
- G40-Q3 → **D20** (chủ sản phẩm 07/12): "Hoàn tác xoá" = tạo lại từ bản lưu (mã mới, mất file) được chấp nhận. X-1 làm trong PR2 theo cách này: xoá ngay (giữ xác nhận), dòng "Đã xoá … · Hoàn tác" tạo lại, nêu rõ mã mới / file không khôi phục.
- G40-X3 Nháp tự động (sessionStorage) — chỉ làm nếu critique sau G-x còn H5 < 4.
- G5-X Trần pref 4 KB chung: `ownerScope` lớn + `listFilter` có thể 413 lặng lẽ; Hợp đồng / Tờ trình chưa có bộ lọc trong hash; chip bước sau reload hiện khoá thay vì tên.
- Q3-X Tìm tờ trình theo mã Opex cần `opexCodes` trong danh sách (`routers/spend_proposals.py:246`).
- Q4-X `spend_renovation.js` (RN_STATUS), `spend_quote.js` (QT/VD) còn dùng glyph sức khoẻ cho trạng thái quy trình; chưa có test tự động cho `uiDateAfter` / `spFilteredEmpty`.

## Hoãn §6. Còn lại sau vòng 08/12 (PR §6)
- F3-5a Q-4 một cơ chế sheet `#spDialog` trong `ui.js` — cần test Playwright Back / Forward trước (D5).
- F3-6a Kiểm WebKit / Safari — container chỉ có Chromium.
- F3-6b Ô chọn mã ở Giải pháp & báo giá (`spend_quote.js`) — chờ chủ SP cho phép sửa file.
- F3-6c `uiChart` dạng hàm theo theme: chỉ Tổng quan ngân sách dùng; view khác giữ (D7).
- F3-7 `-k backup` chạy riêng có 4 test lệ thuộc thứ tự (cả bộ thì pass) — không thuộc Tài chính.
- S-1 Hoàn tác nhập Excel chạy ~14 truy vấn / dòng: gom blocker theo lô bằng `IN (...)` khi có lô lớn thật (≤ 2.000 dòng, thao tác hiếm).
- S-2 `list_projects` Capex nhận `status` CSV / `size` + counts: tab Capex và ô chọn mã đang lọc phía client trên trần 500.
- S-3 `payDue` so chuỗi "Chưa có hạn": server nên trả `dueLabel` null.
- S-4 `month_span` / `pct_change` / `vn_pct` sang `shared/`; gộp `budget_plan._delta_text` với `report._compare`.
- S-5 Xoá dự án Capex để lại SpendFile mồ côi của Opex sinh ra (có từ trước; đổi hành vi xoá file).
- S-6 Loại chi phí đã ngừng vẫn gán được qua API (PUT đơn lẻ và bulk cùng hành vi).
- S-7 Critique Tài chính chưa chấm lại sau vòng §6 (lần gần nhất 37/40, PR #302).
