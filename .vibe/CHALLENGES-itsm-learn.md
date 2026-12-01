# Gate 1 — PLAN-itsm-learn (Fable, 01/12): BLOCK
- F1 Blocker raw không giữ nhãn / cột lạ → Accepted: hàm thuần `parse.grid(html)` (tiêu đề, ô theo dòng, trường đã ánh xạ, đơn vị tiêu đề) đọc lại `description` lúc duyệt; L3 dùng cột `unknown_labels`.
- F2 Blocker tiêu đề chỉ nhận nhờ nhãn đã biết → Accepted: phát hiện tiêu đề độc lập từ điển (dòng đầu không có ô số / IP, bảng > 2 cột = ngang; bảng dọc chỉ khi 2 cột hoặc 3 cột As-is / To-be) + test bảng toàn nhãn lạ.
- F3 Major parsed 1,0 mà thiếu cột → Accepted: nhãn lạ có ô kiểu số / GB / IP → confidence < 0,7 (vào hàng duyệt); L4 báo riêng "parsed còn nhãn lạ". Ghi trong PR vì đổi số thống kê.
- F4 Major khớp ngẫu nhiên → Accepted: 9 quy tắc (chỉ cột chưa ánh xạ; chỉ trường bộ đọc trống / sai; khớp đúng một cột trên mọi dòng; cột có ≥ 2 giá trị khác nhau; qua _value; số dòng bằng nhau; lưu bằng chứng trái; disk theo tổng; đề xuất kèm 3 phiếu ví dụ).
- F5 Major layout_key giòn / thừa / va chạm → Accepted: bỏ bảng itsm_layout; `itsm_label_map` thêm `template` ('' = toàn cục) + `status` proposed|approved|rejected + `source` (manual|learned|suggested); ưu tiên template > toàn cục > mặc định; chữ ký bố cục (hashlib, tập nhãn đã sắp, bỏ đơn vị) chỉ để thống kê; confidence vẫn do _score.
- F6 Major evidence schema → Accepted: dòng (request_id, label_norm, field, template '', agrees) UNIQUE 4 cột đầu; duyệt lại = xoá + ghi theo request_id; đề xuất khi COUNT(DISTINCT request_id) agrees ≥ 3 và disagrees = 0.
- F7 Major đơn vị tiêu đề → Accepted, đã sửa trong I-01 (PR #246) có test.
- F8 Major đáp án L4 lệch description → Accepted: cột `reviewed_hash` (sha256 description lúc duyệt, additive); chỉ phiếu còn khớp hash, có `<table`, số dòng bằng; ghép theo thứ tự; báo riêng duyệt không sửa / có sửa; bỏ metric lịch sử hằng ngày.
- F9 Major reparse xoá gợi ý AI / đổi số → Accepted: duyệt theo lô rồi một lần reparse chỉ phiếu có nhãn bị ảnh hưởng (unknown_labels), giữ dòng AI nếu kết quả mới < 0,7, audit số phiếu đổi; chạy nền (không trong request) nếu > 200 phiếu.
- F10 Minor → Accepted: không tái dùng code quote_layout (chỉ mượn ý signature + evaluate(cases)); dùng disk_os_gb / disk_extra, không thêm "sum:disk"; bug hai cột disk_extra đã sửa trong I-01; cột JSON mới đăng ký stored_text; audit add / delete label.

# Gate 2 (Fable, 01/12): BLOCK
- F1 Blocker phiếu cũ không có unknown_labels → Accepted: PARSER_VERSION "3" + giữ dòng AI, không gọi AI lại khi đọc lại.
- F2 Major nhãn > 128 ký tự làm refresh lỗi mãi → Accepted: cắt một chỗ + try riêng trong collector.
- F3 Major gỡ UNIQUE cũ dù index mới lỗi → Accepted: chỉ gỡ khi index mới hợp lệ.
- F4 Major thread nền → Accepted: bỏ thread, đánh dấu để vòng sync đọc; inline commit theo lô.
- F5 Major từ chối khoá cả nhãn → Accepted: chặn theo (nhãn, trường).
- F6 Minor precision không tính sai → Accepted.
- F7 Minor changed chỉ đếm trạng thái; thêm / xoá nhãn reparse toàn bộ → Accepted.
- F8 Minor refresh / evaluate chậm, trang chờ stats → Accepted.
- F9 Minor rollback với nhãn theo mẫu → Accepted: ghi docs + PR.
- F10 Minor decide trùng / field sai / UI xoá dòng bỏ qua → Accepted.
