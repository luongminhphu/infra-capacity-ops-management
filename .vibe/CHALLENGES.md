# CHALLENGES — UI9 (Gate 1: PASS WITH CONCERNS, 0 Blocker / 6 Major / 2 Minor)
- C-01 [Major] Bắt `invalid` toàn cục đệ quy: Accepted → bỏ, thêm `novalidate` + `uiFormValid` ở form còn thiếu.
- C-02 [Major] `/None`: Accepted → None = "không gửi" ở mọi khoá option của nguồn (một helper); giá trị `/None` đã lưu đọc như trống.
- C-03 [Major] Hai phép đo Sophos khác nhau: Accepted → D7 đổi: giữ hai số, đặt tên rõ ("Có agent" / "Đạt"), không đổi PDF, Excel, ISO, Inbox.
- C-04 [Major] Hoàn tác xoá cửa sổ bảo trì: Accepted → chỉ cho cửa sổ lẻ, chưa bắt đầu, không gắn kế hoạch nâng cấp; còn lại xác nhận. Route sửa dùng `require_owner_admin`.
- C-05 [Major] Focus lên nút phá huỷ của dòng khác: Accepted → chỉ khớp theo id / khoá đối tượng, không khớp thì focus vùng chứa; chạy khi focus còn ở `<body>`, không hộp thoại mở, `preventScroll`.
- C-06 [Major] Ô tiền: Accepted → chỉ nhận khi đúng một cách hiểu, bắn `input`, có bảng test.
- C-07 [Minor] D9: Accepted → kiểm hết rồi mới ghi; thứ tự kiểm trên giá trị đã gộp; giá trị cũ ngoài khoảng giữ nguyên khi đọc.
- C-08 [Minor] Duyệt phiếu: Accepted → bắt buộc theo loại phiếu, "Sửa lại duyệt" dùng `POST /review` có sẵn.
- Q1 uỷ quyền merge: tin nhắn của chủ sản phẩm 24/12 23:15 giờ VN. Q2 giữ nguyên giá trị cũ.

## Gate 2 UI9-0 (PASS WITH CONCERNS, 2 Major / 3 Minor), đều Accepted, đã sửa
- C-09 [Major] Gõ tay "1.200.000,00" thành 120 triệu → nhóm cuối sau dấu phải đủ 3 chữ số, không thì ô báo lỗi và form không lưu; "-5" báo không hợp lệ.
- C-10 [Major] Điện thoại: focus rơi ra sau khung chi tiết đang mở → về nút quay lại trong khung; vùng dự phòng không vẽ vòng focus.
- C-11 [Minor] Dán "1.200.000 VNĐ" → đọc được. C-12 [Minor] Nút trùng selector ở nhiều dòng → chỉ giữ focus theo selector duy nhất. C-13 [Minor] Hành vi trình duyệt chỉ thử tay bằng Playwright (repo không có test trình duyệt).
## Gate 2 UI9-8 (PASS WITH CONCERNS, 0 Blocker / 2 Major / 3 Minor)
- C-32 [Major] Ghi nhiều đợt thanh toán lỗi giữa chừng mất Hoàn tác, tích lại đợt đã ghi: Accepted → đóng hộp thoại, thông báo nêu đợt lỗi, Hoàn tác cho đợt đã ghi.
- C-33 [Major] Hoàn tác bỏ dòng kế hoạch từ form không trả ghi chú cũ: Accepted.
- C-34 [Minor] Bỏ dòng không hỏi lý do: Rejected, chủ sản phẩm đã chọn vậy ở #366.
- C-35 [Minor] Câu kết luận Tổng quan nêu hạn của mọi năm khi năm lọc trống: Accepted. C-36 [Minor] Thêm test: Accepted một phần (ghi nhiều đợt).
## Gate 2 UI9-2 (PASS WITH CONCERNS, 0 Blocker / 3 Major / 3 Minor)
- C-26 [Major] vCenter đã nhớ làm "Đồng bộ ngay" chỉ đồng bộ một nguồn ở trang không hiện bộ lọc: Accepted → chỉ thu hẹp ở trang có ô chọn vCenter.
- C-27 [Major] Đổi tên nhầm class `.cp-chip` của Chi phí: Accepted → trả lại.
- C-28 [Major] Câu AN TOÀN nói "kể cả khi mất 1 host" khi chưa tính, không nêu storage: Accepted + test.
- C-29 [Minor] Kế hoạch tối ưu PDF / Excel không theo vCenter: Accepted → nhãn ghi "mọi vCenter".
- C-30 [Minor] Bộ lọc cluster từ "Thu hồi được" dính lại: Accepted. C-31 [Minor] Tuỳ chọn vCenter đã xoá nằm lại: Rejected, vô hại.
## Gate 2 UI9-5 (PASS WITH CONCERNS, 0 Blocker / 1 Major / 3 Minor)
- C-22 [Major] Lịch sử mô phỏng còn trong tab sau khi đăng xuất: Accepted → xoá khi về màn hình đăng nhập (đăng xuất, hết phiên).
- C-23 [Minor] "Thêm VM" bấm nhầm làm kẹt duyệt phiếu: Accepted → nút "Bỏ VM này".
- C-24 [Minor] "đặt hàng trước Ngay" ở câu kết luận và PDF: Accepted → `planning.order_text`.
- C-25 [Minor] Hai pod cùng nạp quy tắc license lần đầu trên DB trống có thể chèn đôi: Deferred, có từ trước, chỉ xảy ra ở lần cài đầu.
## Gate 2 UI9-4 (PASS WITH CONCERNS, 0 Blocker / 2 Major / 1 Minor)
- C-19 [Major] Sửa cửa sổ của hệ thống không còn trong danh sách âm thầm đổi sang hệ thống khác: Accepted → thêm lựa chọn của chính hệ thống đó.
- C-20 [Major] Đóng hàng loạt ghi đè ghi chú riêng: Accepted → ghi chú chung chỉ vào sự cố chưa có ghi chú, hoàn tác xoá ghi chú chung.
- C-21 [Minor] `pattern` số phiếu sai cú pháp: Accepted.
## Gate 2 UI9-7 (PASS WITH CONCERNS, 0 Blocker / 3 Major / 2 Minor)
- C-14 [Major] Hoàn tác "Chấp nhận lệch" xoá nhầm ngoại lệ có trước: Accepted → so tập id trước / sau, ngoại lệ bị ghi đè thì không cho hoàn tác.
- C-15 [Major] Hoàn tác miễn trừ agent xoá dòng có trước: Accepted → chỉ cho hoàn tác khi trước đó không có dòng nào.
- C-16 [Major] Câu kết luận Vòng đời nêu mục nhẹ hơn mức chung: Accepted → chọn trong đúng mức nặng nhất, kể cả VMSA chưa quá hạn + test.
- C-17 [Minor] Hoàn tác bỏ gán biến gán tự động thành gán tay: Accepted → chỉ hoàn tác VM gán tay.
- C-18 [Minor] Cách sửa phần cứng VM thiếu Tools và host cũ nhất: Accepted.
## Gate 2 UI9-3 (PASS WITH CONCERNS, 0 Blocker / 2 Major / 4 Minor)
- C-49 [Major] Hoàn tác phạm vi / lịch thủ công ghi đè thay đổi của người khác: Accepted → `bkUndo` đọc lại, chỉ hoàn tác khi máy chủ còn đúng bản vừa lưu.
- C-50 [Major] Lọc đêm / policy trên 1.000 job đã tải: Accepted → lọc trong SQL (`night`, `policy` của `GET /api/backup/jobs`) + test.
- C-51 [Minor] `server` lạ trên URL; hoàn tác diễn tập nhầm dòng (`addedId`); "ngoài phạm vi" ghi rõ kể cả VM tắt: Accepted.
- C-52 [Minor] PDF / Excel còn chữ HWM: Rejected, có chú giải ngay trong báo cáo. Mục Inbox về pool đã đánh dấu xong hiện lại một lần do đổi tiêu đề: chấp nhận.
## Gate 2 UI9-1 (PASS WITH CONCERNS, 0 Blocker / 1 Major / 5 Minor)
- C-46 [Major] Thẻ cluster có thể nặng hơn bảng Điểm sức khoẻ: Accepted một phần → giữ "mức chung = phần nặng nhất", ghi rõ khác biệt ở ⓘ Mức chung.
- C-47 [Minor] `?pay=` áp lại mỗi lần vẽ; phím N lặp; lỗi giao việc im lặng; Điều hành giấu mức capacity khi điểm lỗi: Accepted, đã sửa.
- C-48 [Minor] 403 trên thẻ đối tượng vẫn có "Thử lại": Rejected, quyền có thể vừa được cấp.
- Phạm vi: sửa `app.js`, `core.js`, `base.css`, `sla.js`, `spend_contract.js` theo brief bổ sung; Ctrl K tìm theo tên trang Cài đặt.
## Gate 2 UI9-6 (PASS WITH CONCERNS, 0 Blocker / 2 Major / 4 Minor)
- C-42 [Major] Đổi tab lúc đang tải làm trang license hiện số của phạm vi khác: Accepted → chỉ nhận trả lời của phạm vi hỏi sau cùng (`loadingKey`).
- C-43 [Major] Mọi đề xuất theo nhóm thiết bị bị coi là yếu: Accepted → chọn hàng loạt lại được; PDU / UPS / KVM / ODF xếp nhầm nhóm thì không đề xuất.
- C-44 [Minor] "Mở lại" sau khi rời trang làm bẩn URL; câu kết luận hai dấu chấm; thiếu test `kpi.worst`, `LIC_VI`, dòng Sophos: Accepted.
- C-45 [Minor] Bảng Host không sắp theo Cluster / core / RAM GB: Rejected, các cột đã gộp, Excel vẫn đủ.
## Gate 2 UI9-9 (PASS WITH CONCERNS, 0 Blocker / 1 Major / 5 Minor)
- C-37 [Major] Lưu quy tắc đối soát xoá dấu "chưa lưu" của khung bên cạnh: Accepted → bỏ `uiPanelEdits.clear()`.
- C-38 [Minor] RPO theo mức lưu nguyên chuỗi gõ ("1e2"): Accepted → chuẩn hoá 4 số + test.
- C-39 [Minor] Công tắc Bật của nguồn vẫn gửi cả form: Deferred, cần route chỉ đổi `enabled`; đã thử 9 loại nguồn, dữ liệu không đổi.
- C-40 [Minor] Hoàn tác về ngưỡng cũ ngoài khoảng: Accepted → báo lỗi rõ. Ô tìm khớp chữ trong `<option>`, ô sai bị lọc ẩn: Accepted.
- C-41 [Minor] `FieldError` import chéo từ `spend`: Accepted → `shared/errors.py`.
## Vòng 2 — Gate 1 (8 finding, tất cả Accepted, ghi vào brief) và Gate 2 (0 Blocker / 8 Major / 17 Minor)
- C-53 Gate 1 F1–F8: Accepted. `headroom` chỉ ở Inbox; mức Sophos chỉ hiển thị; lý do license không đổi `result_hash`; `inbox.invalidate()` một chỗ cho ghi Chi phí; ma trận đối soát gộp linh kiện theo CI, trừ S15.
- C-54 [Major] `?month=` vào HTML không escape: Accepted → lọc `YYYY-MM` + `esc`.
- C-55 [Major] Khoá việc `headroom` không mang lý do nên đánh dấu xong là ẩn mãi: Accepted → khoá có `host` / `n1`.
- C-56 [Major] PDF license vừa nói đủ vừa giục chọn edition kia: Accepted → hạ xuống thông tin.
- C-57 [Major] Lỗi linh kiện không lên dòng máy khi serial có cả dòng vCenter và OME (hai CI): Accepted → xét mọi CI của máy + test.
- C-58 [Major] "Tạo thiết bị" từ trang khác ghi `?id=` vào URL trang đó: Accepted → chỉ khi đang ở trang Thiết bị.
- C-59 [Major] Hoàn tác xoá dòng hồ sơ mất ghi chú / người xác nhận: Accepted → trả ghi chú, dòng đã tích thì không cho hoàn tác.
- C-60 [Major] Mỗi lời ghi Chi phí dựng lại Inbox: Accepted một phần → trình duyệt gom một lần sau 1 giây; hai pod lệch tới 60 giây như trước.
- C-61 [Major] Ctrl K hiện báo cáo người dùng không xem được: Accepted → ẩn theo quyền ngay lúc đăng nhập.
- C-62 [Minor] Đã sửa: trùng việc với `capacity` (`overNow` hai phía), số dời tối thiểu 1, "mất hẳn" ở PDF / Excel, sự cố ẩn đếm trùng, Ctrl K 500 kết quả đầu, KPI từ 0, hoàn tác cửa sổ bảo trì lỗi giữa chừng, `rebuildFromRaw` thôi đọc ô chưa lưu, câu `when` X04 / X06 / X07, thanh 0 đ trong PDF showback, dòng "Đang kiểm tra kết nối…" kẹt.
- C-63 [Minor] `rollout.listing` đọc thêm 5 truy vấn cố định khi có kế hoạch đang chạy: Rejected, không tăng theo số kế hoạch.
- C-64 [Minor] Esc hai lần liên tiếp trong hộp thoại có thể đóng không hỏi (Chrome bỏ qua `cancel` lần hai): Deferred, chung cho mọi hộp thoại, có sẵn từ trước.
- Q1 (chủ sản phẩm): host vượt ngưỡng overcommit có tính là sự cố trong SLA không? Chưa đổi.

## Vòng 3 — Gate 1 (0 Blocker / 8 Major / 4 Minor, tất cả Accepted, ghi vào `tasks/UI9-R3.md`)
- C-65 F1–F3: câu xu hướng và mức capacity sửa ở nguồn chung (PDF đổi theo) hoặc khoá mới, không đè `overall`; biểu đồ Điều hành giữ đơn vị vật lý, ghi rõ.
- C-66 F4–F8: "Đã hoàn tác" chỉ khi hoàn tác thật; dải Owner sửa ở `owner_scope.js`; tìm job theo IP dùng đúng index của cột IP; báo giá đếm theo "đã kiểm tra"; chia vị trí sửa trong `ui.js`.
- C-67 F9–F12: xoá diễn tập không có Hoàn tác; hộp đẩy ngân sách đọc lại số; đổi hệ thống từ thẻ VM; bỏ qua hàng loạt chỉ dòng đang mở.
## Vòng 3 — Gate 2 (0 Blocker / 4 Major / 12 Minor, tất cả Accepted trừ khi ghi khác)
- C-68 [Major] Điền sẵn từ nội dung phiếu ghép nhầm số giữa các dòng: Accepted → tách dòng theo khối HTML, có số lặp hoặc chữ "tổng" thì để trống hết + test.
- C-69 [Major] Dòng Capacity ở Trang chủ tính cả VM nhàn rỗi là vượt ngưỡng: Accepted → chỉ host / overcommit; bỏ `capacityLevel` không ai dùng.
- C-70 [Major] Lịch VAT không lưu được khi "Căn cứ" trống: Accepted → ô này không bắt buộc.
- C-71 [Major] Mã không phải CPX / OPX làm mất liên kết ngân sách của gói báo giá: Accepted → báo lỗi tại ô, không gửi.
- C-72 [Minor] Đã sửa: câu N+1 ở xu hướng không nêu số, SLA đếm sự cố theo mã, dải Owner không hiện ở trang không lọc, tìm job bằng số khớp cả tên, thứ tự Inbox sau hoàn tác, đóng sự cố không ghi đè ghi chú cũ, mức volume theo datastore, dấu lỗi ô tiền / policy, người nhận báo cáo tháng, appliance mặc định không hạn. Tự tìm thấy: menu "Khác" ở Ảnh chụp license hiện nút rỗng, đã sửa và thử trên trình duyệt.
- C-73 Gate 2 lượt 2 (chỉ soi bản sửa, 0 Blocker / 1 Major / 3 Minor): Major `itsmGuess` còn sai ở "2022 VM", "24/7 VM", "Total", "2x100GB" → sửa + test; mức volume = nặng hơn giữa volume và datastore, kèm lý do; vùng chọn Inbox sau khi giao rồi đánh dấu xong; đọc lịch sử datastore hai lần mỗi request (cố định, không theo số dòng): Deferred.
- Simplify chưa sửa: `uiDateAfter` cho SLA / prechange, nhớ `buildHostRows`, nhãn tự có của `uiMultiSelect`, helper % không ngắt dòng.
