# HISTORY — các vòng cowork đã xong (27/11 → 07/12/2026)

Gom từ PLAN-* / CHALLENGES-* / archive / tasks / LOG cũ (xoá 07/12/2026). Bản đầy đủ: `git show b79dfa9:.vibe/<file>`
(vd `git show b79dfa9:.vibe/PLAN-projects.md`, `git show b79dfa9:.vibe/archive/2026-11-28-dot-5-capsize-ux/CHALLENGES.md`).
Mỗi mục: **M** mục tiêu · **QĐ** quyết định còn ràng buộc code · **Mở** việc Deferred / chưa làm (đánh số) · **Đóng** mục từng Deferred đã xử lý sau.
Trạng thái "todo" trong bảng task của file cũ thường không được cập nhật; mọi tính năng dưới đây đã merge trừ khi ghi khác.

## N5 — Điện & chỗ trong rack (12/12/2026, PR #326)
- **M** Kiểm kê → Rack & điện (`#/assets/racks`): admin khai rack (U, kW, ngưỡng), đặt thiết bị DC (U, số U, W khai tay); U dùng / khối trống / chồng U, công suất so kW theo 4 mức; Tìm chỗ đặt máy; máy OME chưa có trong danh sách DC (Tạo thiết bị); PDF / Excel ở Trung tâm báo cáo. Công suất đo qua OME `GET Devices(<Id>)/Power` (quy tắc 1).
- **QĐ** Công suất = khai tay > đo OME (≤ 3 ngày; đỉnh khi cửa sổ ≤ 35 ngày, ngoài ra trung bình) > không rõ; PSU định mức chỉ tham khảo; thiếu số → mức điện None (chưa đủ dữ liệu). Bỏ qua thiết bị thanh lý; chỉ đặt khi qty = 1; 0U được. Ghép OME theo `norm_serial(service_tag)`; tag rác đếm riêng (`omeNoTag`); serial trùng thiết bị đã thanh lý gắn `removedAssetId`. `place` chỉ ghi `power_w` khi có khoá. Đọc power theo `powerOrder`, lượt dở giữ số cũ, `power_at` chỉ đặt khi xong; 4xx không chặn `complete`. Seed demo chỉ khi mọi vCenter là demo, session riêng. Không dùng Power Manager.
- **Mở** (1) mẫu JSON thật `Devices(Id)/Power` + thời gian đọc trên OME thật; (2) demo `omeMissing` rỗng vì seed trước lần đồng bộ OME đầu; (3) report chưa có danh sách thiết bị chưa đặt (hộp đặt dùng `listAssets`); (4) qty > 1 sau khi đặt giữ `rack_id` ma — sửa ở trang Thiết bị DC; (5) /simplify bỏ qua: gộp kiểm chồng U trong `place`, bỏ `measured_at`, viết lại carry trong `dc_assets.plan`.

## N4 — Rà soát quyền quản trị vCenter (12/12/2026, PR #325)
- **M** Cấu hình & bản vá → Quyền quản trị vCenter (`#/security/access`, chỉ admin): role / permission đặc quyền mỗi vCenter, tài khoản ICO thừa quyền (V01), gán thẳng người quyền sửa phân quyền (V02), chưa xác nhận / quá 183 ngày (V03); xác nhận đã rà soát; PDF / Excel (role admin) ở Trung tâm báo cáo; bằng chứng ISO A.8.2. Quy tắc 1 thêm ngoại lệ đọc `RetrieveAllPermissions` / `HasPrivilegeOnEntities`.
- **QĐ** Đọc cùng phiên kiểm kê, `extras["permissions"]` None = giữ cũ. Bậc A / B theo tiền tố quyền (`vcaccess/rules.py`); kind person / builtin / ico. `vc_perm_state` cập nhật tại chỗ giữ id + `first_seen` + `grant_hash`; xác nhận (`vc_perm_review`, chỉ thêm) hợp lệ khi khoá + hash khớp và sau `first_seen`; confirm gửi (id, grantHash), bỏ dòng lệch / dữ liệu cũ > 26 giờ. Kiểm ICO chỉ giữ cho cùng user; vcenter_uuid đổi → không kế thừa; danh sách rỗng = không đọc được. Tài khoản ICO chỉ cần role Read-Only. Giới hạn cố định: không gồm Global Permission (SSO) và thành viên group.
- **Mở** (1) giả định A1–A4 chưa kiểm trên vCenter thật (RetrieveAllPermissions không gồm global; HasPrivilegeOnEntities chạy với Read-Only và tính cả global + group; Read-Only thấy đủ danh sách; tên quyền trên 7 / 8) — chủ SP thử trên lab; (2) helper `uiReportFiles` chung cho nút PDF / Excel (ransomware, prechange, vcaccess); (3) Inbox / MCP / Hỏi ICO chưa có nguồn quyền vCenter; (4) thành viên group / Global Permission (cần SSO admin API); (5) chủ SP chọn: chấp nhận bằng chứng A.8.2 kèm ghi chú hay bắt nhập tay Global Permission.

## N3 — Sẵn sàng ransomware (12/12/2026, PR #324)
- **M** Tuân thủ → Sẵn sàng ransomware (`#/conform/ransomware`, chi tiết `?id=`): điểm theo hệ thống, hai nhóm Khôi phục (WORM 25, RPO 20, diễn tập 15) / Chống lây (Sophos 20, agent PMP 10, SSH / Shell tắt trên host 10); PDF / Excel ở Trung tâm báo cáo; Excel vào gói bằng chứng ISO A.8.7.
- **QĐ** Thành phần `na` (bỏ, chia lại) / `unmeasured` (không chia lại, nhóm không có điểm) / `measured`; nhóm cần ≥ 60 % trọng số GỐC đo được; mức chung = nhóm xấu hơn. Đo được < 60 % đối tượng → unmeasured (`calc.covered`). Chỉ VM bật; WORM cùng mẫu số RPO. Nguồn chưa khai / lỗi / cũ → unmeasured, kể cả Sophos / PMP chưa khai (chờ chủ SP xác nhận). Backup qua `dr.service.backup_unusable` (dùng chung prechange; catalog > 2 ngày chỉ chặn ransomware). SSH / Shell qua `baseline.rules.evaluate` (quy tắc tắt được tôn trọng, ngoại lệ đã duyệt = đạt). `drill_credit` riêng (thất bại = 0), `dr.rules.drill` giữ nguyên. Không đổi `dr.report`; ghi chú trên trang giải thích khác biệt.
- **Mở** (1) `dr.rules.drill` xét kết quả diễn tập để trang DR khớp điểm; (2) `dr.service.system_members` ghép theo khoá nguồn CI (hiện ransomware ghép riêng qua `prechange.vm_cands`); (3) gộp “Sophos khoẻ” vào `compliance.cell_state` để endpoint / ma trận / ransomware chung một định nghĩa; (4) trọng số do admin chỉnh; (5) tách lỗi ransomware trong evidence a87 khỏi file endpoint.

## N2 — Kế hoạch nâng cấp theo đợt (11–12/12/2026, PR #323)
- **M** Cấu hình & bản vá → Kế hoạch nâng cấp (`#/security/rollout`): host ESXi cần vá (VMSA mở, dòng EoGS bad / crit) hoặc firmware Dell cũ hơn baseline OME → đợt theo cluster giữ sức chứa, lịch đêm (giờ VN, lưu UTC), thí điểm, runbook; tiến độ tự suy ra từ đồng bộ + đánh dấu tay; mở cửa sổ bảo trì theo đợt; PDF / Excel một kế hoạch (`record:ops-rollout`). ICO không thực thi.
- **QĐ** Sức chứa từng ô giờ = `prechange.calc.capacity` (cùng N1), tính khi đọc. `safeParallel` = k lớn nhất k host RAM lớn nhất vắng không bad / crit; ép 1 khi vSAN, HA / DRS tắt / không rõ, VM trên datastore local. Thiếu dữ liệu không bao giờ = xong (firmware cần mỗi linh kiện đích đổi version + compliance ok / downgrade + đo sau giờ bắt đầu). Ghép host theo `usable_serial` (= `service_tag`), trùng thì (vCenter, tên). Close chốt `final_state` + xoá cửa sổ tương lai. Một host một kế hoạch active (create 422). Ghi qua khoá DB (`rollout-create`, `rollout-windows` theo plan; bận → 409); xoá cửa sổ chỉ khi id + CI + giờ khớp. Bảng `rollout_*` không vào sao lưu cấu hình (kết quả sinh ra).
- **Mở** (1) collector OME đọc lại firmware sớm sau đợt (đang trễ ≤ 12 giờ); (2) `safe_parallel` tìm nhanh hơn — cần chứng minh sức chứa đơn điệu; (3) form đọc dòng ESXi từ cả báo cáo lifecycle (nên có endpoint gọn); (4) re-render nhẹ không nháy sau đánh dấu; (5) thanh tiến độ dùng `.sr-bar` chung; (6) `.pc-reasons` / `.ag-checks` đổi tên trung tính; (7) giờ trên web theo múi trình duyệt.

## N1 — Kiểm tra trước thay đổi (11/12/2026, PR #320)
- **M** Sự cố & thay đổi → Kiểm tra trước thay đổi (`#/incidents/prechange`, nút trên thẻ host / cluster / datastore): VM bị ảnh hưởng (IP, hệ thống, owner, backup), sức chứa còn lại, sự cố / sự kiện mở, cửa sổ bảo trì trùng → Sẵn sàng / Cần xem lại / Không nên làm; nháp .eml cho owner; PDF / Excel ở Trung tâm báo cáo.
- **QĐ** Câu hỏi là *bảo trì*, không phải *host chết* (không dùng `outage.run`); sức chứa = `capacity.build_capacity_model` trên host còn lại (trừ mục tiêu, host disconnected / maintenance; cluster trừ thêm host lớn nhất). Backup 4 trạng thái `dr.vm_backups` (ok / late / none / ambiguous). Chỉ crit của nguồn chặn (health, alarm, hardware, storage, datastore, flex, backup) trên mục tiêu / host / hạ tầng bên dưới mới chặn; datastore chỉ chặn khi mục tiêu là datastore; crit trên host nhận = bad. Lý do `unknown` → trần Cần xem lại. Không áp bộ lọc owner. Nháp email mẫu cố định (không đổi schema). `sla.ci_cover` theo `member_of` — cửa sổ cluster cũ phủ hồi tố host / VM (SLA live có thể khác PDF tháng đã lưu).
- **Mở** (1) datastore phụ của VM (builder chỉ có datastore chính); (2) ô chọn mục tiêu có tìm kiếm; (3) /simplify bỏ qua: helper `_names` chung, `group_by_owner`, `_below` qua `cmdb.impact.walk`, các cỡ lô 500 viết cứng; (4) A1 / A2 của Gate 1 (owner hệ thống inactive, mẫu email do admin sửa).

## N0 — Chẩn đoán lỗi backup + Flex Appliance (09–11/12/2026, PR #318 + PR N0b)
- **M** Backup → Chẩn đoán lỗi (cụm lỗi vs mức nền 14 ngày, bằng chứng có giờ đo, AI tắt mặc định); Backup → Flex Appliance (nguồn Flex chỉ GET whitelist, sơ đồ linh kiện, dung lượng cấp phát, instance, vấn đề + chi tiết, PDF / Excel, Inbox, nhắc hạn token).
- **QĐ** NB-F1: bằng chứng phần cứng Flex chỉ là bằng chứng — loại linh kiện theo token (fan / power / psu / temperature không gắn), `matched` chỉ khi khởi phát ± slack, linh kiện lỗi ngay lần đầu thấy → `state_since=None`; không nâng cause / confidence. Họ trạng thái riêng `flex`. Bytes nhị phân. Một luật node / dung lượng cho trang + Inbox (`flex/service.node_reasons`, `capacity_of`). Token che trong mọi lỗi Flex.
- **Mở** (1) từ vựng `type` thật của `health/hardware` (chờ mẫu 200 từ người dùng; appliance thật trả 500 V-476-0-30002); (2) `mediaServer` job ↔ hostname instance chưa xác minh trên dữ liệu thật; (3) "Instance không ONLINE" vào Inbox; (4) hạn token Flex trong Lịch việc; (5) nguồn Flex env → Cài đặt; (6) registry họ nguồn chung (~12 nơi); (7) gọi API Flex song song; (8) /simplify N0a còn lại (cache chung trang / PDF / Excel / AI, try-log song song, sinh OWNER_SCOPED_PATHS).

## PLAN 2 — Sao lưu & khôi phục cấu hình (10/12/2026, PR #317)
- **M** Cài đặt → Sao lưu & khôi phục: tải một file `.zip` gồm cấu hình, phân loại, tài khoản & quyền, dữ liệu Chi phí; nạp vào bản cài mới; đính kèm xuất / nạp theo gói ≤ 25 MB; "Gán lại VM" sau khôi phục.
- **QĐ** Registry `config_backup/registry.py` phân loại mọi bảng + tiền tố `app_settings` (test chặn bảng / FK / khoá chưa khai); bí mật mã hoá lại bằng mật khẩu file (PBKDF2 600k–2M, salt 16 B, HMAC manifest kiểm trước khi giải nén), khôi phục LUÔN đòi mật khẩu file (lệch B-D1, chống file bị sửa nâng quyền); users upsert theo username, không xoá user đích; đích có dữ liệu → từ chối trừ khi xác nhận ghi đè; khoá advisory maintenance (leader + nhắc hạn giữ SHARED, khôi phục lấy EXCLUSIVE, không được → 409); xoá theo reversed(sorted_tables) / chèn theo sorted_tables, không TRUNCATE CASCADE; `xcheck_finding` upsert theo `code`; gói đính kèm theo khoảng id, ≤ 400 file; relink so `System.code` theo id, lệch → 409; log lỗi không kèm tham số SQL.
- **Mở** (1) gom 5 bản `_audit` riêng ở các router thành helper chung (G2-F7); (2) gói > 30 MB khi `SPEND_MAX_UPLOAD_MB` > 25 — `plan` cắt 25 MB, file đơn lẻ lớn hơn giới hạn upload ghi ở hướng dẫn. Test PostgreSQL: cluster tạm `/usr/lib/postgresql/16/bin` ở `/tmp/icopg`.

## 09/12 Tổng hợp tài sản bấm được + 2 việc còn để lại của Tuân thủ (chưa có PR)
- M: mỗi con số trên Kiểm kê → Tổng hợp tài sản mở hộp thoại danh sách đúng đối tượng được đếm (`GET /api/licensing/summary/items`, ≤ 5.000 dòng, mỗi dòng dẫn tới thẻ), Dell OME → `hardware`, Sổ DC → `dc-assets?cat=`; CI VM có `attrs.osText` để số "Đang khớp" của quy tắc appliance đúng với VM Proxmox; pending theo từng nguồn (`pendingKeys` / `pendingSince`), Sophos cũng có mục Inbox "chưa ghép".
- QĐ: một nguồn số — `items` dùng chung helper với `build` (`_phys_rows`, `_storage_q`, `_pick_vms`, `_ep_conds`, `_live_sw`); `ep` cần `type` + `platform` + `state` (alive / stale) — mỗi số bấm riêng; dòng agent / phần mềm có IP của VM đã ghép (`vm_ip.attach`); nhãn cột Tên = tên của dòng; Mục Inbox biến mất một vòng khi thêm nguồn: chấp nhận.
- Mở: (1) `pendingSince` của Sophos lấy `firstSeen` của agent (ngày đăng ký) nên có thể báo Inbox ngay sau lần đồng bộ đầu nếu sổ CI chưa dựng — cần cột "lần đọc đầu" trên `ep_source_state`; (2) `sw` total đếm endpoint_id, dòng theo (nguồn, id) — lệch khi hai tenant trùng id (hiếm).

## 09/12 Tuân thủ agent đợt 2: Inbox, quy tắc "Bắt buộc cài", VM ứng viên (PR #312)
- M: Inbox nguồn `agents` (HSOC / PMP / SDP dưới ngưỡng; chưa ghép > 6 giờ theo min first_seen); quy tắc appliance `action` exclude / include (include thắng mặc định + exclude + HĐH lạ, thua miễn trừ appliance), match `name_exact`; `std_agent_host.match_candidates` (collector giữ, builder so state + candidates).
- QĐ: Inbox không vào events / Discord, Sophos bỏ khỏi Inbox agents (P01 đã có); key Inbox = (agents, code, level); JSON quy tắc cũ không có action = exclude; ghi chú khi include đưa vào ≥ 20 VM.
- Mở: (1) số xem trước quy tắc đếm thiếu toolsGuestFullName / guestId (VM Proxmox) — cần lưu đủ chuỗi HĐH vào attrs CI; (2) pending một phần (một nguồn mới chưa ghép cạnh nguồn đã ghép); (3) rollback trước #312: xoá quy tắc include trước.
- Đóng: (1), (2) — vòng 09/12 Tổng hợp tài sản.

## 08/12 Vận hành → Tuân thủ: ma trận VM × agent tiêu chuẩn (PR #312)
- M: nguồn Elastic Fleet / Patch Manager Plus / kho máy SDP (chỉ GET, `std_agents/`); ma trận VM đang bật (mọi nền tảng ảo hoá) × HSOC / Sophos / PMP / SDP, % đạt theo agent, miễn trừ + appliance (đánh dấu / quy tắc admin), tab Agent không khớp VM; Excel + PDF kỹ thuật / điều hành ở Trung tâm báo cáo; miền "Danh mục" → "Tài sản & Hệ thống".
- QĐ: D10 HSOC đạt = agent online; D13 ngưỡng 95 / 85 / 70; D14 một số VM thiếu Sophos (`compliance.sophos_missing` / `sophos_column` cho ma trận, P01, Bảo vệ endpoint, Tổng hợp tài sản); D15 mẫu số = VM bật − appliance; D16 miễn trừ agent `all` = appliance + quy tắc `agents.appliance_rules.NNN`; nguồn lỗi / chưa ghép → cột "Chưa xác định", không công bố %; ghép agent ↔ VM chỉ ở `cmdb/builder._std_agents` (leader).
- Bẫy: cột chưa từng ghép sau đồng bộ đầu phải là "pending" chứ không "Thiếu" (`_pending`); `.lower()` làm hỏng "VM"/"CI"; regex sửa trạng thái bảng task dễ đổi nhầm dòng.
- Mở: (1) /simplify bỏ qua: registry kind chung, tự dựng CI sau đồng bộ tay, tính quy tắc appliance lúc đọc, `uiKpiStrip`, nguồn SDP ảo trong `source_status`, PK `(kind, source_key)` (khoá `source_key` đang dùng ở `source_status` / `orphans` / `ep_match`), `endpoint/match.prepare_vms`; (2) ép VM trở lại phạm vi; hạn thời gian cho "pending"; IP / ứng viên cho HSOC / PMP / SDP; cảnh báo Inbox / Discord thiếu agent; cache `build`; Fleet sortField; fqdn trong Masker; isTemplate trong data_access; glyph ◐ với Inter; (3) chưa thử API Fleet / PMP / SDP workstations thật; lần chạy đầu sau phát hành sinh loạt P01 mới (VM Proxmox / Nutanix, VM thiếu instance_uuid) — ghi vào mô tả PR.

## 08/12 Tài chính Hoãn §6: hoàn tác nhập Excel, sửa nhiều Opex, gọn helper (PR #303)
- M: hoàn tác lần nhập Opex / Capex của chính mình ≤ 24 giờ (`import_batch`, `POST /api/spend/import/undo`, "Lần nhập gần đây"); chọn nhiều Opex đổi người phụ trách / email / TT chi phí / loại (`POST /api/spend/opex/bulk`, click / `x` / Shift); tab trạng thái Capex; Tổng quan 390 px ngắn 30 %, `uiChart` vẽ lại theo theme; trục tháng / quý, `deltaText`, `budget_key`, `vn_pct` trong `fiscal`; `itemScope` + `byYear.scheduled/paid` từ server cho web / PDF / Excel; helper `spBtn`, `spSearchHandler`, `spOverHtml`, `spMsg({form})`; `bp-menu` → `uiMoreMenu`.
- QĐ: D1 không xoá / đổi tên trường API trong một bản; D2 hoàn tác chỉ Opex + Capex, dòng của mình, `row_version == 1`, giữ dòng có file / liên kết chứng từ / nhắc hạn sent-pending-unknown / tờ trình / báo giá / cải tạo, trả tiền nhiệm `renewed`, Capex chỉ khi Opex sinh ra chưa sửa; D4 bulk chỉ 4 trường, ≤ 100, tất cả hoặc không, 409 khoản đóng / lệch version / khoản Theo Capex khi đổi loại / TT chi phí / tên, không đổi `amount_mode`; D6 `FieldError` ở `spend/errors.py`; D7 `uiChart(el, () => config)`; D8 trục chỉ ánh xạ, ngưỡng ở nơi gọi; một đường xoá con `service.delete_opex_children`; `CLOSED_STATUSES`.
- Bẫy: `tail` che lỗi pytest khi commit trong pipeline; `.hm-split` overflow hidden nên thanh chọn không sticky (≥ 1024 px đặt đầu danh sách); debounce 1,5 s cho Gần đây.
- Mở: PLAN.md "Hoãn §6" (F3-5a, F3-6a–c, F3-7, S-1…S-7).

## 07/12 Tài chính PR3: critique 29 → 37/40, biểu đồ Tổng quan ngân sách (PR #302)
- M: Tổng quan ngân sách có biểu đồ năm (Opex / Capex / đã trả), heatmap hết hạn theo quý / tháng, dòng tiền theo tháng (`execution.cashflow`, `report.expiryMatrix`); một kiểu đầu khung + "Bước tiếp:" + `spActionsHtml` ≤ 4 nút; lỗi máy chủ về đúng ô (`spend/errors.bad`, `uiFieldError`, 422 tiếng Việt); Back / Forward cả app (`goPage`, không view nào tự ghi history); chọn mã qua `spCodePicker`, Ctrl K có Gần đây (`recentSpend`); đợt vượt giá trị HĐ gắn THEO DÕI mọi nơi + xác nhận khi lưu; bảng xếp chồng < 600 px; hàng "Tìm" có nhãn chung (`spSearchRow`), tìm ở Đợt thanh toán.
- QĐ: D18–D20 giữ; Back toàn app (chủ SP đồng ý); mức sắp hết hạn chỉ từ `service.expiry_tone`; năm tài chính lọc ≤ 10 năm liền nhau; Còn lại = giá trị HĐ − đã trả (HĐ chưa có giá trị: "Còn theo lịch"); không thêm liên kết Giải pháp & báo giá.
- Mở: PLAN.md "Hoãn §6" (F3-1..F3-7).

## 07/12 Tài chính PR2: quy trình hồ sơ, Hồ sơ khoản chi, thao tác an toàn (critique 25 → 29/40, mục tiêu ≥ 36)
- M: ngưỡng bắt buộc tờ trình / báo giá (mềm, so sau VAT), thanh bước một chiều, Hồ sơ khoản chi (`spend/workspace.py`, `#/spend-item`), khung đợt thanh toán, gắn hồ sơ → hợp đồng tự động, thanh hành động chung `spActionsHtml` + `uiMoreMenu`, chặn mất dữ liệu (`uiTrackDirty` / `uiMayLeave`), kiểm form tại chỗ (`uiFormValid`), 409 giữ dữ liệu + "Mở bản mới nhất", "Đã …" + Hoàn tác qua lệnh ngược sẵn có, bộ lọc trên hash + pref `listFilter` (chỉ server), Tờ trình dạng danh sách → khung.
- QĐ: D18 editor nhập giá trị HĐ; D19 editor xoá dòng mình nhập (PR X-2 + X-9); D20 Hoàn tác xoá Opex = tạo lại (mã mới, mất file) và chỉ cho khoản manual planned / active; khoản kết thúc giữ trạng thái bước thật, giao diện vẽ thanh đóng theo `terminal`; bộ lọc NCC Opex dùng khoá hash `ven` (`vendor=` = deep link); không thêm liên kết cho Giải pháp & báo giá.
- Mở: (1) chấm lại critique Tài chính (chưa chạy sau Q-1..Q-5) rồi X-1..X-12 cho tiêu chí < 4 (PLAN G-40); (2) /simplify chưa làm: dirty tracking bật theo hộp thoại + registry guard (solution.js, dbIsDirty), chữ ký `spMsg` dạng options + nhận 409 stale theo mã thay vì chữ, `spActionsHtml` danh sách phẳng, gom "Bỏ lọc", helper undo, một serializer đợt thanh toán, gộp `uiRangeError`, tách reload đợt thanh toán, `dbHydrate` N+1 (cần file trong list); (3) Gate 2 G1-F5 back / hashchange, Q1 form trong khung, Q2 `spOnce` kiểm form chặn nút bước; (4) `uiMoreMenu` chèn `label` thô — chỉ truyền chuỗi cố định.

## Mở chung (tổng hợp từ backlog 05/12, chưa ai xử lý)
- Cần đo trên DB / NBU / production thật: (G1) độ phủ job vs catalog backup; (G2) catalog > 30k ảnh / 400 ngày; (G3) dedupRatio theo job; (G4) phân bố MB/s restore; (G5) tỷ lệ phủ owner + backup; (G6) cache tính sẵn Q-02 (chờ p95); (G7) pg_trgm cho tìm nội dung file (> ~20k file); (G8) SLP NetBackup.
- Cần chủ sản phẩm quyết: (G9) license assess bỏ quyền hết hạn — ô "Hết hạn" là hết quyền dùng hay hết SA, đếm production `owned AND valid_to < now()` trước; (G10) PDF danh mục dự án; (G11) truyền bộ lọc so sánh dự án xuống file xuất (D30); (G12) chi phí backup / capacity bằng tiền (showback trong báo cáo); (G13) vị trí NBU primary / VCSA trong Mô phỏng sự cố; (G14) đẩy lại cấu hình mua sắm sau duyệt; (G15) License VMware tách Opex / Capex; (G16) đơn giá trong kịch bản Sizing chia sẻ; (G17) quyền PVE ≤ 8 (VM.Monitor gồm cả guest-exec).
- Lớn / đổi hành vi: (G18) bật lọc so sánh tải lại cả chi tiết dự án; (G19) collector đủ datastore cho VM nhiều datastore; (G20) dọn blob xếp hàng cho leader; (G21) cài đặt về mặc định khi PUT null.
- Đã ghi PR, chưa đụng: (G22) chạy song song 2 truy vấn XDR; (G23) CFG- single-flight; (G24) cờ tabs Trang chủ trong MENU; (G25) sheet Thêm dùng chung menu tài khoản.

## 27–28/11 Tổng hợp tài sản & license
- M: trang Kiểm kê → Tổng hợp tài sản gom HW + SW + nhu cầu license (VMware, Windows Server / client, Sophos, SQL Server), PDF + Excel.
- QĐ: `licensing/summary.build` một nguồn số, toàn tổ chức, không lọc vCenter / owner; phần mềm qua Sophos XDR Data Lake (ngoại lệ POST quy tắc 1), ngày một lần, bảng `ep_software`; tenant không có XDR → ghi chú, không hỏng đồng bộ; nhu cầu Sophos server là khoảng min–max (C-24).
- Mở: (1) `valid_to` trong assess VMware / WS (= G9); (2) đổi tên helper bỏ gạch dưới; (3) coverage theo P01; (4) gaps license khi tắt chỉ lọc theo chuỗi; (5) XDR chưa đối chiếu tài liệu Sophos, role Read-Only có gọi được XDR không (tenant thật); (6) ARP engine khi chỉ cài client tools (tenant thật); (7) khoá source_key + endpoint_id, host import có platform None.
- Đóng: seed_rule_sets (backlog 05/12); `attrs.sophos` khi 2 agent / VM = chọn agent mới nhất (có chủ đích). (XDR song song = G22.)

## 28/11 Review tổng thể → Đ1a / Đ1b / Đ2 / Đ4 (Đ1b #200, Đ2 #201, Đ4 #202): lỗi, liên kết, địa chỉ đối tượng, báo cáo Vận hành
- M: sửa lỗi Inbox / job leader, link chéo giữa trang và thẻ đối tượng, bộ lọc trên URL, Ctrl K nhiều loại, báo cáo Vận hành, lịch nghỉ lễ, số phiếu SDP cho sự cố. Báo cáo: `docs/design/review-2026-11-28.md`. "Hộp việc" → "Inbox".
- QĐ: địa chỉ chuẩn = CI id; `#/entity?type=ci&id=` của CI active tự chuyển sang thẻ đầy đủ (retired giữ thẻ CI); Ctrl K không áp bộ lọc Owner; bộ lọc trang giữ trên URL (`uiReplaceHash`, so hash sau mỗi await); Inbox gắn `ciId` trong `collect()`, không đụng `_compute`; cổng quyền tìm kiếm chỉ qua `_hidden_sources` / `correlation.service.visible` / `cmdb.query.hidden_types`; người nhận sự cố = người thấy được nguồn.
- Mở: (1) O1-pref nhớ bộ lọc phía server (hỏi chủ sản phẩm sau khi dùng thử); (2) palette Ctrl K lỗi mạng khi đã có kết quả cục bộ; (3) khoá `grp|` đổi khi nhóm đổi; (4) người nhận sự cố lọc theo vai trò từng người; (5) hai resolver CI lệch (CiResolver đoán tên); (6) sự cố xcheck Chi phí thấy bởi mọi user; (7) KPI trong báo cáo Vận hành (chưa lọc owner); (8) `sla._load` không lọc nguồn ẩn; (9) test nhánh hàng cũ `maybe_read_vcsa`, TLS test xoá bảng; (10) VM trên máy chủ OME chưa có id hệ thống; CI retired chưa thử trên demo. (CFG- single-flight = G23.)
- Đóng: `_like` chép (backlog); Capacity đọc `?q=` (backlog; Xu hướng Rejected — không có ô tìm); Nhật ký thay đổi lọc `?ci=` (backlog).

## 28/11 Đ3 hiệu năng (số đo `docs/design/perf-2026-11-28.md`)
- M: giảm thời gian các trang nặng ở quy mô ~3.000 VM.
- QĐ: làm P1 cache `history.get_vm_changes`, P7 Inbox single-flight liên pod + trả bản cũ (< `SHARED_SECONDS`), P4 `latest_runs` theo session, P8 vòng poll ngủ bù (sàn `min(60, interval)`); bỏ P2, P3, P5, P6.
- Mở: (1) `changes.listing` 1.000 dòng / 421 KB (×10 song song ~3,3 s); (2) nhánh PostgreSQL của khoá build chưa chạy thật; (3) `since` / nhãn vCenter trong cache history lệch tới lần đồng bộ sau.

## 28/11 Đ5 tính năng nhỏ (F8 #209 … F11 #212)
- M: F1 cluster sắp chạm ngưỡng (Inbox `runway`), F3 X06 thay đổi VM không phiếu, F4 nguồn theo kênh, F5 bản tin tuần, F7 tool MCP hạ tầng, F8 hạn diễn tập, F9 thay đổi → sự cố, F10 tuổi phơi nhiễm VMSA, F11 license host mới → Kế hoạch năm sau. F6 bản tin owner: BỎ.
- QĐ: `runway` không thuộc `events.SOURCES`; bad ≤ 90 ngày, warn ≤ 180, mốc 100 %, bỏ cluster đã ≥ `PUSH_LEVEL_PCT`, chuỗi cpuPct / ramPct ≥ 60 ngày, sàn `RUNWAY_MIN_PCT` 60 %, điểm cuối ≤ 3 ngày. X06 chỉ tạo / xoá VM (tạo gồm clone / deploy / register), bỏ vCLS và user rỗng. Không thêm cột lọc nguồn theo kênh; flap chỉ Discord. Bản tin tuần chỉ số đếm theo nguồn (không tiêu đề mục), `weekly_enabled` / `weekly_dry_run` độc lập tháng, outbox UNIQUE (tuần, người nhận). MCP hạ tầng: công tắc `infraTools` mặc định tắt, qua `Masker`, cluster / hệ thống / vCenter không che, bỏ `ico_ip_lookup`. F11: một dòng Capex nguồn `license`.
- Mở: (1) `plan_cluster` (planning.py) tra trend theo tên → rơi về xu hướng tổng khi nhiều vCenter; (2) runway: span theo chiều, test không mock, nhấp nháy mức; (3) X06 nhánh đổi cấu hình VM — cần mẫu `VmReconfiguredEvent.configSpec` từ vCenter thật; (4) kiểm X06 trên vCenter thật; (5) MCP: `_DOTTED` che nhầm số có đơn vị (12.5GB); (6) path URL sau credential; (7) `HwDeviceState.service_tag` vào `_source_names`; (8) tag của `mask_infra` log khác tag hạ tầng. (Tách Opex / Capex license = G15.)

## 28/11 Capacity + Sizing, Proxmox guest agent, rà UI toàn app (#213–#220; cả đợt 28/11 = PR #198–#220)
- M: cluster định danh theo (vCenter, cluster); sửa đúng + hiệu năng + UI Capacity / Sizing; cột N+1, thu hồi theo cluster, cluster đích Sizing; lưu / chia sẻ kịch bản Sizing; IP / HĐH qua guest agent Proxmox; pill đúng 4 chữ MASTER, khối kết luận 5 trang vận hành.
- QĐ: cluster = (vcenterKey, cluster) ở cả `capacity.py` và `core.js`, `vcenterKey` None → "" và sắp tường minh giống nhau; mã CCPU / CRAM có vcenterKey (đổi một lần); alertKey giữ `cap|<tên>` khi tên duy nhất. Kịch bản Sizing: shared của người khác 403, private 404, admin thấy hết, `MAX_PER_OWNER` 200, rowVersion bằng `UPDATE … WHERE`. Proxmox agent opt-in theo nguồn (LXC bật sẵn), whitelist path, cache ≤ 24 giờ.
- Mở: (1) C-129 bản kịch bản chia sẻ lộ đơn giá / tên khách hàng cho người không có quyền Chi phí (= G16).
- Đóng (đợt "để sau" 29/11): dự báo năm sau gom theo tên (C-121), ★ khi noFit (C-126), thu hồi số thô (C-135), hệ số bảo vệ storage (C-139), Sizing → Hồ sơ giải pháp (C-130), Proxmox 500 "agent bận" (C-154), pill qua map (C-155), link thẻ cluster mục 11.

## 29/11 Việc để sau (T-40…T-43)
- M: làm các mục "để sau" của đợt 28/11, mỗi nhóm một PR.
- QĐ: dự báo Kế hoạch năm sau theo (vCenter, cluster), lưu (name, vcenterKey), không khớp → mặc định + cờ `clusterUnmatched` (cả PDF / Excel, `annual.unmatched_note`); pill qua map / wrapper đúng 4 chữ MASTER hoặc `uiTag`, test tĩnh bắt cả map.
- Mở: (1) C-170 PDF Sizing đầy đủ vẫn tô nền dòng recommended khi noFit; (2) C-178 nhãn trạng thái qua biến còn sót (planning.js ưu tiên, dc_assets.js caseLabel, entity.js statusLabel, nhãn backend) cùng spPill / bkPill — chờ chủ sản phẩm.

## 29/11 Mô phỏng sự cố (T-44…T-49, `backend/app/outage/`)
- M: tắt host / cluster / datastore / mảng / site → VM ngừng, HA, khôi phục về đâu, backup còn không, vượt RTO / RPO / SLA, chi phí hạ tầng ngừng; PDF / Excel.
- QĐ: `outage/calc.py` thuần (`now` bắt buộc); site = nhiều vCenter (`outage_site` + `outage_site_member`), storage unit `location` site | array | offsite (NULL / `[]` = giả định, vẫn tính là còn + cảnh báo); `backup_image.storage_units` JSON `[[unit, hạn]]`; 5 trạng thái loại trừ nhau; một sổ sức chứa chung cho HA → restore_local → restore_dr, đích cùng `platform`, một bước DR; `restoreMBps` = trung vị FULL ≥ 10 GB kẹp [20, 1000]; tính trên toàn hạ tầng rồi mới lọc owner (khối "phạm vi sự cố" không lọc).
- Mở: (1) lưu kịch bản (v1 chỉ trên URL); (2) mạng / điện / DC vật lý, DRS / affinity / restart priority — chỉ ghi giả định. (Đủ datastore của VM = G19; vị trí NBU primary / VCSA = G13; Q3 / Q4 phủ owner, MB/s = G4, G5; catalog > 30k = G2.)

## 29–30/11 Báo cáo Capacity / Backup / Sizing viết lại + lấp đầy trang
- M: PDF Điều hành 2–3 trang + Kỹ thuật, chữ gần gũi, có hình Hiện tại → Sau khi thực hiện; Sizing 3–4 trang; mọi PDF lấp ≥ 85 % trang (trừ trang cuối phụ lục).
- QĐ: số giữ nguyên nguồn (`capacity.py`, `history`, `build_management_brief`, `backup.brief.backup_brief`, `sizing_brief`), chỉ đổi trình bày; bộ chữ ở `.vibe/tasks/R-01-copy.md` và `.vibe/tasks/B-01-copy.md` (GIỮ — code trỏ tới); đo độ lấp bằng `tests/pdf_fill.py`; Sizing manual ẩn thẻ tối ưu, thiếu giá → xếp theo core + ghi chú.
- Mở: (1) `cap` thẻ đề xuất mặc định 8, đổi khi có số production; (2) nhãn web Điều hành "Mã đối soát", "Compliance"; (3) đưa điểm sức khoẻ vào brief PDF Điều hành (rủi ro cao, critique-fix 02/12). (Tiền trong báo cáo = G12; độ phủ job vs catalog = G1.)
- Đóng: `report_renovation` `.replace('<td>')` đã bỏ.

## 30/11 Rà soát owner theo đợt (V-01…V-05)
- M: chia email rà soát theo hệ thống tick chọn, cả bản nháp .eml lẫn kỳ 6 tháng.
- QĐ: đợt = kỳ con (`review_campaigns.parent_id`, nhãn `<kỳ>/<n>`); kỳ mẹ `batched` không item / email, không tự đóng theo hạn; `<kỳ>/x` gom VM còn lại khi đóng kỳ mẹ (ẩn khỏi Cổng Owner / Inbox, xếp "Chưa vào đợt"); `REVIEW_BATCHED` chỉ biến môi trường; cấm "/" trong nhãn tay.
- Mở: (1) rollback bản cũ khi đã có kỳ theo đợt; (2) kiểm `period_label LIKE '%/%'` trên production trước phát hành.

## 30/11 Hồ sơ mua sắm năm sau (M-01…M-07) — QĐ: một bộ cả năm, `procurement/dossier.build` một nguồn số, giá `spend/prices.price_for` (báo giá xác minh ≤ 18 tháng). Mở: khớp "Power Edge"; viền nút primary nền tối.
## 30/11 – 03/12 Giả định chuyển backup ra NAS + SLP — QĐ: `backup/offload.simulate` thuần, MSDP khoảng thấp–cao. Mở: Q1–Q3 trên NBU thật; SLP-01 hoãn tới khi NBU ≥ 2 disk pool.
## 01/12 Đối soát endpoint ↔ VM (E-00…E-04) — QĐ: điểm MAC 100 · FQDN 60 · tên 40 · IP 30 · IPAM 20; `ep_vm_match` nguồn duy nhất endpoint → CI. Mở: lỗi job `cmdb` trên prod.

## 01/12 Hiệu năng chuyển trang + ui-modern (Q-01, Q-03, U-01…U-07)
- M: trang đã xem hiện ngay khi quay lại, bỏ tính thừa; ts-check, tải nhanh, 4 biểu đồ (đồ thị CI, timeline, sankey, heatmap).
- QĐ: không Redis; `apiCached` 60 s phía trình duyệt, xoá khi 401 / đăng nhập; giữ classic script + global (CSP chặn import map) — không ES modules / Web Components / `@layer`; ECharts + Cytoscape tự host, nạp lười, theme từ `chartPalette`, có "Xem bảng" (ngoại lệ MASTER §8, `.vibe/CHALLENGES-ui-modern.md` — GIỮ, MASTER trỏ tới); `uiAutoLabel` mỗi control xét một lần.
- Mở: (1) Q-02 tính sẵn ở leader + `shared/cache.py` kèm F1–F3, F9 (= G6); (2) VM có hai `hosted_on`: entity khác report; (3) `apiCached` chưa có test tự động; (4) `settings/spend` gộp / lười tải khối admin ít dùng.
- Đóng: `backup/jobs` lọc / phân trang trong SQL (BJ-01).
- Số đo (perf_audit, demo, 81 route, Chromium 1440): sau sửa `uiAutoLabel` (ấm) settings/spend 2468 → 223 ms, demand 1385 → 141, incidents 1254 → 142, backup 1208 → 345, home/leader 935 → 121.

  | Chỉ số (U-03) | Trước | Sau |
  |---|---|---|
  | Script nạp ngay | 60 file · 1.967 KB thô / 598 KB gzip | 50 file · 1.168 KB / 375 KB |
  | lucide | 487 KB (2.355 icon) | 32 KB / 9 KB gzip (127 icon) |
  | Tải trang đăng nhập (trung vị 5 lần) | 405 ms | 275 ms |
  | Chuyển trang lạnh (trung vị / TB / max) | 68 / 81 / 418 ms | 66 / 78 / 276 ms |
  | Chuyển trang ấm | 70 / 83 / 377 ms | 73 / 85 / 358 ms |

## 01/12 Zabbix · Đối soát VM cấp mới · ITSM tự học
- M: nguồn Zabbix chỉ đọc (VM được giám sát); đối soát phiếu SDP cấp VM ↔ VM thật (tab, Inbox X07, thẻ VM, PDF / Excel); bộ đọc bảng phiếu học từ chỉnh sửa người duyệt.
- QĐ: Zabbix chỉ `READ_METHODS`, API token, `attrs.zabbix` trên CI VM. `itsm/fulfil.py` một nguồn số, không schema; chấm lúc bàn giao = snapshot đầu sau `resolved_at`, tài nguyên / HĐH chỉ Lệch khi cả snapshot bàn giao lẫn mới nhất lệch; X07 bật mặc định. Luật học = đề xuất, admin duyệt mới áp; không dùng AI cho gợi ý.
- Mở: không.

## 01–05/12 Quản lý dự án (P-01…P-07)
- M: mục lớn "Quản lý dự án" cho dự án IT và cải tạo văn phòng: giai đoạn + mốc, tài liệu, CO / CQ, chi phí, so sánh dự án tương đồng, tìm cả nội dung file.
- QĐ: mở rộng `renovation_projects` (`kind` renovation | it), bảng `project_milestones` / `project_documents`; full-text PostgreSQL, SQLite LIKE; một Capex chỉ gắn một dự án IT (409); quyền theo vai Chi phí; danh mục dự án chỉ Excel.
- Mở: (1) tiến độ nạp lùi trích chữ file (Q2); (2) loại dự án cấu hình được; (3) /simplify chưa làm: suy status từ phase / bỏ cột status, helper `set_phase` ghi hai cột, gộp truy vấn mốc Inbox + agenda, bỏ UPDATE nạp lùi thứ hai (cần khi rollout). (D30 = G11, PDF danh mục = G10, lọc so sánh = G18, pg_trgm = G7.)
- Đóng: thử lại dòng trích chữ lỗi (backlog BL-1); thông báo "PDF" cho docx / xlsx (BL-1); gợi ý nhà cung cấp (BL-3).

## 02/12 Giao diện infra-ops (IS-01…IS-07) + critique 02/12
- M: ICO dùng UI / font / màu / hiệu ứng của infra-ops (rail + menu con, theme system / sáng / tối, Inter + JetBrains Mono); sửa P0–P2 critique 6 mục + 11 mục.
- QĐ: `.vibe/PLAN-infraops-style.md` GIỮ (MASTER trỏ tới); tương phản đo bằng `.vibe/ref/contrast.py` → `.vibe/ref/contrast-IS01.txt` (GIỮ); mỗi số mang danh từ đơn vị; chưa tính được ≠ 0 (hiện "—" + lý do, không pill CẢNH BÁO); kết luận trang = mức xấu nhất của thứ trang hiển thị; sửa lỗi lặp ở tầng chung.
- Mở: (1) /simplify style: observer document ô ngày, observer thuộc tính (bỏ qua có lý do); (2) critique 11 mục — Nhóm E (E-01 License + Owner, E-02 Ngân sách + Mua sắm, E-03 Hợp đồng + Giải pháp + Báo cáo) và Nhóm F (Cài đặt, thanh phạm vi Quy hoạch, form Sizing nhiều cột) còn ghi "todo", không thấy ghi xong; có thể đã phủ bởi critique 06/12 — chi tiết `git show b79dfa9:.vibe/ref/crit11/A-<mục>.md`. (Cờ tabs Trang chủ, sheet Thêm = G24, G25.)
- Đóng: gom hàm định dạng ngày cũ → `uiDateTime` (backlog).

## 03/12 Hồ sơ chứng từ (DB-01…DB-06, DOC-1)
- M: tải PDF scan tổng, AI đề xuất chia theo 12 loại tài liệu, người duyệt rồi tách, liên kết dự án / hợp đồng / đợt / Capex; checklist đợt lấy file từ hồ sơ.
- QĐ: AI `doc_split` mặc định tắt, tắt / lỗi → một đoạn `other`; pdf_sandbox tiến trình con có RLIMIT; tách lại giữ lịch sử (`superseded_at`); xoá đợt CASCADE liên kết (chấp nhận); có huỷ phân tích.
- Mở: (1) giữ cách chia khi sửa metadata (`doc_bundles.save_items`); (2) N+1 của `dbHydrate`.

## 01–05/12 Kho file S3 (blobstore pha 1–4)
- M: file và báo cáo lưu ở kho object S3 thay PVC RWX `/data/files` và cột nhị phân DB.
- QĐ: không MinIO (ngừng duy trì); client S3 chung boto3, kho chạy RustFS (`k8s/08-rustfs.yaml`); không Object Lock / versioning / lifecycle, app duy nhất quyết định xoá; luôn ghi kép (cột cũ + object), đọc object trước; `blob_backend` theo dòng; dọn mồ côi chỉ báo cáo; pha 4 làm rỗng cột sau khi so sha, sau cờ `BLOB_DB_RELEASE` (tắt mặc định).
- Mở: (1) xoá cột vật lý `report_archive.content` / `monthly_report_run.pdf` ở bản phát hành sau; (2) spike trên RustFS thật (init job xoay khoá); (3) /simplify chưa làm: hook xoá object trong `delete_chunked`, `staged_put` cho ghi kép, quy ước `blob_backend` ba bảng, layout FsStore, đọc kết quả check từ `job_runs`, bỏ đọc lại sau put, so khớp dạng luồng trong check. (PUT null về mặc định = G21; dọn tay xếp hàng leader = G20.)

## 05/12 Rà soát tồn đọng (BL-1, BL-3, BL-4) — Mở: (1) Nhật ký thay đổi `?ci=`: link từ thẻ đối tượng chưa làm.

## 06/12 Critique toàn dự án (CF-A…, PR-A / B / C1 / C2)
- M: sửa 3 P0 + mọi số liệu / kết luận sai, rồi P1 giao diện.
- QĐ: kết luận Điều hành = mức xấu nhất mọi mảng (thêm khối `outside` từ `ops_event_open` không gắn cluster / hệ thống + nguồn mất kết nối; lọc một vCenter thì bỏ khối ngoài); client thuộc hệ thống dùng RPO theo mức quan trọng, ngưỡng 26 / 72 giờ chỉ cho client ngoài hệ thống; trạng thái rỗng không pill AN TOÀN; ô tiền giữ `type=number` + dòng `data-money` dưới ô; thẻ đối tượng mở bằng một câu kết luận + pill.
- Mở: (1) Owner + showback Phân bổ ở 390 px vẫn `.table-scroll`; (2) BOM giữ chữ đang gõ dở khi response về; (3) giá showback mặc định theo biến môi trường (C-30 Q1); (4) bất đối xứng thang đo trong / ngoài cluster (đã hỏi chủ sản phẩm có chặn ở CẢNH BÁO không); (5) PR-C1 /simplify: `openTotal` gốc của `GET /spend/payments` trùng `global.openTotal`; mức datastore chưa lưu sẵn lúc đồng bộ; kết luận Điều hành đọc `sourceStatusCache` qua `typeof`; entity.js nhiều lớp chặn thẻ cũ (`hash0`, `enCi`, `mount.enD`); (6) PR-C2 /simplify: guard "chưa lưu" Hồ sơ chứng từ chưa gộp với `solTrackDirty` / `solMayLeave` (G-1 của Tài chính sẽ làm); menu "Khác" chưa dùng `popover`; `renderSubNav` / `markNav` nhánh riêng cho `PAGE_TAB_GROUPS`.

## 06/12 Excel VM theo hệ thống so kỳ trước (SD-1…SD-4)
- M: Excel "Danh sách VM theo hệ thống" tô VM mới, gạch VM đã bỏ so với kỳ rà soát gần nhất.
- QĐ: mốc = kỳ gốc gần nhất có nhãn khác kỳ hiện tại (hoặc `compare=`), gồm mọi kỳ con kể cả `/x`; `owners/inventory.build(compare=True)` một nguồn số.
- Mở: (1) luồng chỉ dùng bản nháp email (chưa có kỳ) — file ghi "Chưa có kỳ rà soát trước"; (2) PDF chưa có so sánh; (3) /simplify: `_chunks` ở itsm/fulfil.py + cmdb/registry.py, hook style theo dòng trong `_write_rows`, gộp `review._prev_decisions` với mốc so, `ReviewItem.signals_dict`.

## 06/12 Dọn code chết (DC-1) — QĐ: bỏ import phải grep cả `<alias>.<tên>`; giữ móc test `invalidate_*_cache`, `scheduler.sync_hardware_sources`, `proposal_doc.text_of`.

## 07/12 Ngân sách ↔ Hợp đồng (SL-1, SL-2) + Wizard từng bước (BW-1…BW-6) + Thư viện API (AL-1…AL-6)
- M: khoản ngân sách thấy hợp đồng / đã ký / đã trả; mỗi dòng ngân sách là một wizard có "Bước tiếp" + lối nhập dữ liệu cũ; mọi endpoint `/api` có nhóm + mô tả, client JS sinh tự động (quy tắc 13).
- QĐ: "Lịch thanh toán" = Σ amount đợt (không gọi là giá trị hợp đồng; giá trị hợp đồng nay là `value_amount`, xem PLAN.md); mức tổng = xấu nhất theo khoản; `spend/workflow.py` `steps` thuần + `for_lines` + `refs`; đợt `paid` legacy chỉ approver; importer `contract` khớp tiêu đề tiền / ngày trả chính xác; dòng gia hạn không có HĐ riêng dùng HĐ trên chuỗi `renewed_from` (≤ 5 bậc); `api_client.js` là file sinh, `/docs` đóng.
- Mở: (1) PDF / Excel tổng quan ngân sách chưa có số thực hiện (C-75); (2) hợp đồng nhiều năm / khoản gia hạn trong số thực hiện (C-72); (3) gộp menu Tài chính; (4) mục Inbox "dòng dừng ở bước quá N ngày"; (5) FK báo giá thắng ↔ hợp đồng; (6) gộp 3 kho file; (7) đợt legacy-paid không tick bù checklist (C-95); (8) gói Opex → hợp đồng bị chặn khi đã có HĐ cùng nhà cung cấp (hỏi chủ sản phẩm); (9) Capex detail gọi cả `by_line` + `for_lines`; (10) hợp đồng nhập (nháp, 0 phiên bản) → bước kế vẫn "Mở hợp đồng"; (11) mở hợp đồng trong khung thay hộp thoại và gộp `opex_items.contract_ref` — một phần đã làm ở Tài chính PR1 / D13, kiểm lại khi đóng PR2. (N+1 `dbHydrate` ghi ở Hồ sơ chứng từ.)

## Brief rời (không có PLAN riêng, đã làm)
N-06 hạn API key / mật khẩu nguồn + nhắc trước 14 ngày; BJ-01 job backup lọc + phân trang trong SQL; K-1…K-3 /simplify Mô phỏng sự cố, Backup, helper PDF dùng chung (`pdf_kit`); U-01 critique trang Bảo vệ endpoint; I-01 Nhu cầu hạ tầng đọc thêm IP / Subnet / Backup / Monitoring; B-07 logo + màu xanh HSC; T-49 PDF Mô phỏng sự cố lấp trang.
