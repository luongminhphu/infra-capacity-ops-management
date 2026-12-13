# P1b-1b: Gate 2 P1b fixes
## Mục tiêu
Sửa các finding Gate 2 P1b (CHALLENGES "Gate 2 P1b"), giữ nguyên phần còn lại của P1b-1.
## Phạm vi
Được sửa: frontend/js/routes.js, frontend/js/views/licensing_assess.js, các comment / docstring liệt kê ở F4, backend/tests/test_frontend_links.py, backend/tests/test_frontend_markup.py, docs/huong-dan-su-dung.md, docs/huong-dan-chi-tiet.md, CLAUDE.md (chỉ đường dẫn).
## Yêu cầu
- F1: TRẢ "Thông số host" (`lic-hardware`, slug `hardware`) và "HĐH guest" (`lic-os`, slug `os`) về Kiểm kê, đúng vị trí cũ (sau Tổng hợp tài sản). License còn 3 tab như trước. Gỡ alias `assets/hardware`, `assets/os` (lại là path thật). Link `#/license/os` sửa lại `#/assets/os`. Docs / CLAUDE.md trả lại đường dẫn cũ cho hai tab này. Thêm test: với mỗi mục menu có ít nhất một tab gắn `feature`, nếu tắt feature đó thì mục không được còn lại chỉ tab không gắn feature (hoặc: mọi tab trong một mục cùng feature hoặc không feature — chọn quy tắc khớp dữ liệu hiện tại).
- F2: `_menu_paths` / test 2–8 tab: assert số mục parse được = `MENU_SRC.count("{ key: '")`; `PAGE_TAB_GROUPS` cắt block tới `};` như test_frontend_markup.py.
- F3: test_frontend_markup: so tập id = tập tab cho MỌI key của PAGE_TAB_GROUPS (settings và backup).
- F4: sửa comment / docstring còn "Vận hành → Tuân thủ", "Sức khoẻ hạ tầng → Bảo vệ endpoint" ở agents.js:2, endpoint.js:2, modules.css:1617, std_agents/compliance.py:1, routers/agent_compliance.py:1, routers/endpoint.py:1, endpoint/service.py:1 → "Bảo mật & tuân thủ → …".
## Tiêu chí
- [ ] `cd backend && python -m pytest tests/test_frontend_links.py tests/test_frontend_navigation.py tests/test_frontend_markup.py tests/test_home.py tests/test_report_center.py -q -p no:warnings` pass
- [ ] `node --check frontend/js/routes.js`; pyflakes các .py đã sửa
- [ ] grep không còn `#/license/os` / `#/license/hardware` trong repo (trừ .vibe)
## Bẫy
Không chạy git stash/checkout/commit, không in biến môi trường.
