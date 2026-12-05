# BL-1: tồn đọng backend (mục 1, 2, 4, 6, 9 của .vibe/PLAN-backlog.md)
Đọc ràng buộc bắt buộc trong .vibe/CHALLENGES-backlog.md (F4, F5, F6, F8, F9) — làm đúng các hướng đã Accepted.
## Phạm vi
- Được sửa: backend/app/shared/pdf_sandbox.py, backend/app/spend/filetext.py, backend/app/spend/doc_bundles.py, backend/app/routers/spend_renovations.py (chỉ để dùng chung khử trùng serial nếu gọn), backend/app/licensing/rules.py, backend/app/owners/service.py, backend/app/mcp_server.py, test trong backend/tests/.
- KHÔNG sửa: licensing/assess.py, summary.py (mục 5 hoãn), events/, routers/incidents.py, frontend (task khác đang sửa).
## Yêu cầu
1. pdf_sandbox: thông báo lỗi của đường `extract_text` (docx / xlsx / pdf) dùng chữ trung tính "file" (vd "Không đọc được file (file hỏng hoặc quá nặng)."); đường PDF thuần (đếm trang / tách / ảnh) giữ chữ "PDF". Grep test / frontend so chuỗi cũ (F9).
2. filetext retry theo F5.
4. Serial Hồ sơ chứng từ theo F8.
6. `seed_rule_sets` theo F6 (cờ module; test vẫn chạy với DB mới mỗi test — nếu cờ module làm test DB mới thiếu rule thì gắn cờ theo engine / bind URL, nói rõ cách chọn).
9. `_like` theo F4 + test.
## Tiêu chí
- [ ] `cd backend && python -m pytest tests -q -k "filetext or doc_bundle or owner or licens or mcp or sandbox"` pass; pyflakes các file sửa.
- Không commit.
