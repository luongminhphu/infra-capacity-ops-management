# Gate 1 (Fable, PR-A) — PASS WITH CONCERNS
## C-1 [Major] D3 mức 1–2 crit ngay khi quá RPO → nhiễu theo nhịp backup đêm (Inbox / sự kiện / điểm sức khoẻ / Điều hành)
- Quyết định: Accepted. Giữ biên crit = RPO mục tiêu + (rpo_crit_hours − rpo_hours) cho MỌI client (cả có hệ thống); quá RPO → warn "Quá RPO". Không crit tức thì. test_dr.py:38 giữ nguyên (warn).
## C-2 [Major] D3 mức 3–4 bỏ min() nới lỏng
- Quyết định: theo Q2 của chủ sản phẩm (RPO theo mức). Có biên crit (C-1) nên mức 3 crit sau 94 giờ, mức 4 sau 214 giờ; lịch hụt đêm vẫn bắt ở tab Tuân thủ lịch. Ghi rủi ro trong báo cáo cho chủ sản phẩm.
## C-3 [Major] D3 các chỗ chữ / số theo rpoHours
- Accepted → brief A-2: report_backup.py:209, :898-902; analysis.py:453 (tiêu đề finding — alertKey đổi một lần, chấp nhận), :735; backup.js:309; excel_backup.py:80,:211; services/entities.py:481; test_dr.py:124-125 (client_rpo trả cặp giờ + mức).
## C-4 [Major] D1 pill đổi nhưng headline / điểm 1 vẫn capacity
- Accepted: khi điểm sức khoẻ kéo xuống, headline web = câu về mảng kéo xuống; câu capacity thành điểm có nhãn "Capacity:"; sửa comment executive.js:127-129; dòng ghi chú "Báo cáo PDF Điều hành là báo cáo capacity".
## C-5 [Major] D1 khác phạm vi vCenter / thời điểm
- Accepted: lọc cluster điểm sức khoẻ theo vCenter đang chọn; nhãn "Kết luận chung" chỉ khi đã có điểm; lỗi / chưa tải → giữ "Kết luận capacity". Chữ nói rõ "capacity + điểm sức khoẻ cluster".
## C-6 [Minor] D5 "—" chỉ ở web
- Accepted: summary.line() shortfall/shortfallMax = None khi status no_entitlement (web + PDF + Excel); assess giữ số, đổi hiển thị ở web + report_license.py. Sophos chưa khai: missing = [], coverageSub, protected/coveragePct None.
## C-7 [Minor] D4 ghi "(mặc định mức 3)"; kiểm test đếm systemLevels. Accepted.
## C-8 [Minor] D7 deep link — Opus đã sửa enTabs (wantTab khi tab chưa có); kiểm bằng trình duyệt ở Verify.
## C-9 [Minor] D6 dùng c["label"] nếu đã kèm vCenter. Accepted → brief.

# Gate 2 (Fable, PR-A) — PASS WITH CONCERNS
## C-10 [Major] "Kết luận chung" chỉ gộp điểm cluster
- Quyết định: Accepted một phần → CF-A6: gộp thêm điểm sức khoẻ theo hệ thống (`d.systems`, cùng phạm vi owner) và đổi nhãn "Kết luận chung (capacity + điểm sức khoẻ)". Mảng không gắn cluster / hệ thống (VCSA, pool NetBackup, TLS, nguồn mất kết nối) — Deferred: báo chủ sản phẩm, đưa vào PR-C nếu muốn (nguồn Inbox).
## C-11..C-16 [Minor] → CF-A6: F2 nhãn theo "đã có điểm cho phạm vi"; F3 KPI backup "RPO mục tiêu"; F4 chi phí bù thiếu khi no_entitlement (web + PDF, không cộng tổng); F5 na / lỗi dữ liệu cũ; F6 tab chỉ nhận EN_TABS + xoá wantTab khi timeline lỗi; F7 chữ "hệ thống vượt RTO" gồm nhóm chưa có owner; A3 kẹp max(0) trong chữ biên crit.

# Gate 1 PR-B (06/12)
## C-17 [Blocker] Ô tiền kiểu ô ẩn bắn change mỗi phím → PUT mỗi phím (Trần ngân sách)
- Quyết định: Accepted, đổi cách (Q1 của Fable): giữ `type=number`, thêm dòng chữ sống dưới ô "= 1.250.000.000 đ · ≈ 1,25 tỷ đ" qua `data-money` + một listener `input` uỷ quyền trong ui.js. Không đổi cách đọc giá trị → loại luôn C-18, C-19.
## C-18 [Major] Quy tắc đọc số khi dán → sai 100 lần — Resolved bởi C-17 (type=number tự từ chối chữ, không tách nghìn).
## C-19 [Major] placeholder / focus / step rơi vào ô ẩn — Resolved bởi C-17.
## C-20 [Major] B-5 cần biết giá nào đã lưu — Accepted: response `/showback` + PUT thêm `prices.saved` (danh sách khoá đã lưu cho năm, `disk_gb|<tier>`) chỉ đọc; placeholder ghi giá mặc định đang áp dụng; test backend.
## C-21 [Major] B-2 table-stack không hợp Owner / Phân bổ / bảng dài — Accepted: B-2 chỉ Điều hành (biến thể chữ dài căn trái), Người dùng, Lưu trữ, cluster Dự phóng. Owner + showback Phân bổ giữ `.table-scroll` (MASTER §6 cho phép) → Deferred. Thêm lớp biến thể `.table-stack-prose` (DB2 nới).
## C-22 [Minor] Ô tiền ở renovation / spend_report / spend_quote — Accepted: gắn `data-money` luôn.
## C-23 [Minor] Mốc 599 vs 640 — Accepted chấp nhận, không đổi mốc chung.
## C-24 [Minor] B-4 hướng — chốt: lưu `open` của `<details>` + selector ô đang focus trước `renderBomView()`, khôi phục sau.
## P1 bỏ sót → PR-C: Capex `spPaneOrDialog`, thanh 9 nút Kế hoạch, Sizing quá dài, `dbLinkPicker` + checklist → Hồ sơ chứng từ, So sánh giả định khôi phục.

# Gate 2 PR-B (06/12)
## C-25 [Major] Bảng Lưu trữ table-layout fixed tràn chữ 600–1000 px — Accepted, Opus sửa: th / ô chữ / tag xuống dòng, cột Giữ 10,5rem; đo 620–1440 px: 0 ô tràn.
## C-26 [Major] Lưu đơn giá coi ô badInput là trống → xoá giá đã lưu — Accepted, Opus sửa: badInput đi qua uiRangeError.
## C-27 [Minor] Gợi ý tiền làm tròn số lẻ ("1.250000" → "= 1 đ") — Accepted: số không nguyên = không hợp lệ.
## C-28 [Minor] aria-live mỗi phím; gợi ý đẩy lệch hàng form Đã thanh toán — Accepted: bỏ aria-live (đã có aria-describedby); gợi ý nổi dưới ô trong `.pay-paid-form`.
## C-29 [Minor] BOM mất chữ ô dự án khi tóm tắt lại — Accepted: bomReadProject() trước khi vẽ lại. Giữ chữ đang gõ dở trong ô cấu hình khi response về: Deferred (có từ trước).
## C-30 [Minor] Placeholder tầng disk "Chưa nhập"; câu xác nhận chưa tách đổi / xoá; Q1 giá mặc định theo biến môi trường — Deferred (PR-C, cùng nhóm "chưa có đơn giá").

# Gate 1 PR-C (06/12)
## C-31 [Blocker] C-7 dùng Inbox sai (không có nguồn mất kết nối, không lọc vCenter / owner, khác theo người xem, đếm trùng) — Accepted: `healthscore.service.report` trả thêm khối `outside` = sự kiện `ops_event_open` không gắn cluster / hệ thống, gom theo nguồn + mức; nguồn mất kết nối từ `/api/sources/status` (đã tải ở thanh trên). Khi lọc một vCenter: bỏ khối ngoài (cùng quy ước điểm hệ thống, Q2). Mục ngoài vẫn theo "xấu nhất mọi mảng" (quyết định chủ sản phẩm) — nêu rõ trong câu kết; báo chủ sản phẩm rủi ro đỏ thường trực (Q1).
## C-32 [Blocker] C-5 tách MENU đổi path + vỡ test — Accepted: giữ MENU; `renderSubNav` vẽ tab theo `PAGE_TAB_GROUPS` vào menu con khi entry có nhóm, ẩn `#pageTabs`; < 1024 px giữ select "Mục".
## C-33 [Major] C-2 link sự cố không có đích + rủi ro IDOR — Accepted: `/api/owner/overview` trả thêm id hệ thống có sự cố mở (trong tập của owner); link chọn hệ thống đó và cuộn tới danh sách sự cố của Hồ sơ; không mở API sự cố cho owner. Test ở test_owner_access.py. Gate 2 bắt buộc.
## C-34 [Major] C-1 mức thẻ datastore / VM / máy chủ không có từ backend — Accepted: datastore_card thêm `level` từ hàm sẵn có của infra (cùng ngưỡng alert_rules); VM / máy chủ: mức = xấu nhất của `openWorst` (timeline) và các khối đã có mức trên thẻ; không đặt ngưỡng trong JS. Thẻ CI cluster: một mức, dòng phụ ghi "sự kiện: … · điểm sức khoẻ: …".
## C-35 [Major] C-3 tờ trình chỉ điền được khi dự án gắn Capex — Accepted: có `d.capex` → `ppOpenCreate({capexCode, subject})`; không có → nút khoá + lý do "Gắn Capex để soạn tờ trình". "Chốt thực chi": chỉ đổi kiểu nút (secondary ngoài Nghiệm thu / Bàn giao), không ẩn.
## C-36 [Major] C-4 Đợt thanh toán đếm theo trang đang tải — Accepted: backend trả số đếm toàn cục (chưa thanh toán / quá hạn / thiếu hồ sơ) không phụ thuộc bộ lọc, test số liệu; task riêng.
## C-37 [Minor] Phạm vi — Accepted: tách PR-C1 (C-1, C-2, C-4, C-7) / PR-C2 (C-3, C-5, C-6, C-8). C-8 làm cuối, có thể Deferred. CSS: mỗi task thêm ở cuối modules.css, đọc lại file ngay trước khi sửa.

## Gate 2 PR-C1 (Fable: PASS WITH CONCERNS)
- C-38 [Major] F1 `_outside` bỏ sự kiện xcheck / endpoint trên CI đã thuộc cluster → Accepted → CF-C5: chỉ bỏ khi source ∈ calc.SOURCE_COMPONENT; counted chỉ từ hệ thống active.
- C-39 [Major] F2 cổng Owner hiện tiêu đề sự cố khớp qua root_ci_id (VM owner khác) → Accepted, Opus quyết: chỉ lấy sự cố có ci_id ∈ related, áp cho cả build và overview → CF-C5.
- C-40 [Minor] F3 exec: khối nguồn khi owner scope, nhãn khi chưa có điểm, mức nguồn tự quy đổi → Accepted → CF-C5 (dùng item.level).
- C-41 [Minor] F4 `_outside` không lọc nguồn module đã ẩn → Accepted → CF-C5.
- C-42 [Minor] F5 entity.js gọi /health-score/entity hai lần, kết luận từ d cũ → Accepted → CF-C5.
- C-43 [Minor] F6 AN TOÀN khi thiếu dữ liệu → Accepted → CF-C5.
- C-44 [Minor] F7 payments.js thiếu global khi rollout → Accepted (fallback một dòng); openTotal gốc giữ vì test / trang chủ còn đọc.
- Q1 bất đối xứng thang đo trong / ngoài cluster → Deferred: đã hỏi chủ sản phẩm (có chặn ở CẢNH BÁO không); mặc định theo "mức xấu nhất mọi mảng".

## Gate 2 PR-C2 (Fable: PASS WITH CONCERNS)
- C-45 [Major] F1 Lưu gộp đổi hồ sơ split → review khi chỉ thêm liên kết → Accepted → CF-C11: chỉ PUT /items khi tài liệu đổi; dbShow lại sau lưu liên kết.
- C-46 [Major] F2 Δ khi một bên null → Accepted → CF-C12: "—" khi thiếu, làm tròn trước khi gắn dấu.
- C-47 [Major] F3 chọn là thêm phá bàn phím / reset bộ chọn → Accepted, Opus quyết: giữ nút "Thêm" nhỏ cạnh ô Đối tượng (không thêm khi change), chỉ vẽ lại chip, giữ Loại / Hợp đồng đã chọn, focus về ô Đối tượng; vẫn một nút Lưu → CF-C11.
- C-48 [Major] F4 Capex mất nhãn trạng thái → Accepted → CF-C12 (nhãn chữ như Opex).
- C-49..C-53 [Minor] F5 dấu "chưa lưu" + poll không vẽ đè khi dirty; F6 thông báo lưu một phần + reload; F7 tóm tắt Sizing ghi "(đã sửa, chưa tính lại)"; F8 Escape / click ngoài đóng menu Khác; F9 đóng #spDialog khi vẽ vào khung + lỗi vào khung → Accepted.
- C-54 [Minor] F10 reveal mục con đang mở; người không phải admin ở tab Nguồn → Accepted (kiểm quyền, có ghi chú nếu thấy tab mà không có bảng).
- Q1 (split giữ khi sửa metadata) → Deferred: thay đổi backend `doc_bundles.save_items`, ngoài PR-C2.
- Q2 → chấp nhận: lý do khoá hiện ở dòng #bkRpMsg cạnh nút.
