# AL-5: Trang Hệ thống → Thư viện API (admin)

## Mục tiêu
Admin mở `#/system/api` thấy toàn bộ API của ICO: lọc theo nhóm, tìm, bảng Method · Đường dẫn · Mô tả · Quyền tối thiểu · Tham số · Hàm JS; nút tải `openapi.json`.

## Bối cảnh cần biết
- PLAN: `.vibe/PLAN-api-library.md` D10. Backend đã có (không sửa): `GET /api/admin/api-catalog` (xem `backend/app/routers/api_catalog.py`, dữ liệu từ `backend/app/api_catalog.py::build` + `groups()`), `GET /api/admin/openapi.json`. Gọi qua thư viện sinh: `api.apiCatalog.<hàm>` — tra tên đúng trong `frontend/js/api_client.js` (tìm `api.apiCatalog = {` hoặc namespace tương ứng của 2 route đó).
- Quy tắc 13 (mới): frontend chỉ gọi backend qua `api.<nhóm>.<hàm>(…)` / `.url` / `.download`. Không `apiRequest(` / `uiDownload(` / chuỗi `/api/` trong view. Kiểm bằng `python backend/scripts/check_api_usage.py`.
- Quy tắc CLAUDE.md: 5 (UI tiếng Việt có dấu), 6 (MASTER §6, `uiTag` cho nhãn trung tính, không màu mới, không cuộn ngang ở 390 px — bảng rộng đặt trong khung cuộn sẵn có của bảng), 7 (escape mọi chuỗi bằng `esc()`), 12 (dùng helper có sẵn: bảng sắp xếp trong `ui.js`, `uiEmpty`, ô tìm như các trang khác).
- Skill: `web-layout`.

## Phạm vi
- Được sửa: `frontend/js/routes.js` (thêm tab trong miền Hệ thống, chỉ admin — làm giống các tab admin khác của miền Hệ thống), `frontend/index.html` (section + nạp script), file mới `frontend/js/views/api_library.js`, cuối `frontend/css/modules.css` nếu thật cần.
- KHÔNG sửa: backend, `api_client.js` (file sinh), `api.js`.

## Yêu cầu chi tiết
1. Thanh trên: chọn nhóm (select, mặc định “Tất cả nhóm”, nhãn nhóm tiếng Việt từ dữ liệu catalog), ô tìm (khớp đường dẫn, mô tả, tên hàm JS), đếm “N API”, nút “Tải openapi.json” (dùng `.download` của thư viện).
2. Bảng: Method (`uiTag`), Đường dẫn (mono), Mô tả, Quyền tối thiểu (nhãn tiếng Việt: user → Người dùng, admin → Quản trị, spend:viewer/editor/approver/admin → Chi phí · xem/sửa/duyệt/quản trị, owner_admin → Quản trị owner, owner → Cổng Owner, public → Công khai, session → Phiên đăng nhập; giá trị lạ hiển thị nguyên), Tham số (path / query rút gọn), Hàm JS (`api.<ns>.<fn>` mono). Sắp xếp được theo cột.
3. Trạng thái rỗng / lỗi bằng helper có sẵn. Không phải admin: tab không hiện (theo cách các tab admin khác ẩn).

## Tiêu chí hoàn thành
- [ ] `python backend/scripts/check_api_usage.py` in `OK`.
- [ ] `node --check frontend/js/views/api_library.js` ok.
- [ ] `cd backend && python -m pytest tests/test_report_center.py tests/test_api_catalog.py tests/test_frontend_api_usage.py -q` pass.
- [ ] Demo đang chạy ở http://127.0.0.1:8765 (mật khẩu admin trong file `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/demo_pass`, không in ra): chạy `.claude/skills/web-layout/scripts/ui_audit.js` cho `#/system/api` ở 1440 và 390 px, không lệch hàng / cắt chữ / cuộn ngang. Báo kết quả.

## Ghi chú / bẫy
- Hook Impeccable chạy sau mỗi lần sửa file giao diện: lỗi thật thì sửa.
- Không hard-code màu; không tạo file CSS mới.
