# CF-C12: Sửa Gate 2 PR-C2 phần còn lại (C-46, C-48, F7–F10)
## Phạm vi: frontend/js/views/backup_restore.js, spend_capex.js, sizing_result.js / sizing.js, spend_plan.js, frontend/js/app.js, frontend/index.html (chỉ nếu F10 cần), cuối modules.css nếu cần. Không đụng spend_docs.js (task khác đang sửa).
## Yêu cầu
1. C-46 backup_restore Δ: một trong hai giá trị null / undefined → "—"; làm tròn theo số chữ số hiển thị trước khi tính dấu (không ra "+0,0" / "-0,0"; bằng 0 → "0").
2. C-48 Capex danh sách: in nhãn trạng thái bằng chữ (CPX_STATUS label) trong dòng như Opex (`spend.js` `sp-li-r` displayLabel), giữ chấm màu; thêm lại "N khoản Opex" nếu có dữ liệu trong dòng phụ.
3. F7 Sizing: khi form đổi so với params của kết quả hiện tại mà chưa tính lại, dòng tóm tắt thêm "(đã sửa, chưa tính lại)" — cập nhật khi input/change trong form.
4. F8 spend_plan menu Khác: Escape và click ra ngoài đóng `.bp-menu[open]`, trả focus về summary; sau khi bấm mục, focus về summary.
5. F9 spend_capex: `cpxOpenDetail` vẽ vào khung `#cpxDetail` khi `#spDialog` đang mở thì đóng dialog trước; GET chi tiết lỗi → ghi `uiError(msg)` vào khung thay vì để "Đang mở…".
6. F10 app.js: reveal mục con đang mở trong menu con (nav-sub active) thay vì link entry; chỉ mục con mang aria-current="page". Kiểm tab Nguồn với người không phải admin: nếu tab hiện mà bảng nguồn ẩn, thêm một dòng uiNote "Chỉ admin xem và sửa nguồn; trạng thái kết nối ở chip trên thanh trên." (hoặc ẩn tab nếu PAGES đã có cơ chế admin-only — dùng cơ chế sẵn có).
## Tiêu chí: node --check; tsc như trên; cd backend && python -m pytest tests -q -k "sizing or restore or dr or route or report_center" pass. Không commit.
