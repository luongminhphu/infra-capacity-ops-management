# AL-4 (a1 / a2 / b / c1 / c2 / e): Chuyển frontend sang Thư viện API

## Mục tiêu
Trong các file của nhóm được giao, mọi lời gọi API đi qua thư viện sinh tự động `api.<nhóm>.<hàm>(…)`, `.url(…)` hoặc `.download(…)`. Hành vi không đổi.

## Bối cảnh bắt buộc đọc
- `.vibe/PLAN-api-library.md` (D7, D9, D11) và `.vibe/CHALLENGES-api-library.md` (C-02, C-03, C-04, C-07, C-11..C-13, và bẫy cho AL-4 ở cuối file).
- `frontend/js/api_client.js`: thư viện. Đầu file có helper và cách dùng. Mỗi dòng ghi method, path template (không có `/api`) và tên tham số path, ví dụ:
  `'readDocumentAi': _apiFn('POST', '/spend/contracts/{code}/payments/{payment_id}/documents/{doc_id}/ai-read', ['code', 'payment_id', 'doc_id'], …)`
  Tìm hàm theo path: `grep -n "'/spend/opex/{code}'" frontend/js/api_client.js`, rồi chọn đúng dòng có **method** khớp.
- `frontend/js/api.js`: `apiRequest`, `apiQuery`, `apiCached`, và khối wrapper phẳng `const api = {…}` (dòng 137 trở đi). **Chỉ đọc**, không sửa. Gặp lời gọi phẳng `api.bkSummary(…)` thì đọc wrapper để biết nó gọi path nào, query nào, rồi gọi thẳng hàm thư viện tương ứng.
- Quy tắc CLAUDE.md: 9 (IP cạnh tên VM — không đụng), 12 (gọn, không chép). Escape giữ nguyên: `esc()` mọi URL đưa vào HTML.

## Chữ ký thư viện (tóm tắt)
- `api.ns.fn(...pathParams, opts)`
  - `opts = {query, body, headers, cache}`, chỉ các khoá này. Sai dạng thì ném `TypeError`.
  - Tham số path: thư viện tự `encodeURIComponent`; `undefined`, `null`, `''` hoặc object thì ném lỗi.
  - `query`: object, `URLSearchParams` hoặc chuỗi.
    - Object: `undefined` / `null` bị bỏ, `''` được giữ, mảng thì lặp khoá.
    - Giá trị là object (không phải mảng) thì ném lỗi.
  - `body`: object hoặc mảng → JSON. `FormData`, `Blob`, `URLSearchParams`, chuỗi → gửi nguyên.
  - `cache: true` (hoặc object tuỳ chọn của `apiCached`): chỉ dùng cho GET.
- `api.ns.fn.url(...pathParams, query)`: chuỗi `/api/…`, đã gắn bộ lọc owner. Dùng cho `<a href>`, `<img src>`, `window.open`.
- `api.ns.fn.download(...pathParams, opts, fallbackName)`: tải file qua `uiDownload`, giữ method và body.

## Mẫu chuyển chuẩn (C-07). Mọi nhóm làm giống nhau
| Cũ | Mới |
|---|---|
| ``apiRequest(`/spend/opex/${encodeURIComponent(code)}`)`` | `api.spend.getOpex(code)`, bỏ `encodeURIComponent` |
| ``apiRequest(`/x?year=${y}&q=${encodeURIComponent(q)}`)`` | `api.ns.fn({query: {year: y, q}})` |
| `` `/x?${apiQuery(params)}` `` hoặc helper dựng sẵn chuỗi query (`xcQuery()`, `dl.dataset.q`, `rptScopeQuery()`) | `{query: chuỗi/URLSearchParams đó}`. Không tách lại thành object |
| `{method: 'POST', body: JSON.stringify(p)}` | `api.ns.create({body: p})`. Bỏ header JSON tự đặt |
| `{method: 'POST', body: formData}` | `{body: formData}` |
| `apiCached('/x')` | `api.ns.fn({cache: true})` |
| `uiDownload('/api/x?…', {method, body}, 'name.pdf')` | `api.ns.fn.download({query, body}, 'name.pdf')` |
| `` href="/api/x/${id}" `` / `` `${API_BASE}/x` `` | `` href="${esc(api.ns.fn.url(id))}" `` |
| `editing ? PUT : POST` | `editing ? api.ns.update(id, {body: p}) : api.ns.create({body: p})` |
| Một chỗ gọi nhiều endpoint theo dữ liệu (`report.${fmt}`, `rptGet(path)`, `qtUrl(...)`, `rnUrl(...)`) | Bảng tra hàm, ví dụ `({pdf: api.x.reportPdf, xlsx: api.x.reportXlsx})[fmt]`. Xoá helper dựng URL khi hết người dùng |
| Nút AI `data-ai-url="…/ai-read"` (`spend_payment.js`, nhóm a2) | Phát `data-ai-args='${esc(JSON.stringify([code, p.id, x.id]))}'` thay cho `data-ai-url` |
| `aiInvoiceRead` đọc `btn.dataset.aiUrl` (`ai_assist.js`, nhóm b) | `api.spendPayments.readDocumentAi(...JSON.parse(btn.dataset.aiArgs))` |

## Bẫy đã biết
- `''` trong query: nơi gọi cũ tự bỏ `''` (ví dụ `bkJobs`, `downloadPdfReport(extra)`) thì vẫn lọc ở nơi gọi. Nơi gọi cũ gửi `clusters=` rỗng có chủ ý thì giữ `''`.
- Query có giá trị có thể là `undefined`: cũ gửi chuỗi `"undefined"`, mới bỏ đi. Chấp nhận (sửa lỗi ngầm). Ghi vào báo cáo nếu thấy.
- Path thư viện **không** có `/api`. `.url` trả có `/api`.
- Không gọi `.url()` rồi đưa vào `apiRequest`.
- Tham số path có thể rỗng (id từ `dataset`): kiểm trước khi gọi nếu code cũ cho phép rỗng, để không ném lỗi bất ngờ.
- Kiểu trả về giữ nguyên: thư viện trả đúng thứ `apiRequest` trả.
- Không đổi thông báo lỗi, `try/catch`, thứ tự gọi, `await`.
- File nạp bằng `uiRequire` (Chi phí, BOM) vẫn dùng được `api.*`, vì thư viện nạp trước mọi view.

## Nhóm file (mỗi agent chỉ sửa file của nhóm mình trong `frontend/js/`)
| Nhóm | File |
|---|---|
| a1 | `views/spend_quote.js`, `views/spend_renovation.js`, `views/spend_docs.js`, `views/spend_proposal.js`, `views/bom.js` |
| a2 | `views/spend_payment.js`, `views/spend.js`, `views/spend_admin.js`, `views/spend_plan.js`, `views/spend_contract.js`, `views/spend_capex.js`, `views/spend_report.js`, `views/spend_import.js`, `views/payments.js` |
| b | `views/owners.js`, `views/passkey.js`, `views/itsm.js`, `views/admin.js`, `views/sources.js`, `views/owner_portal.js`, `views/ai_data.js`, `views/ai_assist.js`, `views/ai.js`, `views/retention.js`, `views/archive.js` |
| c1 | `views/licensing*.js`, `views/solution.js`, `views/sizing*.js`, `views/planning.js`, `views/reports.js`, `views/home.js`, `views/history.js`, `views/executive.js`, `views/capacity.js`, `views/whatif.js` |
| c2 | `views/infra.js`, `views/backup*.js`, `views/incidents.js`, `views/lifecycle.js`, `views/entity.js`, `views/xcheck.js`, `views/sla.js`, `views/showback.js`, `views/outage.js`, `views/dc_assets.js`, `views/endpoint.js`, `views/dr.js`, `views/config_audit.js`, `views/health_score.js`, `views/hardware.js`, `views/contention.js` |
| e | mọi `js/*.js` không thuộc `views/` trừ `api.js`, `api_client.js`, `owner_scope.js` (gồm `app.js`, `ui.js`, `core.js`, `import.js`, `settings_page.js`, `scope_filter.js`, `routes.js` …), cùng `frontend/index.html` và các view còn lại chưa có trong nhóm nào (liệt kê trong báo cáo) |

KHÔNG sửa: `js/api.js`, `js/api_client.js`, `js/owner_scope.js`, backend, file của nhóm khác.

## Tiêu chí hoàn thành
- [ ] `cd backend && python scripts/check_api_usage.py <các file của nhóm>` in `OK`. Nhóm e: những dòng còn lại phải nằm trong `ALLOWED_LINES` của script. Nếu cần thêm ngoại lệ, **không sửa script**: ghi vào báo cáo kèm lý do.
- [ ] `node --check` từng file đã sửa: pass.
- [ ] `git diff --stat` chỉ có file của nhóm.
- [ ] Báo cáo gồm:
  - số lời gọi đã chuyển;
  - các chỗ đổi nghĩa (dù nhỏ), ví dụ `undefined` không còn được gửi;
  - các helper dựng URL đã xoá;
  - chỗ nào không chắc chọn đúng hàm (path / method).

## Ghi chú
- Các agent khác chạy song song trên nhóm khác. Không chạy lệnh sửa hàng loạt ngoài file của nhóm.
- Opus sẽ chạy smoke Playwright so với baseline và full pytest sau khi gộp.
- Hook Impeccable có thể báo lỗi sau khi sửa file giao diện. Chỉ sửa nếu lỗi do chính thay đổi của mình.
