# Mục tiêu
Sửa P0–P2 của critique 11 mục ngày 02/12/2026 (báo cáo đầy đủ: `.vibe/ref/crit11/A-<mục>.md` đánh giá thiết kế, `B-<mục>.md` detector).
Thứ tự (mặc định đã đề xuất, chủ sản phẩm bảo chạy tiếp): (D) rủi ro dữ liệu + số liệu → (E) khối kết luận + trạng thái trống → (F) form, nhãn, 390 px. Mỗi nhóm một PR, merge khi CI xanh.

# Ràng buộc
- Không đổi phép tính capacity / sizing (quy tắc 3, 11); chỉ đổi cách gán nhãn mức cho khớp `getStatusForPct` / backend.
- Hành động gửi ra ngoài / ghi dữ liệu phải hỏi lại (`uiConfirm`) và nói hậu quả.
- Bỏ phần thêm dữ liệu demo cho Chi phí (không yêu cầu).

# Nhóm D — rủi ro dữ liệu + số liệu
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| D-00 | Dữ liệu mồ côi: dòng `net_iface` của Sophos không còn bị xếp vào vCenter / xoá nhầm (orphans.py lọc theo source_kind) + test | Cao (xoá dữ liệu) | done (Opus) |
| D-01 | Quy hoạch: mức N+1 Sizing theo `getStatusForPct` (khớp What-if, PDF / Excel sizing nếu có cùng cột); Dự phóng ghi phương pháp + liên kết sang Nhu cầu năm sau; P1 của A-simulate (390 tràn, pill quý → tag, số vi-VN, Sự cố "Chưa chọn") | TB | todo |
| D-02 | Cấu hình & bản vá: P1 của A-security (tên quy tắc ngược trạng thái, "40 VMSA", pill bị cắt, 390 mất đối tượng); Cài đặt: "Chạy ngay" báo cáo tháng hỏi lại (nói rõ gửi email thật khi không chạy thử); Ngân sách năm sau: "Lập kế hoạch" hỏi lại | TB | todo |
| D-03 | Nhu cầu hạ tầng: số đếm lệch giữa tab (giải thích / thống nhất), liên kết ngược sang Dự phóng; các P1 khác của A-demand | TB | todo |

# Nhóm D: PR #268.

# Nhóm E — kết luận, trạng thái trống và mọi P1/P2 của 7 mục (License, Owner, Ngân sách, Mua sắm, Hợp đồng, Giải pháp, Báo cáo)
| ID | Mục | Trạng thái |
|----|-----|------------|
| E-01 | License + Hệ thống & Owner | todo |
| E-02 | Ngân sách + Mua sắm | todo |
| E-03 | Hợp đồng & thanh toán + Giải pháp & báo giá + Báo cáo | todo |
# Nhóm F — Cài đặt (A-settings) + phần còn lại của Quy hoạch (thanh phạm vi nhất quán, form Sizing nhiều cột).
