# CHALLENGES — NS-4 nhập AOP FAD (17/12)
Gate 1 vòng 1: BLOCK.
## F1 [Blocker] `ico` một dòng FAD ↔ committed + renewal đếm 1,5 — Accepted: đích = tập dòng của khoản, chia số FAD theo base_net (D-NS4-6).
## F2 [Blocker] dòng `new` sinh Opex / Capex khi Áp dụng — Accepted (a): nguồn `fad` ngoài APPLIED_SOURCES; Depreciation mặc định skip.
## F3 [Major] `opex_items.budget_code` không giúp ghép — Accepted: bỏ cột; gợi ý theo l8_code kế hoạch này / năm trước + chọn tay.
## F4 [Major] revise mất l8_code — Accepted.
## F5 [Major] khoá idempotent vỡ — Accepted khác: nhập lại thay toàn bộ dòng `fad` (D-NS4-7).
## F6 [Major] đơn vị — Accepted cả 3 (D-NS4-3). F7 [Major] công thức không cache — Accepted (D-NS4-8). F8 [Minor] sha + rowVersion — Accepted.
Gate 1 vòng 2: BLOCK (chữ, không cần vòng 3) — F1 refresh xoá dòng fad → USER_SOURCES (D-NS4-10); F2 fad + ICO đếm hai lần →
fad chỉ cho dòng không đích + chặn commit (D-NS4-11); F3 mã lặp → nhiều dòng một đích; F4 chia bỏ dòng không included / stale (D-NS4-12);
F5 thực tế dòng fad = 0 → tài liệu, Hoãn gắn tay; F6 chỗ liệt kê nguồn → D-NS4-10; F7 CHECK pod cũ → ghi PR. Q2 VAT: code commit sau khi chủ SP trả lời.
Hết 2 vòng Gate 1: Opus chấp nhận mọi finding, không còn Blocker mở → sang code (ghi LOG).
## F9 [Minor] Làm mới sau nhập — Accepted: tài liệu + test. Q4 VAT → thẻ hỏi chủ SP. Q2 / Q3 (tỷ lệ ghép trên dữ liệu thật) → chọn tay là luồng chính.

# CHALLENGES — NS-3 phân bổ năm tài chính (17/12)
Gate 1 vòng 1: BLOCK.
## F1 [Blocker] committed phần năm + renewal cả kỳ = 1,5 lần; hai dòng xoá nhau khi Làm mới — Accepted: gộp 3a + 3b một PR, renewal chỉ phần năm, bỏ hoán đổi trong refresh, test refresh hai lần (D-NS3-5).
## F2 [Major] kế hoạch duyệt trước so với thực tế dồn tích — Accepted (ii): ghi chú trên trang; dòng đã Áp dụng so với cả khoản (D-NS3-6).
## F3 [Major] khoản renewed vắt năm sót committed — Accepted (D-NS3-5).
## F4 [Major] execution.for_report vỡ khi một khoản có hai dòng — Accepted: gộp theo mã, paid / scheduled theo năm của ngày (D-NS3-4).
## F5 [Major] quy tắc FY sửa tay bật ngoài ý — Accepted rẻ: form xoá ô FY khi đổi ngày bắt đầu; đổi tháng bắt đầu năm ghi tài liệu; không thêm cột.
## F6 [Minor] đếm khoản / nhãn phần năm / VAT hiệu dụng — Accepted (D-NS3-3, D-NS3-5, D-NS3-6).
## F7 [Minor] showback / danh sách / workflow theo fiscal_year — Ngoài phạm vi, ghi PLAN.
Gate 1 vòng 2: PASS WITH CONCERNS — N1 (renewal chỉ planned / active, bỏ one_time), N2 (manual đổi cơ sở → stale), N3 (renewal cộng phần năm
khoản nguồn khi không có committed), N4 (paid / scheduled phân theo tỷ lệ phần năm thay vì theo ngày), N5 (committed = cả tập OPEX_SPENT) Accepted
vào D-NS3-4..6; N6 chấp nhận + tài liệu; Q1 không buộc Làm mới, ghi chú trang đủ.
## Q1 năm đã đóng sổ đổi số — chủ SP đã chốt chia theo ngày (thẻ 17/12, ghi rõ số năm cũ đổi). Q2 lọc số tiền theo cả khoản. Q3 có kỳ thì kỳ thắng FY (như NS-2).
Gate 2: BLOCK.
## G2-F1 [Blocker] khoản 0 đ vắt năm → `money.split` chia 0, báo cáo 500 — Accepted: trọng số tổng 0 → phần cuối nhận cả; test báo cáo + money.
## G2-F2 [Major] cờ "cơ sở đổi" mất ở lần Làm mới thứ hai, áp mọi nguồn, không đếm — Accepted: chỉ committed / renewal, giữ cờ tới khi người sửa dòng (PUT xoá), đếm `stats.stale`; test Làm mới hai lần.
## G2-F3 [Minor] sửa dòng committed mất `grossExact` — Deferred (lệch vài chục nghìn đồng trên dòng số tay; làm khi có ca thật).
## G2-F4 [Minor] `vat_pct` bình quân vẫn gửi tờ trình — Accepted: nhiều thuế suất → `vat_pct` null; tài liệu + D-NS3-7 sửa chữ.
## G2-F5 [Minor] thực tế đếm hai lần khoản kế tiếp có dòng committed riêng — Accepted: bỏ khoản trong `committed_ids` khi đi chuỗi; test.
## G2-F6 [Minor] spend.js `prevStart` thành rỗng khi xoá ô ngày — Accepted.
## /simplify (4 góc) — sửa: `money.share` = `mul_minor`; renewal dùng `share`; `vat.avg_pct` dùng chung; `vn_g` thay `_pct_text`; kỳ nạp theo id khoản; `actuals` nhận fsm; execution gọn; cờ "cơ sở đổi" xoá trong `_apply_line` (cả Dùng giá hồ sơ); năm tài chính tự tính lại ở máy chủ thay JS (đủ mọi đường ghi) + test.
Bỏ qua (ghi PR): lọc số tiền trong SQL (cần đổi `keep`), `suggest` đọc Opex hai lần, `yearShares` đi qua dòng báo cáo, các ô "số khoản" khác nhau (dòng / khoản) ở báo cáo, ghi chú thực tế lặp web + Excel, cờ `BASE_CHANGED` trong `detail` thay vì cột riêng.

# CHALLENGES — NS-2 VAT theo kỳ (17/12)
Gate 1: BLOCK (nhẹ, sửa plan).
## F1 [Blocker] lịch VAT trong app_settings vượt 255 ký tự — Accepted: bảng `spend_vat_rates` (D-NS2-2).
## F2 [Major] PUT không `periods` ghi đè tổng / Hoàn tác lệch — Accepted: khoản có kỳ bỏ qua tiền của body, cờ `periodsMismatch`, snapshot có kỳ, spOpexBody mang kỳ.
## F3 [Major] vat_pct bình quân làm dòng committed lệch 38.444 đ — Accepted: `grossExact` cho committed (D-NS2-8); renewal → NS-3.
## F4 [Major] gia hạn mang VAT bình quân — Accepted (D-NS2-6).
## F5 [Minor] biên tin cậy kỳ / route gợi ý / delete children — Accepted (D-NS2-9, D-NS2-1).
## Q1 năm của kỳ — Opus chọn: theo ngày của kỳ, lưu cột `fiscal_year`; FY sửa tay của khoản chỉ cho kỳ ngầm (NS-3).
## Q2 khoản cũ không kỳ — NS-3 chia theo ngày lúc đọc; số đổi khi bấm Tách là chủ ý (số tay thắng).
## Q3 số NCC lệch chia ngày — chấp nhận, gợi ý chỉ là điểm xuất phát.
## Q4 đổi tháng bắt đầu năm sau khi có kỳ — chỉ ghi tài liệu.
## A2 khôi phục sao lưu cũ không có bảng kỳ — thêm test ở T2.

Gate 2: PASS WITH CONCERNS.
## G2-F1 [Major] Hoàn tác sau khi thêm kỳ không trả tiền cũ — Accepted: `spOpexBody` gửi `periods: []` khi chi tiết đã nạp không có kỳ.
## G2-F2 [Major] Tách lại dùng VAT bình quân — Accepted: mặc định = thuế suất kỳ cuối; Bỏ tách kỳ đặt VAT = kỳ cuối và tính lại tiền sau VAT (trả lời Q2).
## G2-F3 [Major] fiscalYear tính lại thay vì cột đã lưu — Accepted: `period_view` dùng cột đã lưu; test đổi tháng bắt đầu năm.
## G2-F4 [Major] lỗi tiếng Anh từ vat.py — Accepted: thông điệp tiếng Việt; test.
## G2-F5 [Minor] NaN / năm 1999 → 500 — Accepted: so sánh trong try, kỳ ngoài 2000–2100 → 400; test.
## G2-F6 [Minor] thiếu test khôi phục backup cũ — Deferred NS-3 (đọc code: bảng vắng không bị xoá, CASCADE trên PG).
## G2-F7 [Minor] lịch thuế suất không khoá lạc quan — Rejected: chỉ admin, ít sửa, audit có before / after; ghi PR.
## G2-F8 [Minor] vẽ lại bảng kỳ mất focus khi Tab — Accepted: chỉ cập nhật ô VAT + tổng, không vẽ lại.
## G2-Q1 tờ trình in VAT bình quân 9,34 % cho khoản có kỳ — Deferred NS-3 (rà mẫu tờ trình + báo cáo Opex cùng phân bổ năm).

# CHALLENGES — NS-1 NCC tuỳ chọn khi Opex Dự kiến (17/12)
Gate 1: PASS WITH CONCERNS.
## F1 [Blocker] `dc_assets.opex_links` INNER JOIN NCC → khoản Dự kiến không NCC biến mất khỏi phủ bảo hành — Accepted: outerjoin + test (NS1-T1).
## F2 [Major] D-NS4 ghi NCC ngược lúc tạo hợp đồng nháp — Accepted hướng (a): không ghi ngược; tạo hợp đồng gắn Opex bắt buộc NCC (nhập > báo giá > khoản); confirm / reactivate khoản thiếu NCC lấy NCC của hợp đồng gắn nó nếu đúng một NCC, ngược lại 409. Hợp đồng gắn Capex giữ như cũ (NULL được).
## F3 [Major] importer: thứ tự lỗi + khoá chống trùng — Accepted: không ghép chuỗi khi `vendorName` rỗng; lỗi "thiếu NCC" đặt ở vòng cuối khi trạng thái ≠ planned; chống trùng "cả hai không NCC" so bằng `not vendorName`; test ca NCC mới.
## F4 [Minor] đường thứ ba tới active (`unmark_renewed`) + CHECK báo sai nghĩa — Accepted: helper chung cho transition / unmark_renewed; pod cũ trong lúc rollout chấp nhận (ghi PR).
## F5 [Minor] migration — Accepted: ghi bước kiểm `pg_constraint` sau deploy vào mô tả PR; SQLite dev cũ giữ NOT NULL ghi tài liệu.
## F6 [Minor] giao diện ngoài phạm vi — Accepted: pill "Thiếu nhà cung cấp" ở spend_plan.js đổi nghĩa (không còn bị bỏ), ô NCC hợp đồng `required` khi khoản chưa có NCC, tài liệu.
## Q2 tờ trình với khoản không NCC — Accepted: test không in "None".
Gate 2: PASS WITH CONCERNS.
## G2-F1 [Major] test `opex_links` đòi None, code trả "—" — Accepted: giữ "—" ở service (frontend `esc(o.vendor)` không có fallback), sửa test.
## G2-F2 [Major] khoản Dự kiến không NCC bị Ngừng thì ngõ cụt — Accepted (a'): Kích hoạt lại khoản không NCC trả về Dự kiến; test.
## G2-F3 [Minor] nhập hợp đồng Excel gắn Opex không NCC — Accepted: lỗi dòng khi khoản chưa có NCC và file không ghi NCC.
## G2-F4 [Minor] PUT thiếu khoá vendorName xoá NCC — Accepted: sửa khoản chỉ đụng NCC khi body có `vendorId` / `vendorName`; test.
## G2-F5 [Minor] dòng lỗi thiếu NCC vẫn chiếm khoá `seen` — Deferred (ca hiếm; người dùng sửa file).
## G2-F6 [Minor] nới assert audit — Accepted: mốc `max(AuditLog.id)` trước apply, giữ `== 1`.
## G2-F7 [Minor] form hợp đồng chưa `required` — Rejected một phần: chỉ đổi placeholder (danh sách mã không mang NCC; server trả 400 vào ô `vendorName`), D-NS7 sửa lại.
## G2-Q1 khoản Dự kiến không NCC rồi nhập Excel cùng nội dung + ngày có NCC → hai khoản — Accepted: cảnh báo ở xem trước, không tự gộp.
## G2-Q2 kế hoạch đã áp dụng trước bản này: bấm Áp dụng lại sẽ tạo Opex cho dòng từng bị bỏ — ghi mô tả PR (đúng ý D-NS5).

# CHALLENGES — DG Nhóm thiết bị + xoá mã cũ (16/12)
Gate 1: BLOCK → F1 nhập lại Excel trùng (D7), F2 đổi nhóm đổi CI (D8), F3 pod cũ / rollback (D4), F4 bỏ bảng (D1), F5 nhãn thô, F6 nhóm mồ côi — Accepted hết.
Gate 2 vòng 1: PASS WITH CONCERNS.
## G2-F1 [Major] D12 làm phình `missing` — Accepted: `cats` lấy từ nhóm của file trước khi ghi đè; test.
## G2-F2 [Major] xoá mã cũ, thiết bị khoá `sn:` bị đè mã / tạo trùng — Accepted: khớp dự phòng SN + tên (thay cho khớp `sn:` bỏ đoạn nhóm, gộp D7), thiết bị khoá `sn:` đã có mã thì Excel không đè mã ICO; test hai ca.
## G2-F3 [Major] tên sheet khớp đúng thắng ô — Accepted: ô rồi sheet, mỗi nguồn exact rồi từ khoá; test.
## G2-F4 [Minor] tên nhóm trùng mã nhóm khác — Accepted: cấm.
## G2-F5 [Minor] audit xoá mọi mã cũ chỉ 50 mẫu — Accepted: ghi đủ (id, tên, mã cũ).
## G2-F6 [Minor] loại thuộc nhóm mồ côi không lưu được — Accepted: giữ nhóm hiện tại như `save_manual`.
Gate 2 vòng 2: PASS WITH CONCERNS.
## R2-F1 [Major] giữ mã ICO cho thiết bị khoá `sn:` nuốt im lặng tag Excel sửa — Accepted: vẫn giữ mã ICO nhưng báo ở xem trước (`kept` → dòng lỗi "Giữ mã … của ICO, file ghi …"); dấu nguồn gốc mã (cột mới) Deferred.
## R2-F2 [Minor] save_kind thiếu nhóm → 500 — Accepted.
## R2-F3 [Minor] mã nhóm mới trùng tên nhóm khác — Accepted.
## R2-F4 [Minor] khớp SN + tên với serial rác — Accepted: bỏ qua `is_junk_serial`.
## Q2 ô ghi rõ "Khác" không kéo thiết bị về Khác — Accepted as is (D12, đổi nhóm ở form).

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

## Gate 2 (Fable 15/12: PASS WITH CONCERNS, không Blocker / Major)
- C-19 [Minor] kind không phải chuỗi → 500: Accepted, `isinstance(kind, str)` + test.
- C-20 [Minor] pod cũ để lại `face` khi bỏ rack: Accepted một phần — `place` chỉ dùng lại `face` khi thiết bị đang ở rack; còn lại ghi PR.
- C-21 [Minor] sơ đồ theo mặt vs khối trống cả hai mặt: Accepted, tip ở KPI "Khối trống lớn nhất".
- C-22 [Minor] `place` kiểm face trước nhánh bỏ rack: Accepted, dời xuống.
- Q1 tấm che đè máy → tủ VƯỢT NGƯỠNG: giữ (chồng U là lỗi vị trí), nêu trong PR.

## AT Gate 2 (backend, 15/12) — PASS WITH CONCERNS, không Blocker
- F1 [Major] ghép theo tag bỏ qua SN → Accepted (AT-T05: bỏ ứng viên khi SN khác).
- F2 [Major] ghép theo prev + import-new qua bất biến trùng → Accepted (vòng ghép prev; dòng new trùng mã → lỗi dòng). Ca "mã trung gian bị đổi tay rồi đổi lô" chấp nhận, ghi tài liệu.
- F3 [Major] tiêu đề mới nuôi category_of → Accepted (chỉ cột category như cũ).
- F4 [Major] thiết bị không tag: khoá sn: tính lại theo giá trị hiện tại khi vẫn không tag; khoá tag: đóng băng → Accepted.
- F5 [Minor] make_asset_code dựng owners một lần → Accepted; listing suggest_kind → Rejected (vài trăm thiết bị × 9 loại, không đo được).
- F6 [Minor] KindInUse + IntegrityError → 409, sort → Accepted; xoá hết loại quay về mặc định → chấp nhận, ghi tài liệu.
- F7 [Minor] recode áp kèm `expect` → Accepted. F8 test bổ sung → Accepted. D3 "cảnh báo dòng" khi loại không khớp → bỏ (để trống im lặng, gợi ý loại xử lý sau).
- Q2 kind mồ côi sau restore → chấp nhận (hiện mã). A1 rollback sau đổi mã → ghi tài liệu cùng mục rollout.

## AT Gate 2 (giao diện + AT-T06, 15/12)
- F1 [Major] test_settings_keys_classified đỏ vì router ghi app_settings → Accepted: `dc_assets.set_template`, router chỉ gọi.
- F2 [Major] form Sửa xoá ngầm kind / siteId khi danh mục chưa nạp → Accepted: không gửi hai khoá khi `dcState.kinds` null; loại mồ côi có option riêng.
- F3 [Minor] Xem trước hiện thẻ HTML thô (uiNote escape) → Accepted.
- F4 [Minor] Sinh mã dùng site đã lưu dù form để trống / rack thắng im lặng → Accepted: form luôn gửi `siteCode` (rỗng = bỏ site đã lưu), ghi chú khi rack thắng; test mới.
- F5 [Minor] nhập Excel đổi tên thiết bị không tag làm mất site_id / kind gán tay → Deferred (hệ quả D0: đổi tên = thiết bị mới; làm khi có ca thật).
- F6 [Minor] chữ token {site}, maxlength 128, tài liệu thiếu ý → Accepted. Đổi tên loại không vẽ lại danh sách tới khi tải lại → Deferred (nhỏ).
- Q1 site tay vs rack: giữ rack thắng (D7b), form báo khi khác.

## AT /simplify + security review (15/12)
- /simplify (4 góc) → AT-T07: sinh mã một thiết bị + gán loại theo gợi ý chuyển vào `dc_assets.py` (`make_code`, `kind_suggestions`), dùng chung `_facts` / `next_free_code` / `_site_ctx`, `code_taken` chỉ nhận index, `_holders` một truy vấn SQL thay tải cả bảng, `match_kind` tiền xử lý cụm từ, `_audit` dùng chung, bỏ khoá `sites` thừa. Chưa sửa (ghi PR): chuẩn hoá tag ở racks/importer (`norm_text`) và cmdb (`norm_serial`) khác `_norm_code`; quy tắc loại → nhóm chỉ ở form; các `opt` cục bộ có từ trước.
- Security: không có lỗ khai thác được. Sửa: dòng Excel khớp thiết bị cũ không được nhận tag mới đang thuộc thiết bị khác (tag hai máy đã dùng chung từ trước thì giữ); `sort` kẹp ±9999; id chỉ nhận số ASCII; mẫu mã khôi phục từ backup không hợp lệ → dùng mặc định.

## NS-4 Gate 2 (17/12): BLOCK → sửa hết
- F1 [Blocker] nhập lại đổi đích, số FAD nằm hai dòng — Accepted: dòng ICO mang mã của dòng ico/fad lần này mà không được ghi → về `auto`, bỏ mã (`reset` trong kết quả); mã chỉ đổi một phần → 400; dòng `skip` giữ nguyên. Thay luật chặn `fad` cũ. Test.
- F2 [Major] gợi ý theo tên khoá `fad` — Accepted: chỉ khoá khi gợi ý theo L8 / năm trước (`locked`), bỏ `blockedBy`, mặc định không gợi ý = `fad`.
- F3 [Major] mã L8 lặp đổi kết quả khi nhập lại — Accepted: mã có ở > 1 dòng file không dùng để gợi ý. Test.
- F4 [Major] kiểm tỷ lệ commit khác preview — Accepted: cả hai dùng tổng file (`_file_total`). Test.
- F5 [Minor] kiểu xấu → 500 — Accepted: kiểm dict / list số nguyên / bool, `bump_version` bắt OverflowError. Test.
- F6 [Minor] câu "trên N dòng" sai — Accepted: bỏ. F7 [Minor] dòng La Mã có mã L8 — Accepted: coi là dòng dữ liệu. Test.
- Q1 VAT dòng đích — Accepted cùng câu trả lời "sau VAT": quy net theo VAT từng dòng nhận (null → VAT lịch). Test 8 %.
- Q2 Làm mới sinh renewal mới cho khoản đã nhận FAD → Deferred (chỉ khi khoản đổi trạng thái; ghi PR).
## NS-4 Gate 2 v2 (17/12): PASS WITH CONCERNS → sửa
- F1 [Major] dòng stale trong đích vẫn tính tổng — Accepted: dòng "cơ sở đổi" là đích dùng được (ghi số FAD xoá cờ); dòng "không còn nguồn" còn included trong đích / cần reset → 400. Test.
- F2 [Major] mã lặp ghép tay bị dời khi nhập lại — Accepted: mã lặp đang nằm trên dòng ICO included → mặc định `ico` đích trống, người dùng phải chọn. Test.
- F3 [Minor] skip một dòng cùng đích làm mất số — Accepted: tài liệu ghi rõ dòng ICO được ghi lại bằng tổng lần này.
- F4 [Minor] nhánh vat_pct None chết — Accepted: bỏ. Preview hiện net theo VAT lịch, commit theo VAT dòng — chấp nhận, giao diện có ghi.
- Q1 FAD chỉ lập phần gia hạn? → Deferred: hỏi chủ SP khi có số thật (ghi PR).
