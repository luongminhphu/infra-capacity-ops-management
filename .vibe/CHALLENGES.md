# Challenges: ISO (ISO-1 đến ISO-4)
## Gate 1 plan (26/12/2026), kết luận BLOCK → đã gỡ
- C-01 [Blocker] "Có bằng chứng" = `not empty` nói quá / nói thiếu: Accepted. Builder trả `missing` riêng, `empty` chỉ quyết định file "không có dữ liệu"; thêm trạng thái `error`; `basis` period / snapshot; kỳ tương lai 400; bảng quy tắc ở I1-B mục 2; nguồn ngừng đồng bộ → còn thiếu.
- C-02 [Major] Lỗi SQL một control làm hỏng cả gói trên PostgreSQL: Accepted, `begin_nested()` mỗi control, không cache kết quả có lỗi.
- C-03 [Major] `files()` lỗi thì trang và gói lệch: Accepted, gói gọi `files()` ngay trong try của control đó; trang không dựng file nên chấp nhận chênh lệch này.
- C-04 [Major] Quyền `audit` thấy dữ liệu nhóm khác: Accepted thành quyết định D11.
- C-05 [Major] Dòng tay trong `controlled_document` cướp mã báo cáo, mất khi khôi phục: Accepted, D7 đổi sang bảng riêng `iso_document`.
- C-06 [Major] Kỳ cũ bị cắt bởi thời hạn lưu: Accepted, control theo kỳ ghi "Chỉ còn dữ liệu từ <ngày>"; việc tự ghi không suy từ `audit_log`.
- C-07 [Major] Một diễn tập không được dời hạn cả việc: Accepted, hạn = hạn sớm nhất trong mọi hệ thống mức 1–2 + "x / y còn hạn" (D8).
- C-08 [Minor] Cache: Accepted, chỉ cache phần control; khối `iso` tính mỗi lần.
- C-09 [Minor] `_merge` sự cố làm mất cột ATTT; so người bằng user.id: Accepted (ISO-4).
- C-10 [Minor] Nhóm quyền `iso`: SOURCE_AREA, agenda, test_access, config_backup registry, không vào events / alert_rules, tab đầu mở được, sửa CLAUDE.md dòng evidence: Accepted.
- Q1 khoá nhập Excel: cột ID ẩn, rồi mã. Q2 sửa ghi nhầm: dòng "huỷ" tham chiếu, chặn ngày tương lai. Q3 link: chỉ https, `rel=noopener noreferrer`, không giới hạn host (chưa biết tên miền SharePoint của HSC). Q4: đo thời gian overview trên demo trước khi chốt cache.
## Gate 2 ISO-1 (26/12/2026), PASS WITH CONCERNS
- F1 [Major] A.5.33 / A.8.15 bị cắt bởi thời hạn lưu: Accepted (`purged`). F2 [Major] email người miễn trừ ở A.5.36: Accepted. F3 [Major] số hiện trạng bị gọi là "trong kỳ": Accepted, bỏ chữ "trong kỳ" ở câu kết luận, thẻ "Hiện trạng" ở dòng và ô chi tiết.
- F4–F8 [Minor]: Accepted; riêng khoá cache toàn cục giữ nguyên (overview 0,4 giây trên demo), lỗi cache 60 giây.
- Q1: chưa đo trên DB thật. Q2: D11 chỉ áp cho file MỚI; `A.8.6` (đơn giá host) và `A.5.18` (email owner) là báo cáo sẵn có, vai Kiểm toán đã đọc được ở nhóm `demand` / `owners`.
- A1 (thiết bị xoá khỏi sổ không qua thanh lý) và A2 (nguồn đã gỡ khỏi cấu hình): chấp nhận, ghi ở HISTORY mục Mở.

## Gate 2 ISO-2 (26/12/2026), PASS WITH CONCERNS, sửa hết
- C-20 [Major] Nhập lại cùng file nhân đôi dòng mới chưa có mã: Accepted, ghép thêm theo tên + loại trong các tài liệu chưa có mã.
- C-21 [Minor ×6] ID ẩn của môi trường khác, ô Trạng thái / Phiên bản bị xoá, `2.0` thành `2`, quá 1.000 dòng bị cắt im lặng, Tổng quan vẽ đè khi đổi tab nhanh, ký tự điều khiển: Accepted, đã sửa.

## Gate 2 ISO-3 (26/12/2026), PASS WITH CONCERNS, sửa hết
- C-30 [Major] Kỳ rà soát theo đợt chưa gửi email, và dòng "/x", vẫn dời hạn: Accepted, bỏ kỳ cha + dòng còn lại, tính từ đợt đầu đã gửi (có test).
- C-31 [Minor ×6] vCenter chưa đọc được quyền thì im lặng, câu chữ "chưa làm lần nào" sai với quyền vCenter, mục ngoài cửa sổ ở lịch việc, diễn tập hỏng tính là còn hạn, báo động khi chưa có hệ thống / module backup tắt, huỷ đồng thời trả 500: Accepted, đã sửa.
- Q1: diễn tập đạt một phần vẫn dời hạn, theo quy tắc sẵn có của trang DR. Q2: kỳ rà soát tính từ ngày mở, ghi trong hướng dẫn. A2 (chỉ mở tháng 1 mà chu kỳ 6 tháng): chấp nhận, do cấu hình.
