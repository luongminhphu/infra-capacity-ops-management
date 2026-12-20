# CHALLENGES — DX-5 Liên thông dữ liệu (21/12)
- Gate 1 PASS WITH CONCERNS. F1 [Major] IPAM theo serial = 0 % khi nguồn không khai cột serial → Accepted: chỉ áp dụng khi có `ipam_host.serial`, nhãn "theo serial"; ghép theo IP hoãn (cần IP iDRAC của thiết bị, làm cùng K5). F2 [Major] owner theo `records` không alias → Accepted: đích = records ∪ `serial_index.ci_id` của dòng chạy, test alias. F3 [Major] `serial_index` trễ / dòng cũ → Accepted: phía sổ + Opex đọc trực tiếp, `serial_index` chỉ cho nguồn ngoài. F4 [Major] bảo hành hai định nghĩa → Accepted: `evaluate` + Dell, như nhau với mọi người; Opex chỉ ẩn cột. F5 [Major] mẫu số không xét nguồn → Accepted: áp dụng theo nguồn khai, "thấy chạy" như S02 + miễn trừ S02 ignored. F6 [Major] storage cha + controller con → Accepted: khoá gồm thành phần. F7 [Minor] S01 → Accepted (visible, trừ đã có, controller → thành phần, admin). F8 [Minor] → bỏ pill mức ở kết luận; owner "n/m VM". F9 [Minor] → đếm dòng, qty>1 không serial = không áp dụng. Q1 K3 tối thiểu → Rejected trong PR này: dùng đúng `opex_links`/`evaluate` của trang Thiết bị (cùng số với 4 nơi DCIM); alias cho Opex = K3, đổi số Thiết bị / DC5 → hoãn. Q2 tách theo nhóm → hoãn. Q3 → ghi chú nguồn lỗi.

- Gate 2 PASS WITH CONCERNS. F1 [Major] Thấy chạy không xét nguồn khai → Accepted: như S02, nhóm → family (server: ảo hoá / OME, storage: storage), không family nào được khai → `na`; test. F2 [Major] Opex lọc / mẫu số → Accepted: Opex `na` cho lô không serial + máy giữ không bảo hành; người xem Chi phí thấy cả dòng chỉ thiếu Opex (x/y không đổi); test. F3 dcForm khi chưa nạp sổ → Accepted (`dcLoad` trước `dcForm`, sửa luôn racks.js). F4 nguồn `never` → ghi chú; S01 tạm dừng: không cần (sổ rỗng thì trang rỗng). F5 `serial_index` không lọc `last_seen` → Deferred (dòng cũ ≤ `cmdb_retire_days`, ghi tài liệu). F6 truncated → câu kết luận + Excel ghi "(chưa xét hệ thống & owner)". F7 độ rộng Excel động, bộ lọc về "Thiếu bất kỳ" khi cột mất, dùng lại `all_keys`, chọn dòng chạy ổn định. Q1 hiệu năng không cache → Deferred (đo khi có dữ liệu thật). Q2 server không giám sát → giữ lối "bỏ qua S02".
- /simplify: sửa — `RUN_FAMILIES` dùng chung S02 (`correlation/rules.py`), đọc `SerialIndex.family` (bỏ bảng ref→family), `_active` → `_in`, `_owner_cells` trả `truncated`, biến `miss` thay closure, bỏ `GROUPS` chết, thành phần một truy vấn (không `IN` id), câu kết luận `verdict` từ backend cho trang + Excel, độ rộng Excel theo spec cột, `dcCreate` trong `dc_assets.js` (nạp sổ rồi mở form, dùng ở Liên thông + Sơ đồ & tủ), thanh % dùng `.bar`, `_site_ctx` → `site_ctx`. Bỏ qua (ghi PR): gom chuỗi owner với `overlay._roots/_owners` + `dc_profile._targets` (khác `ROOT_KIND`), `dell_coverage` (khác chuẩn hoá tag), đọc `dc_rack` 2 lần, cache `build`, `dcLoad` nặng cho form, `_in` lên `cmdb/registry`, KPI "đủ" chung với `correlation.service.devices`, helper test trùng overlay.
- /security-review: không có phát hiện (route `get_current_user`, Opex / finding qua `spend_ok` + `visible`, escape đủ, Excel qua `_write_rows`).
# CHALLENGES — DX-4 Lớp phủ sơ đồ phòng (20/12)
- Gate 1 PASS WITH CONCERNS. F1 [Major] BFS "thăm một lần" + trần cắt âm thầm → Accepted: lan tập nhãn, bỏ protected_by, trả truncated, test VM từ 2 tủ. F2 [Major] thành phần → Accepted (gốc gồm thành phần, bỏ máy thanh lý). F3 [Major] đếm trùng sự kiện / root → Accepted (như dc_profile._events, sự cố có root vật lý tính). F4 [Major] luật mức viết lại → Accepted: dùng thẳng `evaluate`, bỏ ngưỡng 90 ngày (Q2). F5 weak → đếm riêng. F6 lọc active → Accepted. F7 ghi chú khi bộ lọc Owner bật → Accepted. Q1 tách qua máy chủ / qua lưu trữ → Accepted. A2/A3 ghi nhận.
- Gate 2 PASS WITH CONCERNS. F1 [Major] tủ toàn máy thiếu ngày hiện AN TOÀN → Accepted: mức tuổi chỉ từ máy có kết luận (`noData`), không có thì None → tag *Chưa đủ dữ liệu*; test. F2 [Major] trần 5.000 chung cho cả site, ô cắt vẫn ra "không có" → Accepted: trần riêng `overlay.MAX_NODES` 20.000, khi `truncated` ô Sự cố / Owner rỗng hiện *Chưa đủ dữ liệu*. F3 [Minor] thành phần đặt ở tủ khác bị tính về tủ cha → Accepted (`rack_id IS NULL`), test. F4 [Minor] đổi site nhanh kẹt "đang tải" → Accepted (đếm lượt `ovGen`). F5 aria đếm trùng → `systems`; bỏ `topCriticality` chết; pill "Không có" → AN TOÀN. Q1 mức lớp Bảo hành = mức thiết bị → giữ D2, chú giải ghi rõ.
- /simplify: sửa — `systems_of_vms`, `_in_site`, `today_vn`, `_devices` trả `{asset_key: rack}` (bỏ một truy vấn), dạng rỗng một hàm, `skip` mặc định `()` (overlay tự truyền), JS: `uiLevelPill`, `rkULine` / `rkPowerLine`, lớp Tổng thành một ca của `rkLensCell` (một template ô), xoá `ov` trong `rkLoad` + `rkRender` tự nạp lớp phủ, `maxAgeText` từ backend (bỏ `rkAgeText`). Bỏ qua (ghi PR): `opex_links` lọc serial bằng Python (helper cũ), gom "sự cố + sự kiện lẻ" với `dc_profile._events`, gom tra `records` với `dc_profile._targets`, cache lớp phủ theo site, memo cạnh trong `reach_grouped`, tách mức tuổi / bảo hành riêng trong `evaluate`.

# CHALLENGES — DX-2 Hồ sơ thiết bị 360° (20/12)
Gate 1 (fable-critic): PASS WITH CONCERNS, không Blocker.
- F1 [Major] `walk` cắt 300 mọi loại → KPI / bảng VM sai với storage → Accepted (D2, D3): tách `impact.reach` trả đủ tập, KPI trên tập đầy đủ, chỉ cắt lúc hiển thị; test storage > 300 node.
- F2 [Major] server đã có `topology` → Accepted (D2): một đường `reach` cho cả hai + test số khớp `topology`.
- F3 [Major] cộng gross cả kỳ rồi chia đều → Accepted (D7): đ / năm theo ngày kỳ, chỉ `active` phủ hôm nay, mẫu số = serial_key khác nhau, tách nhóm, nhãn ước tính.
- F4 [Major] backup sai khi không có NetBackup → Accepted (D3): None + nhãn "Có client backup".
- F5 [Major] tự viết truy vấn sự kiện → Accepted (D6): dùng `events.service.open_on`.
- F6 [Minor] liên kết yếu theo hostname → Accepted (D3).
- F7 [Minor] nhiều `records` / cha gom con → Accepted (D2): hợp đích của thiết bị + con; con theo cha.
- F8 [Minor] sổ CI trễ / thanh lý / nhóm không ghép → Accepted (D8).
- F9 [Minor] gói + tag mới cho một route → Accepted (D1): route trong router `dc_assets`; `opex_links` lọc Python chấp nhận (một lần đọc bảng nhỏ).
- Q1 → D3 (hệ thống là khối chính, VM ≤ 50). Q2 → đ / năm (mặc định, không hỏi chủ SP). Q3 → tách theo nhóm. A3 (`card_block` đầy đủ) đo ở VERIFY.

Gate 2 (fable-critic): PASS WITH CONCERNS, không Blocker. Quyền, XSS, reach / walk, race đã soi sạch.
- G2-F1 [Major] khoản `renewed` còn phủ hôm nay bị loại khỏi tổng → Accepted: `COUNTED = (active, renewed)` + test; nhãn "Không tính" tách dự kiến / đã ngừng / chưa-hết hiệu lực.
- G2-F2 [Minor] kỳ ngắn bị nhân lên → Accepted: số ngày tối thiểu 365 + test.
- G2-F3 [Minor] sự kiện thuộc sự cố hiện hai lần; sự cố của VM bị lọc → Accepted: bỏ sự kiện có `incidentId` đã hiện, bỏ sự cố có `ciId` bị lọc owner.
- G2-F4 [Minor] `truncated` không hiện → Accepted: ghi chú trên khung.
- G2-F5 [Minor] mất contractRef / category; mảng `opex` / `opexCount` chết ở `listing` → Accepted: hồ sơ trả + hiện; gỡ khỏi `listing` + sửa 3 test.
- G2-F6 [Minor] `_ome_block` đầy đủ → Accepted giữ: đo DEMO 15–24 ms một thiết bị.
- Q1 Opex của thành phần → ghi chú "theo SN của chính thiết bị (chưa gồm thành phần)"; hoãn cộng gộp tới khi chủ SP cần.

# CHALLENGES — BE Sửa hàng loạt Thiết bị DC (18/12)
Gate 1 (fable-critic): PASS WITH CONCERNS, không Blocker
- C-01 [Major] Đổi Nhóm / Chức năng / Ngày xáo dòng Kế hoạch năm sau (khoá (category, business), sourceId = min id) → Accepted: xem trước cảnh báo số máy bị ảnh hưởng; không sửa budget_plan.
- C-02 [Major] Model là khoá mẫu W / kg của Rack & điện → Chủ SP chọn bỏ Model khỏi sửa hàng loạt đợt này (18/12).
- C-03 [Major] Ghi chú nối > 500 → lỗi PostgreSQL; nối đôi khi bấm lại → Accepted: kiểm độ dài, 400 có tên máy; bỏ qua máy đã có đoạn thêm.
- C-04 [Major] Audit chỉ 50 giá trị cũ → Accepted: ghi đủ giá trị cũ mọi máy.
- C-05 [Minor] Ngữ nghĩa trống → Accepted: trống = None, cấm xoá Ngày / Nhóm.
- C-06 [Minor] Nhóm đổi liên kết CMDB; Site vô hiệu khi ở rack; đổi mã lần sau → Accepted: câu cảnh báo trong xem trước.
- C-07 [Minor] Đường dẫn /api/assets/dc, 400 thay cắt im lặng, diff thuần không rollback, không chép nhánh disposed_on → Accepted.
- Q2 thành phần tính tuổi theo máy cha → ghi rõ trong xem trước.
- A2 rebase sau thread "báo cáo trên 5 năm" trước khi code.
Gate 2 (fable-critic): PASS WITH CONCERNS, không Blocker / Major.
- G2-F1 [Minor] cảnh báo Kế hoạch lệch plan_suggestions → Accepted: nới `limit - 24` (ước lượng), bỏ thành phần.
- G2-F2 [Minor] thành phần tính tuổi theo cha chưa báo → Accepted: warnings.component + uiNote.
- G2-F3 [Minor] Áp dụng khác bản xem trước → Accepted: báo số khác bản xem trước.
- G2-F4 [Minor] diff rỗng vẫn ghi audit → Accepted: trả sớm.
- G2-F5 [Minor] `.dc-bulk{flex:none}` → Rejected: cần để nút bấm được ở 390 px; ui_audit 1440 + 390 sạch.
- G2-F6 [Minor] test hở → Accepted: test_gate2_edges (ngày xa, dryRun chuỗi, id trùng, không ghi audit khi rỗng, old notes / ngày, thành phần).
- G2-Q1 bật Nhóm nhận nhóm đầu → Accepted: option "— Chọn nhóm —" (server từ chối trống); Loại / Site trống = xoá, xem trước hiện rõ.

# CHALLENGES — DC5 Báo cáo thiết bị dùng từ 5 năm (18/12)
Gate 1: PASS WITH CONCERNS, không Blocker.
## F1 [Major] Dùng tiếp còn hạn nhưng HW không active vẫn "theo dõi" — Accepted: extend + HW active → Xem lại khi đến hạn; extend + HW không active → "Dùng tiếp — mua / gia hạn bảo hành HW", Bắt buộc; nocover → "Không mua bảo hành …", Xem lại; không ngày xem lại thì không in "đến".
## F2 [Major] "không còn bảo hành" gộp expired / none / planned; mâu thuẫn Dell OME — Accepted: ưu tiên giữ Bắt buộc (khớp plan_suggestions must), chữ theo trạng thái (none = ghép hợp đồng hoặc thay; planned = bảo hành mới bắt đầu dd/mm/yyyy); Dell OME còn hạn → thêm ghi chú "Dell còn bảo hành đến …, chưa ghép Opex" (Q1 mặc định an toàn).
## F3 [Major] seed_demo thêm ngày lan sang Inbox / sự kiện / Kế hoạch; 1 trang khó đầy — Accepted: không sửa seed_demo; test_pdf_fill đặt ngày + quyết định ở cuối `_generate` (như `_batched_review`), render dc-aged sau cùng; PDF có khối tóm tắt + bảng theo nhóm + trạng thái rỗng.
## F4 [Major] thiết bị thiếu ngày biến mất — Accepted: ghi chú "N thiết bị thiếu ngày đưa vào sử dụng" (summary unknown) ở PDF + Excel.
## F5 [Major] PDF lưu Kho báo cáo scope general lộ mã hợp đồng — Accepted: PDF luôn opex_detail=False; mã hợp đồng chỉ ở Excel cho người xem được Chi phí. Lỗi sẵn có của hardware-pdf → Hoãn.
## F6 [Minor] đếm theo qty — Accepted + test qty=3.
## F7 [Minor] recommend chép extended_until — Accepted: listing() phát `keptUntil`.
## F8 [Minor] nhãn ưu tiên — Accepted: Bắt buộc / Nên có (như Kế hoạch năm sau) / Xem lại khi đến hạn.
## Q2 bộ lọc Owner — toàn tổ chức như Tổng hợp tài sản, không lọc owner.
Gate 2: PASS WITH CONCERNS, không Blocker.
## G2-F1 [Major] chú giải PDF nói planned = Nên có — Accepted: sửa chú giải (planned = Bắt buộc, replace còn bảo hành = Nên có).
## G2-F2 [Major] `_dmy` chép `pdf_kit.short_date` — Accepted ở PDF; `_dmy` trong dc_assets giữ (module thuần không import pdf_kit).
## G2-F3 [Minor] KPI không ai đọc — Accepted: bỏ replace / kept / undecided.
## G2-F4 [Minor] extend + planned ghi "cần mua bảo hành" — Accepted: ghi "bảo hành mới chưa bắt đầu" + test.
## G2-F5 [Minor] Excel viết cứng 5 năm — Accepted: theo limitMonths.
## G2-F6 [Minor] câu tổng kết + tài liệu — Accepted.
## Opus (xem PDF demo): bỏ cột Vị trí, site vào dòng nhỏ dưới tên thiết bị (tên không bị cắt chữ).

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

