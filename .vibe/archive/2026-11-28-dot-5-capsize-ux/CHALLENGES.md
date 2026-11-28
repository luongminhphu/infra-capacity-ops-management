# Gate 1 — báo cáo review 28/11 (vòng 1)
## C-01 [Major] B1 trích sai dòng → Accepted: sửa báo cáo, chỉ `collect()`; brief sẽ cấm đổi `_compute` + test hai lần gọi liên tiếp.
## C-02 [Major] Đ1 quá to, rủi ro sai → Accepted: tách Đ1a (lỗi, Gate 2 cho B1 / B3) / Đ1b (link); O5 xuống nợ kỹ thuật; O3 kiểm backend; L6 / L9 đi cùng URL của O1 ở Đ2.
## C-03 [Major] P6 không đáng → Accepted: bỏ.
## C-04 [Major] F1 thiếu dữ liệu nền → Accepted: M, Cao, chỉ Inbox đợt đầu.
## C-05 [Major] L1 CI retired → Accepted: chỉ chuyển khi CI active.
## C-06 [Major] Rủi ro nhạy cảm bị đánh thấp (F4, F6, F7, P5, P8, L8, Proxmox) → Accepted: ghi vào bảng đợt.
## C-07 [Minor] B2 phóng đại → Accepted: ghi "lỗi tiềm ẩn", xếp sau.
## C-08 [Major] P2 phụ thuộc now → Accepted: khoá + TTL, chỉ làm nếu đo thấy chậm.
## C-09 [Major] Đ3 chưa đo → Accepted: spike đo trước.
## C-10 [Minor] Thiếu phụ thuộc, F12 → Accepted: thêm cột phụ thuộc; F12 chỉ báo cáo tháng.
## Q1 địa chỉ chuẩn → Opus quyết: CI id; `/api/ci/{id}` trả `entity`. Q2 cluster theo vCenter (cmdb vc_key) → Đ2. Q3 ack / assign mồ côi do B1 → kiểm trong Đ1a.
# Gate 2 Đ1a
## C-12 [Major] collect() đọc lại _cache có thể None khi invalidate() chen → Accepted, Opus sửa: trả _capped(_grouped(items)) từ giá trị _compute.
## C-13 [Minor] enTimeline .catch bắt lỗi vẽ + vẽ vào thẻ đã đổi → Accepted, Opus sửa: .then(render, fail) + mount.dataset.enCi.
## C-14 [Minor] maybe_read_vcsa hợp đồng commit → docstring cập nhật. Test nhánh hàng cũ / TLS test xoá bảng → Deferred (full suite pass).
## C-15 [Minor] palette lỗi mạng khi có kết quả cục bộ → Deferred. Q1 khoá grp| đổi khi nhóm đổi → Deferred (hành vi sẵn có).
# Gate 2 Đ1b
## C-16 [Major] /api/incidents/assignees là danh bạ (UPN = email) → Accepted (b): `/api/incidents/{iid}/assignees`, 404 khi caller không thấy sự cố (`_hidden_sources`), chỉ người thấy được nguồn đó; act(assign) kiểm người nhận thấy được sự cố.
## C-17 [Major] uiReplaceHash sau await ghi đè URL khi đã rời trang → Accepted: so hash đầu hàm sau mỗi await.
## C-18..C-21 [Minor] assignee cũ bị xoá khi submit; act tải 500 user + chép truy vấn Inbox; VM đã loại link 404; _ome_block lặp + type hint → Accepted hết.
## C-16 ghi chú: ẩn nguồn chỉ theo công tắc tính năng toàn cục → danh sách người nhận = mọi user full-scope (giống Inbox). Chấp nhận (app nội bộ); lọc theo vai trò từng người → Deferred.
# Gate 1 Đ2
## C-22 [Major] T-08 cổng quyền tìm kiếm mơ hồ → Accepted: bảng hàm visibility cố định trong brief + test tham số hoá; D-Đ2a không áp OwnerScope.
## C-23 [Major] Trần 60 + LIKE mỗi phím → Accepted: loại theo mẫu so đúng / tiền tố, trần theo loại, test mã Opex vẫn ra.
## C-24 [Major] Inbox nhóm không có ci, resolver đoán tên, quét bảng mỗi request → Accepted: resolve trong collect() trước _grouped, không đoán khi trùng tên, link type=ci.
## C-25 [Major] osOpen dính list, link vào cổng Owner → Accepted: GET /{id}, uiSystemLink chữ thường cho owner, không thêm link vào email.
## C-26 [Major] T-09 quá to, phụ thuộc ngược → Accepted: tách URL (T-06 trước), O2 riêng (T-10), O1-pref Deferred.
## C-27 [Minor] cluster thẻ riêng → Accepted: resolver → thẻ CI sẵn có.
## C-28 [Minor] systemId chạm showback → Accepted: chỉ thêm field; sửa showback/service.py thì Gate 2.
# Gate 2 Đ2
## C-29 [Major] _attach_ci không bọc lỗi trên đường cảnh báo → Accepted T-11.
## C-30 [Major] _like thay `_` bằng dấu cách → Accepted T-11 (escape + like(escape=), gộp bản sao cmdb/query.py).
## C-31 [Minor] tra CI 2 lần → Accepted T-11. Hai resolver lệch (CiResolver đoán) → Deferred.
## C-32 [Minor] trần mềm âm / cắt lệch → Accepted T-11 (bỏ trần tổng, giữ trần theo loại).
## C-33 [Minor] CFG- không single-flight → Deferred.
## C-34 [Minor] mã đối soát không open → trang rỗng → Accepted T-11 (thêm state=).
## C-35 [Minor] owners deep link mở lại hộp thoại mỗi render → Accepted T-11 (chỉ mở khi id đổi so với hộp thoại đang mở).
## Q1 sự cố xcheck spend thấy bởi mọi user → Deferred (hành vi sẵn có), báo người dùng.
# Gate 1 Đ4
## C-36 [Major] stats() không có cận trên → Accepted T-12: `until=` (mặc định hành vi cũ) + test.
## C-37 [Major] Builder theo tháng không khớp kỳ ISO → Accepted: builder nhận (start, end, label, osc); ISO chỉ phần sự cố.
## C-38 [Major] Danh sách sự cố / thay đổi theo khoảng → Accepted: since/until cho list_incidents; changes.between dùng chung (a832 dùng luôn); PDF tóm tắt + 200 dòng, Excel đủ có trần.
## C-39 [Major] KPI không lọc owner → Accepted (a): bỏ phần KPI khỏi báo cáo này (KPI Deferred) → cũng loại reclaimSaving (Q2) và hết tính trùng (C-41).
## C-40 [Minor] sla._load không lọc nguồn ẩn → Deferred (sẵn có). Escape qua pdf_kit / esc.
## C-41 [Minor] tính trùng → giải bởi C-39 + sla.report(related=).
## C-42 [Major] T-13 PUT cũ xoá holidays; vòng lặp ngày lễ → Accepted T-13 (chỉ đổi khi có khoá, chặn cuối tháng, validate fromisoformat, ≤ 60, csv_column).
## C-43 [Major] T-14 sdp_url cần source; chữ-số → link hỏng → Accepted T-14 (link khi ITSM_BASE_URL hoặc đúng một nguồn SDP; chỉ số mới có link; backend trả ticketUrl; merge giữ ticket_ref; base tính một lần).
## Q1 tháng mặc định = tháng trước, parse_month. Q3 báo cáo riêng "Sự cố & SLA tháng", test byMonth khớp monthly.build.
# Gate 2 Đ4
## C-44 [Major] Danh sách sự cố không có IP VM; cột Excel sai nhãn → Accepted T-15.
## C-45..C-49 [Minor] holidays dạng list bị xoá; #id định dạng vi-VN; MTTA tháng cuối kỳ / 0 → "—"; tháng tương lai 422 + "Còn N" sai khi chạm trần; thiếu test escape → Accepted T-15.
# Gate 2 Đ3
## C-50 [Major] _ack_many INSERT ngoài try → 500 khi double click → Accepted, Opus sửa + test race.
## C-51 [Major] bản cũ Inbox không giới hạn tuổi → Accepted, Opus sửa (chỉ khi < SHARED_SECONDS) + test.
## C-52 [Minor] _pg_try_build_lock lỗi abort transaction → SAVEPOINT. C-53 history lock rò + scopes trùng → finally + dedupe. C-54 sleep(0) khi vòng dài → sàn min(60, interval). Đã sửa.
## Deferred: changes.listing 1.000 dòng / 421 KB (x10 vẫn ~3,3 s); nhánh PostgreSQL của khoá build chưa chạy thật; since / nhãn vCenter trong cache history lệch tới lần đồng bộ sau.
# Gate 1 F1 (runway)
## C-55 [Blocker] key trend_growth ≠ tên cluster khi nhiều vCenter → Accepted: lặp history["groups"] (key vc::name), growth + pct từ cùng chuỗi, hint ci có vc; test 2 vCenter trùng tên.
## C-56 [Blocker] mốc 30 / 90 ngày trùng item capacity → Opus quyết: bad ≤ 90 ngày (lead 3 tháng), warn ≤ 180; mốc 100 %; bỏ cluster có peak ≥ PUSH_LEVEL_PCT (đã có item capacity + Discord).
## C-57 [Major] growth 2 điểm nhiễu, capacity đổi → Accepted: growth trên chuỗi cpuPct / ramPct; ≥ 60 ngày; alert_key không gồm mức; include_import=False.
## C-58 [Major] get_resource_history mỗi lần dựng → Accepted: memo theo max(SnapshotRun.id) ok.
## C-59 [Minor] feature="planning", thứ tự SOURCE_LABELS sau capacity, không sửa ask_ico → Accepted.
## Nợ: plan_cluster (planning.py:195) tra trend theo tên → rơi về xu hướng tổng khi nhiều vCenter (sẵn có) → Deferred.
# Gate 2 F1
## C-60 [Major] ngoại suy lũy thừa cho cluster thấp đang nạp tải → Opus sửa: sàn RUNWAY_MIN_PCT 60 % + test.
## C-61 [Major] chuỗi đã ngừng vẫn báo → Opus sửa: điểm cuối ≤ 3 ngày, ngày dự kiến tính từ điểm cuối + test.
## C-62 [Minor] memo khoá thêm ngưỡng overcommit → sửa. Còn lại (span theo chiều, test không mock, nhấp nháy mức) → Deferred.
# Gate 1 F4
## C-63 [Major] Trùng Rule.channels (Cài đặt → Cảnh báo đã chọn kênh theo nguồn); AND hai bộ lọc → mất cảnh báo im lặng → Opus chọn (a): KHÔNG thêm cột. Form kênh hiển thị "nguồn gửi tới kênh này" (đọc từ quy tắc) + liên kết sang Cài đặt → Cảnh báo. Hết rủi ro schema / rollout (C-66 bỏ).
## C-64 [Major] resolve / C-65 flap → không áp lọc mới (không còn lọc mới). Lỗi sẵn có: notify_flapping gọi validate_discord_url cho mọi kênh → kênh không phải Discord làm flap_alerted kẹt → Accepted sửa một dòng (chỉ kind == discord) + test.
## C-67 [Major] API nguồn cho form → endpoint `GET /api/spend/admin/channels/options`? Không cần nữa: tóm tắt nguồn trả kèm danh sách kênh (đọc alert_rules.rules(db)).
# Gate 1 F3 (X06)
## C-68 [Blocker] vm_reconfigured không có vCPU/RAM trong detail; Q1 configSpec có thể là full spec → Opus quyết: CẮT nhánh resize khỏi T-21 (Deferred, cần kiểm vCenter thật).
## C-69 [Blocker] engine không tạm dừng khi chưa có SDP; nạp lùi → Accepted: chưa cấu hình itsm → []; còn nguồn chưa backfill_done → None; nạp cờ vào Ctx.
## C-70 [Major] vm_created thiếu clone / deploy / register; vCLS / user rỗng báo giả → Accepted: thêm VmClonedEvent / VmDeployedEvent / VmRegisteredEvent → vm_created ở vcenter/events.py (chỉ đọc thuộc tính event, thêm vào bộ lọc QueryEvents) + demo; bỏ user rỗng và tên vCLS-. Rủi ro Cao → Gate 2.
## C-71 [Major] mã finding theo (CI, loại) → subject gồm ngày sự kiện mới nhất.
## C-72 [Major] tiêu đề lấy ChangeLog.object_name; bằng chứng "không có phiếu đã ghép"; docs ghi phiếu lập bù không khớp.
## C-73 [Minor] IP cạnh tên VM (rule 9), SOURCE_NAMES thêm itsm, truy vấn chọn cột + lọc SQL.
# Gate 2 F3
## C-74 [Major] cờ backfill đọc cả nguồn đã gỡ → lọc theo configured["itsm"]. C-75 [Major] _load_itsm chưa có test DB → thêm.
## C-76..C-79 [Minor] tiêu đề VM xoá + ngày VN; kẹp days ≤ 90; appeared bỏ VmRegisteredEvent; CLAUDE.md dòng Đối soát thêm X06 → Accepted.
## Q2 tài khoản dịch vụ tạo / xoá VM → giữ là finding (ghi docs, dùng Bỏ qua). Q3 finding tự đóng sau `days` → chủ ý (ghi docs). Q1 / A1 kiểm vCenter thật → Deferred.
# Gate 1 F5 (bản tin tuần)
## C-80 [Major] rò Chi phí / mục theo quyền → Opus quyết: email CHỈ số đếm theo nguồn (ITEM_SOURCES + runway, bỏ mục có role / feature tắt) + tên cluster của runway + link; KHÔNG in tiêu đề mục (hết rò, hết vấn đề quy tắc 9) — Q1.
## C-81 [Major] số theo tuần → stats(since=) + đếm resolved trong khoảng (events/service, _hidden_sources) + count_by_kind; không gọi events.report.build.
## C-82 [Major] tick mỗi vòng dựng lại → kiểm rẻ trước; chạy thử chỉ xếp preview, không dựng nội dung; test _compute không gọi lần 2.
## C-83 [Major] công tắc chung tháng → (b) cột weekly_enabled + weekly_dry_run (DEFAULT TRUE), chỉ đổi khi có khoá; độc lập `enabled` của tháng.
## C-84..C-86 [Minor] bảng mới weekly_digest_notice + tách vòng claim-gửi dùng chung với tháng; %G-W%V, today_vn, tuần nghỉ trọn → bỏ qua; preview JSON + iframe sandbox; link chỉ PUBLIC_URL; try riêng trong scheduler; config_out trả notice tuần.
# Gate 2 F5
## C-87 [Major] preview của người nhận đã gỡ thành mail thật (cả tháng) → Accepted T-22b: chỉ chuyển / gửi dòng có recipient trong danh sách hiện tại, sửa ở hàm dùng chung + test.
## C-88 [Major] weekly phụ thuộc enabled của tháng → Accepted: bỏ phụ thuộc + docs + test.
## C-89..C-92 [Minor] job_runs nhiễu khi dry; errors in tên thô → nhãn, lọc; text/plain đủ; server_default → Accepted.
## Q1 gửi trễ trong tuần khi bật giữa tuần → chấp nhận (ghi docs). Q2 MTTR tính đến lúc gửi → chấp nhận (ghi "tại thời điểm gửi").
# Gate 1 F7 (MCP hạ tầng)
## C-93 [Blocker] mask_infra không che email / cụm / FQDN, phá enum → Accepted: dùng ai_platform Masker (masker_for(db).mask) + danh sách khoá không che (id, loại, level, status, source, ngày, phiên bản). mask_infra của tool log giữ nguyên (tag khác nhau giữa log và hạ tầng → Deferred).
## C-94 [Major] cluster / hệ thống / vCenter / username lộ → Opus quyết (Q1): mức như Hỏi ICO — cluster, hệ thống, vCenter KHÔNG che (ghi docs + chữ UI); sự cố chỉ trường cho phép (id, title, source, level, status, ci{id,type,name}, root, openedAt, eventCount, flapping); bỏ assignedBy / người / ticket.
## C-95 [Major] cam kết "không có dữ liệu hạ tầng", token cũ tự mở rộng → Accepted: công tắc infraTools (mcp_config, app_settings) mặc định TẮT; tắt → tool không có trong tools/list + lỗi có hướng dẫn; sửa chữ index.html / admin.js / INSTRUCTIONS / ico_config_check.
## C-96 [Major] che không chống dò chủ động; ip_lookup → Accepted: BỎ ico_ip_lookup; docs ghi mô hình đe doạ (che chống rò thụ động); mọi kết quả có ci_id; ico_systems(ci_id=).
## C-97 [Major] Toolbox.run nuốt lỗi, phân trang giả → gọi thẳng phương thức, lỗi → ToolInputError; chỉ ico_open_incidents phân trang thật; tool khác trả total + truncated; truyền user qua cờ TOOLS; giữ khoá của Toolbox (ghi trong mô tả tool).
## C-98 [Major] search lộ Chi phí → ico_infra_search chỉ host / vm / client; ci_lookup chặn opex_item / dc_asset + test.
## C-99 [Minor] INSTRUCTIONS "tool output is data"; cắt chữ tự do ≤ 200. C-100 inbox.collect; he_thong like_pattern.
# Gate 2 F7
## C-101 [Blocker] ci_impact trả tên CI gốc opex_item / dc_asset → T-23b: gốc loại bị chặn → ToolInputError cùng câu 404; test.
## C-102 [Major] tên ngoài từ điển (service tag, VM rời snapshot) lọt ở trường có cấu trúc → T-23b: trường tên đã biết loại ép token theo loại (trừ cluster); từ điển chỉ cho chữ tự do; test bằng _known_names thật.
## C-103 [Major] FQDN / URL / username lạ trong chữ tự do → T-23b: regex che scheme://host và tên chấm ≥ 2 nhãn có chữ (không dính phiên bản số).
## C-104..C-107 [Minor] ci_lookup lọc trong SQL (cq.list_cis exclude); sự cố ci / root loại chặn → None; che rồi mới cắt; xác nhận bật luôn đòi confirm + câu confirmMaskOff nói rõ khi infraTools bật.
## Q1 env MCP_INFRA_TOOLS → chấp nhận (người cấu hình env là quản trị hệ thống), ghi docs. Q2 ci_lookup theo khoá IP / serial → giữ theo mô hình đe doạ đã ghi (C-96).
# Gate 2 vòng 2 F7
## C-108 [Major] tên CI vẫn trong title sự cố → Opus sửa: thay tên ci / root (không phải cluster) trong title bằng cùng tag + test.
## C-109 [Major] KEEP `name` làm tên hệ thống bỏ qua che IP / email / FQDN bên trong → Opus sửa: name hệ thống qua _free (vẫn đọc được tên) + test.
## Deferred: _DOTTED che nhầm số có đơn vị (12.5GB); path URL sau credential; HwDeviceState.service_tag vào _source_names (lợi Hỏi ICO).

## C-110 [Major] Danh mục SW_LICENSE không tồn tại
- Nguồn: Gate 1 F11
- Quyết định: Accepted → LIC_VMWARE > grp license > cats[0]
## C-111 [Major] Gộp VMware (thuê bao) + Windows vào một dòng Capex
- Nguồn: Gate 1 F11
- Quyết định: Accepted một phần — giữ 1 dòng Capex (đúng cách hầu hết đơn vị mua gói nhiều năm lúc thêm host); detail + docs ghi rõ thuê bao năm sau cần Opex gia hạn và chưa trừ quyền đang dư. Tách Opex / Capex: Deferred.
## C-112 [Major] refresh(only="capacity") bỏ qua license
- Nguồn: Gate 1 F11
- Quyết định: Accepted → only nhận tập nguồn, gọi một lần.

## C-113 [Major] Quy hoạch / Mô phỏng vẫn gom theo tên
- Nguồn: Gate 1 Capacity + Sizing
- Quyết định: Accepted → T-28 gồm planning.build_plan, whatif.js, executive.js; làm sau khi F11 merge (planning.py).
## C-114 [Minor→Major] vcenterKey None và thứ tự sắp khác nhau Python / JS
- Quyết định: Accepted → chuẩn hoá "" và sắp tường minh trong T-28.
## C-115 [Major] Đổi alertKey capacity gây đóng-mở sự kiện hàng loạt
- Quyết định: Accepted → giữ `cap|<tên>` khi tên duy nhất, chỉ thêm vCenter khi trùng; gợi ý CI theo vc_key.
## C-116 [Major] Bỏ "Chỉnh nhanh giả định" làm mất tính lại tức thì
- Quyết định: Accepted → giữ khối, chỉ gập phần trùng ở cột trái.
## C-117 [Info] Mã CCPU / CRAM không được lưu ở bảng nào
- Quyết định: đổi một lần an toàn; ghi docs + skill capacity-math.

## C-118 [Major] Quy hoạch tách cặp ở backend nhưng hiển thị / nút Capex theo tên
- Nguồn: Gate 2 T-28
- Quyết định: Accepted → T-28b.
## C-119 [Major] licensing/whatif HA chỉ là cặp đầu khi không có vCenter
- Quyết định: Accepted → Opus sửa: vck None thì HA tính trên tập gộp.
## C-120 [Minor] Bản nháp nâng cấp host không reset khi đổi giữa hai cluster trùng tên
- Quyết định: Accepted → Opus sửa (so cả vc).
## C-121 [Q] itsm/annual.py dự báo năm sau vẫn gom theo tên
- Quyết định: Deferred — lỗi có từ trước, cần sửa cùng history.get_resource_history (khoá theo nhãn); task riêng sau PR-C.
## C-122 [A] Dòng import (vcenterKey None) trùng tên cluster với vCenter live → tách thành 2 dòng, alertKey đổi một lần
- Quyết định: chấp nhận (trước đây bị cộng đôi); ghi trong mô tả PR.

## C-123 [Major] Headline "Không profile nào" sai khi chọn tay profile không vừa
- Nguồn: Gate 2 PR-B
- Quyết định: Accepted → câu riêng cho cấu hình chọn tay; test.
## C-124 [Major] Lọc mức "Thông tin" ra danh sách rỗng
- Quyết định: Accepted → không ẩn khi lọc đúng mức info hoặc mọi dòng đều info; option lọc đổi chữ Vượt ngưỡng / Theo dõi.
## C-125 [Major] PDF gắn chữ "Cảnh báo" lên glyph THEO DÕI
- Quyết định: Accepted → SEVERITY_LABEL_VI + thẻ / donut / tiêu đề PDF dùng Vượt ngưỡng / Theo dõi; executive.js đổi chữ.
## C-126 [Minor] Mọi profile noFit vẫn gắn ★ Đề xuất
- Quyết định: Deferred — readiness đã crit, headline nói rõ.

## C-127 [Blocker] Stored XSS qua data chia sẻ (data-id không escape)
- Nguồn: Gate 1 T-34
- Quyết định: Accepted → kiểm bằng model Pydantic sẵn có + model doc, bỏ khoá lạ; client sinh lại id + esc data-id; test.
## C-128 [Major] Quyền chưa chốt (403/404, admin, owner)
- Quyết định: Accepted → shared người khác 403, private 404; admin thấy mọi bản; PUT không đổi owner, có updated_by; owner chữ thường.
## C-129 [Q] Bản chia sẻ lộ đơn giá / tên khách hàng cho người không có quyền Chi phí
- Quyết định (Opus): cho phép, ghi rõ ở ô chia sẻ; người lập tự quyết khi bật chia sẻ. Nêu với chủ sản phẩm trong báo cáo.
## C-130 [Major] Trùng Hồ sơ giải pháp (sol_case)
- Quyết định: giữ bảng riêng (khác quyền / dữ liệu), dùng chung model kiểm; docs ghi khác nhau; liên kết sang hồ sơ giải pháp Deferred.
## C-131 [Major] Trần 2.000 dòng lệch MAX_VMS 5.000
- Quyết định: Accepted → MAX_VMS + trần 1 MB, thông báo rõ.

## C-132 [Major] Cluster đích không vào payload PDF / AI khi chưa mở menu PDF
- Nguồn: Gate 2 PR-C1
- Quyết định: Accepted → payload lấy từ sizingState().targetCluster (còn tồn tại trong rows).
## C-133 [Minor] Cột N+1: Infinity sắp như tốt nhất, pill "na"
- Quyết định: Accepted → khoá sắp 1e9, pill VƯỢT NGƯỠNG khi không còn dung lượng.
## C-134 [Q] "Thu hồi được" gồm VM tắt nhưng % overcommit chỉ tính VM bật
- Quyết định: giữ, ghi rõ trong ⓘ.
## C-135 [A] vCPU cấp dư lệch trang Thu hồi (reclaim.py parse số đã làm tròn; đếm idle + cấp dư hai dòng)
- Quyết định: Deferred — sửa ở reclaim.py (dùng số thô, gộp theo VM) trong task riêng; ghi mô tả PR.

## C-136 [Major] max_length mới ở VmIn làm vỡ import → tính
- Nguồn: Gate 2 PR-C2
- Quyết định: Accepted → bỏ max_length ở VmIn.name / note (trần 1 MB của kịch bản đủ); test ghi chú 1.500 ký tự → /calc 200.
## C-137 [Major] rowVersion so bằng Python
- Quyết định: Accepted → UPDATE … WHERE row_version = expected, rowcount ≠ 1 → 409 (cùng cách spend.bump_version, viết tại chỗ để không import chéo module).
## C-138 [Minor] Không có trần số kịch bản mỗi người
- Quyết định: Accepted → MAX_PER_OWNER = 200.
## C-139 [Minor] storage_protection_factor bị ép 1.0 khi lưu ở chế độ không local
- Quyết định: Deferred (ô nhập hiện giá trị).

## C-140 [Blocker] VM.Monitor (PVE ≤ 8) cho cả guest-exec
- Nguồn: Gate 1 T-36; đã kiểm pve-devel 7/2025 (PVE 9 tách VM.GuestAgent.*, bỏ VM.Monitor)
- Quyết định (chủ sản phẩm): opt-in theo nguồn, mặc định tắt; LXC IP bật sẵn; docs cảnh báo PVE ≤ 8.
## C-141 [Major] allow của JsonClient không áp cho GET
- Quyết định: whitelist path trong ProxmoxClient.get, allow luôn False, không đổi JsonClient.
## C-142 [Major] Không phân biệt 403 / 500 / timeout
- Quyết định: StorageError.status tuỳ chọn; lỗi theo VM bị nuốt.
## C-143 [Major] Trường dữ liệu agent cho os_classify / I05
- Quyết định: toolsStatus / toolsGuestFullName / toolsGuestFamily; guestId giữ nguyên.
## C-144 [Major] IP nhấp nháy khi đọc thiếu một lượt
- Quyết định: giữ giá trị snapshot trước cho VM bị cắt / timeout; xoay vòng thứ tự; test() báo thiếu quyền.
## C-145 [Major] Ngân sách 60 s không giữ được
- Quyết định: client agent timeout 10 s, kiểm hạn mỗi lời gọi, huỷ future, bỏ lệnh sau khi net lỗi.

## C-146 [Major] Verdict Sizing khuyên mua host không chứa nổi VM (lùi C-123)
- Nguồn: Gate 2 PR-D
- Quyết định: Accepted → noFit thì câu = headline backend; luôn đưa recommendation.detail vào ý phụ (C-147).
## C-147 [Major] recommendation.detail mất khỏi web
- Quyết định: Accepted → ý phụ của verdict.
## C-148 [Major] "Không cluster nào hấp thụ được" khi chưa có kiểm kê; target na
- Quyết định: Accepted → không có cluster thì chỉ câu đề xuất; target na coi như không chọn.
## C-149 [Major] Mức verdict là của cái gì
- Quyết định (Opus): xấu nhất của phương án mua host (readiness) và cluster đích; khi readiness ≠ ok thêm ý "Phương án mua host: …".
## C-150 [Major] Xu hướng mất bảng VM thêm / bỏ khi 2 lần đồng bộ cùng ngày
- Quyết định: Accepted → vẫn vẽ bảng khi changes.available.
## C-151 [Minor] Nhãn còn sót (szExSev, "Sát ngưỡng" web / Excel, "Chưa đạt" crit)
- Quyết định: Accepted → Theo dõi / Vượt ngưỡng / bad.

## C-152 [Major] 403 / denied không đánh agentStale
- Quyết định (Opus): Accepted → denied giữ None như khi tắt công tắc; `extras["agent"].denied` vẫn báo.
## C-153 [Major] Giữ giá trị cũ: bỏ scheduler, dùng cache trong proxmox.py
- Quyết định (Opus): Accepted → cache theo (nguồn, instanceUuid), ≤ `PROXMOX_AGENT_KEEP_HOURS` (24), điền trường còn None khi cắt / timeout / đọc dở; xoá VM không còn; scheduler.py về như origin/main.
## C-154 [Minor] 500 kèm "timeout" mất body
- Quyết định (Opus): Deferred; ghi giới hạn vào docs.
## C-155 [Minor] Pill qua map / wrapper (AI_*, LIC_*, ITSM_STATUS_TONE, MW_STATE, EN_SEV, fwTone, bkPill, spPill, licPill…) chưa soát
- Nguồn: T-37
- Quyết định: Deferred — task riêng sau PR-E2; test tĩnh chỉ bắt literal.
## C-156 [Major] Đổi chữ assess.py làm đổi result_hash
- Nguồn: Gate 2 PR-E1
- Quyết định: Accepted → giữ chữ engine, dịch lúc hiển thị (display_text / licVi), test.
