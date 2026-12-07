# Mục tiêu
Một khoản chi (Opex / Capex) đi trọn chuỗi tờ trình → hợp đồng → đợt thanh toán → chứng từ với ít thao tác nhất: mỗi màn hình nói đúng bước kế
và có nút làm bước đó, dữ liệu mang sang bước sau, chứng từ đã tách gắn một lần cho cả đợt.
Nguồn: `/impeccable critique` Tài chính 07/12/2026 (`.impeccable/critique/2026-12-07T10-44-09Z__…` 22/40; lần 2 `2026-12-07T13-15-03Z__…` 25/40).
Chủ sản phẩm chọn: tự động hoá chuỗi trước; phạm vi P0 + P1 + P2 + vỏ app; thêm *Hồ sơ khoản chi* và *Bước tuỳ chọn theo ngưỡng tiền*;
ưu tiên *trạng thái khớp nhau*; đợt của hợp đồng chưa ký *hiện, không báo*.

# Ngoài phạm vi
- Giải pháp & báo giá: không thêm liên kết / nút (chủ sản phẩm dùng riêng); chỉ đọc mã gói báo giá đã có của khoản chi.
- Sao chép file tờ trình / báo giá thành bản mới trong Hồ sơ chứng từ (dùng liên kết tới file sẵn có).
- Kế hoạch năm sau, Cải tạo, Nhập Excel: không đổi.

# PR1 (#300, đã merge) — quyết định còn hiệu lực
- Giá trị hợp đồng `contracts.value_amount` (VND sau VAT, CHECK ≥ 0, NULL = theo ngân sách sống); `contract_value()` = `value_amount` nếu > 0, không thì ngân sách; điền sẵn chỉ từ báo giá có VAT / tờ trình `approved` cùng dòng; `PUT /contracts/{code}/value` (approver, mọi trạng thái, audit); 0 → 400 (C-03, C-06, C-11, C-19, C-20, Q1, Q4).
- Bước hợp đồng = một bảng luật `workflow.contract_step(c) → {key, label, action, role}`; `_next` nhánh hợp đồng gọi nó; đếm bước ở backend `GET /spend/contracts/steps` (D2, C-08, C-10).
- Lịch đợt mẫu `POST …/payments/plan` (editor): `full` / `split` / `cycle`; chia % dùng chung `_apply` (ROUND_HALF_UP, đợt cuối nhận phần dư); `one_time` / Capex chỉ `full` / `split`; đợt ≤ 0 → 400; `value` khác giá trị hiện có → 409 (D4, C-09, C-12, C-14).
- Gắn hàng loạt `POST …/payments/{pid}/documents/attach-items` all-or-nothing, khoá đợt, Σ > 100 MB → 413, không tick `done` (người xác nhận từng dòng); bước `docs` → "Liên kết hồ sơ chứng từ đợt N · HĐ" (D5, C-01, C-05, C-17, C-18, C-21).
- Khung hợp đồng: thanh bước của khoản cha + khối Liên quan; tờ trình đã duyệt → "Tạo hợp đồng" (`ProposalContract`); mọi mã chứng từ qua `spCodeLink(kind, code)`; điều hướng bằng helper chờ render, không `setTimeout` (D3, D6).

# Ràng buộc & quyết định (PR2) — mâu thuẫn với CHALLENGES.md thì theo CHALLENGES
- D7 — **Bước tuỳ chọn theo ngưỡng tiền**: `SpendSettings.proposal_required_from`, `quote_required_from` (VND, 0 = tắt). Ngân sách dòng ≥ ngưỡng → bước bắt buộc (là bước hiện tại, chặn bước sau). Sửa ở Chi phí → Quản trị (admin). Luật chi tiết: C-02.
- D8 — **Hồ sơ khoản chi**: trang `#/budget/item?k=opex|capex&c=<mã>`; `GET /api/spend/workspace/{kind}/{code}` (viewer) một nguồn số: dòng + `workflow` + tờ trình + mã gói báo giá + hợp đồng (giá trị, bước D2) + đợt (trạng thái, chứng từ thiếu) + hồ sơ chứng từ liên kết. Mỗi khối có trạng thái và đúng một nút chính (mở khung / hộp thoại sẵn có). Khung Opex / Capex có "Mở hồ sơ khoản chi". Số truy vấn cố định (dùng chung hàm dựng `_detail`, C-07).
- D9 — P2: thanh công cụ Opex 390 px không cắt nút, chip lọc xếp ngang cuộn được, ô nhập / nút cùng hàng cao bằng nhau (cuối `modules.css`), tiêu đề hộp thoại không nhảy h2 → h4. (Ô `contractRef`: theo D13.)
- D10 — **Đợt chưa đến bước**: đợt `pending` của hợp đồng chưa đến bước thanh toán không tính "thiếu hồ sơ" ở đâu (`_global_counts.missingDocs`, Inbox, kết luận Đợt thanh toán); `requiredMissing` vẫn trả, hàng ghi "Chưa đến bước", tone trung tính. Vẫn tạo / sửa / lập lịch được. "Đến bước": C-23.
- D11 — **Thanh bước một chiều**: mọi bước sau bước hiện tại hiện `todo`; bước hiện tại = bước chưa xong đầu tiên (C-26).
- D12 — **Kết luận Hồ sơ chứng từ** theo số đợt đang chờ chứng từ (chỉ hợp đồng đến bước); không AN TOÀN khi còn đợt chờ.
- D13 — **Mã hợp đồng trên Opex suy ra** từ hợp đồng đã gắn (link); ô `contractRef` chỉ đọc khi có giá trị cũ và không có hợp đồng gắn. Nhập Excel giữ cột.
- D14 — **Gắn tài liệu đã tách = liên kết**: gắn (hàng loạt và từng dòng) thêm `DocLink` nếu chưa có, idempotent, cùng commit (đối tượng: C-25).
- D15 — **Khung đợt thanh toán**: bấm một đợt (trang Đợt, Inbox, bước tiếp) mở khung: đầu khung = hợp đồng + dòng Opex / Capex (link) + số tiền / hạn / trạng thái; checklist (`payRender` cho một đợt); tài liệu đã tách khớp + gắn hàng loạt; nút chính theo bước (Nộp hồ sơ / Ghi nhận thanh toán). Hàng đợt có nội dung hợp đồng; bỏ lặp "Đợt 1 · Đợt 1".
- D16 — **Mẫu đầu khung** cho mọi khung chi tiết Tài chính (Opex, Capex, hợp đồng, đợt, tờ trình, hồ sơ): [nút chính] [phụ] … [⋯ menu: Xoá…], một helper dùng chung (`spActionsHtml` hoặc tương đương).
- D17 — **Vỏ app**: số đếm trên rail ≥ 11 px (`base.css`), không vỡ ở 390 px (tab đáy).
- D18 — (Chủ sản phẩm, 07/12) Editor được nhập giá trị hợp đồng khi tạo / khai lịch; approver vẫn sửa được. Giữ hành vi hiện tại.
- Quy tắc áp dụng: 4, 5, 6, 7 (endpoint mới chọn quyền Chi phí rõ), 9 (không có danh sách VM), 10 (không file xuất mới), 11 (test số liệu), 12, 13 (`api.*`, chạy `gen_api_client.py`).

# Tiêu chí hoàn thành (kiểm chứng được)
- [ ] (Chủ sản phẩm, 07/12) `/impeccable critique` Tài chính lần tới ≥ **36/40** (lần trước 25: Nielsen 3,3,3,2,2,2,3,2,2,3); vươn tới **40/40**, mọi tiêu chí mức 4. Khoảng trống + task: `.vibe/GAP.md`.
- [ ] `pytest tests -q -m "not slow"` pass. Test số liệu: `contract_step` mọi trạng thái, lịch đợt `split` 30/70 của 100.000.001 đ (30.000.000 + 70.000.001), `cycle` quý cho 12 tháng (4 đợt, hạn đúng), bulk attach 2 cặp ok + 1 cặp sai (PR1, đã đạt); ngưỡng D7 (ngân sách 99 / 100 / 101 triệu với ngưỡng 100 triệu); workspace: số truy vấn cố định khi 1 và 5 hợp đồng.
- [ ] `ctVerdict` trên demo có hợp đồng nháp → không còn "AN TOÀN".
- [ ] `check_api_usage.py` OK; `api_client.js` khớp generator.
- [ ] `ui_audit.js` 1440 + 390 cho `#/contracts`, `#/budget/opex`, `#/budget/item?...`, `#/docbundles`: không lệch hàng / cắt chữ / cuộn ngang.

# Task PR2
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| F-11a | D10 + D12 theo C-23 / C-24: biểu thức "đến bước" dùng chung; missingDocs / tone thiếu hồ sơ / nhãn requiredMissing / kết luận Hồ sơ chứng từ | — | Cao | done |
| F-11b | D11 theo C-26 + Gate 2 F3: `contract_step` dùng `reached` (HĐ nháp đã trả → bước nộp / trả) | F-11a | TB | done |
| F-11c | D14 theo C-25 (liên kết hợp đồng khi gắn) | F-11a | Cao | done |
| F-12 | Ngưỡng D7 theo C-02 | F-11b | Cao | done |
| F-13 | Khung đợt D15 + D13 theo C-27 | F-11c | TB | done |
| F-14a | Hồ sơ khoản chi backend (endpoint + test số truy vấn) | F-12, F-13 | Cao | done |
| F-14b | Hồ sơ khoản chi frontend (trang, routes, nút mở) | F-14a | TB | done |
| F-15 | P2 + polish + D16 + D17 (F-15a seed, F-15b đầu khung, F-15c polish) | F-14b | TB | done |
| G-1 | Chặn mất dữ liệu: xác nhận đóng / rời khi chưa lưu, Esc trả focus (GAP.md §3) | F-15 | Cao | done |
| G-2 | Kiểm form tại chỗ, 409 giữ dữ liệu + "Mở bản mới nhất" | G-1 | TB | done |
| G-3 | "Đã …" trong dòng trạng thái + Hoàn tác (ngừng khoản, ghi nhận thanh toán) | G-2 | TB | done |
| G-4a | Thuật ngữ + ⓘ + trạng thái rỗng: Ngân sách / Kế hoạch / Nhập Excel | G-3 | Thấp | done |
| G-4b | Thuật ngữ + ⓘ: Hợp đồng / Đợt / Tờ trình / Hồ sơ | F-13, G-4a | Thấp | done |
| G-5 | Bộ lọc nhớ được (hash + uiPref), Opex dùng uiListKeys / uiPaneOrDialog | G-4a | TB | done |
| G-6 | Tờ trình: danh sách → khung chi tiết | F-15 | TB | done |
| Q-1 | H1 stepper đúng: số bước thật, khoản xong / gia hạn / ngừng đóng stepper (`workflow.py` + `spFlowHtml`) | G-5 | TB | done |
| Q-2 | H4 Hợp đồng / Đợt: thanh hành động chung, bỏ "Đợt N" lặp, nhãn động từ, HĐ không mượn stepper Capex, thứ tự thanh công cụ | G-5 | Thấp | done |
| Q-3 | H6/H3/H2 Tờ trình + Hồ sơ khoản chi: ô tìm, gợi ý mã HĐ, nhãn + ⓘ, breadcrumb, khối rỗng một dòng có nút | G-5 | Thấp | done |
| Q-4 | H5/H9/H8/H2 Opex + Capex: kiểm khoảng ngày + VAT tại chỗ, một lỗi mỗi ô, chip "Tất cả" ẩn, rỗng do lọc, Capex ⋯, glyph quy trình trung tính | Q-1 | TB | done |
| Q-5 | H3 Hoàn tác xoá (D20) + Hoàn tác lưu Sửa Opex / Capex | Q-4 | TB | done |
| G-7 | Sửa Gate 2 milestone (F1–F5, F7, F8) | Q-5 | TB | done |
| G-8 | Sửa điểm /simplify | G-7 | TB | done |
| G-40 | Phần thêm để lên 40/40: X-1..X-12 + spike S-1 trong `.vibe/GAP.md` §4 (Gate 1 trước khi code) | G-6 | Cao | todo (PR sau, sau khi chấm lại critique) |
| F-16 | Tạo dữ liệu demo đủ Opex / đợt / hồ sơ trước critique; Gate 2, /simplify, /security-review, docs, critique lại | tất cả | — | done trừ chấm lại critique (chuyển PR sau) |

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
