> **Uỷ quyền chủ SP 10/12:** mỗi bước lớn (PLAN 2, N0, N1…N6) xong + kiểm chứng (pytest, /simplify, security review) thì tự tạo PR và merge vào main, không cần hỏi lại.

# LỘ TRÌNH SAU PLAN 2 (chủ SP 10/12: làm tuần tự 1 → 6, mỗi tính năng một PR, xong thì merge)
| # | Tính năng | Ghi chú | Trạng thái |
|---|---|---|---|
| N0 | Chẩn đoán backup Veritas (chủ SP 10/12): vì sao job failed nhiều trong ngày — đầy disk volume / đầy phân vùng log / lỗi phần cứng / nguyên nhân khác; số đo biểu hiện; AI phân tích sâu qua ai_platform + Masker. Quyết định: phần cứng = **Flex Appliance** (đọc Flex Appliance Console, tài khoản chỉ đọc → ngoại lệ chỉ đọc mới vào quy tắc 1); log **chỉ qua API** (NetBackup job try-logs, disk volumes, Flex Console cảnh báo / phần cứng / dung lượng) — không SSH, không syslog, không Elastic; làm **ngay sau PLAN 2**, trước N1. Bước đầu: spike xác minh API Flex Console thật (tài liệu Veritas), không đoán endpoint. **Giao diện (chủ SP 10/12):** mục con riêng trong Backup (vd `#/backup/appliance`, “Flex Appliance”): sơ đồ đồ hoạ phần cứng (mặt trước / sau node + shelf: ổ đĩa, PSU, quạt, NIC / HBA — mỗi bộ phận tô theo 4 mức + glyph, bấm để xem chi tiết), trạng thái health, lỗi đang mở, capacity (disk pool / volume / phân vùng log, xu hướng + dự báo đầy); khối nhận định tổng hợp; deep dive từng lỗi / sự cố (dòng thời gian, số đo biểu hiện, job bị ảnh hưởng, nguyên nhân khả dĩ + bằng chứng, AI phân tích, việc cần làm). Sơ đồ vẽ bằng SVG/HTML từ dữ liệu (không ảnh hãng); báo cáo PDF / Excel vào Trung tâm báo cáo (quy tắc 10) | | done (PR #318, #319) |
| N1 | Kiểm tra trước thay đổi (host / datastore / cluster → hệ thống & owner bị ảnh hưởng, N+1, VM chưa backup gần đây, sự cố mở / bảo trì trùng, nháp thông báo + mở cửa sổ bảo trì) | ghép cmdb/impact, capacity N+1, dr RPO, owners, events/sla | done (PR #320) |
| N2 | Kế hoạch nâng cấp firmware / bản vá theo đợt (OME baseline, VMSA, EoGS → thứ tự host theo cluster giữ N+1, khớp cửa sổ bảo trì, runbook, theo dõi) | | done (PR #323) |
| N3 | Điểm sẵn sàng chống ransomware theo hệ thống (WORM, RPO, diễn tập, Sophos, PMP, SSH/Shell) + bằng chứng ISO | | done (PR #324) |
| N4 | Rà soát quyền quản trị vCenter (chỉ đọc AuthorizationManager) → ngoại lệ chỉ đọc mới vào quy tắc 1 | | done (PR #325) |
| N5 | Điện & chỗ trong rack (OME power chỉ đọc + Thiết bị DC) → ngoại lệ chỉ đọc mới vào quy tắc 1 | | done (PR #326) |
| P1 | Hiệu năng (đo → Rust có điều kiện) + cân đối menu + chuẩn danh sách / khung phải + biểu đồ (chủ SP 12/12: làm sau N5, trước N6) | P1a–P1d, mỗi cái một PR | done (PR #327–#330, #332, P1c-3) — xem HISTORY "P1" |
| P1e | Nút *Xuất Excel* cho mọi danh sách lọc — yêu cầu chủ SP 13/12 (uỷ quyền merge 15:39) | | done (PR #334) — xem HISTORY "P1e" |
| TL | Đồ thị timeline (Nhật ký thay đổi, chi tiết sự cố, kế hoạch nâng cấp, bảo trì, chẩn đoán backup / Flex, vòng đời) — chủ SP 13/12 | | done (PR #336) — xem HISTORY "TL" |
| N6 | "Lần trước xử lý thế nào?" (sự cố / thay đổi / phiếu SDP tương tự trên CI, AI tóm tắt qua ai_platform + Masker) | | done |
| OW | Cột Owner ở Bảo mật & tuân thủ → Agent tiêu chuẩn (chủ SP 14/12, ưu tiên trước việc tồn đọng): cột + ô lọc Owner, Owner trong Xuất Excel và Excel nhanh (Ma trận, VM thiếu agent); PDF giữ nguyên | chưa có uỷ quyền merge → chờ duyệt | review |
| X | Việc tồn đọng (chủ SP 14/12, uỷ quyền merge): X1 ký tự điều khiển → 500 Excel, X2 test PDF chẩn đoán theo giờ, X3 khung chi tiết Nhật ký thay đổi, X4 gọn khung app điện thoại | | done (PR #339–#342) — xem HISTORY "X" |
| AG | Sửa trạng thái *Mất liên lạc* ở Agent tiêu chuẩn (chủ SP 14/12): ô Đạt xét theo lần liên lạc cuối (ngày VN); agent còn liên lạc nhưng báo lỗi = Đạt + ghi chú (chủ SP chọn) | chưa có uỷ quyền merge → chờ duyệt | review |
| GD | Ổ đĩa trong HĐH sắp đầy + đề xuất giảm RAM thừa (chủ SP 14/12, mục #4 đợt gợi ý; duyệt ngoại lệ Zabbix `item.get` / `trend.get`) | | done (PR #344) — xem HISTORY "GD" |
| DR | Dọn rác hệ thống (chủ SP 14/12, mục #7 + gom): R1 đổi Thu hồi tài nguyên thành *Dọn rác hệ thống* + datastore không còn VM; R2 VMDK / thư mục VM mồ côi (ngoại lệ `Datastore.Browse`, chủ SP duyệt); sau đó R3 license vSphere (đọc LicenseManager, không cần Global.Licenses), R4 storage policy (StorageProfile.View), R5 vLCM chỉ đọc — mỗi bước một PR | chủ SP merge R1 (#345), R2 (#346); uỷ quyền merge R3 (14/12 23:07) | R1 done · R2 done · R3 done (PR #347) · R4 done · R5 done |
| VL | Tra cứu nhanh VM theo IP / tên VM / hostname HĐH (chủ SP 14/12): mở rộng Ctrl K + khung xem trước + Hồ sơ nhanh VM | chủ SP duyệt merge 15/12 | done (PR #348, xem HISTORY "VL") |
| FX | Chẩn đoán Flex Appliance nâng cao (chủ SP 14/12): phân tích lỗi theo node, tương quan, xu hướng, đề xuất xử lý / tối ưu. FX-1 dữ liệu sẵn có; FX-2 đọc thêm GET đã duyệt (Flex `health/services`, `/v1/tasks`, NBU `/config/hosts` + `/admin/hosts/{uuid}/services`) — cần mẫu JSON thật | chủ SP duyệt merge FX-1 15/12 | FX-1 done (PR #349), FX-2 chờ mẫu JSON — xem HISTORY "FX-1" |
| RD | Thiết kế lại Rack & điện theo chuẩn DCIM (chủ SP 15/12): RD-1 sơ đồ mặt sàn … RD-6 báo cáo, mỗi bước một PR | chủ SP duyệt lộ trình 15/12 10:12; RD-1, RD-2 merge từng PR; **RD-3 → RD-6 gộp một PR, chủ SP uỷ quyền merge một lần khi xong (15/12 14:51)** | RD-1 done (#352) · RD-2 done (#354) · RD-3 → RD-6 done (#355) · RD-7 done (PR, merge chờ chủ SP duyệt) |
| CL | Nhân bản thiết bị Data Center (chủ SP 15/12): nút *Nhân bản* ở khung chi tiết → form Thêm điền sẵn | chưa có uỷ quyền merge → chờ duyệt | review (PR) — xem HISTORY "CL" |
| AT | Loại thiết bị + quy tắc mã tài sản cho Thiết bị Data Center (chủ SP 15/12): danh mục loại (admin), cột Loại, mẫu mã tuỳ biến, đổi mã toàn bộ | chưa có uỷ quyền merge → chờ duyệt | review (PR) — xem HISTORY "AT" |
| DG | Nhóm thiết bị tự định nghĩa (thêm Văn phòng) + nút xoá mã cũ cho Thiết bị DC (chủ SP 16/12) | chủ SP duyệt merge 16/12 | done (PR #360) — xem HISTORY "DG" |
| NS | Ngân sách năm theo kỳ dịch vụ (chủ SP 17/12 duyệt thiết kế "Thiết kế luồng Capex / Opex theo kế hoạch năm"): NS-1 NCC tuỳ chọn khi Opex Dự kiến · NS-2 VAT theo kỳ + lịch thuế suất · NS-3 phân bổ theo năm tài chính, kế hoạch vs thực tế, gia hạn — mỗi bước một PR | chưa có uỷ quyền merge → chờ duyệt từng PR | NS-1 merged #361 (60bbda6) · NS-2 review (PR) |

# PLAN NS — Ngân sách năm theo kỳ dịch vụ (17/12)
Thiết kế đã duyệt: Claude Doc "Thiết kế luồng Capex / Opex theo kế hoạch năm". Quyết định chủ SP 17/12: ngân sách năm tính theo
**kỳ dịch vụ** (dồn tích, chia theo kỳ VAT / năm tài chính), dòng tiền xem ở lịch thanh toán; NCC bắt buộc từ Hợp đồng / Hiệu lực;
Capex giữ một thuế suất; lịch thuế suất admin khai; khoản cũ VAT sai sửa tay, không chuyển hàng loạt.
## NS-1 — NCC tuỳ chọn khi Dự kiến (PR 1)
# Mục tiêu
Khoản Opex Dự kiến (kế hoạch) lưu được khi chưa có NCC; NCC bắt buộc khi Đang hiệu lực hoặc khi tạo hợp đồng; Áp dụng kế hoạch không bỏ dòng thiếu NCC.
# Ngoài phạm vi
VAT theo kỳ (NS-2), phân bổ năm (NS-3), Capex (giữ như cũ), sửa vendor của hợp đồng đã có.
# Quyết định
- D-NS1: `opex_items.vendor_id` nullable (model + PG `DROP NOT NULL` idempotent trong `ensure_schema`, theo mẫu `report_archive`); CHECK
  `ck_opex_vendor_active` = `vendor_id IS NOT NULL OR status <> 'active'` (dữ liệu cũ đều có NCC → VALIDATE qua).
- D-NS2: `service.resolve_vendor(..., required=)`; `apply_fields` bắt buộc NCC khi trạng thái sau lưu = active; khoản Dự kiến gửi NCC rỗng → NULL.
- D-NS3: `transition` confirm / reactivate (→ active) không có NCC → 409 "Chọn nhà cung cấp trước khi …".
- D-NS4 (Gate 1 F2): tạo hợp đồng gắn Opex: NCC = nhập tay > báo giá được chọn > NCC của khoản; không có → 400; KHÔNG ghi ngược về khoản.
  confirm / reactivate khoản thiếu NCC: lấy NCC của các hợp đồng gắn khoản nếu đúng một NCC (audit), ngược lại 409. Helper chung với `unmark_renewed` (F4).
- D-NS8 (F1): `dc_assets.opex_links` outerjoin NCC.
- D-NS5: `budget_plan.apply` không bỏ dòng thiếu NCC.
- D-NS6 (F3): nhập Excel Opex: thiếu NCC là lỗi ở vòng cuối khi trạng thái ≠ Dự kiến; không ghép chuỗi gia hạn khi NCC rỗng; chống trùng "cả hai không NCC" so `not vendorName`.
- D-NS7: form Opex: nhãn "Nhà cung cấp" có * và `required` chỉ khi trạng thái (chọn / hiện tại) là Đang hiệu lực; ô NCC của form hợp đồng ghi "bắt buộc nếu khoản chưa có" (server 400); pill "Thiếu nhà cung cấp" ở kế hoạch đổi nghĩa (F6).
- Rollout (quy tắc 4): pod cũ đọc NULL đã an toàn (serialize / report / home / tờ trình đều `.get` → "—"); pod cũ không ghi NULL.
# Tiêu chí hoàn thành
- [ ] test: tạo Dự kiến không NCC OK; tạo Hiệu lực không NCC 400; confirm không NCC 409; reactivate không NCC 409; hợp đồng không NCC 400,
      hợp đồng có vendorName gán NCC cho khoản; apply dòng không NCC sinh Opex Dự kiến; import dòng Dự kiến không NCC OK, Hiệu lực không NCC lỗi;
      báo cáo / Excel hiện "—"; CHECK DB chặn active + NULL.
- [ ] `python -m pytest tests -q` pass; pyflakes file sửa; ui_audit form Opex 1440 / 390.
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| NS1-T1 | backend D-NS1…D-NS6 + test | Cao (schema, tiền) | done |
| NS1-T2 | form Opex D-NS7 + tài liệu hướng dẫn chi tiết | Thấp | done |
## NS-2 — VAT theo kỳ (PR 2, sau khi NS-1 merge)
# Mục tiêu
Một khoản Opex có một hoặc nhiều kỳ (ngày, tiền trước VAT, thuế suất, tiền VAT); tổng khoản = tổng các kỳ. Báo giá PureStorage
03/09/2026–02/09/2027: 422.989.000 × 8 % + 852.971.000 × 10 % → 1.395.096.220 đ (không còn 1.403.556.000).
# Ngoài phạm vi
Phân bổ theo năm trong báo cáo / kế hoạch vs thực tế / dòng kế hoạch tách kỳ (NS-3); Capex (một thuế suất); nhập Excel kỳ; sửa khoản cũ hàng loạt.
# Quyết định
- D-NS2-1: bảng mới `opex_periods` (opex_id FK CASCADE, seq, start_date, end_date, fiscal_year (tính từ ngày lúc lưu — Gate 1 Q1, NS-3 gom bằng SQL),
  amount_net, vat_pct, amount_vat, amount_gross; CHECK ngày / tiền / VAT 0–100 / 0 ≤ vat ≤ net / gross = net + vat; UNIQUE opex_id + seq; ≤ 24 kỳ).
  Khoản không có dòng kỳ = một kỳ ngầm (như hiện nay), không chuyển dữ liệu. `delete_opex_children` xoá kỳ; config_backup nhóm `spend`.
- D-NS2-2 (Gate 1 F1): lịch thuế suất = bảng nhỏ `spend_vat_rates` (from_date UNIQUE, vat_pct, basis ≤ 255), admin Chi phí sửa ở Cài đặt Chi phí,
  audit; config_backup nhóm `spend`. Lịch rỗng → gợi ý theo VAT mặc định (khoản mới: ô VAT; gia hạn: thuế suất kỳ cuối của khoản gốc).
- D-NS2-3: phép tính thuần `spend/vat.py`: `rate_on(calendar, d, default)`; `suggest(start, end, net, fiscal_start_month, calendar, default)` cắt
  kỳ ở ranh giới năm tài chính và ngày đổi thuế suất, chia tiền theo số ngày (phần dư dồn vào kỳ cuối để tổng đúng), VAT ROUND_HALF_UP tới đồng;
  `check(periods, start, end, fsm)` phủ kín [start, end], liền nhau, không chồng, không vắt qua ranh giới năm tài chính; `totals`.
- D-NS2-4: payload Opex có `periods` (tuỳ chọn): có ≥ 1 kỳ → lưu kỳ, `amount_net` / `amount_gross` của khoản = tổng kỳ, `vat_pct` = VAT bình quân
  (làm tròn 0,01 — chỉ để hiện); `amountVat` của kỳ sửa tay được (số NCC in thắng), bỏ trống thì tự tính. `periods: []` = xoá kỳ (về một kỳ ngầm).
  Không gửi khoá `periods` khi sửa = giữ kỳ, và khi khoản đang có kỳ thì bỏ qua `amountNet` / `vatPct` / `amountGross` của body (tổng luôn tính
  từ kỳ — Gate 1 F2, chống Hoàn tác / pod cũ ghi lệch); đổi ngày làm kỳ hở → 400. `serialize` thêm `periods` + cờ `periodsMismatch` (tổng khoản
  ≠ tổng kỳ, chỉ xảy ra khi pod cũ ghi); `snapshot` audit gồm kỳ; `spOpexBody` mang `periods`.
- D-NS2-8 (F3): dòng kế hoạch committed của Opex dùng `grossExact` (như Capex) để tiền = `amount_gross` của khoản; renewal để NS-3.
- D-NS2-9 (F5): route gợi ý giới hạn ngày 2000–2100, ≤ 24 kỳ; `0 ≤ amountVat ≤ amountNet`.
- Gate 1 Q3: số NCC (422.989.000) ≠ chia theo ngày (419.493.699) → nút gợi ý chỉ là điểm xuất phát, số tay thắng (đúng thiết kế).
- Gate 1 Q4: đổi tháng bắt đầu năm tài chính sau khi đã có kỳ → kỳ giữ `fiscal_year` cũ; lần lưu sau bị 400 nếu kỳ vắt năm mới — ghi tài liệu.
- D-NS2-5: route `POST /api/spend/opex/periods/suggest` (viewer) trả kỳ gợi ý cho form; `serialize` khoản thêm `periods`.
- D-NS2-6 (F4): Gia hạn khoản có kỳ: khoản kế nhiệm nhận kỳ gợi ý theo lịch của kỳ mới (mặc định = thuế suất kỳ cuối của khoản gốc), bỏ
  `vatPct` / `amountGross` kế thừa; form gia hạn khoá ô VAT khi khoản có kỳ ("theo lịch thuế suất"); khoản không kỳ giữ như cũ.
- D-NS2-7: form Opex: khối "Kỳ VAT" (nút *Tách theo năm tài chính / thuế suất*, bảng kỳ sửa được, dòng tổng); có kỳ thì ô tiền tổng chỉ đọc.
  Khung chi tiết hiện bảng kỳ. Cài đặt Chi phí: bảng lịch thuế suất.
# Tiêu chí hoàn thành
- [ ] test thuần: PureStorage tay → VAT 33.839.120 + 85.297.100, sau VAT 1.395.096.220; gợi ý 1.275.960.000 (FY tháng 1, lịch 8 % → 10 % từ 01/01/2027)
      → kỳ 1 = 419.493.699 (120 / 365 ngày), kỳ 2 = 856.466.301; check từ chối hở / chồng / vắt năm; lịch rỗng dùng VAT mặc định.
- [ ] test API: tạo / sửa khoản có kỳ, tổng khoản = tổng kỳ, xoá kỳ, đổi ngày lệch kỳ → 400, gia hạn sinh kỳ mới; lịch thuế suất chỉ admin ghi.
- [ ] test: PUT không `periods` trên khoản có kỳ giữ tổng; dòng committed PureStorage = 1.395.096.220; gia hạn lịch rỗng dùng thuế suất kỳ cuối;
      lịch 6 mốc lưu được; xoá khoản xoá kỳ.
- [ ] pytest pass; gen_api_client; ui_audit form + cài đặt 1440 / 390.
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| NS2-T1 | `vat.py` thuần + test | Cao (tiền) | todo |
| NS2-T2 | model `opex_periods` + service / route / settings + test API | Cao (schema, tiền) | todo |
| NS2-T3 | form Opex + chi tiết + Cài đặt Chi phí + tài liệu | TB | todo |
## NS-4 — Nhập file AOP của FAD vào Ngân sách năm sau (PR 4)
# Mục tiêu
Kế hoạch nháp năm Y nhận file AOP của FAD (.xlsx): mỗi dòng có mã L8 thành một dòng kế hoạch giữ mã L8; dòng trùng gợi ý ICO
được đánh dấu ở bước xem trước để chọn giữ bên nào (chủ SP chọn phương án "Nhập thành dòng kế hoạch", thẻ 17/12).
# Cấu trúc file (đọc từ 2 mẫu thật, không chép số; fixture dùng số giả)
- Sheet "Ngân sách"; dòng tiêu đề có "L8 Code" + "Categories" (cột C / D); nhóm = dòng có số La Mã ở cột A + tên ở cột B
  (Information Service, HW - Maintenance, SW - Maintenance, Network, One-off, Operation services, Office Tool, Depreciation IT,
  Equipment Replacement (EOL), NEW INVESTMENT …, NEW OPERATION …); dòng TOTAL cuối.
- Cột năm: tiêu đề đúng "Y<năm>" (có cả "Y2026 (F)" ở khối thực hiện — bỏ). Vị trí cột khác nhau giữa các năm (V vs T).
- Đơn vị khác nhau: một mẫu "Đvt: triệu đồng" (số ~10^3), mẫu kia đồng (~10^9). Ô số có thể là công thức (đọc giá trị đã tính).
- Mã L8 có thể là danh sách "A, B, C"; cùng mã lặp ở nhóm khác (175 mã / 187 dòng). Cột "Phụ trách" (AA) có ở một mẫu.
# Ngoài phạm vi
Sheet "New" (dự án mới, tỷ đồng) · xuất ngược ra mẫu FAD · cột 2028–2030 · sửa mẫu FAD.
# Quyết định (sửa sau Gate 1 v1)
- D-NS4-1: preview → commit hai bước, cùng file gửi lại (như `spend_import`); preview trả `sha256` file + `rowVersion` kế hoạch,
  commit kiểm cả hai (`_touch(..., expected)`) và mọi id dòng đích thuộc kế hoạch. Chỉ kế hoạch nháp, quyền Chi phí editor.
  Upload `xlsx_io.read_upload` (10 MB, chặn zip-bomb), tìm sheet "Ngân sách" theo tên (norm_text), `max_cols` ≥ 60, ≤ 2000 dòng,
  tổng dòng kế hoạch ≤ `MAX_LINES`.
- D-NS4-2: cột năm = tiêu đề đúng "Y<năm kế hoạch>" (bỏ "Y… (F)"); 0 cột hoặc ≥ 2 cột khớp → 400. Dòng nhóm = số La Mã ở cột A;
  dòng con không có mã L8 → bỏ, báo số dòng; dòng "TOTAL" bỏ.
- D-NS4-3: đơn vị: dòng "Đvt" (norm_text) chứa "trieu" → 10^6, "ty" / "ti" → 10^9, "dong" → 1; không thấy → bắt chọn ở preview
  (không mặc định). Commit nhận đơn vị người dùng chốt. Nhân bằng `Decimal(str(v))`, HALF_UP về đồng, qua `service._money`.
  Preview hiện tổng FAD sau quy đổi cạnh tổng kế hoạch ICO hiện tại; tỷ lệ ngoài 0,1–10 → commit cần `confirmScale`.
- D-NS4-4: số FAD là SAU VAT (chủ SP, thẻ 17/12): net = gross × 100 / (100 + VAT của dòng nhận); dòng FAD mới dùng VAT lịch ngày đầu năm. Loại: nhóm có "depreciation" → mặc định `skip` (khấu hao tài sản đã mua,
  không phải khoản chi); "investment" → Capex; còn lại Opex. Loại chi phí chọn một lần mỗi nhóm FAD ở preview, mặc định category
  trùng tên (norm_text), không có thì bắt chọn.
- D-NS4-5: nguồn dòng mới `fad` (PLAN_LINE_SOURCES, CHECK `ck_bpl_source_v7`, v6 vào RETIRED_CHECKS, nhãn "FAD"); KHÔNG nằm trong
  `APPLIED_SOURCES` — Áp dụng kế hoạch không sinh Opex / Capex từ dòng FAD (G1-F2). Dòng FAD xoá được như dòng `new`.
  Cột additive `budget_plan_lines.l8_code` String(255) nullable; `revise` chép theo (`cols`), `_line_out.l8Code`, Excel Chi tiết.
  Không thêm `opex_items.budget_code` (G1-F3).
- D-NS4-6: ghép dòng FAD ↔ dòng ICO: đích = TẬP dòng ICO cùng khoản nguồn (committed + renewal của một Opex, G1-F1). Gợi ý:
  (1) dòng ICO của kế hoạch có `l8_code` giao với tập mã L8 của dòng FAD (tách dấu phẩy); (2) kế hoạch năm trước có dòng
  cùng `source`/`source_id` mang mã đó; (3) `difflib` ≥ 0,8 trên norm_text tiêu đề. Người dùng chọn tay đích bất kỳ (một khoản
  nguồn hoặc một dòng không có nguồn) ở preview. Lựa chọn: `ico` (chia số FAD net cho các dòng đích theo `base_net` bằng
  `money.split`, mỗi dòng `manual` + `l8_code`; tổng = số FAD) · `fad` (thêm dòng nguồn `fad`) · `skip`. Mặc định: có gợi ý → `ico`,
  không → `fad`; số 0 / trống → `skip`. Một dòng ICO chỉ là đích của một dòng FAD (trùng → lỗi preview).
- D-NS4-7: nhập lại = thay toàn bộ dòng nguồn `fad` của kế hoạch (preview báo "N dòng FAD hiện có sẽ được thay", sửa tay trên đó mất).
  Dòng ICO từng nhận số FAD mà lần này không là đích: giữ nguyên, preview liệt kê.
- D-NS4-8: mọi dòng có mã L8 trống / 0 ở cột năm → 400 "mở bằng Excel rồi lưu lại" (ô công thức không có giá trị cache). Ô chữ ở cột
  số = lỗi dòng.
- D-NS4-10 (G1 v2): `USER_SOURCES = ("new", "fad")` thay mọi chỗ `== / != "new"` (refresh `by_key`, `_apply_line` sửa tiêu đề / loại /
  category / baseNet, lý do bỏ dòng, xoá dòng, JS `isNew`). Dòng `fad`: `base_net` = số FAD, `amount_mode="auto"`, `uplift_pct=0`,
  `start_date` = ngày đầu năm, `terms=1`. `BP_SOURCE.fad`, Excel "Theo nguồn" lặp theo `SOURCE_LABELS`, dossier xếp `fad` cùng nhóm `new`.
- D-NS4-11 (G1 v2 F2): `fad` chỉ cho dòng FAD không có đích; dòng có đích chỉ `ico` / `skip`. Commit trả 400 nếu thêm dòng `fad` mà còn
  dòng ICO `included` mang `l8_code` giao mã của nó. Preview hiện tổng FAD, tổng dòng ICO đã nhận số FAD và tổng dòng ICO Opex chưa là
  đích (để thấy phần chồng).
- D-NS4-12 (G1 v2 F3, F4): nhiều dòng FAD được cùng một đích (đích nhận tổng). Chia chỉ cho dòng đích `included` và không stale, thứ tự
  (sort_order, id); tập rỗng → lỗi preview. Dòng committed chuyển `manual` mất `grossExact` (G2-F3 NS-3, ghi tài liệu).
- D-NS4-13 (G1 v2 F5): dòng `fad` không có thực tế (actual = 0), khoản tạo tay sau đó vào "ngoài kế hoạch" — ghi tài liệu + nhãn;
  gắn tay khoản thật vào dòng FAD → Hoãn. `renewalUplift` / `byQuarter` với dòng FAD: ghi tài liệu. Rollback pod cũ thêm lại CHECK v6:
  ghi bước kiểm `pg_constraint` trong PR.
- D-NS4-9: audit một dòng `spend.plan.import` (thêm / cập nhật / bỏ, sha256), không ghi số từng dòng. Làm mới sau nhập: số tay giữ,
  cờ "cơ sở đổi" như NS-3; gross có thể đổi theo VAT của nguồn (tài liệu).
# Tiêu chí hoàn thành
- [ ] test parser trên 2 workbook giả (openpyxl dựng trong test, cấu trúc như 2 mẫu: cột năm khác chỗ, đơn vị triệu / đồng,
      ô số thường (file test không có giá trị cache của công thức); mã lặp; dòng TOTAL bỏ)
- [ ] test preview: gợi ý theo l8_code / năm trước / tên, mặc định lựa chọn; commit `ico` (chia theo base_net, tổng = số FAD, khoản vắt năm không 1,5) / `fad` / `skip`; nhập lại thay dòng fad; Làm mới sau nhập không xoá / stale dòng fad
- [ ] test quyền (viewer 403, kế hoạch không nháp 409), file không phải xlsx 415, thiếu cột năm 400
- [ ] giao diện: nút "Nhập file FAD" ở kế hoạch nháp, hộp thoại xem trước (uiDropzone, bảng nhóm → loại chi phí, bảng dòng
      với lựa chọn), 1440 / 390 không cuộn ngang; gen_api_client; tài liệu; pytest toàn bộ pass
# Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| NS4-T1 | `spend/aop_import.py` (parse + ghép + preview / commit) + nguồn `fad` + cột `l8_code` + route preview / commit + revise / Excel + test | Cao (tiền, schema) | done |
| NS4-T2 | giao diện hộp thoại nhập ở `spend_plan.js` (chọn đơn vị, nhóm → loại chi phí, dòng → đích / lựa chọn), gen_api_client, tài liệu | TB | done |
| NS4-T3 | đóng chuỗi NS: gộp NS-1..NS-4 vào HISTORY.md, xoá brief NS*, rút gọn PLAN | Thấp | todo |
## NS-3 — Phân bổ theo năm tài chính (PR 3; gộp 3a + 3b sau Gate 1 F1 để main không có số lệch cơ sở)
# Mục tiêu
Báo cáo ngân sách, baseline / dòng committed / dòng gia hạn của Kế hoạch năm sau và Kế hoạch so với thực tế tính Opex theo KỲ DỊCH VỤ:
phần của khoản rơi vào năm tài chính. Khoản có kỳ = tổng kỳ của năm; khoản chưa có kỳ = chia theo ngày (chủ SP chốt 17/12, thẻ quyết
định; số năm cũ đổi là chấp nhận), trừ khi năm tài chính sửa tay khác năm của ngày bắt đầu → cả khoản vào năm đó.
Ví dụ PureStorage: 456.828.120 vào 2026, 938.268.100 vào 2027.
# Ngoài phạm vi
Danh sách Opex lọc theo năm + đếm bước quy trình (`routers/spend.py:228`, `workflow.summary`) giữ theo `fiscal_year` của khoản; Showback
(`showback/service.py:98`) giữ; Capex (một thuế suất, theo năm dự án); NS-4.
# Quyết định
- D-NS3-1: `spend/alloc.py` thuần `shares(start, end, fiscal_year, net, gross, periods, fsm) -> {fy: (net, gross)}`; chia theo ngày bằng
  `payments.split` (dư vào năm cuối), net và gross chia riêng. FY sửa tay = `fiscal_year != fiscal.fiscal_year(start, fsm)`
  (F5: form xoá ô FY khi đổi ngày bắt đầu mà FY đang bằng FY suy ra của ngày cũ; đổi tháng bắt đầu năm → ghi tài liệu). Chia theo ngày
  khác số sau khi bấm Tách (chia net rồi tính VAT từng kỳ) — chủ ý, có test (A1).
- D-NS3-2: `alloc.year_amounts(db, years, statuses, q_filters)`: SQL chồng lấn [ys min, ye max] HOẶC `fiscal_year IN years`; kỳ nạp bằng
  join / cùng điều kiện; trả list (item, fy, net, gross). Một nguồn cho report / baseline / suggest / actuals.
- D-NS3-3: báo cáo ngân sách một dòng mỗi (khoản, năm), `amountGross` = phần năm, thêm `itemGross` + `split`; bộ lọc số tiền so với
  `itemGross` (Q2: "khoản lớn" theo cả khoản); danh sách sắp hết hạn giữ cả khoản (`_rows` chế độ `fiscalYears=None`); đếm "khoản"
  (fromCapex, planned_next) theo mã khác nhau (F6).
- D-NS3-4 (F4, Gate 1 v2 N4): `execution.for_report` gộp theo mã một lần (totals cả khoản như cũ); `byYear.scheduled / paid` của khoản
  chia năm = phân theo tỷ lệ phần năm của khoản (`payments.split`, mọi năm của khoản rồi mới giữ năm trong bộ lọc), khoản một năm / Capex
  như cũ; chú thích trang / PDF / Excel đổi thành "phân theo phần năm của khoản".
- D-NS3-5 (F1, F3, v2 N1/N2/N5): Kế hoạch năm Y theo dồn tích: dòng committed = phần năm Y (> 0) của mọi khoản `OPEX_SPENT` (planned /
  active / renewed) — cùng tập `year_amounts` với baseline / actuals, `grossExact` = phần năm, `baseNet` = net phần năm, VAT hiệu dụng của phần năm cho sửa tay / uplift; dòng renewal
  CHỈ từ khoản planned / active, bỏ `one_time` = các kỳ dự kiến tiếp sau `end_date` chồng lấn Y, chỉ phần rơi vào Y (net chia theo ngày), thuế suất = lịch tại ngày đầu phần đó (mặc
  định = thuế suất kỳ cuối / của khoản; shortcut: lịch đổi giữa phần năm không tách). Một khoản có thể có cả hai dòng: bỏ logic hoán đổi
  renewal ↔ committed trong `refresh`; dòng sửa tay (manual) mà `base_net` đổi → `stale` + detail "cơ sở đổi theo kỳ dịch vụ" (N2);
  test refresh hai lần ra cùng số dòng / tổng (A2), chuỗi 2 bậc, khoản quarterly. Baseline Y-1 cũng dồn tích. Khoản FY sửa tay: committed
  cả khoản, renewal chia ngày — chồng nhỏ chấp nhận (N6).
- D-NS3-6 (F2, v2 N3): actuals: dòng committed / renewal / ngoài kế hoạch = phần năm; dòng renewal cộng thêm phần năm của chính khoản
  nguồn khi kế hoạch không có dòng committed cùng `source_id` (kế hoạch duyệt trước NS-3); dòng đã Áp dụng (new, …) = cả khoản sinh ra như cũ (dòng
  mới người nhập là chi phí của khoản). Trang Kế hoạch so với thực tế ghi một dòng: "Thực tế tính theo kỳ dịch vụ (phần rơi vào năm); kế
  hoạch duyệt trước 17/12/2026 tính cả kỳ." Dòng committed / renewal ở trang Kế hoạch + Excel ghi "phần năm".
- D-NS3-7 (NS-2 G2-Q1): dữ liệu soạn tờ trình mang `vat_text` "8 % · 10 %" (các thuế suất của kỳ); nhiều thuế suất thì `vat_pct` = null (G2-F4).
- D-NS3-8 (NS-2 G2-F6): test khôi phục bản sao lưu cũ không có `opex_periods` + xuất / khôi phục khoản có kỳ.
# Tiêu chí hoàn thành
- [ ] test alloc: PureStorage {2026: 456.828.120, 2027: 938.268.100}; khoản không kỳ 01/07/2026–30/06/2027 chia theo ngày, tổng đúng; FY sửa tay → một năm.
- [ ] test kế hoạch FY 2027 với khoản yearly 01/07/2026–30/06/2027 = 0,5 committed + 0,5 renewal (không 1,5); refresh hai lần không đổi.
- [ ] test báo cáo FY 2026 + 2027 (dòng, đếm khoản, execution theo năm), baseline, actuals.
- [ ] `python -m pytest tests -q` pass; pyflakes; /simplify; /security-review; giao diện 1440 / 390.
# Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| NS3-T1 | `alloc.py` thuần + `year_amounts` + test | Cao (tiền) | done (Opus) |
| NS3-T2 | report `_rows` / build + execution.for_report + test | Cao (tiền) | done |
| NS3-T3 | budget_plan suggest (committed / renewal) + refresh + baseline + actuals + test | Cao (tiền) | done |
| NS3-T4 | form FY, nhãn "phần năm" trang / PDF / Excel, tờ trình VAT, test sao lưu, tài liệu | TB | done |

# PLAN DG — Nhóm thiết bị tự định nghĩa + xoá mã cũ (16/12) — xong, xem HISTORY "DG"

# PLAN AT — Loại thiết bị + quy tắc mã tài sản (15/12) — xong, xem HISTORY "AT"; PR chờ chủ SP duyệt merge

# PLAN RD — Rack & điện chuẩn DCIM (15/12) — RD-1…RD-6 đã xong, xem HISTORY "RD-3 → RD-6", "RD-2", "RD-1"

# PLAN RD-7 — Thiết bị nhiều thành phần (15/12) — xong, xem HISTORY "RD-7"; PR chờ chủ SP duyệt merge

# PLAN DR — Dọn rác hệ thống (14/12) — R1–R5 + Proxmox `ds_vm` đã xong, xem HISTORY "DR R1–R2", "DR R3", "DR R4", "DR R5", "PX"

# PLAN AG — Mất liên lạc ở Agent tiêu chuẩn (14/12)
Nguyên nhân (điều tra chỉ đọc): `compliance.cell_state` đòi `status ∈ {online, updating, enrolling}` VÀ liên lạc ≤ N ngày. Fleet
`degraded` / `error` / `orphaned` (Kibana: Unhealthy — vẫn check-in) và `offline` tạm thời (im lặng vài phút), PMP `computer_live_status` 2
(trạng thái lúc đọc) đều thành Mất liên lạc dù liên lạc cuối = hôm nay. Ngày so theo UTC.
- D-AG1: Đạt / Mất liên lạc chỉ xét lần liên lạc cuối so với `STALE_DAYS` (theo ngày giờ VN). Trạng thái nguồn không đổi mức.
- D-AG2 (chủ SP chọn trên thẻ): agent còn hạn nhưng trạng thái nguồn khác online/updating/enrolling → vẫn Đạt, chi tiết ô `status`
  + ghi chú ("agent báo lỗi (degraded)", "offline lúc đồng bộ"); web, Excel / PDF ma trận cùng ghi chú.
- D-AG3: Fleet `uninstalled` (agent đã gỡ khỏi máy) bỏ ở parser như `unenrolled` → ô Thiếu, không phải Đạt.
- D-AG4: builder lưu `lastCheckin` = ngày VN (vẫn theo ngày để không ghi lại CI mỗi lần đồng bộ).
- D-AG5 (Gate 1 F1/F2): Fleet `orphaned` luôn Mất liên lạc; ô PMP đổi kéo theo thành phần `patch` của Sẵn sàng ransomware (chủ ý).
- Tiêu chí: test cell_state với degraded / offline / ngày VN biên 23:30 UTC; test parser uninstalled; pytest pass; tài liệu hướng dẫn chi tiết sửa bảng điều kiện.
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| AG-1 | compliance.cell_state + builder ngày VN + fleet uninstalled + agents.js / report_agents ghi chú + test + tài liệu | Cao (số tuân thủ, client nguồn) | done |

# Tiếp theo: N6 (chưa lập plan)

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
| K1b | modules.py + trường `module` ở registry + test | K1a | TB | done |
| K3a | spike so 2 matcher VM ↔ backup client (chờ số production) | — | Thấp | review |
| K2 | archmap CLI + JSON + mcp_arch 3 tool + prompt + eval | K1b | Cao (MCP) | done |
| U1 | archmap phần UI (menu, trang, liên kết, cú bấm) + tool `ico_arch_ui` | K2 | TB | done |
| U3 | `ux-tasks.json` 3 vai, việc từ lời người dùng, holdout, chế độ người làm, tree test lộ từng tầng + prompt `ico_ux_review` (F13–F15, F19) | U1 | TB | done |
| U4 | Ctrl+K không dấu + khớp từng từ (`uiFold` / `uiMatchWords`); `kw` sau khi có dữ liệu | — | Thấp | done |
| U5 | đề xuất MENU mới: holdout + người thật + ≥ 30 ngày page_flow, ≤ 5 mục / đợt, chủ SP duyệt | U3 | TB | done |
| (hoãn) | hợp đồng `Column.info` + test cột (cần spike F7) | K2 | TB | hoãn |

# Hoãn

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
