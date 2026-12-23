# DL1 — Excel Danh sách thiết bị gửi Audit

# Mục tiêu
Nút *Xuất danh sách* ở Trung tâm dữ liệu → Thiết bị tải file Excel trình bày chuyên nghiệp, gửi được cho Audit / quản trị rủi ro, đúng dòng và thứ tự đang lọc trên trang. Mẫu đã đưa chủ sản phẩm xem: `/mnt/project-files/device-xlsx/mau-danh-sach-thiet-bi.xlsx` (mã mẫu `prototype_excel_dc_list.py` cùng thư mục).

# Ngoài phạm vi
Các nút xuất danh sách khác; báo cáo Danh mục và ≥ 5 năm; schema; công thức mức / tuổi / bảo hành. Merge: chờ chủ sản phẩm duyệt PR.

# Quyết định
- D1 `POST /api/assets/dc/list.xlsx`, `get_current_user`, body `{ids, filters}`. Trình duyệt chỉ gửi id theo thứ tự hiển thị và câu mô tả bộ lọc; số liệu lấy lại từ `dc_assets.listing` ở máy chủ. Không chép luật lọc sang Python.
- D2 Đầu vào: `ids` là danh sách số nguyên, 1–5.000, bỏ trùng, sai thì 400; id không còn trong sổ bị bỏ, không còn dòng nào thì 404; `filters` cắt 500 ký tự, ghi qua `ext_cell`.
- D3 Nhà cung cấp chỉ khi máy chủ xác nhận quyền Chi phí (`_opex_detail`). Không bao giờ có mã / tên hợp đồng Opex.
- D4 (Gate 1) dựng file qua `workers.run`, ghi nhật ký, giữ thứ tự `listing`. 3 sheet: Tổng quan · Danh sách thiết bị · Giải thích. Dùng lại `excel_style`; `_grid` + `_LEVEL` chuyển từ `excel_dc_catalog.py` sang `excel_style.py`.
- D5 Tổng quan đếm theo cột Số lượng, bỏ thiết bị đã thanh lý / luân chuyển và thành phần (như `catalog`). Dải KPI bảo hành trên trang đếm theo dòng nên có thể lệch khi một dòng có số lượng > 1; sheet Giải thích ghi cách tính.
- D6 (chủ sản phẩm chọn 23/12) có quyết định vòng đời, lý do, ngày; không có ghi chú tự do.
- D7 In A4 ngang, 2 trang chiều rộng, lặp dòng tiêu đề và 3 cột đầu.
- D8 `exports.py`: thêm dòng `dc-list-xlsx`, `center` = `record:dc-assets` (id trang thật tra trong `routes.js`), lối tắt trong Trung tâm báo cáo vì bộ lọc nằm ở trang.

# Hoãn
Xem HISTORY, mục DL1.

# Tiêu chí hoàn thành
- [x] Test: đúng id + thứ tự; tổng các nhóm = tổng chung, không gồm thanh lý / thành phần; ngày là ô ngày thật; `=cmd()` không thành công thức; không quyền Chi phí thì không có cột NCC; không có ghi chú tự do và mã Opex; ids sai → 400
- [x] Bấm nút trên demo với 2 bộ lọc: số dòng file = số dòng trang
- [x] `pytest tests -q`, pyflakes; Gate 1, Gate 2, /simplify, /security-review

# Task (một PR)
| ID | Mô tả | Rủi ro | Ai | Trạng thái |
|---|---|---|---|---|
| T-01 | `excel_dc_list.py` từ mẫu, route, chuyển `_grid`, test | Cao (endpoint mới) | Opus (mã mẫu đã có, chỉ nối vào) | done |
| T-02 | `dcExport`, `gen_api_client.py`, `exports.py` + Trung tâm báo cáo, tài liệu | TB | Opus | done |
