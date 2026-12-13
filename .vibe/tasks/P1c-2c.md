# P1c-2c: cơ chế chung list → khung / sheet (sửa Gate 2 + critique)
## Mục tiêu
Sửa ở tầng dùng chung (ui.js / api.js) các lỗi điều hướng mà Gate 2 P1c-2 đo được, áp cho mọi trang dùng `.hm-split.hm-sheet`
(P1c-1: home Inbox, incidents, racks, backup Client & RPO; P1c-2: infra datastore/alarm, contention, backup_appliance, dr, dc_assets, xcheck).
## Bối cảnh
- MASTER §6 "Chi tiết đối tượng", D3 (.vibe/PLAN.md "PLAN P1"), CHALLENGES "Gate 2 P1c-2".
- Quyết định Opus: **được sửa `frontend/js/ui.js` và `frontend/js/api.js`** lần này (sửa đúng gốc, quy tắc 12). Không chép đoạn xử lý lần thứ ba.
- Q1 đã chốt: trên điện thoại, đóng sheet (Back / Esc / "Về danh sách") **xoá tham số chọn khỏi URL** → URL về danh sách (đúng tiêu chí PLAN). Màn rộng giữ tham số.
## Phạm vi
- Được sửa: frontend/js/ui.js, frontend/js/api.js, frontend/js/views/{home,incidents,racks,backup,infra,contention,backup_appliance,dr,dc_assets,xcheck}.js,
  .claude/skills/web-layout/scripts/{detail_audit.js,run_demo.sh,seed_spend.py}, design-system/ico/MASTER.md (§6, chỉ câu chữ cơ chế).
- KHÔNG sửa: backend, CSS (trừ khi bắt buộc, thì cuối modules.css), spend_plan.js / spend_quote.js (task P1c-2d).
## Yêu cầu
1. **Tham số chọn** (F1): split khai `data-sel-param="ds"` (có thể nhiều, phẩy). Khi sheet đóng trên điện thoại, ui.js xoá các tham số đó bằng `uiSetHashParams` và các trang không coi hash mới là link sâu (chốt `lastQuery` hoặc tương đương dùng chung). Sau Back → vẽ lại (đổi vCenter / filter / refreshAll) sheet KHÔNG mở lại. dc_assets `dcRender(!!q.get('id'))`, xcheck `xcState.deep`, backup_appliance `g.openIssue` phải theo cơ chế này.
2. **Vẽ lại khi sheet mở** (F2): một helper trong ui.js giữ `sheetId` + `hm-open` qua lần vẽ lại (thay bản chép ở backup.js:686-690 và dc_assets.js:104-136), dùng ở mọi trang split. `apiFreshRedraw` coi `.hm-split.hm-open` trong mount là bận (hiện "Có số liệu mới").
3. **J / K nhiều bước** (F3): mọi guard `e.target.id !== '<list>'` đổi thành `!e.target.closest('#<list>')` (hoặc đưa vào uiListKeys), gồm incidents / racks. Bấm J 4 lần đi 4 dòng.
4. **Link sâu trên điện thoại** (F10): `?sel=` (contention), `?sys=` (dr), và mọi tham số chọn khi vào trang ở < 1024 px thì mở sheet, giống `?ds=` / `?code=`.
5. **Mặc định khi vào trang** (critique P1): ≥ 1024 px tự chọn dòng đầu khi chưa có lựa chọn ở MỌI trang split (dc, xcheck, contention, dr, appliance hiện để trống). Khung "Chọn một …" chỉ khi danh sách rỗng. < 1024 px không tự mở sheet.
6. **Focus** (critique P1d): mở sheet → focus nút "Về danh sách" (hoặc tiêu đề khung); không để dòng / BODY giữ focus. Đóng → focus dòng đã chọn.
7. **DR ở 390 px**: Assessment B ghi bấm dòng đầu → app chuyển `#/owners?id=…`. Tìm nguyên nhân (link hệ thống trong dòng?) và sửa để chạm dòng mở sheet DR; link hệ thống chỉ khi bấm đúng link.
8. **Kiểm chứng tự động** (F4): `run_demo.sh` bật `FLEX_1_DEMO` (xem sources.py / scheduler `_all_vcenters_demo` cho biến), `seed_spend.py` tạo thêm bản nháp kế hoạch năm sau (POST /api/spend/plans {}) và ≥ 2 nhà cung cấp (đọc router spend_quotes / spend để biết endpoint) — idempotent. `detail_audit.js` thêm: J hai lần đi hai dòng; Back → `renderActiveView()` → sheet không mở và URL không còn tham số chọn; link sâu ở 390 px mở sheet; trang thiếu dữ liệu báo `SKIP(no data)` thay vì FAIL mơ hồ.
## Tiêu chí hoàn thành
- [ ] `node --check` các file đã sửa.
- [ ] `cd backend && python -m pytest tests/test_frontend_markup.py tests/test_frontend_api_usage.py tests/test_frontend_links.py tests/test_frontend_navigation.py -q` pass; `python backend/scripts/check_api_usage.py` OK.
- [ ] `detail_audit.js` (demo = run_demo.sh + seed_spend.py) pass mọi trang trong PAGES, không SKIP ở 9 trang P1c-2 + 4 trang P1c-1; dán output.
- [ ] `ui_audit.js` 1440 + 390 cho các trang đã sửa = 0 finding, chạy SAU chỉnh sửa cuối.
## Bẫy
- `uiSetHashParams` dùng replaceState: không có hashchange; chú ý thứ tự với `history.back()` của uiSheetClose (popstate tới trước, rồi mới xoá tham số).
- Inbox Trang chủ dùng ?sel= riêng, đừng phá link sâu từ backend (`inbox.py`, `services/entities.py`).
- Không chạy git stash/checkout/commit, không in biến môi trường.
