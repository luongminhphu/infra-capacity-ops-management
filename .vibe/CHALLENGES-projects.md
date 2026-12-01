# Gate 1 — PLAN-projects (Fable, 01/12): BLOCK
- F1 Blocker dự án IT chưa có mô hình chi phí, trùng CapexProject → Resolved (chủ sản phẩm 01/12/2026): DAIT là lớp hồ sơ trên Capex — gắn `capex_project_id`, số tiền đọc từ Capex + hợp đồng + thanh toán (một nguồn số); chỉ nhập tay khi dự án không có Capex.
- F2 Major floor / UNIQUE / lọc kind → Accepted: floor NULL cho IT (DROP NOT NULL idempotent PostgreSQL), giữ uq_renov_floor_year; mọi truy vấn cải tạo lọc kind = 'renovation'.
- F3 Blocker chữ trích trên project_documents → Accepted: bảng `spend_file_text` cho mọi SpendFile (FK CASCADE, xoá cùng purge), nạp lùi bằng job leader.
- F4 Major trích chữ đồng bộ → Accepted: upload ghi pending; trích ở job nền, tiến trình con có timeout + RLIMIT_AS, trần trang / ký tự; docx python-docx, xlsx xlsx_io.
- F5 Major đoạn trích lọt quyền / Hỏi ICO → Accepted: /api/spend/projects/search (require_spend viewer + feature spend); Ctrl K chỉ tên + mã, không đoạn trích; Hỏi ICO / MCP không nhận đoạn trích (Q3 chốt 01/12/2026: không gửi đoạn trích).
- F6 Major tsvector / unaccent → Accepted: bản đầu LIKE trên text_norm cả hai DB (shortcut ghi rõ ngưỡng thêm GIN); đoạn trích lưu bản gốc đã cắt có dấu.
- F7 Major nhắc hạn → Accepted: bản đầu mốc vào Inbox + Lịch hạn, không email.
- F8 Major project_links trùng → Accepted: bỏ project_links; báo giá dùng FK sẵn có; hợp đồng / tờ trình / thanh toán qua capex_project_id.
- F9 Major chia PR → Accepted: 4 PR (lõi + so sánh + menu → mốc → tài liệu + CO/CQ → trích chữ + tìm kiếm).
- F10 Minor → Accepted: giữ id trang spend-renovations (đổi nhãn + PATH_ALIASES), dùng config_tags, scale đăng ký stored_text + norm_text tên chỉ số, roundup, PREFIXES DAIT, ghi quyền approver vào spend-module.md.

# Gate 2 — P-01 (Fable, 01/12): PASS WITH CONCERNS
- F1 Major thực chi dở dang thắng trong so sánh → Accepted → P-01b: actual chỉ dùng khi dự án đã đóng; còn lại awarded → estimate.
- F2 Major awarded lấy stated_subtotal → Accepted → P-01b: cùng số trang báo giá (tổng dòng × fx, trước VAT, `subtotalVnd`), đọc dòng theo lô, cờ `awardedPartial`, dùng helper fx / to_int có sẵn. (Q1: Opus chốt = số trang báo giá, để một nguồn số.)
- F3 Major một Capex nhiều DAIT đếm lặp → Accepted → P-01b: 409 khi Capex đã gắn dự án IT khác (Q2: Opus chốt chặn; nới sau nếu chủ sản phẩm cần chia).
- F4 Minor nhánh chết → Accepted → P-01b.
- F5 Minor NaN / Infinity → Accepted → P-01b.
- F6 Minor import / kiểm trùng floor không lọc kind → Accepted → P-01b. Thông báo sai trên SQLite cũ: Rejected (chỉ máy dev).
- A2 estimate gồm Capex draft, không lọc năm: chủ ý (dự án IT theo dõi toàn dự án Capex).
