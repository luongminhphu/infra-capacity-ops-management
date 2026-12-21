> Bước SG **chưa** có uỷ quyền merge: PR chờ chủ SP duyệt.

# PLAN SG — Một kiểu nút cho mỗi việc: chuyển trang / chọn chế độ xem (21/12, /impeccable critique P2)
Nguồn: `/mnt/project-files/critique/2026-12-21-giao-dien-ico.md` (P2 mục 4). Chủ SP 21/12 23:12: "Sau khi test xong chạy tiếp P2 cho xong".
## Mục tiêu
Hết ba kiểu nút chọn đoạn: tab viền `.sim-tab` = đổi trang / khung con; pill `.hm-view` = chọn chế độ xem / lọc trong cùng một khối. `.sz-finding` thôi có vạch trái 4 px xám không gắn trạng thái.
## Hiện trạng
- Kiểu 3: `.btn.btn-secondary.btn-sm[aria-pressed]` + `.rk-face .btn[aria-pressed="true"]` viền xanh — 3 chỗ ở `racks.js` (lớp phủ sơ đồ 7 nút, mặt trước / sau, nhóm mẫu thiết bị trong hộp thoại).
- `.sz-finding` (pages.css:186) `border-left:4px solid var(--text-tertiary)`; mức `info` (12 / 34 nhận định sizing) giữ vạch xám.
## Ngoài phạm vi
Đổi `.sim-tab` / `.hm-view` (giữ nguyên hình); `aria-pressed` của nút bật / tắt đơn (Chọn nhiều ở Chi phí) — không phải nhóm chọn đoạn.
## Quyết định
- D1 3 nhóm ở `racks.js` → `<div class="hm-views rk-face" role="group">` + `.hm-view` (`aria-pressed` giữ, handler giữ `data-rk-*`). Xoá luật `.rk-face .btn[aria-pressed="true"]`.
- D2 `.sz-finding` viền 1 px đều; chỉ critical / warning / ok có vạch trái 3 px màu mức (như vạch pill / KPI của DESIGN.md); info không vạch.
- D3 MASTER §6 thêm một gạch đầu dòng quy tắc hai component (+ DESIGN.md dòng tương ứng).
## Tiêu chí hoàn thành
- [ ] `grep 'class="btn[^"]*"[^>]*aria-pressed' frontend/js` chỉ còn nút bật / tắt đơn của Chi phí.
- [ ] DEMO Sơ đồ & tủ: lớp phủ, mặt tủ, mẫu thiết bị đổi đúng; ui_audit `dcim/racks` + sizing 1440 / 390 sạch.
- [ ] `python -m pytest tests -q`, `/simplify`, `/security-review`.
## Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| SG-1 | D1–D3 | Thấp | review |
## Hoãn
