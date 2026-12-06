# CF-C2: cổng Owner — sự cố có đường đi, kết luận không mất
## Mục tiêu
Trong cổng Owner: "N sự cố đang mở" bấm được và dẫn tới đúng hệ thống + danh sách sự cố trong Hồ sơ; chọn hệ thống vẫn còn kết luận; bộ chọn hệ thống ở đầu trang; `#/owner-review` thiếu `c=` không còn là ngõ cụt.
## Bối cảnh
- PLAN PR-C (C-2); CHALLENGES C-33 (KHÔNG mở API sự cố / app đầy đủ cho owner — IDOR). Critique R-entity: owner_portal.js ~28-33, 44, 72, 217.
- Backend: `backend/app/routers/owner_portal.py` `/api/owner/overview`, `backend/app/owners/profile.py` ~123-152 (`incidents`, `rel` theo hệ thống). Owner chỉ thấy hệ thống của mình (`owners/access.py::get_owner_user`). Quy tắc 7 (auth), 12; test `backend/tests/test_owner_access.py`.
## Phạm vi
- Sửa: `frontend/js/views/owner_portal.js`, `backend/app/routers/owner_portal.py` và/hoặc `owners/profile.py` (chỉ thêm trường), `backend/tests/test_owner_access.py`, CSS cuối modules.css nếu cần (đọc lại file ngay trước khi sửa).
- KHÔNG: entity.js, ui.js, security.py, quyền route.
## Yêu cầu
1. `/api/owner/overview` trả thêm danh sách id hệ thống (chỉ trong tập của owner) có sự cố đang mở + số sự cố mỗi hệ thống. Test: owner A không thấy id hệ thống của owner B; số khớp.
2. Frontend: "N sự cố đang mở" thành nút / link: một hệ thống → chọn hệ thống đó + cuộn tới mục sự cố của Hồ sơ; nhiều → danh sách ngắn các hệ thống để chọn.
3. Khi đã chọn hệ thống: kết luận dựng từ `opState.profile` (mức, đếm) sẵn có — không gọi thêm API.
4. Bộ chọn hệ thống lên đầu trang (trước các khối).
5. `#/owner-review` không có `c=`: hiện danh sách kỳ rà soát đang mở của owner (API sẵn có) hoặc `uiEmpty` có lối về trang chủ cổng.
## Tiêu chí
- [ ] `cd backend && python -m pytest tests/test_owner_access.py -q` pass (gồm test mới).
- [ ] Demo :8765 đăng nhập owner (nếu demo có tài khoản owner; nếu không, dùng test + kiểm render bằng dữ liệu giả trong Playwright và ghi rõ) ; `node --check`, pyflakes.
