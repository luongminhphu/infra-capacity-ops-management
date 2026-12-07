# Mục tiêu
Thư viện API chuẩn cho ICO, hai tầng:
- **Backend:** mọi endpoint `/api` khai báo nhóm tính năng và mô tả tiếng Việt. Quyền và tham số được suy tự động. Có trang tra cứu cho admin.
- **Frontend:** client JS sinh từ danh mục, nằm ở `frontend/js/api/` và gom theo nhóm. View gọi `api.<nhóm>.<hàm>(…)`, không tự viết đường dẫn `/api/...`.

Quy tắc mới trong CLAUDE.md (quy tắc 13), có test chặn: endpoint mới phải có `summary` và tag thuộc nhóm đã khai báo; chạy lại generator; view chỉ gọi qua thư viện.

# Ngoài phạm vi
- Không đổi hành vi endpoint, đường dẫn hay dạng dữ liệu trả về.
- Không thêm `response_model` / Pydantic cho 557 endpoint.
- Không đụng MCP và tool AI.

# Hiện trạng (khảo sát 07/12/2026)
- **Backend**
  - 557 route `/api`: 555 có tag, 0 có `summary`, 156 có docstring, 3 có `response_model`.
  - 61 file router, 64 `include_router`.
  - `main.py` để `FastAPI(title=…)` mặc định, nên `/docs`, `/redoc`, `/openapi.json` trả 200 **không cần đăng nhập** — lộ bản đồ API.
  - Mẫu test quét mọi route: `test_owner_access.py::test_every_api_route_requires_full_scope_unless_allowlisted`.
- **Frontend**
  - 496 `apiRequest(` trong 50 file, 34 `uiDownload(`, 15 chuỗi `'/api/…'` (link `href` tải file).
  - `apiRequest(path, options)` tự gắn `/api` và bộ lọc owner (`ownerScopeApply`).
  - Không có build step. Gói Chi phí và BOM nạp theo trang bằng `uiRequire`.

# Quyết định
- **D1–D3 (chủ sản phẩm):** làm cả hai tầng; PR riêng; chuyển toàn bộ code trong PR này.
- **D4 — Đóng tài liệu công khai**
  - `FastAPI(docs_url=None, redoc_url=None, openapi_url=None)`.
  - Admin xem danh mục qua `GET /api/admin/api-catalog` (`require_admin`) và tải `GET /api/admin/openapi.json` (`require_admin`, dùng `app.openapi()` có cache).
  - Không phục vụ Swagger UI: nó tải script từ CDN, trái CSP và quy tắc vendor.
- **D5 — Metadata đặt tại chỗ trên decorator**
  - Mỗi route có `summary="<tiếng Việt, ≤ 80 ký tự>"`. Không lập bảng đăng ký riêng, để đường dẫn không bị chép ở hai nơi.
  - Nhóm lấy từ tag sẵn có của router. Ánh xạ tag → nhóm ở `backend/app/api_catalog.py::GROUPS` (`tag → (nhãn VN, namespace JS)`).
  - Quyền **suy từ dependency**, không khai tay:
    - `require_admin` → admin;
    - `require_spend(role)` → `spend:<role>` (gắn thuộc tính `role` vào hàm phụ thuộc);
    - `require_owner_admin`;
    - `get_owner_user` → owner;
    - `get_current_user` → user;
    - không có gì → công khai (chỉ các route trong allowlist sẵn có).
  - Tính năng (`require_feature`) suy cùng cách.
  - Tham số path / query, có body hay không, kiểu trả (JSON hay file) suy từ `route.dependant` + `response_class`.
- **D6 — Client JS sinh tự động, commit kết quả** (C-01, C-06, C-10)
  - `backend/scripts/gen_api_client.py` đọc `api_catalog.build(app)` và ghi **một file** `frontend/js/api_client.js`, gắn namespace vào object `api` sẵn có (`api.spend = {…}`); không khai `const` mới.
  - File sinh không chứa `summary` / quyền (C-05). Test so file trên đĩa với output sinh trong bộ nhớ.
  - Tên hàm = tên hàm Python dạng camelCase. Trùng tên trong namespace thì sửa bằng `name=` ở AL-1; sau AL-1 tên đóng băng.
- **D7 — Chữ ký hàm** (C-02, C-04)
  - Gọi thường: `api.spend.getOpex(code, opts)`, với `opts = {query, body, headers, cache}`.
    - Tham số path theo thứ tự trong path; ném lỗi nếu là `undefined` / `null` / object.
    - `body` là object thì `JSON.stringify`; là `FormData` thì gửi nguyên.
    - `query` nhận object, `URLSearchParams` hoặc chuỗi. Bỏ `undefined` / `null`, giữ `''`; mảng thì lặp khoá.
    - `cache: true` → `apiCached`.
  - `.url(path…, query)`: đường dẫn `/api/…` đã gắn bộ lọc owner, dùng cho `<a href>` / `<img src>`.
  - `.download(path…, opts, tênMặcĐịnh)`: qua `uiDownload`, giữ method và body.
  - Mọi lời gọi qua `apiRequest`. Không có `signal`.
- **D8 — Nạp script:** `index.html` nạp `js/api_client.js` ngay sau `js/api.js`, trước mọi view.
- **D9 — Chặn đường gọi thẳng** (C-08)
  - Ngoài lõi (`js/api.js` phần lõi, `js/api_client.js`, `js/owner_scope.js`) không còn `apiRequest(`, `apiCached(`, `uiDownload(`, `API_BASE` hay chuỗi `/api[/'"\`$]`.
  - Allowlist từng mục kèm lý do: `ui.js` định nghĩa `uiDownload`; link SSO `/api/auth/oidc/login` ở `index.html` / `app.js`.
- **D10 — Trang tra cứu admin**
  - Hệ thống → **Thư viện API** (`#/system/api`), `require_admin`, đọc `GET /api/admin/api-catalog`.
  - Bộ lọc nhóm; ô tìm; bảng Method · Đường dẫn · Mô tả · Quyền tối thiểu · Tham số · Hàm JS.
  - Nút tải `openapi.json`.
- **D11 — Kiểm chứng tĩnh trong pytest** (C-03; CI không có node)
  - Mọi `api.<ns>.<fn>` trong `frontend/js` có trong catalog.
  - Không có `encodeURIComponent(` trong đối số `api.*.*(`.
  - Khoá literal trong `query: {…}` thuộc tham số query của route (ngoại lệ ghi rõ).

# Tiêu chí hoàn thành
- [ ] `/docs`, `/redoc`, `/openapi.json` trả 404. `/api/admin/openapi.json` và `/api/admin/api-catalog`: admin xem được, user nhận 403, chưa đăng nhập nhận 401.
- [ ] `test_api_catalog.py`:
  - mọi route `/api` có `summary` không rỗng và tag thuộc `GROUPS`;
  - quyền suy được cho mọi route;
  - không trùng tên hàm JS trong một namespace;
  - client trên đĩa khớp output generator.
- [ ] `test_frontend_api_usage.py`: không còn `apiRequest(` / `uiDownload(` / `'/api/` ngoài các file được phép.
- [ ] `pytest tests -m "not slow"` pass; `node --check` mọi file JS.
- [ ] Demo smoke:
  - script Playwright mở mọi trang trong `routes.js` ở 1440;
  - không lỗi JS (`pageerror`), không request 404 / 405 mới;
  - so số request lỗi trước / sau.
- [ ] CLAUDE.md có quy tắc 13; `docs/huong-dan-chi-tiet.md` có mục "Thư viện API".

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| AL-3 | Smoke baseline Playwright: mở mọi trang + đăng nhập owner, ghi tập (method, path, query) | — | Thấp | done |
| AL-1 | Đóng docs; `api_catalog.py` (GROUPS, build, quyền tối thiểu); 2 endpoint admin; sửa trùng tên bằng `name=`; generator + `api_client.js` + nạp trong `index.html`; test khớp + test D11 (chế độ báo cáo) | AL-3 | Cao (auth) | done |
| AL-2a..d | `summary=` cho 557 route, 4 nhóm router không trùng file | AL-1 | Thấp | todo |
| AL-4a..d | Chuyển `views/*.js` sang `api.*`, 4 nhóm file không trùng | AL-1 | TB | done |
| AL-4e | Chuyển file ngoài `views/` (`app.js`, `core.js`, `ui.js`, `import.js`, `settings_page.js`, `scope_filter.js`) | AL-1 | TB | done |
| AL-4f | Chuyển 91 lời gọi `api.<phẳng>(`, xoá wrapper trong `api.js` | AL-4a..e | TB | done |
| AL-5 | Bật test chặn D9 / D11, trang Thư viện API, CLAUDE.md quy tắc 13, docs | AL-2, AL-4f | Thấp | done |
| AL-6 | Smoke so tập với baseline, `/simplify`, Gate 2, `/security-review` | tất cả | — | todo |

Challenge: `.vibe/CHALLENGES-api-library.md` (C-01..C-10).

# Câu hỏi đã trả lời
Xem Q1–Q4 trong CHALLENGES-api-library.md. Q4 (ai đang dùng `/docs`) chờ chủ sản phẩm.
