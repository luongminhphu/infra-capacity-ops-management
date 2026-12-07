# AL-1: Lõi Thư viện API (catalog, đóng docs, generator, client JS)

## Mục tiêu
1. Đóng tài liệu API công khai.
2. Có danh mục API (catalog) suy tự động từ app.
3. Có hai endpoint admin.
4. Có generator sinh `frontend/js/api_client.js`, file đó được nạp trong `index.html`.
5. Tên hàm JS chốt và đóng băng.

Trong task này **chưa** chuyển view nào sang dùng thư viện.

## Bối cảnh cần biết
- PLAN: `.vibe/PLAN-api-library.md`, các quyết định D4–D11.
- CHALLENGES: `.vibe/CHALLENGES-api-library.md`, các mục C-01, C-02, C-04, C-05, C-06, C-09, C-10. Bắt buộc đọc trước khi làm.
- Chủ sản phẩm đã xác nhận không ai dùng `/docs` / `/openapi.json` nên được đóng.
- Quy tắc CLAUDE.md áp dụng:
  - 7 (bảo mật): endpoint mới phải dùng `require_admin`;
  - 12 (gọn, chạy pyflakes);
  - 11 (test có số liệu cụ thể).
  - Test có sẵn `tests/test_owner_access.py::test_every_api_route_requires_full_scope_unless_allowlisted` phải vẫn pass.
- Skill nên dùng: `mcp-builder` (chỉ để tham khảo cách mô tả tool). Task này không động tới MCP.

## Phạm vi
- Được sửa / tạo:
  - `backend/app/main.py` (dòng `FastAPI(...)` ở dòng 123 và chỗ `include_router`);
  - `backend/app/api_catalog.py` (mới);
  - `backend/app/routers/api_catalog.py` (mới; hoặc đặt endpoint vào router admin có sẵn nếu hợp lý hơn);
  - `backend/scripts/gen_api_client.py` (mới);
  - `frontend/js/api_client.js` (file sinh);
  - `frontend/index.html` (một dòng script ngay sau dòng 1523 `js/api.js`);
  - `backend/app/spend/roles.py` (gắn thuộc tính `role` cho `_dep`);
  - `backend/app/features.py` (gắn thuộc tính `feature` cho `_dep`);
  - decorator của các router **chỉ để thêm `name=`** khi trùng tên hàm;
  - `backend/tests/test_api_catalog.py` (mới).
- KHÔNG được sửa:
  - thân hàm endpoint;
  - đường dẫn route;
  - `frontend/js/views/*`;
  - `frontend/js/api.js`;
  - `summary=` (thuộc AL-2).

## Yêu cầu chi tiết

### 1. Đóng docs
- Đổi thành `FastAPI(title=..., lifespan=..., docs_url=None, redoc_url=None, openapi_url=None)`.
- Kiểm `app.openapi()` vẫn chạy được (giả định A1 của Gate 1).

### 2. `app/api_catalog.py`
- **`GROUPS`**: dict `tag → (nhãn tiếng Việt, namespace JS)`.
  - Phải phủ mọi tag hiện có. App có khoảng 60 tag; liệt kê bằng cách duyệt `app.routes`.
  - Namespace JS dạng camelCase, ví dụ `spend`, `spendCapex`, `infra`, `backup`.
  - Nên gộp ít: mỗi tag một namespace, trừ khi hai tag rõ ràng cùng một tính năng. Gộp ít thì ít trùng tên.
  - Route có nhiều tag: lấy tag đầu tiên.
  - Route `/api/health*` không có tag: gán tag (ví dụ `health`) trên decorator hoặc router.
- **`build(app) -> list[dict]`**: duyệt `APIRoute` có path bắt đầu `/api`. Mỗi phần tử gồm:
  - `method` (một dòng cho mỗi method);
  - `path`;
  - `name` (tên hàm Python, hoặc `route.name` nếu có `name=`);
  - `jsName` (camelCase của `name`);
  - `group`, `groupLabel`, `ns`;
  - `summary` (`route.summary` hoặc `''`);
  - `pathParams` (theo thứ tự xuất hiện trong path);
  - `queryParams`: tên, có bắt buộc không, lấy từ `route.dependant.query_params`, kể cả trong sub-dependency (dùng `get_flat_dependant` của FastAPI hoặc tự duyệt);
  - `body`: `json` / `form` / `none`. Có `File` / `Form` thì `form`;
  - `access`: quyền tối thiểu, theo mục 3;
  - `feature`: lấy từ dependency có thuộc tính `feature`, nếu có.
- **Phần tử phải xác định thứ tự**: sắp theo `(ns, path, method)`.

### 3. Suy quyền (C-09)
Duyệt cây dependency của route, gồm cả dependency của router.
- Có `require_admin` → `admin`.
- Hàm có thuộc tính `role` (từ `require_spend`) → `spend:<role>`. Có nhiều thì lấy vai cao nhất theo `spend.roles.RANK`; `admin` là cao nhất.
- `require_owner_admin` → `owner_admin`.
- `get_owner_user` / `get_reviewer` → `owner`.
- `get_current_user` → `user`.
- `get_session_user` mà không có các dependency trên → `session`.
- Không có dependency nào → `public`.
- Dependency lạ không suy được, ví dụ `dc_assets._decider`: ghi `other:<tên hàm>`.

Ưu tiên lấy mức hẹp nhất, theo thứ tự: admin > spend:* > owner_admin > owner > user > session > public. Một route có `require_admin` thì ghi `admin`, dù có thêm `get_current_user`.

### 4. Endpoint admin
Cả hai dùng `Depends(require_admin)`:
- `GET /api/admin/api-catalog` → `{items: build(app), groups: [{tag, label, ns}]}`.
- `GET /api/admin/openapi.json` → `request.app.openapi()`.

Không thêm vào `exports.py`: đây không phải báo cáo.

### 5. Trùng tên (C-06)
- Tên `jsName` trùng trong cùng `ns` thì thêm `name="<tên mới>"` trên decorator. Tên mới tiếng Anh, mô tả đúng việc, ví dụ `preview_quote_import`.
- Cùng một hàm Python gắn hai method, như `mail_draft_preview` có GET và POST: đặt tên khác nhau cho từng method. Nếu một hàm có hai decorator, tách thành hai `name=`.
- Không đổi tên hàm Python.
- Kiểm không có `url_for` dùng tên route. Gate 1 đã grep: không có.

### 6. `backend/scripts/gen_api_client.py`
- Có hàm `render(items) -> str` (test dùng) và `main()` ghi ra `frontend/js/api_client.js`.
- Chạy được: `cd backend && python scripts/gen_api_client.py`. Cần env tối thiểu như conftest; xem `tests/conftest.py`. Nếu app cần `DATABASE_URL` thì đặt SQLite tạm trong script.
- Output là JS thuần, không có `summary` / quyền (C-05). Đầu file có comment `// Generated by backend/scripts/gen_api_client.py — do not edit.`
- Phần helper viết **một lần** trong output (hoặc trong template của script):
  - `_apiPath(tpl, names, args)`:
    - thay `{x}` bằng `encodeURIComponent(String(v))`;
    - ném `TypeError` nếu `v` là `undefined` / `null` / object.
  - `_apiQs(query)`:
    - nhận object / `URLSearchParams` / chuỗi;
    - object thì bỏ `undefined` / `null`, giữ `''`, mảng thì lặp khoá;
    - trả `''` hoặc `'?...'`.
  - `_apiCall(method, path, opts)`:
    - gắn query;
    - `body` là FormData thì gửi nguyên, object thì `JSON.stringify` và đặt `Content-Type: application/json`. Đọc `apiRequest` trong `js/api.js` xem nó đã tự đặt header chưa, tránh đặt trùng;
    - `opts.cache` thì gọi `apiCached(pathKhôngCó/api)`; đọc `apiCached` để biết dạng tham số;
    - còn lại gọi `apiRequest(path, {method, body, headers})`.
  - `_apiFn(method, tpl, names)` trả hàm `f(...args)`:
    - `names.length` đối số đầu là path, đối số kế tiếp là `opts`;
    - `f.url = (...args) => ownerScopeApply(API_BASE + path + qs)`, trong đó đối số sau path là `query`;
    - `f.download = (...args) => uiDownload(API_BASE + path + qs, {method, body, headers}, fallbackName)` với dạng `(...path, opts, fallbackName)`;
    - lưu ý `uiDownload` tự gọi `ownerScopeApply`, đừng gọi hai lần trong `.download`.
- Dạng output:
  ```js
  api.spend = {
    'getOpex': _apiFn('GET', '/spend/opex/{code}', ['code']),
    'delete': ...
  };
  ```
  Tên hàm là khoá dạng chuỗi, vì có tên trùng từ khoá. Gắn vào object `api` sẵn có trong `api.js`, **không** khai `const api` (C-01). Nếu namespace trùng một hàm phẳng có sẵn trong `api.js` (ví dụ `api.spend` đã là hàm), báo lỗi và đổi `ns`.
- `path` trong template **không** có tiền tố `/api`: `apiRequest` tự thêm `API_BASE`.

### 7. `index.html`
- Thêm `<script src="js/api_client.js?v=__ASSET_V__"></script>` ngay sau dòng `js/api.js`.
- Kiểm `uiDownload` / `ownerScopeApply` / `apiCached` được định nghĩa trước khi hàm **được gọi**. Chúng chỉ cần có lúc chạy, không cần lúc nạp file.

### 8. Test `tests/test_api_catalog.py`
- `/docs`, `/redoc`, `/openapi.json` → 404.
- `/api/admin/api-catalog` và `/api/admin/openapi.json`: admin 200, user thường 403, chưa đăng nhập 401. Dùng fixture có sẵn trong conftest / test khác.
- Mọi route `/api` có tag thuộc `GROUPS`.
- Không trùng `jsName` trong một `ns`.
- Không có `access` rỗng.
- Kiểm cụ thể vài route:
  - một route `require_admin` → `admin`;
  - một route `require_spend('editor')` → `spend:editor`;
  - một route owner portal → `owner`;
  - `/api/auth/login` → `public`.
- `render(build(app))` bằng đúng nội dung `frontend/js/api_client.js` trên đĩa. Nếu fail, báo lệnh chạy lại `python scripts/gen_api_client.py`.
- `_apiQs`: kiểm quy tắc giá trị rỗng (C-04). Không có node trong CI, nên tách logic thành hàm Python cùng quy tắc trong generator **hoặc** bỏ qua phần này nếu chỉ có JS. Tốt hơn: viết test node tuỳ chọn, `pytest.skip` nếu không có `node`. Trong môi trường này có node: dùng `subprocess` chạy `node -e` nạp `api_client.js` với stub `apiRequest` / `API_BASE` / `ownerScopeApply` / `uiDownload`, rồi kiểm:
  - `{a: undefined, b: null, c: '', d: [1, 2]}` → `?c=&d=1&d=2`;
  - path param `undefined` ném lỗi;
  - `'a/b'` mã hoá thành `a%2Fb`;
  - `.url` gọi `ownerScopeApply`.

## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_api_catalog.py tests/test_owner_access.py -q` pass.
- [ ] `cd backend && timeout 590 python -m pytest tests -q -m "not slow" -p no:warnings` pass toàn bộ.
- [ ] `python -m pyflakes` các file .py mới / đã sửa: sạch.
- [ ] `node --check frontend/js/api_client.js` pass.
- [ ] `python scripts/gen_api_client.py` chạy hai lần cho cùng output, không diff.
- [ ] Báo cáo gồm:
  - số route;
  - số namespace;
  - danh sách các `name=` đã thêm;
  - phân bố `access`;
  - các route `other:*`;
  - kích thước `api_client.js`.

## Ghi chú / bẫy đã biết
- Một số router gắn dependency ở `APIRouter(dependencies=[...])` hoặc `include_router(..., dependencies=...)`. Chúng nằm trong `route.dependencies` / `route.dependant.dependencies`. Duyệt đệ quy `route.dependant`, so `dep.call`.
- `require_spend(x)` và `require_feature(x)` trả closure mới mỗi lần gọi. Phải gắn thuộc tính lên closure (`_dep.role = minimum`), không so bằng `is`.
- Route trong `main.py` khai trực tiếp bằng `@app.get` (nếu có) cũng phải vào catalog.
- Hook Impeccable có thể chạy khi sửa `index.html`: lỗi thật thì sửa, không tắt hook.
