# CHALLENGES — FX-1 Gate 2 (Fable, 15/12): PASS WITH CONCERNS — Opus sửa
- G2-F1 [Major] truy vấn job lỗi không cận start_time → Accepted: `start_time >= start − 2 ngày` (index start_time).
- G2-F2 [Major] pool DOWN nhận hành động pool đầy → Accepted: `DOWN_ACTION` / `FULL_ACTION` + test.
- G2-F3 [Major] đề xuất 196 khi thiếu ngày đồng bộ → Accepted: chỉ khi `trend.direction` không None + test.
- G2-F4 [Minor] `?day=` lần bấm thứ hai → Accepted: đọc rồi bỏ query bằng `history.replaceState`. Link không mang server: Deferred (trang Chẩn đoán lọc theo server đang chọn, thường "all").
- G2-F5 [Minor] pool vượt HWM / DOWN không có job lỗi → Accepted: luật theo trạng thái hiện tại; "Đã vượt" ở web + PDF; ngưỡng mặc định 98 cả hai phía. `storage_table` không catalog fallback: Deferred (đắt, chỉ ảnh hưởng pool không tăng).
- G2-F6 [Minor] `latest_pools` hai lần, history 31 ngày cả domain → Deferred (ghi PR; số truy vấn cố định).
- G2-F7 [Minor] test biên → Accepted một phần: biên `direction`, DOWN, 196 thiếu ngày, pool vượt không job; biên ngày VN / tiền tố media → Deferred.
- /simplify (4 góc) → FX-T3 sửa: cờ pool `overHwm` / `down` một chỗ, mức pool theo ngưỡng admin (`status`), nhãn tin cậy dùng chung `CONF_LABEL` / `BKD_CONF`, `trend.text` một nguồn, `group_level` / `component_label` / `hw_error_action` / `_failed_leaf_jobs` dùng chung, `latest_pools` một lần + history chỉ pool cần, `storage_table` giữ `capturedAt`, ngày qua helper, `?day=` lưu trên hash. Chưa sửa (ghi PR): index `backup_jobs(nbu_key, parent_job_id)` (schema), gộp hai truy vấn job, `sync_days` distinct.
- Q1 lỗi `_analysis` làm sập trang → Accepted: try/except → `analysis = None` + log tên lỗi. Q2 ngưỡng mức nhóm tuyệt đối → Deferred (cần số thật).

# CHALLENGES — FX Gate 1 (Fable, 14/12/2026) — RESOLVE của Opus
Kết luận Fable: BLOCK bản nháp đầu; PASS WITH CONCERNS nếu cắt theo F1–F4. Opus chấp nhận cắt.

- C-01 [Blocker] F1 plan đảo NB-F1 (phần cứng → nguyên nhân) không có bằng chứng mới. → Accepted: phần cứng Flex chỉ là "bằng chứng trùng thời điểm"; nguyên nhân chỉ từ `diagnose._cause` (pool / volume DOWN / try-log). Nâng lại chỉ khi có mẫu `health/hardware` 200 thật và chủ SP đồng ý (Q3).
- C-02 [Blocker] F2 "chập chờn" không tính được từ ops_event (khoá theo node, không theo linh kiện). → Deferred: cần lịch sử mức linh kiện (schema), làm khi ops_event flex cho thấy có hiện tượng thật (Q4).
- C-03 [Major] F3 try-log chỉ 1 job / cụm, giữ 14 ngày. → Accepted: gom theo nhóm mã × STU / media server như `diagnose`; try-log chỉ là "log mẫu, 1 / N job có log".
- C-04 [Major] F4 tiêu chí demo không đạt / dạy sai. → Accepted: demo = cụm 129 nguyên nhân "pool đầy (matched)", ổ / PSU là bằng chứng `current_only`; ca trùng giờ chỉ trong test thuần.
- C-05 [Major] F5 viết lại diagnose. → Accepted: dùng `dg.diagnose` lọc theo `mediaHosts` của node; tách `_units` + nền để tính một lần nhiều ngày nếu cần; `_concurrent_jobs` dùng cùng định nghĩa job lỗi (khử retry) hoặc ghi rõ khác biệt.
- C-06 [Major] F6 nạp 44 ngày job mỗi lần mở trang. → Accepted: xu hướng bằng SQL GROUP BY ngày + lọc media server; diagnose chỉ cho ngày có cụm / sự kiện; deep dive đọc cửa sổ quanh `since`.
- C-07 [Major] F7 pool "trên appliance" không xác định. → Accepted: gắn pool qua job → STU → `disk_pool` của job trên media server của node; còn lại ghi "cùng domain NetBackup"; bỏ đề xuất "pool khác trống".
- C-08 [Major] F8 dời lịch không có bằng chứng tải. → Accepted: chỉ bắn khi mã 196 (hết cửa sổ) tăng so với 7 ngày trước hoặc thời lượng policy tăng so với nền của chính nó; nhãn "gợi ý xem xét".
- C-09 [Major] F9 hồi quy trên số đếm nhỏ, ngày thiếu = 0. → Accepted: chỉ so 7 ngày với 7 ngày trước, `None` khi thiếu ngày theo `BackupSyncRun`; không gọi là "dự báo lỗi"; test có ca thiếu dữ liệu.
- C-10 [Minor] F10 owner / IP. → Accepted: khối mới chỉ hiện số đếm ở trang tổng; danh sách client / job mẫu (deep dive) dùng `osc` + `vm_ip.attach(vc_key=None)`.
- C-11 [Major] F11 FX-2 thiếu căn cứ (NB-F8 đã bỏ health/services; tasks schema 2.x; NBU host services có thể gọi realtime / 403). → Accepted: FX-2 = spike, chỉ làm sau khi người dùng gửi mẫu JSON 200 thật (health/hardware, health/services); không viết parser khi chưa có mẫu; /v1/tasks và NBU host services hoãn.
- Q1 (job lỗi storage có media server không) → task spike trong FX-1: đo trên demo + ghi giới hạn; khi có DB thật chạy truy vấn đếm.
- Q2 (instance HA liệt kê cả 2 node) → giữ ghi chú "Giới hạn" trên trang.

# CHALLENGES — DR R3 Gate 2 vòng 2 (cuối, 14/12): PASS WITH CONCERNS
## F1 [Major] host gán key không có trong danh sách / dòng gán rỗng thành "có license" — Accepted: chỉ key thật của vCenter mới tính; `:eval` → Đang dùng thử, khác → "License không có trong danh sách key" + test.
## F2 [Major] key che toàn bộ cùng edition: bản sau bị bỏ — Accepted: cộng total / used, hạn sớm nhất + test + tài liệu.
## F3 [Minor] thẻ / lựa chọn idle_license khi tắt License — Accepted: bỏ khỏi byKind khi tắt module; ca lọc Owner giữ như datastore.
## F4 [Minor] chữ — Accepted: ghi chú Linked Mode tiếng Việt, lý do Dọn rác một gạch, costUnit rỗng, nhãn "license vSphere". `report.idle` / `hostCount` thừa → giữ (`idle` dùng cho test, rẻ). A1 extras với names rỗng: chấp nhận (chỉ khi host_names lỗi).
## Q1 (dạng assignedLicense thật) — Deferred cùng Q1–Q4 Gate 1.

# CHALLENGES — DR R3 Gate 2 vòng 1 (backend, 14/12): PASS WITH CONCERNS
## F1 [Major] đối chiếu "Lệch" khi vCenter chưa đọc / lọc vCenter — Accepted: `reconcile(complete=)` chỉ khi toàn bộ vCenter + mọi vCenter đã đọc + test.
## F2 [Major] hostCount trùng moId giữa vCenter — Accepted: đếm theo (vCenter, entityId) + test.
## F3 [Major] `cpuPackage:Ncore` vào nhóm core — Accepted: tiền tố cpuPackage → per-CPU, chỉ `core` / `cpuCore` vào core.
## F4 [Major] dữ liệu license cũ → host "Chưa gán" giả — Accepted: chỉ xét host khi lần đọc ≤ 48 giờ (`STALE_HOURS`), `capturedAt` theo vCenter.
## F5 [Minor] linked + đứng riêng cộng sai — Accepted: cộng used theo cặp (total, used) khác nhau; không ghi chú cho key dùng thử.
## F6 [Minor] key hết hạn không dùng → VƯỢT NGƯỠNG mãi — Accepted (đổi D-R3-5): THEO DÕI + vào Dọn rác `idle_license`.
## F7 [Minor] key bị che toàn bộ = dùng thử — Accepted: `keyId = edition:masked`, eval False.
## F8 [Minor] test vặt, `{used:g}`, get_latest_combined nạp VM — Accepted phần chữ (bỏ số trong reason); nạp VM Deferred (cache sẵn của data_access).
## Q1 lọc vCenter ở Linked Mode — Accepted cùng F1 (không đối chiếu khi lọc). Q2 log số dòng gán bị loại theo scope — Deferred (cần vCenter thật).

# CHALLENGES — DR R3 Gate 1 (14/12): BLOCK gỡ bằng sửa plan
## F1 [Blocker] keyId trộn vCenter → Linked Mode không gộp — Accepted → D-R3-2 (keyId không có vCenter), test gộp qua hàm của client.
## F2 [Major] key bị che khi thiếu Global.Licenses — Accepted → keyId = editionKey + 5 ký tự cuối, bỏ HMAC.
## F3 [Major] chưa đọc ≠ không có gán — Accepted → mốc = có dòng vc_license_state; vCenter chưa có mốc không xét host + test.
## F4 [Major] UNIQUE / Linked Mode làm hỏng vòng sync — Accepted → savepoint, UNIQUE (vc, entity, key), lọc scope = instanceUuid.
## F5 [Major] đối chiếu theo tên — Accepted → chỉ `esx.*`, một con số so `vmw_ent_total` / legacy, mức vCenter.
## F6 [Major] total = 0, gộp used — Accepted → total ≤ 0 không giới hạn; cùng (total, used) = linked, khác = cộng used + ghi chú.
## F7 [Minor] chỗ đụng reclaim + cờ license — Accepted → D-R3-7.
## F8 [Minor] whitelist trường, log — Accepted → D-R3-2.
## Q1–Q4 spike vCenter thật — Deferred (không có vCenter trong môi trường cloud): giả định ghi tài liệu; Q4 VCF 9 → không liệt kê host khi vCenter không trả dòng gán host. Task: tách thuần R3-2.

# CHALLENGES — AG Mất liên lạc (14/12)
Gate 1: PASS WITH CONCERNS.
## F1 [Major] Ransomware `patch` (ô PMP) đổi theo — Accepted: hệ quả chủ ý (D-AG5), ghi tài liệu + mô tả PR, thêm test ô PMP offline còn hạn = ok.
## F2 [Major] offline / orphaned — `offline`: Rejected (Fleet offline = im lặng > vài phút; ngưỡng chung `STALE_DAYS` như Sophos, chủ SP thấy hướng "chỉ xét lần liên lạc cuối"). `orphaned`: Accepted — Kibana `build_status_runtime_field.ts` suy ra từ `audit_unenrolled_reason == 'orphaned'` (agent không còn nối Fleet) → luôn Mất liên lạc kèm ghi chú.
## F3 [Major] ghi chú viết 3 lần / status thô — Accepted: `cell_state` trả `detail.note` từ bảng cố định, giá trị lạ → câu chung; JS / PDF / Excel chỉ in `note`.
## F4 [Minor] ngày VN ba dạng — Accepted: `to_vn_date` hai vế, test biên có ca Sophos datetime.
## F5 [Minor] demo / test / dọn — Accepted: demo thêm degraded + uninstalled, đổi tên test, bỏ `ONLINE`, sửa comment models.py + tài liệu.
Gate 2: PASS WITH CONCERNS, không Blocker.
## G2-F1 [Major] ghi chú không tới bảng VM thiếu agent — Accepted: `gap_lines` dùng `state_text`; ma trận PDF (ô 7 px) không in ghi chú, tài liệu ghi rõ.
## G2-F2 [Minor] bản orphaned thắng bản sống cùng ngày — Accepted: `rank` đặt `status not in LOST` đầu.
## G2-F3 [Minor] `unknown` ghi chú cả cột — Accepted: `unknown` không ghi chú.
## G2-F4 [Minor] test builder phụ thuộc giờ chạy; demo không assert — Accepted: now cố định 01/12 18:00 UTC → "2026-12-02"; test demo.
## G2-F5 [Minor, có sẵn] cờ `stale` khi ghép so theo datetime — Deferred (lệch ≤ 1 ngày, không do thay đổi này).

# CHALLENGES — ICO tự mô tả (10/12)

Gate 1 (plan + `docs/design/ico-architecture-model.md`), kết luận PASS WITH CONCERNS.

## F1 [Major] modules.py liệt kê thành viên bằng tay = danh sách thứ 8
- Quyết định: Accepted → K1 đảo chiều: `modules.py` chỉ ~25 dòng (key, label, domain, feature); mỗi registry có sẵn thêm trường `module` tại chỗ khai (api_catalog.GROUPS, exports, inbox, events.SOURCES, PAGES, job). Test chỉ kiểm key tồn tại.
## F2 [Major] packages= không suy ra bảng / file phẳng
- Quyết định: Accepted → gán bảng theo tiền tố tên bảng, file phẳng theo tiền tố tên file; K1 bắt đầu bằng spike phân bố (Q4): module nền tảng ≤ 25 % route / bảng, vượt thì chia lại trước khi viết test.
## F3 [Major] linkage lặp kpi.py, đo độ phủ nghiệp vụ chứ không đo tận dụng
- Quyết định: Accepted → bỏ job + kind `linkage`. Số mới (độ bất đồng giữa đường ghép, % dòng bảng trạng thái ghép được CI) thêm vào `kpi.compute` sau spike K3a. Định nghĩa "tận dụng" chờ chủ SP (Q3).
## F4 [Major] K3 cần bộ so hai matcher, K2 không cung cấp
- Quyết định: Accepted → thứ tự mới K0 → K1 → K3a (spike so `protected_by` với `vm_client_keys`, in danh sách VM lệch, chạy demo + production) → quyết K3. Hợp đồng `Column.info` (K2a cũ) hoãn.
## F5 [Major] usage theo page không làm được với perf_buckets
- Quyết định: Accepted → chỉ hứa usage theo route / module, ghi rõ cửa sổ 30 ngày và nhãn "theo mùa" cho route định kỳ (ISO, tổng kết năm, rà soát). Bộ đếm theo page (bảng additive) chờ chủ SP.
## F6 [Major] findings tự động phần lớn là khai tay
- Quyết định: Accepted → mỗi finding nhãn `measured` / `declared`; tool chỉ trả loại đo được (lệch bản kê, bảng 0 dòng, route 0 lượt trong cửa sổ, import chéo, job chưa chạy). Phần khai tay ở tài liệu.
## F7 [Major] test hợp đồng theo tên cột nhiễu
- Quyết định: Deferred cùng K2a; làm spike đếm báo nhầm trước khi giao.
## F8 [Minor] bước leader lỗi cắt vòng
- Quyết định: Accepted → bước mới nào ở leader cũng bọc try/except như `tls`, đặt cuối vòng.
## F9 [Minor] count(*) 171 bảng
- Quyết định: Accepted → PostgreSQL `pg_class.reltuples`, SQLite đếm; bỏ "lần ghi gần nhất".
## F10 [Minor] rò qua tool kiến trúc
- Quyết định: Accepted → công tắc `archTools` mặc định tắt, admin; audit_log / ai_runs chỉ gộp theo module / route; cài đặt chỉ trả tiền tố + số khoá; test output demo không chứa email / IP / tên CI.
## F11 [Minor] ast trên pod, 28 tool
- Quyết định: Accepted → `python -m app.archmap` sinh `docs/design/ico-archmap.json` (commit, test chặn lệch như api_client.js); MCP chỉ 3 tool: `ico_arch_overview`, `ico_arch_usage`, `ico_arch_findings` + prompt.
## F12 [Minor] FAMILIES / JOBS của MCP lỗi thời
- Quyết định: Accepted → K0 sửa ngay, độc lập: `FAMILIES` lấy từ `source_status.FAMILIES`, `JOBS` bỏ whitelist cố định.

Gate 1 lớp UX (§2.4, U1–U5), kết luận PASS WITH CONCERNS.

## F13 [Major] Cổng "điểm tree test tăng" tự thoả mãn
- Quyết định: Accepted → U3 chia tập thiết kế / tập giữ lại (holdout); U5 chấm chỉ trên holdout, ≥ 5 lần chạy mỗi việc, phải tăng vượt dao động.
## F14 [Major] Không hiệu chỉnh AI với người thật
- Quyết định: Accepted → script U3 có chế độ người làm; chủ SP + 2–3 người dùng làm trước U5; chỉ tin AI ở nhóm việc đồng thuận cao. Tín hiệu hành vi đối chiếu = tỷ lệ đến qua Ctrl+K + chuỗi đi lạc, không dùng lượt mở thô.
## F15 [Major] Cây AI thấy khác cây người thấy
- Quyết định: Accepted → tree test lộ từng tầng (miền → mục → tab), chỉ nhãn, lọc theo quyền từng vai. Bỏ vai Owner (cổng Owner riêng, không dùng MENU) → 3 vai.
## F16 [Major] Chốt schema nguồn đến trước khi merge
- Quyết định: Accepted (biến thể) → K1c chưa lên main nên thay `page_view` bằng một bảng `page_flow(day, from_page, to_page, via, views)` UNIQUE 4 cột; lượt mở trang = tổng theo `to_page`. Một POST mỗi lần đổi trang → task K1d.
## F17 [Major] Nguồn đến dễ sai nghĩa
- Quyết định: Accepted → `via` truyền tường minh từ nơi gọi: rail, subnav, tab, search (chỉ kết quả trang / thao tác), link, history, direct; backend whitelist from / to / via; test mỗi nguồn một ca.
## F18 [Major] Thắng nhanh thật của Ctrl+K là bỏ dấu + khớp từng từ
- Quyết định: Accepted, đã làm (Opus) → `ui.js::uiFold` / `uiMatchWords` dùng chung (spend bỏ `spFold`), palette tìm trang / thao tác không dấu, mọi từ. `kw` chỉ thêm sau khi có dữ liệu; tree test không thấy `kw`. Ghi ngày phát hành làm mốc.
## F19 [Major] Bộ việc thiên lệch nếu viết từ desc
- Quyết định: Accepted → việc lấy từ lời người dùng (chủ SP + câu hỏi thật), test cấm trùng từ nhãn menu, `targets` là tập trang, người gán đích khác người viết; việc không có trang → finding "tính năng không có địa chỉ".
## F20 [Minor] Rò / phình page_flow
- Quyết định: Accepted → MCP chỉ trả tổng cửa sổ ≥ 7 ngày, ẩn ô n < 5; sau công tắc `archTools` + admin.
## F21 [Minor] Liên kết tĩnh thiếu một nửa
- Quyết định: Accepted → liên kết tĩnh nhãn `declared`, liên kết thật lấy từ `page_flow`; trang ngoài MENU `clicks: null`.
## Q7 Chi phí học lại
- Quyết định (Opus): mỗi đợt dời ≤ 5 mục, giữ `PATH_ALIASES`, so tỷ lệ đến qua Ctrl+K trước / sau 30 ngày.

Gate 2 K1c (PASS WITH CONCERNS): F1 POST xoá cache SWR, F2 trang đầu phiên không đếm [Major]; F3 purge 2 lần, F4 whitelist hỏng im lặng, F5 scan/purge lệch 1 ngày PG, F6 trang ẩn đếm thành home [Minor].
- Quyết định: Accepted tất cả → gộp vào K1d.

---
## Gate 1 N0 (10/12) — PASS WITH CONCERNS
- N0-F1 [Blocker] luật “25 + nbpem STOPPED” sai nghiệp vụ → Accepted: bỏ đọc dịch vụ khỏi N0a (N0-D4), luật đòi khớp phạm vi + thời gian (N0-D2).
- N0-F2 [Major] bằng chứng hiện tại vs job quá khứ → Accepted: snapshot gần endTime, `measuredAt`, 3 bậc tin cậy, id fnv (N0-D2).
- N0-F3 [Major] mức nền / leaf job / nguồn số thứ hai → Accepted (N0-D2).
- N0-F4 [Major] SVG trên schema chưa mẫu → Accepted: lưới theo dữ liệu, 404/403 (N0-D8), N0b.
- N0-F5 [Major] tách PR → Accepted: N0a / N0b.
- N0-F6 [Major] /config/hosts chưa xác minh, tải → Accepted: hoãn dịch vụ host; trần byte `_read` (N0-D4, D5).
- N0-F7 [Major] try-log vào AI / HTML → Accepted (N0-D5, D6).
- N0-F8 [Minor] disk-volumes thừa → Accepted (N0-D3).
- N0-F9 [Minor] hạn token Flex → Accepted (N0-D1).
- N0-F10 [Minor] whitelist GET Flex → Accepted (N0-D1).
- N0-F11 [Minor] IP + tên “Chẩn đoán” → Accepted (N0-D2, D7).

## Gate 2 N0a-1 (10/12) — PASS WITH CONCERNS → N0a-1b
- G2-F1 [Major] bỏ theo job nên đọc dần mọi job lỗi → Accepted: cụm đã có log trong 24 giờ thì bỏ cả cụm.
- G2-F2 [Major] trùng tryNo / chuỗi dài / lô hỏng lặp / log lộ tham số → Accepted: enumerate, cắt 255, savepoint mỗi job, log không exc_info / không tham số.
- G2-F3 [Major] phong bì `data` dict → Accepted: bọc list; marker chỉ khi list rỗng thật.
- G2-F4 [Minor] giữ source_lock lâu → Accepted: dừng sau 2 lỗi mạng liên tiếp + ngân sách 120 s.
- G2-F5 [Minor] job cha ở biên + quét end_time → Accepted: tập cha 48 giờ, chặn start_time ≥ now − 8 ngày, một truy vấn.
- G2-F6 [Minor] cắt 8 KB bỏ ERROR đầu → Accepted: bỏ INFO trước.
- Q1 banner 403 thường trực → giữ (như warning policy / pool), ghi quyền RBAC vào docs ở N0a-3.
- Q2 404 job đầu → Accepted: chỉ kết luận "không hỗ trợ" khi 2 job đầu cùng 403/404.

## Gate 2 N0a milestone (11/12) — PASS WITH CONCERNS → N0a-6
- M-F1 [Major] che tên policy / SU / media server lan sang mọi task → Accepted: bỏ khỏi `_source_names`, chỉ nạp cho `backup_diagnose` (tên bổ sung của masker).
- M-F2 [Major] lỗi kéo dài thành "rải rác" sau ~8 ngày → Accepted: cụm ≥ MIN_JOBS không vượt nền = chẩn đoán loại "kéo dài" (vẫn tra bằng chứng), test 9 ngày.
- M-F3 [Major] lọc owner trên mẫu 50 → Accepted: tập client owner truyền vào `diagnose()`, xét trên toàn cụm; headline / totals ghi rõ phạm vi.
- M-F4 [Major] "job cuối thắng" che lỗi thật → Accepted: retry chỉ khi job OK bắt đầu sau khi job lỗi kết thúc và trong 4 giờ.
- M-F5 [Minor] confidence lấy cả bằng chứng không dẫn tới cause; HWM mặc định 95 ≠ 98 → Accepted.
- M-F6 [Minor] demo volume DOWN làm pool crit thường trực → Accepted: bỏ volume DOWN của staging; burst kẹp sau 00:00 giờ VN. HWM 40 của staging giữ (chủ ý: pool đầy trong demo).
- M-F7 [Minor] tên volume chưa che → Accepted: thêm vào tên bổ sung của `backup_diagnose`.
- M-F8 [Minor] slack cứng 2 giờ → Accepted: 2 × chu kỳ poll; cache job / O(n²) burst / try-log 14 vs 30 ngày → Deferred (đo khi có dữ liệu thật).
- Q1 storage_unit rỗng với 2074/213/800, Q2 403 storage-units → Đóng (chủ SP 11/12/2026): job lỗi 2074 / 213 / 800 có ghi storage unit; tài khoản NBU đọc được storage-units. Giữ thiết kế phạm vi = storageUnit.

## Gate 1 N0b (Flex Appliance, 11/12)
- NB-F1 [Blocker] bằng chứng phần cứng / job bị ảnh hưởng = tương quan giả → Accepted (N0b-2c): chỉ gắn khi loại linh kiện khớp nhóm lỗi (Disk / Enclosure / RAID / Controller ↔ storage · media; Network / NIC / FC ↔ network; PSU / Fan / Temperature chỉ khi node không phản hồi); `matched` chỉ khi `state_since` trong ± slack quanh lúc cụm khởi phát, còn lại `current_only`, không nâng `cause` / độ tin cậy (M-F5); media server lấy từ `mediaServer` của job trong cụm; nhãn "job lỗi cùng thời gian" + so mức nền trước khi lỗi mở; test ca âm PSU hỏng 20 ngày + spike hôm nay.
- NB-F2 [Major] quy đổi State đoán → Accepted: mỗi node gọi 2 lần (không `include` = tập lỗi theo hãng; `include=all` = lưới); trong tập lỗi: Failed/Critical/Offline → crit, còn lại → bad; ngoài tập lỗi → ok, hiện nguyên văn State; so không phân biệt hoa thường.
- NB-F3 [Major] timeline qua events → Accepted: Inbox một mục / node (như OME), `flex_component.state_since` giữ qua các lần thay; giới hạn: lỗi đã hết không còn dấu mức linh kiện (ghi docs).
- NB-F4 [Major] cache / lỗi node → Accepted: thay theo node (node mất khỏi `/v1/nodes` mới xoá), lưu `last_cached` / `last_responded` + lỗi theo node; cũ > 2 giờ → node THEO DÕI "dữ liệu phần cứng cũ"; `measuredAt` = `last_cached`.
- NB-F5 [Major] xu hướng capacity → Accepted: `metrics.record` capacity Flex mỗi lượt; dự báo đầy dùng helper dự báo sẵn có (N0b-2a xác minh); khoá ghép pool ↔ instance xác minh trước khi viết service.
- NB-F6 [Minor] → Accepted: `events.SOURCE_FEATURE` flex→backup, `monthly.ITEM_SOURCES`, nhãn `owners/profile`; điểm sức khoẻ + enum MCP → Deferred.
- NB-F7 [Minor] → Accepted: node fullmatch `[A-Za-z0-9._-]+`, whitelist khoá + giá trị params, `proxy=False`, token không phải JWT → `tokenExpiresAt=None`.
- NB-F8 [Minor] → Accepted: bỏ `health/services`; `props_json` đăng ký stored_text, escape; AI không gửi `properties`, tăng `PROMPT_VERSIONS`.
- NB-F9 [Minor] → Accepted: tách 1a / 1b / 1c / 2a / 2b / 2c.
- Q1 phiên bản + mẫu JSON → đã xin chủ SP (không chặn 1a). Q2 → ghép mọi hostname instance của node với `mediaServer` theo `short_name` (A3: chấp nhận, ghi docs). Q3 → 403 trên `health/hardware` = `hardware=None` + cảnh báo nguồn, nodes / storage vẫn dùng. A4 → mục token hạn là loại quản trị, không thành sự cố.

## Gate 2 N0b-1a (11/12)
- G2-F1 [Major] dòng lỗi không khớp khoá `include=all` bị nuốt; `all_doc` rỗng xoá linh kiện → Accepted (N0b-1b §0): dòng lỗi lẻ thành dòng riêng bad / crit; tài liệu không có khoá enclosure nào → không đọc được, giữ dữ liệu cũ.
- G2-F2 [Major] 0 node xoá sạch → Accepted: nguồn thật 0 node = FlexError, giữ dữ liệu cũ (như Zabbix).
- G2-F3 [Major] cột String(64) < cắt 255 → Accepted: parser cắt theo `Column.type.length`, test chuỗi 300 ký tự.
- G2-F4 [Major] 403 / 404 có errorCode bị coi là "đang thu thập" → Accepted: xét 403 / 404 trước; errorCode chỉ khi 2xx / ≥ 500.
- G2-F5 [Minor] storage lỗi làm hỏng cả nguồn → Accepted: storage=None + note, không ghi đè storage_json cũ.
- G2-F6 [Minor] node `.` / `..` → Accepted: từ chối tên toàn dấu chấm / chứa `..`.
- A1 host chứa `/` `@` → 1b kiểm host ở sources.py; A2 bỏ NUL trong `_s`; A3 `_ts` nhận mili giây (> 1e12 → /1000). Q1 (403 body, khoá giữa 2 chế độ) → chờ mẫu thật khi appliance hết kẹt.

## Gate 2 N0b-1b/1c (11/12) — BLOCK
- G3-F1 [Blocker] sync nguồn NetBackup UI → 500 (`cfg.kind`) + G3-F2 [Blocker] chặn UI thay nguồn env NBU cùng mã + G3-F3 [Major] họ `backup` chung làm lệch đối soát / ITSM → Accepted (N0b-1d): Flex có họ trạng thái riêng `flex` ("Flex Appliance"); bỏ nhánh `cfg.kind == "flex"` trong họ backup và bỏ kiểm mã chéo NBU / Flex (do Opus thêm ở 45f3d09); test sync NBU qua route.
- G3-F4 [Major] credential_expires tự điền không đổi khi đổi token, env không được nhắc → Accepted: collector KHÔNG ghi DataSource nữa; `credential_items` thêm mục từ `FlexSourceState.token_expires_at` (phủ cả env), mục quản trị như cũ.
- G3-F5 [Major] warn thoáng qua flap → Accepted: `n.error` không còn là lý do riêng (chỉ thêm vào mô tả khi đã có lý do khác); ngưỡng cũ giữ 2 giờ, xét lại khi có số chu kỳ cache thật (Q1).
- G3-F6 [Minor] nút Xem appliance → trang 2a cùng PR (không sửa).
- G3-F7 [Minor] env flex → Accepted: `import_env` bỏ qua flex + nút không hiện cho flex; `env_flex` qua `validate_host`, thêm `FLEX_i_CA_CERT`; `.env.example` dời khối FLEX sau khối NETBACKUP.
- G3-F8 [Minor] "None" trong mô tả → Accepted: `state or status or "lỗi"`.
- Q2 `last-failed` = lần thử lỗi gần nhất? → kiểm trên production (so hai lần đọc); tới lúc đó giữ luật 7 ngày, chữ "từ" đổi thành "lần lỗi gần nhất" nếu đúng là lần thử.

## Gate 2 milestone N0b (2a + 1d + 2b + 2c) — PASS WITH CONCERNS
- G4-F1 [Major] `state_since` = now khi node / nguồn mới hoặc node quay lại → ổ hỏng cũ thành `matched` → Accepted (N0b-1e): linh kiện chưa có dòng cũ mà đã không ok → `state_since=None`; đổi giữa các mức không ok giữ `state_since`.
- G4-F2 [Major] FLEX_TYPES khớp chuỗi con → Accepted (N0b-1e): tách token, loại trừ fan / power / psu / temperature / thermal trước; thêm fibre / fibrechannel / hba / adapter.
- G4-F3 [Major] "Node không phản hồi" = lỗi đọc của ICO, chập chờn → Accepted: bỏ khỏi bằng chứng; `hwError` chỉ khi `since ≤ lastAt` của cụm.
- G4-F4 [Major] mức nền 0 giả + nạp job không chặn → Accepted: nền = 14 ngày trước `start` (cửa sổ ≤ 21 ngày); thiếu lịch sử → `baselinePerDay=None`, giao diện "chưa đủ lịch sử".
- G4-F5 [Minor] trang ↔ Inbox lệch → Accepted một phần: `n.error` một mình không thành vấn đề trên trang; dùng chung `STALE_HOURS` / `HW_OLD_DAYS`. "Instance không ONLINE" vào Inbox → Deferred.
- G4-F6 [Minor] "None" → Accepted: một helper `state or status or "lỗi"`.
- G4-F7 [Minor] → Accepted: bỏ linh kiện `since > lastAt + slack`; `matched` có `measuredAt = since`; cụm `persistent` luôn `current_only`.
- G4-F8 [Minor] `issue()` dựng cả nguồn → Deferred (một appliance, chi phí nhỏ); thêm "theo node" vào câu giới hạn.
- G4-F9 [Minor] → Accepted: không dự báo đầy khi đã `crit`; mức tính trên % đã làm tròn 1 chữ số.
- Q1 (từ vựng `type` thật), A1 (`mediaServer` ↔ hostname instance) → chờ mẫu `health/hardware` thật của người dùng.
