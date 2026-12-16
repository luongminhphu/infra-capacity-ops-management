# DG-2: Frontend — Nhóm thiết bị + nút xoá mã cũ
## Mục tiêu
Giao diện quản lý Nhóm thiết bị và 2 nút xoá mã cũ ở trang Thiết bị Data Center; Rack & điện hiện tên nhóm.
## Bối cảnh cần biết
- Đọc `.vibe/PLAN.md` mục "PLAN DG" (D6, D9, D10, F6). DG-1 (backend) làm song song, hợp đồng API:
  - `GET /api/assets/dc/kinds` thêm `categories: [{code, name, builtin}]` (thứ tự hiển thị sẵn).
  - `api.dcAssets.createCategory({body:{code, name}})`, `api.dcAssets.updateCategory(code, {body:{name}})`, `api.dcAssets.removeCategory(code)` (409 khi đang dùng, 400 lỗi nhập).
  - `api.dcAssets.clearPrevTag(id)` (POST, không body), `api.dcAssets.clearPrevTags()` → `{cleared}`.
  - Dòng thiết bị Rack (`racks.js`) có `categoryLabel`.
  Nếu `frontend/js/api_client.js` chưa có các hàm này lúc bạn làm, vẫn gọi đúng tên trên (DG-1 sinh file).
- Quy tắc CLAUDE.md: 5 (tiếng Việt có dấu), 6 + skill `web-layout` (form, nhãn, 390 px), 7 (escape bằng `esc`), 13 (chỉ qua `api.*`). Hook Impeccable: lỗi thật thì sửa.
## Phạm vi
- Được sửa: `frontend/js/views/dc_assets.js`, `frontend/js/views/racks.js`, `frontend/js/views/licensing_summary.js` (chỉ nếu đang tra bảng nhóm DC cứng), `frontend/css/modules.css` (cuối file, nếu cần), `docs/huong-dan-chi-tiet.md` (mục Thiết bị Data Center: Nhóm thiết bị tự thêm, Văn phòng, xoá mã cũ, ghi chú rollback).
- KHÔNG sửa: backend, `api_client.js`.
## Yêu cầu chi tiết
1. Bỏ `DC_CAT` cứng: nhóm lấy từ `dcState.kinds.categories` (đã nạp ở `dcLoad`); dự phòng khi chưa nạp được = 4 nhóm cũ + Văn phòng. Dùng ở bộ lọc `#dcCat`, form thiết bị `#dcfCat`, form loại `#dckCat`, bảng loại. Select ở form thiết bị luôn có giá trị hiện tại của thiết bị dù không có trong danh mục (hiện mã thô) — F6.
2. Hộp thoại *Loại & mã tài sản* (`dcKindsDialog`): thêm khối **Nhóm thiết bị (n)** giống khối Loại thiết bị: bảng Mã · Tên · (nhãn "Dựng sẵn" bằng `uiTag` cho nhóm gốc) · nút Sửa / Xoá chỉ cho nhóm tự thêm; nút *Thêm nhóm* mở form (Mã, Tên) — sửa thì khoá ô Mã. Xoá hỏi `uiConfirm`. Lỗi hiện như form loại hiện có. Sau ghi: tải lại danh mục + danh sách như `reload` hiện có.
3. Nút *Xoá mã cũ* (admin, chỉ khi `a.assetTagPrev`) trong khung chi tiết thiết bị (cạnh dòng "SN · asset tag" hoặc nhóm nút của khung): `uiConfirm` nêu rõ mã cũ sẽ bị xoá và không tìm theo mã đó được nữa; xong tải lại và giữ thiết bị đang chọn. Nút *Xoá mọi mã cũ* trong hộp thoại *Loại & mã tài sản* (khối mã tài sản, chỉ hiện khi có thiết bị mang mã cũ): xác nhận có số thiết bị, xong báo số đã xoá (`uiToast` hoặc cách khối recode đang báo).
4. `racks.js`: bỏ `RK_CAT`, cột loại dùng `x.categoryLabel || x.category`.
5. Tài liệu hướng dẫn chi tiết.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `cd backend && python -m pytest tests/test_frontend_api_usage.py tests/test_report_center.py -q` pass (nếu api_client chưa có hàm mới, ghi rõ trong báo cáo, Opus chạy lại sau DG-1).
- [ ] `grep -n "DC_CAT\|RK_CAT" frontend/js/views/*.js` không còn bảng cứng (chỉ có hằng dự phòng nếu cần, đặt tên rõ).
- [ ] Chạy demo (`.claude/skills/web-layout/scripts/run_demo.sh`) + `ui_audit.js` ở 1440 + 390 cho trang `#/assets/dc` (danh sách, hộp thoại Loại & mã, form Thêm nhóm, khung chi tiết) — sạch hoặc ghi lý do; lưu ảnh vào `/mnt/project-files/device-groups/` (dg-*-1440.png / -390.png). Nếu backend DG-1 chưa xong thì chụp sau, ghi rõ.
## Ghi chú / bẫy đã biết
- Chi tiết thiết bị chỉ admin thấy nút ghi (xem cách `dcState`/`isAdmin` đang dùng cho nút *Nhân bản*).
- Nhãn một dòng, không “(tuỳ chọn)”.
