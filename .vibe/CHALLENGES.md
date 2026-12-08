# CHALLENGES — Tuân thủ agent tiêu chuẩn

## C-01 [Blocker] Ghép agent ↔ VM sai tầng
- Nguồn: Gate 1. `match()` cần VM + `net_iface`; hiện chỉ `cmdb/builder.py` (leader) ghép (khuôn `_zabbix` / `_endpoint`).
- Quyết định: Accepted. Thêm bước `_agents` trong `cmdb/builder.py` ghi `attrs.agents.<code>` lên CI VM; `compliance.py` chỉ đọc CI VM active + bảng agent. Hàng ma trận lấy từ CI. A-01/A-03 thêm builder vào phạm vi (Cao).

## C-02 [Blocker] MEEC xác thực + `som/computers` gồm cả máy chưa cài
- Nguồn: Gate 1 (nghi ngờ, chưa thử máy thật).
- Quyết định: chờ người dùng chốt phiên bản (on-prem / cloud). Mặc định: on-prem, admin dán authtoken tạo sẵn (không login qua API), chỉ GET, whitelist path; parser chỉ nhận `installation_status == 22`; HTTP 200 + `status: error` = lỗi, giữ dữ liệu cũ.

## C-03 [Major] Thiếu ô "chưa xác định"
- Quyết định: Accepted. Thêm ô `unknown` (ghép ambiguous / CI chưa dựng / nguồn không ok) — không vào mẫu số, đếm riêng. % chỉ công bố khi nguồn `ok`. Ô `ok` ghép theo tên ngắn mang dấu "ghép theo tên", báo cáo đếm số ô loại này. Ghim tay: Deferred.

## C-04 [Major] Mẫu số Sophos lệch P01
- Quyết định: Accepted. Đưa `_protected_vm` (correlation/rules.py) ra chỗ dùng chung; thêm ô `na` theo quy tắc (appliance / vCLS / VM mới < 7 ngày / HĐH ngoài phạm vi agent) tách khỏi `exempt`. Mẫu số = VM − na − exempt. Test: số thiếu Sophos của ma trận = `kpi.vmsMissing`.

## C-05 [Major] Fleet: IP `/nn`, giới hạn 10.000, space/basePath, unenrolled, re-enroll
- Quyết định: Accepted. Parser cắt `/nn`; `perPage` 500, vượt 10.000 = lỗi rõ; ô đường dẫn gốc (space); `unenrolled` = bỏ; nhiều bản ghi một máy → check-in mới nhất; `error`/`degraded` = ok kèm nhãn "lỗi agent" (Deferred tinh chỉnh). Fixture theo tài liệu hãng, spike trên máy thật khi người dùng cấp quyền.

## C-06 [Major] Hai PDF cùng path → `exports.find` lẫn
- Quyết định: Accepted. Hai path riêng `/api/agents/report-technical.pdf`, `/report-executive.pdf`.

## C-07 [Major] Bước nối thiếu
- Quyết định: Accepted, đưa vào brief A-02: `routers/sources.py FAMILY_OF_KIND`, `ai_platform._source_names`, `views/sources.js` (SRC_FIELDS, nhãn, payload), chip nhóm `app.js`, `api_catalog.GROUPS`, test hết hạn credential. Thẻ VM: ngoài phạm vi (Deferred). Tên gói: `std_agents/` (tránh nhầm `.claude/agents/`).

## C-08 [Minor] Miễn trừ + đổi tên miền
- Quyết định: miễn trừ khoá theo CI VM, `require_admin`, ghi tài liệu. Đổi tên: sửa cả `dr.js`, `owners.js`, `owner_scope.js`, MASTER, docs, DESIGN.md (+ `/impeccable document`); ui_audit rail 76 px + tab đáy. Nhãn entry giữ "Tuân thủ" (người dùng chọn), tab "Agent tiêu chuẩn".

## C-09 [Major] Gate 2 A-01: số liệu sai im lặng + whitelist Fleet
- F1 thiếu `total` dừng trang 1 → Accepted: không có `total` hợp lệ thì đọc tới trang ngắn / rỗng (A-01c).
- F2 dedupe theo tên ngắn gộp nhầm → Accepted: khoá `norm_fqdn(hostname)`; chỉ gộp re-enroll khi cùng tên đầy đủ VÀ (chung MAC hoặc một bên không MAC) (A-01c).
- F3 `base_path` không kiểm → Accepted: chỉ đoạn `[A-Za-z0-9._~-]+`, cấm `..`; A-02 kiểm lại khi lưu nguồn (cả host).
- F4 key ngoài ASCII → lỗi rõ; F6 `_int` an toàn + giữ `detail` đã `_clean`; F7 báo "đọc N bản ghi, 0 hợp lệ"; bỏ `kbn-xsrf`, bỏ index thừa (A-01c).
- F5 MAC nhiễu → `norm_macs` bỏ `is_noise_mac` (A-01c); IP nhiễu lọc ở builder bằng `is_noise_ip` (ghi brief A-03).
- Q2 sortField Fleet: Deferred tới spike máy thật. A3 NUL trong hostname: `_text` bỏ ký tự điều khiển (A-01c).

## C-10 [Major] Gate 2 A-02
- F1 form Zabbix mất ô Giao thức → Accepted, sửa: phần tử dùng chung hiện khi kind có `zbx` hoặc `std`. Kiểm bằng ui_audit ở A-05.
- F2 trùng mã elastic / pmp / sdp xoá dữ liệu nhau → Accepted: 409 khi tạo trùng mã trong nhóm; `store` xoá theo key + kind. Test.
- F3 Đồng bộ ngay không đọc lại kho SDP → Accepted: `force` bỏ ngưỡng 6 giờ. Lỗi kho SDP hiện ở trang tuân thủ (chip nguồn) — A-05.
- F4 deadline / SourceBusy log: Deferred (đo trên máy thật, Q1 số workstation). F5 đổi host giữ key: có sẵn ở mọi nguồn → Deferred, ghi PLAN Hoãn.
- F6 test thiếu: thêm test trùng mã; còn lại Deferred. F7 tài liệu: A-06 (thêm `fqdn` vào Masker: Deferred).

## C-11 [Major] Opus kiểm A-03
- "VM mới < 7 ngày = na" làm bản cài mới toàn `na` một tuần → chỉ tính VM mới khi sổ CI cũ hơn VM ≥ 1 ngày. Test.
- `byName` gán cả ghép chỉ theo IP → đổi thành `weak`: "name" | "ip" | None, UI ghi "ghép theo tên" / "ghép theo IP". Test.
- Fleet `degraded` / `error` = stale (không ok); Sophos không xét health — giữ (đơn giản, khớp "có agent online"). `isTemplate` không có trong data_access: Deferred.

## C-12 [Blocker] Gate 2 A-03
- F1 gộp 3 kind vào một `match()` → MAC/IP chung bị loại, tụt về tên / ambiguous → Accepted: `match()` riêng từng kind, `vm_in` dựng một lần. Test cùng MAC ở 2 kind + 2 VM trùng tên → high theo mac. (A-03b)
- F2 cột SDP đọc trạng thái phiếu → Accepted: ok của `sdp` từ `StdAgentSourceState` kind sdp (`state_of` ngưỡng 3 × 6 giờ); test `_sources` không mock. (A-03b)
- F3 Sophos lệch `kpi.vmsMissing` → Người dùng 08/12: hai số phải luôn bằng nhau → D14, task A-03c.
- F4 VM đã xoá còn trong ma trận tới 7 ngày → Accepted: lọc `last_seen` ≥ max(last_seen VM) − 2 giờ. (A-03b)
- F5 `_vm_inputs` 3 lần → dựng một lần ở `collect()`; `lastCheckin` trên attrs làm tròn theo ngày (giảm UPDATE); `build` chọn cột + lọc phạm vi trong SQL. Cache: Deferred. (A-03b)
- F6 một nguồn lỗi xoá cả cột → Accepted: chỉ ô chưa ok thành unknown; VM có ô missing/stale tính "chưa đủ" dù có ô unknown. (A-03b)
- F7 nhánh `weak == "ip"` không thể xảy ra → bỏ, `weak` chỉ "name". Miễn trừ: gia hạn = UPDATE, hiện dòng của CI retired (A-04).
- Q2 Fleet `updating` / `enrolling` → tính như online nếu check-in còn hạn. (A-03b)

## C-13 Gate 2 A-03c + A-04 (commit 0d44050)
- F1 [Blocker] nguồn Sophos lỗi → 100 % / 0 VM thiếu: Accepted → A-03f (nguồn không ok: pct/level None + `sourceOk` false, `_overall` bỏ cột đó; endpoint: coveragePct None + ghi chú, danh sách thiếu = finding P01 đang mở). Q1 tự quyết theo mặc định an toàn.
- F2 [Major] Tổng hợp tài sản đếm khác: Accepted → A-03f (`licensing/summary` lấy cột Sophos của compliance). Q2 = có.
- F3 match_pending đếm hết VM thiếu: Accepted → A-03f. F4 IP / HĐH dự phòng từ `c.cis`: Accepted → A-03f.
- F5 tính lặp + prepare không try: Accepted → A-03f. F6: `code None` + chữ "7 ngày" → A-03f; lệch tạm thời khi miễn trừ / vCenter lỗi → ghi tài liệu A-06.
- F7 strip lý do, IntegrityError, hạn theo ngày giờ VN: Accepted → A-03f; created_by ghi đè: Rejected (audit giữ người đặt ban đầu).
- F8: `unmatched` → A-03d, trang → A-05; Excel ghi phạm vi owner → A-03f. Q3 (đợt P01 mới lần đầu) → ghi mô tả PR.

## C-14 Gate 2 A-03d + A-03e
- F1 [Major] từ mặc định khớp chuỗi con (mariadb → "aria"): Accepted → A-03g (khớp theo token / tiền tố). Q1 (ép VM vào lại phạm vi): Deferred — sau F1, chờ dữ liệu thật.
- F2 [Major] quy tắc quá rộng im lặng: Accepted → A-03g (`matched` mỗi quy tắc ở GET/PUT, audit ghi cả danh sách, bảng "VM không áp dụng" + lý do ở PDF kỹ thuật / Excel; UI cảnh báo khi một quy tắc khớp > 20 % VM — A-05/A-05b).
- F3 [Major] match_state mất sau đồng bộ / lô hỏng khi id đổi: Accepted → A-03g (store mang match_state sang theo agent_id; UPDATE Core không kiểm rowcount; `agentsPending`).
- F4 [Major] `_reverse` chạy mọi build, máy trạm lấn át: Accepted → A-03g (`build(reverse=False)` mặc định, chỉ router bật; `agentsWorkstation` tách khỏi unmatched, không liệt kê; lọc NetIface theo source_key).
- F5 JSON > 255: Accepted → 422. F6 PUT đồng thời / audit tách commit / thông báo IntegrityError: Accepted → A-03g.
- F7 nhánh chưa phát hành (A1 đúng — std_agents chưa lên main): Accepted → bỏ dòng additive + RETIRED_CHECKS, CHECK giữ tên gốc; bỏ cột không ai đọc `match_reason`, `ci_id`.
- Q2: `agentsMatched` đếm agent ghép với mọi VM (cả VM tắt) — ghi tài liệu A-06.

## C-15 Gate 2 A-05 (giao diện) + pending
- F1 [Major] miễn trừ hàng loạt lỗi giữa chừng: Accepted → A-05b (POST `/exemptions/batch` {ciIds ≤ 500, agents, reason, expiresOn} một transaction / một audit, như `/appliances`; Q1 tự quyết).
- F2 [Major] chọn giữ VM bị lọc ẩn: Accepted → A-05b (cắt `sel` theo lọc, hộp thoại liệt kê tên + IP, không reset limit khi chọn tất cả).
- F3 [Major] mẫu số cảnh báo 20 %: Accepted → A-05b (`vmTotal` từ `rule_counts`; "Đang khớp" chỉ cho dòng chưa sửa).
- F4 [Major] `_pending` không lọc nguồn đã cấu hình: Accepted → A-05b; pending không đè nguồn lỗi thật; Q2: `sophos_missing` trả None khi Sophos pending (P01 tạm dừng, không đóng / mở lại). Giới hạn thời gian pending: Deferred (cột vẫn ghi rõ "chờ ghép"; dựng CI lỗi đã có job_runs).
- F5 sắp xếp tự viết, không bàn phím: Accepted → dùng `applySort` / `bindSortableHeaders`. F6 lỗi tải tab: Accepted. F7 lọc ngầm tab không khớp: Accepted (ô tìm riêng / bỏ q). F8: chi tiết ô Đạt, chặn > 500 VM ở UI, ẩn nút Cài đặt với non-admin: Accepted; IP của ứng viên + ứng viên HSOC/PMP/SDP: Deferred (cần lưu candidates trên std_agent_host).
