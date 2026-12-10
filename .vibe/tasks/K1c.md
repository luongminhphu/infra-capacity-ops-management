# K1c: đếm lượt mở trang web (bảng mới, rủi ro Cao — schema)
## Mục tiêu
Mỗi lần người dùng mở một trang của app, cộng 1 vào (ngày VN, page id). Không ghi người dùng. Để ~30 ngày sau đo được mức dùng theo trang (quyết định chủ SP 10/12, CHALLENGES F5).
## Bối cảnh
- Quy tắc CLAUDE.md: 4 (schema: bảng mới qua `create_all`, không sửa bảng cũ), 7 (`get_current_user`, owner scope 403), 13 (frontend chỉ qua `api.*`, chạy `python backend/scripts/gen_api_client.py`, route có `summary=` tiếng Việt + tag trong `api_catalog.GROUPS`).
- Page id hợp lệ = id trong `frontend/js/routes.js` `PAGES` (xem cách `backend/tests/test_frontend_links.py` cắt `PAGES_SRC`). Backend phải từ chối id lạ (whitelist đọc một lần từ routes.js, cache), để không ai bơm rác vào bảng.
- Điều hướng: `frontend/js/app.js` (`navigateTo`, sự kiện đổi trang sau khi router cho qua ~dòng 311).
- Retention: `backend/app/retention_policy.py` `SPECS` (thêm dòng, mặc định 400 ngày để thấy báo cáo theo năm).
## Phạm vi
- Được sửa: `backend/app/models.py` (model `PageView`: day Date, page String(40), views Integer, UNIQUE(day, page)), một router nhỏ (đặt trong router sẵn có hợp lý, vd `routers/home.py`, hoặc file mới `routers/usage.py` đăng ký ở main.py), `retention_policy.py`, `frontend/js/app.js`, `frontend/js/api_client.js` (sinh), test mới `backend/tests/test_page_views.py`.
- KHÔNG sửa: mcp_*.py, cmdb/, backup/.
## Yêu cầu
1. `POST /api/usage/page-view` body `{page}` → 204. `get_current_user`. Id không có trong PAGES → 400. Upsert tăng `views` (INSERT … ON CONFLICT DO UPDATE theo dialect, chạy cả SQLite và PostgreSQL; hai pod cùng ghi không mất lượt).
2. Ngày theo giờ VN (`timeutil`).
3. Frontend: gọi một lần mỗi lần đổi trang thành công, không chặn điều hướng, nuốt lỗi; không gọi trong cổng Owner.
4. Retention xoá theo `day`.
5. Test: id hợp lệ tăng đúng (2 lần → views=2), id lạ 400, user owner-scope 403, retention dọn dòng cũ. Test `test_owner_access.py::test_every_api_route_requires_full_scope_unless_allowlisted`, `test_api_catalog.py`, `test_frontend_api_usage.py` phải pass.
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_page_views.py tests/test_owner_access.py tests/test_api_catalog.py tests/test_frontend_api_usage.py tests/test_retention*.py -q` pass
- [ ] pyflakes sạch các file .py đã sửa
## Bẫy
- Không lưu username / IP.
- Không thêm cột vào bảng cũ.
