# P1c-3d: Hệ thống & Owner › Hệ thống — hộp thoại hệ thống → danh sách + khung phải / sheet (`?id=`)
## Mục tiêu
Tab Hệ thống (`frontend/js/views/owners.js`, `osSystemsHtml` bảng + `osOpen` mở `uiPanelDialog`) đổi sang mẫu chuẩn P1c như P1c-3a / 3b (đọc `hardware.js`, `ransomware.js`, `rollout.js`, `itsm.js` đã đổi và làm giống). Hộp thoại hệ thống không còn; form Thêm / Sửa / Nhân bản / gán VM (`osForm`, `osAssignDialog`) vẫn là `#spDialog` mở đè lên.
## Bối cảnh cần biết
- `.vibe/tasks/P1c-3a.md` (helper, bẫy — y nguyên), PLAN.md D3, D6 (link từ showback / DR / thẻ là `#/systems?id=`), D7; CHALLENGES.md "Gate 1 P1c-3" **F1, F2, F3** (đọc kỹ — đó là danh sách bẫy của task này).
- Danh sách chỉ nạp 500 hệ thống `status=active` theo bộ lọc `osState.f` (giữ giữa các lần vào trang). `osOpen` đọc `api.owners.getSystem(id)` + `getMembers(id)` độc lập với danh sách → giữ cách đọc này cho khung (D7: id ngoài danh sách / retired / bị lọc → khung vẫn hiện, không dòng nào chọn, `uiOutOfList('data-os-clear')` → xoá bộ lọc của tab).
- Bốn khối bổ sung hiện chèn vào `#spDialogBody .sp-dialog-body` sau await, không kiểm thứ tự: `osProfileInto` (owners.js), `drIntoSystemDialog` (dr.js ~150, gọi cả `api.dr.report()`), `sbIntoSystemDialog` (showback.js ~182, gọi cả `api.showback.report()`), `hsIntoSystemDialog` (health_score.js ~80).
## Yêu cầu chi tiết
1. Card `uiListPage` (verdict `osVerdict` trước; KPI sau card như MASTER §6), thanh lọc hiện có (giữ các bộ lọc, `uiListBar`). Dòng: glyph mức tình trạng nếu danh sách có dữ liệu mức (nếu không có → `.hm-rows.no-lv`), mã — tên, owner (hoặc tag "Chưa có owner"), số VM, mức quan trọng. Sắp như hiện tại hoặc "chưa có owner trước" — chọn theo MASTER §6 mục 3 và ghi lý do.
2. Khung: `uiDetailHead` (tên, dòng phụ mã · phòng ban, tag mức quan trọng), `uiDl` các trường (đúng nội dung dialog hiện tại), bảng VM của hệ thống (VM + IP — quy tắc 9, cluster, nguồn gán, nút Bỏ gán), rồi **bốn chỗ giữ cố định** theo thứ tự: Tình trạng (hồ sơ) → Khôi phục & DR → Chi phí → Điểm sức khoẻ. Mỗi khối điền khi dữ liệu về **chỉ nếu khoá đang hiện vẫn là id đó** (seq hoặc so `osState.sel`). `uiDetailActions`: Sửa, Nhân bản, Chuyển hết VM…, Bỏ gán hết VM, Xoá (phá huỷ cuối) — theo quyền `canManage` như hiện tại.
3. Đổi bốn hàm `*IntoSystemDialog` / `osProfileInto` thành hàm trả HTML (hoặc nhận phần tử đích) thay vì tự tìm `#spDialogBody`; DR và showback: báo cáo nạp **một lần** cho lần vào trang (giữ trong state của trang với thời hạn ngắn, vd 60 s, khoá theo bộ lọc owner như `ransomware.js` làm với `rwState`), tra theo id — J / K không gọi lại báo cáo. Kiểm `dr.js` / `showback.js` / `health_score.js` còn nơi nào khác gọi các hàm này; xoá tên cũ nếu không còn ai gọi.
4. Thay `osOpenId` + `osDialogClosed` bằng khoá chọn trong `osState` (vd `osState.sel`). Mở chi tiết ghi hash qua `uiSelHash({ id }, open)`, split `data-sel-param="id"`. Vẽ lại danh sách (gõ lọc, nạp lại sau 5 s khi quay lại trang, sau gán) bọc `uiSheetKeep(mount)` và **không nạp lại khung khi khoá không đổi** (chỉ cập nhật dòng).
5. Các luồng, kết quả mong đợi (kiểm cả 1440 và 390 px):
   - Bỏ gán 1 VM / Bỏ gán hết (confirm) / Chuyển hết VM (form `osAssignDialog`): xong → danh sách cập nhật số VM, khung nạp lại cùng hệ thống, sheet điện thoại vẫn mở, lỗi hiện trong khung (`uiSetStatus` vào một `role=status` của khung, không `#spDialogMsg`).
   - Sửa / Nhân bản (form #spDialog): Lưu → khung + dòng cập nhật; Nhân bản → chọn hệ thống mới.
   - Xoá (không còn VM): confirm → hệ thống biến mất, khung chọn dòng đầu (rộng) / sheet đóng đúng lịch sử và `?id=` bị xoá (điện thoại); còn VM → thông báo trong khung như hiện tại.
   - `osDelete` từ danh sách khi còn VM (nút "Mở hệ thống") → chọn hệ thống đó trong khung.
   - `#/systems?id=` của id 404 / 403 → thông báo ngắn trong khung, xoá `?id=`.
   - Link từ showback sankey (`showback.js` ~97) và `uiSystemLink` ở trang khác → mở đúng hệ thống trong khung (điện thoại: sheet).
6. `detail_audit.js`: thêm dòng `['#/systems', …, 'id', true, '<outHash: id hệ thống bị lọc>']`. MASTER §6: sửa câu "chi tiết mở từ trang khác (điểm sức khoẻ, hệ thống từ DR / showback) là ngoại lệ giữ hộp thoại" cho đúng (hệ thống giờ luôn mở ở khung qua `#/systems?id=`; điểm sức khoẻ cluster ở Điều hành vẫn là ngoại lệ). Sửa `docs/huong-dan-chi-tiet.md` chỗ mô tả "bấm hệ thống → hộp thoại".
## Phạm vi
- Được sửa: `frontend/js/views/owners.js` (tab Hệ thống), `dr.js` / `showback.js` / `health_score.js` (chỉ các hàm chèn khối vào hệ thống), `frontend/css/modules.css` cuối, `detail_audit.js` (thêm dòng), `design-system/ico/MASTER.md` (một câu §6), `docs/huong-dan-chi-tiet.md`.
- KHÔNG sửa: backend, ui.js, app.js, tab VM chưa có owner (ngoài chỗ buộc phải đổi vì dùng chung).
## Tiêu chí hoàn thành (dán output)
- [ ] `node --check` các file đã sửa.
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests/test_frontend_markup.py tests/test_frontend_api_usage.py tests/test_frontend_links.py tests/test_frontend_navigation.py tests/test_owner*.py -q -p no:warnings` pass.
- [ ] Demo cổng 8765 + `seed_demo.py`: `detail_audit.js --only '#/systems'` mọi cột pass (gồm (i)), không SKIP; toàn bộ detail_audit một lần cuối.
- [ ] Playwright (in bảng pass / FAIL) cho các luồng mục 5 ở 1440 và 390; đếm request `api/dr` và `api/showback` khi bấm J 3 lần ở 1440 → không tăng sau lần đầu.
- [ ] `ui_audit.js` 1440 + 390 `#/systems` và `#/systems?id=<id>`: 0 finding; ảnh `.vibe/shots/p1c3d-*`.
- [ ] Hook Impeccable không báo lỗi mới.
## Bẫy
Như P1c-3a. Thêm: `$('#spDialogBody').onclick` gán đè handler dùng chung — dùng listener trên mount / khung. Một form #spDialog mở từ sheet: Back đóng form trước, sheet ở lại (cơ chế popstate chung đã có).
