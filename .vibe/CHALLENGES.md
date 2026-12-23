# CHALLENGES — LY, Gate 1 vòng 1 (23/12/2026): PASS WITH CONCERNS, không Blocker
- F1, F2, F3, F5, F6, F7, F8, F10 [Major] Accepted → D1–D4 đã sửa.
- F4 [Major] Accepted, chọn luật: Sự kiện chỉ lên *Cần xử lý* khi nặng hơn mọi mảng khác; câu đầu đếm mảng.
- F9 [Major] Accepted một phần: hai PR thay vì ba (D1–D4 là một quyết định của chủ sản phẩm, người dùng đổi thói quen một lần); LY-1 và LY-3 có Gate 2 riêng.
- F11–F15 [Minor] Accepted → D1, D2, D3, tiêu chí.
- A4: nhận hàng loạt ở Sự cố chặn 200 dòng mỗi lần.
# Gate 2 vòng 1, LY-1 + LY-2: PASS WITH CONCERNS, không Blocker
- F1 [Major] Số đếm lệch khi Inbox > 300 → Accepted: bỏ hẳn mức cắt 300 (mỗi nguồn vẫn tối đa 60), API trả `capped`, trang ghi "ít nhất".
- F2 [Major] Hoãn đã hết hạn vẫn mang `ack` nên không được đếm → Accepted: server chỉ trả `ack` khi việc còn đang ẩn, có test.
- F3–F6 [Minor] Accepted: "Cài đặt" hiện cả dưới 1024 px và trên tên tab trình duyệt; `guestdisk` về Sức khoẻ hạ tầng; `unavailable` bỏ trùng; `pinName`; sửa tiêu chí PLAN.
- Q2 "N việc đang ẩn" Deferred → LY-5. A1 `fresh` chỉ có ở nguồn hạ tầng: có từ trước, giữ nguyên.
# Gate 2 vòng 1, LY-3: PASS WITH CONCERNS, không Blocker
- F1 [Major] AN TOÀN khi chưa đo gì → Accepted: chỉ AN TOÀN khi có phần khác Cấu hình / Sự kiện đã có mức; câu đầu nói số phần chưa có dữ liệu.
- F2–F5 [Minor] Accepted: lỗi vẽ timeline hiện "chưa tải được"; điểm sức khoẻ không rơi sang thẻ khác; `?tab=` chỉ cuộn một lần; heading con mức 4.
- F6 [Minor] Accepted: IP cạnh tên VM ở đầu thẻ (quy tắc 9). F7 Accepted: dòng "Độ phủ" trong Backup, "N agent đạt".
- Q1 Accepted: sự kiện nằm ở *Các phần khác* thì câu đầu vẫn nói "Có N sự kiện đang mở".
# Gate 2 vòng 2, PR 1: PASS WITH CONCERNS, chỉ còn Minor; rà bảo mật không có HIGH / MEDIUM
- F1–F4 [Minor] Accepted: dòng "chỉ hiện các việc nặng nhất" không hiện ở *Đã xong*; mở lại cùng link `?tab=` vẫn cuộn; VM tắt = "không áp dụng" ở Nghẽn; điểm sức khoẻ so `mount.enD`.
- Q1 mức 60 mỗi nguồn cắt trước khi lọc việc đã ẩn (có từ trước) Deferred → LY-5.
- /simplify chưa sửa (lớn, để PR sau): tách nội dung khỏi khung của `enContentionHtml` / `enConfigHtml` / `enItsmHtml` thay cho CSS ẩn; `enTimeline` hai chế độ; thanh công cụ một hàng cuộn có 3 bản CSS; giữ focus chung trong `homeRender`; bỏ `events` khỏi dòng Inbox.
