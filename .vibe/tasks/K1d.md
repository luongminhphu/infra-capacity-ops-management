# K1d: bảng page_flow thay page_view + sửa Gate 2 K1c (rủi ro Cao — schema, frontend toàn app)
## Mục tiêu
Một bảng ghi đường đi giữa các trang và cách đến trang, thay `page_view` (chưa lên main, được phép thay). Sửa luôn các lỗi Gate 2 của K1c.
Bối cảnh: app chỉ có MỘT người dùng (chủ SP), họ đồng ý đo hành vi điều hướng của chính mình, không lưu chữ gõ.
## Bối cảnh
- Đọc `.vibe/CHALLENGES.md` F16, F17, F18; brief cũ `.vibe/tasks/K1c.md`; code hiện tại: `backend/app/routers/usage.py`, `models.py::PageView`, `retention_policy.py` (`_page_views`, `purge_page_views`, `purge_simple`, `scan`), `collectors/retention.py::purge_all`, `frontend/js/app.js` (`navigateTo`, `goPage`, `applyInitialRoute`, `finishLogin`, `bootstrap`, click handler `[data-nav-link]` ~dòng 371, `navLink` dòng 71 rail / subnav, `.sim-tab` dòng 184), `frontend/js/views/entity.js` (palette Ctrl+K: `palGo`, đóng palette), `frontend/js/api.js::API_CACHE_KEEP`.
- Quy tắc CLAUDE.md 4, 7, 13 (chạy `python backend/scripts/gen_api_client.py`).
## Phạm vi
- Được sửa: các file trên + `backend/tests/test_page_views.py` (đổi tên thành `test_page_flow.py` được), `frontend/js/api_client.js` (sinh), `docs/huong-dan-chi-tiet.md` (một đoạn ngắn: app đếm đường đi giữa các trang, không lưu người dùng / chữ gõ, giữ 400 ngày, chỉnh ở Cài đặt → Lưu trữ dữ liệu).
- KHÔNG sửa: mcp_*.py, cmdb/, backup/, ui.js.
## Yêu cầu
1. Model `PageFlow`, bảng `page_flow`: id, day Date (index), from_page String(40) NOT NULL DEFAULT '' ('' = không có trang trước), to_page String(40) NOT NULL, via String(12) NOT NULL có CHECK (`shared/schema.py::in_check`), views Integer; UNIQUE(day, from_page, to_page, via). Xoá model / spec / purge `PageView` (bảng chưa từng lên production).
2. `via` ∈ rail, subnav, tab, link, search, history, direct, search_none. Truyền TƯỜNG MINH từ nơi gọi, không suy đoán:
   - click `[data-nav-link]`: trong rail → rail; trong menu con → subnav; `.sim-tab` → tab; còn lại (nội dung trang, thẻ, Trung tâm báo cáo) → link;
   - chọn kết quả loại trang / thao tác trong Ctrl+K → search (chọn VM / hợp đồng… mở thẻ đối tượng cũng là search, to_page = trang thẻ);
   - hashchange không có via đang chờ → history; trang đầu tiên sau đăng nhập / F5 / deep link → direct (from_page '');
   - mở Ctrl+K rồi đóng mà không chọn gì (đã gõ ít nhất 1 ký tự) → một dòng via=search_none, from_page = trang hiện tại, to_page = trang hiện tại. KHÔNG gửi chữ đã gõ.
3. `POST /api/usage/page-view` đổi thành nhận `{from, to, via}` (đổi tên route/hàm nếu hợp lý, vd `/api/usage/nav`); whitelist from / to theo PAGES (from được rỗng), via theo tập trên → 400 nếu sai. Upsert ON CONFLICT 4 cột, cả SQLite và PostgreSQL. `get_current_user`.
4. Gate 2 K1c:
   - F1: path mới vào `API_CACHE_KEEP` (POST đếm không được xoá cache SWR).
   - F2: trang đầu của phiên được đếm (direct), cả sau đăng nhập lại; reset `lastCountedPage` khi đăng nhập.
   - F3: bỏ dòng khỏi `purge_simple`, chỉ purge ở `purge_all`.
   - F4: test assert số id whitelist = số `id:` trong PAGES.
   - F5: `scan` và purge cùng mốc ngày (so `day < cut.date()` ở cả hai, hoặc lý do nếu không làm được).
   - F6: trang ẩn / không đủ quyền KHÔNG đếm (bỏ qua, không quy về home).
5. Không gọi trong cổng Owner (`accessScope === 'owner'`), không chặn điều hướng, nuốt lỗi, một POST mỗi lần đổi trang.
6. Test: mỗi via một ca hợp lệ; via lạ / to lạ → 400; owner 403; hai lần cùng khoá → views=2; retention scan + purge; whitelist đủ.
## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_page_flow.py tests/test_owner_access.py tests/test_api_catalog.py tests/test_frontend_api_usage.py tests/test_frontend*.py tests/test_retention*.py -q` pass
- [ ] pyflakes sạch file .py đã sửa
- [ ] Chạy demo (`scripts/run_demo.sh` của skill web-layout hoặc uvicorn với VCENTER_1_DEMO=true NETBACKUP_1_DEMO=true) + Playwright: đăng nhập, bấm rail, tab, một liên kết trong trang, Ctrl+K chọn trang, Ctrl+K gõ rồi Esc, Back → bảng có đúng các dòng via tương ứng. Ghi lại lệnh + kết quả trong báo cáo.
## Bẫy
- Không thêm lời gọi thứ hai mỗi lần đổi trang.
- Không lưu username / IP / chữ gõ.
