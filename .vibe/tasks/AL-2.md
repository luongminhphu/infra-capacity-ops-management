# AL-2 (a1 / a2 / b / c1 / c2): Mô tả tiếng Việt `summary=` cho route

## Mục tiêu
Mọi decorator route trong các file router của nhóm được giao có thêm `summary="..."`: tiếng Việt có dấu, không quá 80 ký tự. Mục đích là trang Thư viện API mô tả được từng endpoint.

## Bối cảnh cần biết
- PLAN: `.vibe/PLAN-api-library.md` (D5). CHALLENGES: `.vibe/CHALLENGES-api-library.md` (C-05: `summary` không được đi vào `frontend/js/api_client.js`).
- Quy tắc CLAUDE.md số 5: chữ hiển thị viết tiếng Việt có dấu, văn phong ngắn.
- `summary` chỉ là metadata của FastAPI, không đổi hành vi.

## Nhóm file (mỗi agent chỉ làm nhóm của mình)
| Nhóm | File trong `backend/app/routers/` (+ `main.py` nếu ghi) |
|---|---|
| a1 | `spend.py`, `spend_admin.py`, `spend_capex.py`, `spend_contracts.py`, `spend_docs.py`, `spend_import.py`, `spend_payments.py` |
| a2 | `spend_plans.py`, `spend_proposals.py`, `spend_quotes.py`, `spend_renovations.py`, `spend_reports.py`, `bom.py` |
| b | `owners.py`, `owner_portal.py`, `owner_rules.py`, `reviews.py`, `itsm.py`, `users_admin.py`, `auth.py`, `admin.py`, `ai_admin.py`, `ai_data.py`, `api_catalog.py`, `appconfig.py`, `settings.py`, `sources.py`, `retention.py`, `backend/app/main.py` (chỉ các route `/api`) |
| c1 | `backup.py`, `baseline.py`, `cmdb.py`, `contention.py`, `correlation.py`, `dashboard.py`, `data.py`, `dc_assets.py`, `dr.py`, `endpoint.py`, `entities.py`, `hardware.py`, `health_score.py`, `home.py` |
| c2 | `compliance.py`, `evidence.py`, `export.py`, `exports.py`, `imports.py`, `incidents.py`, `infra.py`, `licensing.py`, `lifecycle.py`, `monthly_report.py`, `outage.py`, `report_archive.py`, `reports.py`, `showback.py`, `sizing.py`, `sizing_scenarios.py`, `sla.py`, `solution.py`, `vcenters.py` |

## Phạm vi
- Được sửa: chỉ dòng decorator `@router.get/post/put/patch/delete/api_route(...)` (và `@app.*` trong `main.py` với nhóm b) của các file trong nhóm, để **thêm** `summary=`.
- KHÔNG được sửa: thân hàm, đường dẫn, `name=`, tag, dependency, import, file ngoài nhóm, `frontend/js/api_client.js`, `backend/app/api_catalog.py`.

## Yêu cầu chi tiết
1. Đọc thân hàm để viết đúng việc endpoint làm. Không đoán theo tên hàm.
2. Văn phong:
   - Bắt đầu bằng động từ hoặc danh từ chỉ kết quả: "Danh sách Opex theo năm tài chính", "Tạo hợp đồng từ báo giá đã chốt", "Tải PDF báo cáo sức khoẻ hạ tầng".
   - Không lặp method / đường dẫn, không viết "API để …".
   - Endpoint trả file ghi rõ "Tải PDF …" / "Tải Excel …".
   - Endpoint admin không cần ghi "(admin)": quyền đã suy tự động.
3. Tối đa 80 ký tự. Không xuống dòng, không dùng dấu `"` bên trong.
4. Decorator đã có `summary=` thì giữ nguyên.
5. Decorator dài thì xuống dòng theo kiểu đang có trong file.

## Tiêu chí hoàn thành
- [ ] Mọi route `/api` thuộc file trong nhóm có `summary` không rỗng, ≤ 80 ký tự. Kiểm bằng lệnh (đổi `FILES` theo nhóm):
  ```bash
  cd backend && DATABASE_URL=sqlite:///$(mktemp -u).db JWT_SECRET=x SECRETS_KEY=$(python -c 'import secrets;print(secrets.token_hex(32))') python - <<'EOF'
  import inspect
  from app.main import app
  FILES = {...}  # basename các file của nhóm
  from fastapi.routing import APIRoute
  bad = [(r.path, sorted(r.methods)) for r in app.routes if isinstance(r, APIRoute) and r.path.startswith('/api')
         and inspect.getsourcefile(r.endpoint).rsplit('/', 1)[-1] in FILES and not (r.summary and len(r.summary) <= 80)]
  print(len(bad), bad[:20])
  EOF
  ```
  Kết quả phải là `0 []`. Nếu env thiếu biến thì xem `backend/scripts/gen_api_client.py` để biết cách nó đặt env tạm.
- [ ] `python -m pyflakes` các file đã sửa: sạch.
- [ ] `cd backend && python -m pytest tests/test_api_catalog.py -q` pass. Test so client sinh phải vẫn khớp, vì `summary` không vào file sinh.
- [ ] `git diff --stat` chỉ có file trong nhóm; `git diff` chỉ thêm `summary=`.

## Ghi chú / bẫy đã biết
- Bốn agent khác chạy song song trên các nhóm khác. Không đụng file ngoài nhóm, không chạy lệnh format cả thư mục.
- Không chạy full pytest: Opus sẽ chạy sau khi gộp.
