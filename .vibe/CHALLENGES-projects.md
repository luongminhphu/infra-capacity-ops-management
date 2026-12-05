# Gate 1 — PLAN-projects (Fable, 01/12): BLOCK
- F1 Blocker dự án IT chưa có mô hình chi phí, trùng CapexProject → Resolved (chủ sản phẩm 01/12/2026): DAIT là lớp hồ sơ trên Capex — gắn `capex_project_id`, số tiền đọc từ Capex + hợp đồng + thanh toán (một nguồn số); chỉ nhập tay khi dự án không có Capex.
- F2 Major floor / UNIQUE / lọc kind → Accepted: floor NULL cho IT (DROP NOT NULL idempotent PostgreSQL), giữ uq_renov_floor_year; mọi truy vấn cải tạo lọc kind = 'renovation'.
- F3 Blocker chữ trích trên project_documents → Accepted: bảng `spend_file_text` cho mọi SpendFile (FK CASCADE, xoá cùng purge), nạp lùi bằng job leader.
- F4 Major trích chữ đồng bộ → Accepted: upload ghi pending; trích ở job nền, tiến trình con có timeout + RLIMIT_AS, trần trang / ký tự; docx python-docx, xlsx xlsx_io.
- F5 Major đoạn trích lọt quyền / Hỏi ICO → Accepted: /api/spend/projects/search (require_spend viewer + feature spend); Ctrl K chỉ tên + mã, không đoạn trích; Hỏi ICO / MCP không nhận đoạn trích (Q3 chốt 01/12/2026: không gửi đoạn trích).
- F6 Major tsvector / unaccent → Accepted: bản đầu LIKE trên text_norm cả hai DB (shortcut ghi rõ ngưỡng thêm GIN); đoạn trích lưu bản gốc đã cắt có dấu.
- F7 Major nhắc hạn → Accepted: bản đầu mốc vào Inbox + Lịch hạn, không email.
- F8 Major project_links trùng → Accepted: bỏ project_links; báo giá dùng FK sẵn có; hợp đồng / tờ trình / thanh toán qua capex_project_id.
- F9 Major chia PR → Accepted: 4 PR (lõi + so sánh + menu → mốc → tài liệu + CO/CQ → trích chữ + tìm kiếm).
- F10 Minor → Accepted: giữ id trang spend-renovations (đổi nhãn + PATH_ALIASES), dùng config_tags, scale đăng ký stored_text + norm_text tên chỉ số, roundup, PREFIXES DAIT, ghi quyền approver vào spend-module.md.

# Gate 2 — P-01 (Fable, 01/12): PASS WITH CONCERNS
- F1 Major thực chi dở dang thắng trong so sánh → Accepted → P-01b: actual chỉ dùng khi dự án đã đóng; còn lại awarded → estimate.
- F2 Major awarded lấy stated_subtotal → Accepted → P-01b: cùng số trang báo giá (tổng dòng × fx, trước VAT, `subtotalVnd`), đọc dòng theo lô, cờ `awardedPartial`, dùng helper fx / to_int có sẵn. (Q1: Opus chốt = số trang báo giá, để một nguồn số.)
- F3 Major một Capex nhiều DAIT đếm lặp → Accepted → P-01b: 409 khi Capex đã gắn dự án IT khác (Q2: Opus chốt chặn; nới sau nếu chủ sản phẩm cần chia).
- F4 Minor nhánh chết → Accepted → P-01b.
- F5 Minor NaN / Infinity → Accepted → P-01b.
- F6 Minor import / kiểm trùng floor không lọc kind → Accepted → P-01b. Thông báo sai trên SQLite cũ: Rejected (chỉ máy dev).
- A2 estimate gồm Capex draft, không lọc năm: chủ ý (dự án IT theo dõi toàn dự án Capex).

# Gate 1 — PR2 / P-02 (Fable, 05/12): PASS WITH CONCERNS
- F1 Major phase ↔ status lệch → Accepted: `phase` 7 giá trị init…handover; trả ra `closed` khi status = closed; PUT /phase 409 khi dự án đã chốt, không nhận closed;
  ô "Trạng thái" bỏ khỏi form, status planning/executing suy từ phase (≥ execute → executing) khi đổi phase; nạp lùi idempotent status=executing ∧ phase=init → execute.
- F2 Major checklist đếm item cũ / AI chưa xác nhận → Accepted: `superseded_at IS NULL` và (source = manual hoặc bundle đã tách `split_at IS NOT NULL`); nhãn "có trong hồ sơ chứng từ liên kết".
  Q1 (báo giá / hợp đồng qua Capex): Deferred → P-03 (tài liệu dự án tải lẻ + liên kết); PR2 chỉ đọc bundle nối project_id.
- F3 Major lách cổng approver → Accepted: cần approver khi phase cũ HOẶC mới thuộc nhóm có cổng (accept, handover) — áp cho done, bỏ done, xoá, đổi phase của mốc và đổi phase dự án.
- F4 Minor home.js + đọc ?code= → Accepted.
- F5 Minor crit mãi → Accepted: agenda cắt −90 ngày, Inbox sắp theo hạn + limit; tài liệu ghi "xoá mốc hoặc chốt dự án".
- F6 Minor → Accepted: xoá mốc tay trong delete_project, PUT /phase bump_version, ẩn tiến độ cho is_historical, due_date bắt buộc khi tạo mốc.

# Gate 2 — P-02 (Fable, 05/12): PASS WITH CONCERNS
- F1 Major editor sửa mốc nghiệm thu đã xong → Accepted. Q1 Opus chốt: mốc có cổng (accept / handover) — editor được tạo / sửa / xoá khi CHƯA xong (lập kế hoạch);
  đánh dấu xong, bỏ xong, sửa hoặc xoá khi ĐÃ xong, đổi phase sang / khỏi nhóm cổng cần approver.
- F2 Minor deep link giữ state cũ → Accepted: tiêu thụ một lần bằng history.replaceState, bỏ rnState.linked; dự án không tồn tại → về danh sách.
- F3 Minor lệch status khi rollout → Accepted: UPDATE đối xứng status='planning' ↔ phase trước execute (status <> 'closed'); có test.
- F4 Minor reopen dự án chốt trước P-02 về Khởi tạo → Accepted: reopen đặt phase='execute' khi phase trước execute.
- F5 Minor → Accepted: doneAt qua timeutil.to_iso_utc; nextMilestone bỏ cho dự án đã chốt; done phải là bool (422); POST theo quy tắc F1.

# Gate 1 — P-03 (Fable, 05/12): PASS WITH CONCERNS
- F1 Major báo giá dự án IT không tick → Accepted: cùng điều kiện danh sách gói báo giá trên trang (renovation_project_id, hoặc kind it ∧ capex_project_id).
- F2 Major tick khi chưa có file / chưa xác nhận → Accepted: quotation cần Quotation.file_id; contract cần status = 'signed'; nguồn hợp đồng chỉ cho kind it (cải tạo chung Capex nhiều tầng thì không áp).
- F3 Major SpendFile mồ côi → Accepted: xoá item → flush → db.delete(file) → commit → files.remove (mẫu spend_docs).
- F4 Major validate thứ hai / serial hai dạng → Accepted: được sửa doc_bundles.py, tách phần trường của `_row` thành helper dùng chung; serial lưu như người gõ, lọc so khớp bằng norm_serial hai vế ở backend.
- F5 Minor → Accepted: CHECK (bundle_id IS NULL) <> (project_id IS NULL) và project_id IS NULL OR file_id IS NOT NULL.
- F6 Minor → Accepted: IntegrityError khi xoá dự án → 409.
- F7 Minor → Accepted: dùng doc_bundles.read_file (không thêm nhánh 410 riêng).
- Q1 tải biên bản nghiệm thu tick checklist chỉ cần editor: chấp nhận — checklist là thông tin, cổng approver nằm ở mốc (P-02). Q2 bundle nối hợp đồng / thanh toán / Capex: ngoài phạm vi, ghi tài liệu. Q3 CO / CQ ảnh JPG: chỉ PDF / docx / xlsx, thông báo lỗi + tài liệu nói rõ "scan thành PDF".

# Gate 2 — P-04a (Fable, 05/12): PASS WITH CONCERNS
- F1 Major lỗi kho tạm thời thành error vĩnh viễn → Accepted: `blobstore.BlobCorrupt` (sai sha) + `BlobNotFound` mới ghi error; BlobError khác → dừng vòng, không ghi dòng. Thử lại dòng error tự động: Deferred (xoá dòng để trích lại).
- F2 Minor ngoại lệ lạ chặn hàng đợi → Accepted: bắt Exception theo file (ghi error + log), guard_zip bọc Exception, bỏ NUL.
- F3 Minor truncated bị bỏ → Accepted: cột `truncated` (bảng mới, chưa phát hành).
- F4 Minor file xoá giữa chừng → Accepted: lấy id trước, `db.get` từng file, bỏ file đã xoá / purge.
- F5 Minor chữ của file purge sót khi race → Accepted một phần: P-04b luôn lọc `purged_at IS NULL`; tick kiểm purged ngay trước khi đọc.
- Q1 phạm vi file → P-04b chỉ join tài liệu của dự án + test hợp đồng cùng từ khoá không lộ. Q2 tiến độ nạp lùi: Deferred.
- A2 thông báo "PDF" cho docx/xlsx: Deferred (P-04b không hiện cột error). A3 skipped thừa: giữ (vô hại). A4 docx header/footer: ghi docs.

# Gate 1 — P-07 (Fable, 05/12): PASS WITH CONCERNS
- F1 Major giá trị chính → Accepted: dựng dòng danh sách dùng chung (`list_projects` và danh mục gọi cùng hàm), backend trả `main` + `mainKind`, `rnMain` chỉ đọc. Quy tắc theo code hiện có (cải tạo: tổng theo nhóm, PREFERENCE_CURRENT / HISTORY; IT: thực chi khi đóng → báo giá trúng → dự toán).
- F2 Major checklist theo lô → Accepted: một hàm lô `doc_categories_many(db, ps)`; bản một dự án gọi lại nó; test bằng nhau với chi tiết + đếm truy vấn.
- F3 Major lịch sử / đã đóng → Accepted: dự án lịch sử không chấm checklist / mốc ("—"), hồ sơ PDF / Excel của dự án lịch sử bỏ hai khối; mốc quá hạn chỉ dự án chưa đóng, không áp MILESTONE_STALE_DAYS.
- F4 Major lọc → Accepted: thẻ có rpt-opts loại + mở / đóng / tất cả; nút trên trang truyền loại đang chọn; không thêm lọc năm; 422 tham số sai; > 500 ghi "đã cắt".
- F5 Major thứ tự route → Accepted: khai ngay sau /renovations/search, test qua HTTP.
- F6 Major escape / công thức / serial dài → Accepted.
- F7 Minor VAT → Accepted: cột "Nguồn số", không cộng tổng chung.
- F8 Minor → Accepted (chi tiết xuất có tài liệu; viewer đã thấy trên trang).
- Q1 PDF danh mục: Opus chốt chỉ Excel (theo dõi nội bộ, D7 gốc là hồ sơ PDF + Excel) — PDF danh mục để sau nếu chủ sản phẩm cần. Q2: dự án lịch sử có trong danh mục, không chấm.

## Gate 1 P-05 (05/12/2026) — PASS WITH CONCERNS
- F1 Major giá trị 0 làm mất peer → Accepted: lọc theo từng chỉ số, 0 / None ở một bên = không vào dòng đó.
- F2 Major "MỌI chỉ số" gộp → Accepted: theo từng chỉ số (Q1); `exceeds` cần ≥ 2 dự án; so `Decimal`, test biên 0,5× / 1,5×.
- F3 Major thông báo rỗng sai nguyên nhân → Accepted: backend trả số bị loại; JS sửa đủ 3 chỗ `rnState` (reset / query / mở lại sau lưu).
- F4 Major D30 vô nghĩa → Accepted phương án (b): D30 Deferred.
- F5 Major biểu đồ → Accepted: một biểu đồ + select, ≤ 12 peer, nhãn chữ "· dự án này", `chartPalette`, trung vị màu trung tính; cải tạo bỏ biểu đồ.
- F6 Minor → Accepted: ghi Ngoài phạm vi.
- Q2 → giữ dự án mở (dự toán / báo giá trúng), hiện loại tiền trong tooltip + bảng.

## Gate 2 P-05 (05/12/2026) — PASS WITH CONCERNS
- F1 Major excludedBySizeTotal đếm cả peer còn ở dòng khác → Accepted (Q1: số sau lọc): tổng = peer không còn ở dòng nào; dòng mô tả "N dự án để so" = peers.length − tổng.
- F2 Major bộ lọc không reset sau "Danh sách dự án" (lỗi cũ với sameTags) → Accepted: điều kiện `!rnState.current || code khác`.
- F3 Minor Decimal(None) → Accepted: giá trị không phải số > 0 không vào dòng khi similar; không đổi Decimal khi tắt; test None.
- F4 Minor pill "ok" khi < 2 peer → Accepted: `exceeds` None khi < 2 đơn giá, JS hiện uiTag trung tính.
- F5 Minor loại tiền chỉ trong tooltip → Accepted: nhãn trục thêm "(Dự toán)" … khi khác loại dự án hiện tại.
- F6 Minor → Accepted phần: ẩn biểu đồ khi < 2 cột; tooltip không dòng trống; destroy ở renderRenovationsPage nếu gọn. Theme đổi: giữ như trang khác.
