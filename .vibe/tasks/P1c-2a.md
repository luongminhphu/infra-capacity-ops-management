# P1c-2a: Hộp thoại chi tiết lớn → danh sách + khung phải / sheet
## Mục tiêu
Các trang dưới đây mở chi tiết đối tượng bằng hộp thoại lớn; chuyển sang mẫu chuẩn của P1c-1: ≥ 1024 px khung phải, < 1024 px sheet toàn màn, Back / Esc đóng, chặn chưa lưu.
## Trang
- Sức khoẻ › Datastore (`infra.js` ~352: dialog chi tiết + biểu đồ lịch sử) — `#/health`
- Sức khoẻ › Alarm vCenter (`infra.js` ~80) — `#/health/alarms`
- Capacity › Nghẽn tài nguyên (`contention.js` ~151: VM / host + chart) — `#/capacity/contention`
- Backup › Flex Appliance: dialog **vấn đề** (`backup_appliance.js` ~201) → khung phải; dialog linh kiện giữ dialog hẹp — `#/backup/appliance`
- Backup › Khôi phục & DR (`dr.js` ~117: hệ thống) — `#/backup/dr`
## Bối cảnh
- PLAN.md "PLAN P1" D3; MASTER §6 "Chi tiết đối tượng" (thêm ở PR #329); CHALLENGES "Gate 2 P1c-1" (một nguồn `uiDirty`, `data-nodirty` cho control lưu ngay).
- Mẫu tham chiếu: `frontend/js/views/racks.js` và `incidents.js` (`.hm-split.hm-sheet`, `.hm-list` / `.hm-rows` role listbox + `uiListKeys` / `uiListSelect`, `.hm-detail`, nút `.hm-back`, `uiSheet`, chọn dòng ghi `uiSetHashParams`). Tài chính dùng `uiPaneOrDialog` + `.sp-split`/`.sp-detail` (nhánh hẹp đã là sheet) — với trang spend dùng cơ chế này cho đồng bộ nhóm.
- Danh sách VM phải có IP (quy tắc 9) — giữ cột IP nếu đang có.
- Quy tắc CLAUDE.md 5, 6 (web-layout), 12 (không chép lại — tái dùng hàm dựng body của dialog cũ cho khung phải, xoá code dialog cũ), 13. Skill: web-layout.
## Phạm vi
Được sửa: frontend/js/views/infra.js, contention.js, backup_appliance.js, dr.js; frontend/css/modules.css (cuối file) nếu cần; .claude/skills/web-layout/scripts/detail_audit.js (thêm các trang này vào danh sách).
KHÔNG sửa: backend, ui.js (nếu thấy cần sửa helper chung thì dừng và báo), trang khác.
## Yêu cầu
1. Mỗi trang: bảng / danh sách hiện tại + khung chi tiết cạnh bên ở màn rộng (bảng rộng thì danh sách có thể gọn cột: giữ cột nhận diện + mức + 1–2 số chính; bảng đầy đủ vẫn xuất qua Excel / PDF như cũ). Màn hẹp: sheet.
2. Link sâu: nếu trang đang có tham số chọn (`?id=`, `?ds=`…) hoặc dialog mở từ link Inbox / Ctrl+K, giữ hoạt động — mở đúng dòng trong khung / sheet.
3. Dialog mở từ **trang khác** (vd hệ thống DR mở từ hộp thoại hệ thống, datastore mở từ thẻ entity) giữ nguyên dialog (D3) — chỉ đổi đường mở từ chính trang danh sách.
4. Form sửa / xác nhận giữ dialog, mở đè lên.
5. Xoá code dialog chi tiết không còn dùng; `python backend/scripts/check_api_usage.py` không lỗi mới (không gọi `/api/` trực tiếp).
## Tiêu chí
- [ ] `node --check` file đã sửa; `cd backend && python -m pytest tests/test_frontend_markup.py tests/test_frontend_api_usage.py tests/test_frontend_links.py tests/test_frontend_navigation.py -q -p no:warnings` pass
- [ ] detail_audit.js với các trang trên: pass (dán output)
- [ ] ui_audit 1440 + 390 px các trang: 0 finding; ảnh 1440 + 390 vào .vibe/shots/ (tên p1c2a-*)
- [ ] Hook Impeccable không báo lỗi mới
## Bẫy
Không chạy git stash/checkout/commit, không in biến môi trường. Tắt demo server khi xong.
