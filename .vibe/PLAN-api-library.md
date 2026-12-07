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
- **D6 — Client JS sinh tự động, commit kết quả**
  - `backend/scripts/gen_api_client.py` đọc `api_catalog.build(app)` và ghi:
    - `frontend/js/api/<namespace>.js` (mỗi nhóm một file);
    - `frontend/js/api/index.js` (`const api = {}` và helper).
  - Test so file trên đĩa với output sinh trong bộ nhớ; lệch thì fail, báo lệnh chạy lại.
  - Tên hàm = tên hàm Python của endpoint, chuyển sang camelCase.
  - Trùng tên trong cùng namespace thì generator báo lỗi; sửa bằng `name=` trên decorator.
- **D7 — Chữ ký hàm**
  - Dạng gọi: `api.spend.getOpex(code, opts)`. Tham số path theo thứ tự trong path, rồi `opts = {query, body, signal, headers}`.
    - `body` là object thì tự `JSON.stringify`; là `FormData` thì gửi nguyên.
    - `query` đi qua `apiQuery`: mảng thì lặp khoá.
  - `.url(pathParams…, query)` trả đường dẫn đầy đủ `/api/…`, dùng cho `uiDownload`, `<a href>`, `<img src>`.
  - Mọi lời gọi vẫn qua `apiRequest`, nên giữ nguyên retry, lỗi tiếng Việt, xử lý 401 và bộ lọc owner.
- **D8 — Nạp script**
  - `index.html` nạp `js/api/index.js` và mọi file nhóm trước `js/views/*`. Tổng dự kiến 60–80 KB chưa nén.
  - Không nạp theo trang: thư viện phải có trước mọi view, kể cả view nạp bằng `uiRequire`.
- **D9 — Chuyển toàn bộ view**
  - Sau khi chuyển, `apiRequest(`, `uiDownload(` và chuỗi `'/api/'` chỉ còn được phép trong `js/api.js`, `js/api/*`, `js/owner_scope.js`.
  - Test quét `frontend/js/**/*.js` và `index.html`; allowlist rỗng ở cuối PR.
- **D10 — Trang tra cứu admin**
  - Vị trí: Hệ thống → **Thư viện API** (`#/system/api`), `require_admin`, đọc `GET /api/admin/api-catalog`.
  - Nội dung: lọc theo nhóm; ô tìm theo đường dẫn / mô tả / tên hàm JS; bảng gồm Method, Đường dẫn, Mô tả, Quyền, Tham số, Hàm JS.
  - Nút "Tải openapi.json".
  - Không xuất báo cáo, nên quy tắc 10 không áp dụng.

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
| AL-1 | Đóng docs công khai; `api_catalog.py` (GROUPS, build, suy quyền); `/api/admin/api-catalog` + `/api/admin/openapi.json`; generator + test khớp; sinh `js/api/` lần đầu + nạp trong `index.html` | — | Cao (auth) | todo |
| AL-2a..d | `summary=` tiếng Việt cho 557 route, chia 4 nhóm router không trùng file | AL-1 | Thấp | todo |
| AL-3 | Script smoke Playwright quét mọi route trước khi chuyển (baseline request lỗi) | AL-1 | Thấp | todo |
| AL-4a..e | Chuyển view sang `api.*`, chia 5 nhóm file JS không trùng | AL-1, AL-3 | TB | todo |
| AL-5 | Test chặn frontend (allowlist rỗng), trang admin Thư viện API, CLAUDE.md quy tắc 13, docs | AL-2, AL-4 | Thấp | todo |
| AL-6 | Smoke sau chuyển so với baseline, `/simplify`, Gate 2, `/security-review` | tất cả | — | todo |

# Câu hỏi mở cho Gate 1
- Tên hàm lấy từ tên hàm Python: đổi tên hàm Python là vỡ frontend. Test generator bắt được, nhưng có nên dùng `operation_id` cố định không?
- Endpoint trả file / streaming / SSE: còn chỗ nào dùng `fetch` trực tiếp (EventSource, upload có tiến độ bằng XHR) cần ngoại lệ không?
- 496 lời gọi viết tay ghép query theo nhiều kiểu. Chuyển sang object `query` có thể đổi nghĩa (thứ tự, encode, giá trị rỗng).
