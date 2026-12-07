# Challenges — Thư viện API

## C-01 [Blocker] `const api` đã có ở `api.js:137`, còn 91 lời gọi `api.<hàm phẳng>(` chưa kiểm kê
- Nguồn: Gate 1 (F1)
- Quyết định: Accepted.
  - File sinh gắn thuộc tính vào object có sẵn (`api.spend = {…}`), không khai `const` mới.
  - Thêm AL-4f (tuần tự, chạy cuối): chuyển 91 lời gọi phẳng rồi xoá khối wrapper viết tay trong `api.js`.
  - Test chặn: `api.js` không còn `apiRequest(` ngoài định nghĩa hàm lõi.

## C-02 [Blocker] Tải file: D7 mâu thuẫn D9; không suy được kiểu trả về từ `response_class`
- Nguồn: Gate 1 (F2)
- Quyết định: Accepted. Không suy kiểu trả về. Mỗi hàm sinh có:
  - lời gọi thường;
  - `.url(...)`: có `/api`, tự gắn bộ lọc owner;
  - `.download(..., opts, tên mặc định)`: đi qua `uiDownload`, giữ method và body;
  - `opts.cache` → `apiCached`.

## C-03 [Major] Smoke mở trang không bắt được sai tên, sai khoá query, mã hoá hai lần, sai thứ tự tham số
- Nguồn: Gate 1 (F3)
- Quyết định: Accepted. Thêm kiểm tra tĩnh trong pytest (Python thuần, CI không có node):
  - mọi `api.<ns>.<fn>` trong `frontend/js` phải có trong catalog;
  - không có `encodeURIComponent(` trong đối số của lời gọi `api.*.*(`;
  - khoá literal trong `query: {…}` phải thuộc tham số query của route (ngoại lệ ghi rõ, vd `ai` ở `spend_reports.py:75`).

  Ngoài ra:
  - Hàm sinh ném lỗi khi tham số path là `undefined` / `null` / object.
  - Smoke so tập `(method, path, query đã sắp)` trước và sau, thêm một lượt đăng nhập owner.

## C-04 [Major] Nghĩa của `query` với giá trị rỗng
- Nguồn: Gate 1 (F4)
- Quyết định: Accepted.
  - Bỏ `undefined` / `null`, giữ `''` (giữ ca `clusters=` của PDF).
  - `query` nhận object, `URLSearchParams` hoặc chuỗi.
  - Có test cho quy tắc này.

## C-05 [Major] Client sinh ra vẫn là bản đồ API trong file tĩnh công khai
- Nguồn: Gate 1 (F5)
- Quyết định: Accepted một phần.
  - D4 ghi rõ mục tiêu là đóng schema (kiểu, body, mô tả); đường dẫn vốn đã nằm trong JS của view.
  - File JS không chứa `summary` hay quyền.
  - Từ chối "chỉ sinh hàm cho route có view gọi": thư viện phải đủ để tính năng mới dùng ngay; lọc theo lời gọi sẽ làm generator phụ thuộc frontend, thành vòng lặp.

## C-06 [Major] Song song đụng nhau ở tên hàm và file sinh
- Nguồn: Gate 1 (F6)
- Quyết định: Accepted.
  - AL-1 chốt `GROUPS` và mọi `name=` để hết trùng; sau AL-1 tên hàm đóng băng.
  - File sinh không phụ thuộc `summary`, nên AL-2 không đụng file sinh.
  - AL-3 (baseline smoke) chạy trước AL-1.
  - Các file ngoài `views/` (`app.js`, `core.js`, `ui.js`, `import.js`, `settings_page.js`, `scope_filter.js`, `owner_scope.js`) gom vào AL-4e.
  - `api.js` chỉ sửa ở AL-4f.

## C-07 [Minor] Một lời gọi trỏ tới nhiều endpoint, hoặc URL do dữ liệu quyết định
- Nguồn: Gate 1 (F7)
- Quyết định: Accepted. Brief AL-4 có bảng mẫu chuyển chuẩn:
  - bảng tra `{pdf, xlsx}[fmt]`;
  - `qtUrl` / `rnUrl`;
  - `data-ai-url` thành tên hàm;
  - `editing ? PUT : POST`.

## C-08 [Minor] Allowlist rỗng không đạt được; regex có kẽ hở
- Nguồn: Gate 1 (F8)
- Quyết định: Accepted.
  - Chặn theo `/api[/$'"\`]` và `\bAPI_BASE\b`.
  - Allowlist khai từng mục kèm lý do: `ui.js` (định nghĩa `uiDownload`), `index.html` + `app.js` (link SSO OIDC).

## C-09 [Minor] Quyền suy được chỉ là mức tối thiểu
- Nguồn: Gate 1 (F9)
- Quyết định: Accepted.
  - Cột ghi "Quyền tối thiểu"; dependency lạ ghi "khác", không làm test fail.
  - Nhiều `require_spend` trên cùng route thì lấy vai cao nhất.
  - Hàng rào quyền vẫn là `test_owner_access.py`.

## C-10 [Minor] Nhiều file nhóm thành nhiều thẻ script
- Nguồn: Gate 1 (F10)
- Quyết định: Accepted.
  - Sinh một file `frontend/js/api_client.js`.
  - Hàm là thuộc tính object (có tên trùng từ khoá `delete` / `export`).

## Câu hỏi
- **Q1** — xung đột với nhánh khác: chỉ có nhánh `claude/optimistic-hypatia-2mn400`, và nó vừa đồng bộ với main. Đóng băng endpoint mới cho tới khi PR này merge.
- **Q2** — đặt tên hàm: dùng tên hàm Python, cùng test C-03.
- **Q3** — nhóm lấy theo tag. Tag lệch tiền tố path (`home` phủ `/api/admin/...`) được giữ: nhóm theo tính năng, không theo path.
- **Q4** — ai đang dùng `/docs`: hỏi chủ sản phẩm trước khi đóng.
- **A5** — không có EventSource / XHR / `fetch` riêng; bỏ `opts.signal` khỏi D7.

## Gate 2 — AL-1 (PASS WITH CONCERNS)
- C-11 [Major] `_apiFn` không báo lỗi khi gọi sai dạng (payload đặt vào chỗ opts, cache kèm POST, tên file đặt vào chỗ opts, thừa đối số) → Accepted → AL-1b: ném `TypeError`.
- C-12 [Minor] Tham số path là `''` thì gọi nhầm sang route danh sách → Accepted → AL-1b: chặn chuỗi rỗng.
- C-13 [Minor] Body / query không phải kiểu được hỗ trợ bị đổi thành `"{}"` / `[object Object]` → Accepted → AL-1b: `Blob` / `URLSearchParams` gửi nguyên; giá trị query là object thì ném lỗi.
- C-14 [Minor] Path có converter `{x:path}` lệch giữa Python và JS → Accepted → AL-1b: `render()` báo lỗi khi gặp.
- C-15 [Minor] `_PARAM_DEPS` so theo tên → Accepted → AL-1b: so theo đối tượng hàm.
- C-16 [Minor] `api_catalog` import từ router → Accepted → AL-1b: gắn thuộc tính lên `require_owner_admin`, bỏ import router.
- Q1 — `build(app)` chạy lại mỗi request → AL-1b: đo; cache theo tiến trình nếu > 300 ms.
- A1 — pyflakes báo fixture import trong test: chấp nhận, cùng mẫu với `test_ai_data.py`.
- A2 — tài liệu cho endpoint admin: làm ở AL-5.
- Bẫy cho AL-4: `_apiQs` giữ `''`. Nơi gọi cũ đang tự bỏ `''` (`bkJobs`, `downloadPdfReport(extra)`) thì giữ việc lọc đó ở nơi gọi.
