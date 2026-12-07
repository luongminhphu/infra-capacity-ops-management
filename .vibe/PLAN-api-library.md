# Mục tiêu
Một thư viện API chuẩn cho ICO, gồm hai tầng:
- **Backend:** danh mục endpoint có khai báo đủ (nhóm tính năng, mô tả tiếng Việt, quyền, đầu vào / đầu ra), cùng trang tra
  cứu cho admin.
- **Frontend:** mô-đun `frontend/js/api/` gom mọi lời gọi theo tính năng. View không tự viết đường dẫn `/api/...`.

Quy tắc mới trong CLAUDE.md: tính năng mới phải thêm API của mình vào thư viện, và có test chặn.

# Quyết định của chủ sản phẩm (07/12/2026)
- D1: Làm cả hai tầng (backend + frontend).
- D2: PR riêng, làm **sau** khi PR Wizard ngân sách (`PLAN-budget-wizard.md`) đã merge.
- D3: Chuyển **toàn bộ** code hiện có trong cùng PR. Khoảng 529 endpoint / 63 router, 487 lời gọi `apiRequest` trong 50 file
  JS. Test chặn mọi chỗ còn nằm ngoài chuẩn.

# Việc cần làm khi bắt đầu (Bước 0 của cowork)
- Khảo sát:
  - `frontend/js/api.js`: `apiRequest`, `apiQuery`, `uiDownload`;
  - các wrapper sẵn có theo trang;
  - `backend/app/main.py`: `FastAPI(...)` đang để `/docs` mặc định;
  - cách đặt tag / prefix của router;
  - `exports.py` (registry file xuất, có thể là mẫu tốt);
  - `test_owner_access.py::test_every_api_route_requires_full_scope_unless_allowlisted` (mẫu test quét mọi route).
- Câu hỏi cần trả lời trong PLAN:
  - Có bật `/docs` / `/openapi.json` cho admin không? Cần che, vì hiện có thể đang công khai; kiểm tra.
  - Frontend không có build step: thư viện là file JS thường, nạp theo thứ tự trong `index.html` như các file khác, hay nạp
    theo trang qua `uiRequire`?
  - Có sinh tự động client JS từ OpenAPI không? Không có build step, nên sinh bằng script và commit kết quả, có test so khớp.
- Gate 1 bắt buộc (thay đổi kiến trúc).
