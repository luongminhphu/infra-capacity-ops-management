# AL-1b: Sửa sau Gate 2 cho AL-1

## Mục tiêu
Client sinh báo lỗi ngay khi bị gọi sai dạng, và catalog bớt các điểm dễ vỡ. Xem C-11..C-16 trong `.vibe/CHALLENGES-api-library.md`.

## Phạm vi
- Được sửa: `backend/scripts/gen_api_client.py`, `frontend/js/api_client.js` (chạy lại generator), `backend/app/api_catalog.py`, `backend/app/routers/api_catalog.py`, `backend/app/routers/owners.py` (chỉ để gắn thuộc tính lên `require_owner_admin`, đặt ngay sau định nghĩa hàm), `backend/tests/test_api_catalog.py`.
- KHÔNG sửa: các decorator route khác, thân endpoint, `frontend/js/api.js`, các view.

## Yêu cầu
1. **C-11** — trong `_apiFn` (template JS), ném `TypeError` có thông điệp nêu tên hàm khi:
   - `opts` có mặt mà không phải object thuần (`Object.getPrototypeOf(o) === Object.prototype || null`);
   - `opts` có khoá ngoài `query` / `body` / `headers` / `cache`;
   - số đối số lớn hơn `n + 1` (lời gọi thường), `n + 1` (`.url`: path rồi query), hoặc `n + 2` (`.download`: path, opts, tên file; tên file phải là chuỗi nếu có);
   - `cache: true` đi với method khác GET hoặc có `body`.
2. **C-12** — `_apiPath`: ném lỗi khi `String(v) === ''`.
3. **C-13** — body:
   - `FormData`, `Blob`, `URLSearchParams` và chuỗi: gửi nguyên, không đặt Content-Type JSON;
   - object thuần hoặc mảng: `JSON.stringify` kèm Content-Type JSON;
   - kiểu khác: `TypeError`.

   Giá trị query là object (trừ mảng): `TypeError`.
4. **C-14** — `render()` ném lỗi nếu path có `:` bên trong `{}`.
5. **C-15** — `_PARAM_DEPS` so theo đối tượng hàm, import từ module định nghĩa. Nếu một trong các hàm đó nằm trong router, gắn thuộc tính `_param_only = True` lên hàm và kiểm bằng `getattr`, không import router.
6. **C-16** — gắn thuộc tính (ví dụ `require_owner_admin.access = "owner_admin"`) ngay sau định nghĩa trong `routers/owners.py`. `api_catalog.py` nhận diện qua `getattr(call, "access", None)`. Bỏ dòng import router.
7. **Q1** — đo thời gian `GET /api/admin/api-catalog` và `/api/admin/openapi.json` bằng TestClient, mỗi endpoint 3 lần. Nếu `build()` > 300 ms thì cache theo tiến trình (ví dụ lưu trên `app.state`). Ghi số đo vào báo cáo.
8. Bổ sung test node vào `test_api_catalog.py`: mỗi ca ở mục 1–3 ném lỗi; ca đúng vẫn chạy (body object, FormData, `.download(id, {query}, 'x.pdf')`).
9. Chạy lại `cd backend && python scripts/gen_api_client.py`.

## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_api_catalog.py tests/test_owner_access.py tests/test_owner_inventory.py -q` pass.
- [ ] `python -m pyflakes backend/app/api_catalog.py backend/app/routers/api_catalog.py backend/scripts/gen_api_client.py` sạch.
- [ ] `node --check frontend/js/api_client.js` pass.
- [ ] Phân bố `access` không đổi so với AL-1: user 183, admin 111, spend:editor 89, spend:viewer 72, spend:admin 36, owner_admin 34, public 13, spend:approver 12, owner 8, session 1, other 1. Báo lại bảng.
