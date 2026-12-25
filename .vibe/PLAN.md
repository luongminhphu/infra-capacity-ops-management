# Mục tiêu
PQ: admin gán vai trò cho từng tài khoản và chỉnh ma trận vai trò × nhóm tính năng trên giao diện. Người dùng chỉ thấy mục giao diện thuộc quyền của mình; máy chủ từ chối phần còn lại, kể cả đường vòng (Inbox, tìm kiếm, thẻ, báo cáo, Kho báo cáo, Hỏi ICO). Chủ sản phẩm chốt 25/12/2026 19:00 (ma trận) và 19:16 (chỉ xem mục được phân quyền). Merge CHỜ DUYỆT RIÊNG.
# Ngoài phạm vi
Cách đăng nhập; tự tạo vai trò; quyền theo vCenter / cluster; 4 mức Chi phí, cờ `owner_admin`, phạm vi cổng Owner; MCP (vẫn chỉ admin).
# Ràng buộc & quyết định
- D1 `users.app_role` (additive, NOT NULL DEFAULT 'engineer', CHECK) + `app_role_source`; `is_admin` luôn thắng. Bảng `role_permission` chỉ giữ ô khác mặc định; mặc định ở `access/__init__.py`.
- D2 Một chỗ quyết: `access.level(user, area)` → none / view / edit; vai / nhóm / mức lạ = từ chối. Ma trận đọc một lần mỗi phiên DB, đổi là có hiệu lực ở request kế tiếp trên mọi pod.
- D3 Route → nhóm qua tag, ngoại lệ theo đường dẫn (`access/routes.py`): một nhóm, tuple (một trong), frozenset (tất cả), ALWAYS, hoặc "settings". Không khai = đóng, có test.
- D4 `get_current_user` kiểm Xem; `require_operate` kiểm Thao tác ở route ghi nghiệp vụ. Việc chạm hệ thống thật (đồng bộ, dò NetBackup, quét datastore) và cấu hình giữ `require_admin`.
- D5 `owner_admin` = Thao tác ở Hệ thống & Owner + cửa sổ bảo trì (`require_windows`), như trước.
- D6 Dữ liệu gộp nhiều nhóm: khối bị chặn trả `None`; tên + IP của VM là định danh, hiện ở mọi nơi. Trang ghép có chủ ý (điểm sức khoẻ, ransomware, kiểm tra trước thay đổi, báo cáo tháng, sự cố, liên thông) tính theo nhóm của chính trang.
- D7 `/api/auth/me` trả `role`, `areas`; `PAGES[].area` quyết định menu / tab; `uiCan` / `uiCanEdit` cho khối và nút.
- D8 `GET` / `PUT /api/admin/roles` (`expect` → 409 khi người khác vừa sửa), `PUT /api/admin/users/{id}/app-role`; có audit. Entra: `ENTRA_<VAI>_ROLES`; thu role → `finance`.
- D9 Tiền: tổng Opex / Capex (`basis`) cần Chi phí ≥ Xem; đơn giá license cần thêm hoặc Thao tác ở License.
- Uỷ quyền: 25/12/2026 20:00 chủ sản phẩm duyệt tự merge PR của PQ vào main sau khi kiểm chứng xong.
# Tiêu chí hoàn thành (kiểm chứng được)
- [x] `tests/test_access.py`: mặc định, mọi route đã khai, kỹ thuật = quyền cũ, từ chối thật theo vai, khối bị chặn = None, tiền, Kho báo cáo, sửa ma trận, Entra
- [x] Dùng thử 5 vai trò trên trình duyệt ở 1440 + 390 px: không 403 / 500 / lỗi JS ở trang được phép
- [x] pytest toàn bộ, pyflakes, node --check, ui_audit, Gate 2, /simplify, /security-review
# Hoãn
- Tự tạo vai trò, quyền theo vCenter / cluster: khi có nhu cầu thật.
