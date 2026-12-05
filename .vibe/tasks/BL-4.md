# BL-4: sửa Gate 2 backlog
Làm đúng các mục Accepted ở .vibe/CHALLENGES-backlog.md "Gate 2 backlog" (F1, F3, F4, F5, F6-phần chữ số).
- Được sửa: frontend/js/views/capacity.js, frontend/js/views/incidents.js, backend/app/licensing/rules.py, backend/app/spend/filetext.py, backend/app/spend/doc_bundles.py, test tương ứng (test_licensing_overrides.py, test_spend_filetext.py, test_doc_bundles.py).
- F3: test hai engine `sqlite://` liên tiếp đều được seed.
- F4: test dòng bị xoá giữa chừng không tăng `done` (nếu dựng được gọn; không thì kiểm rowcount bằng đọc code và nói rõ).
- F5: test `serials: [null, "A1"]` → ["A1"]; `[{"a":1}]` → 400 (qua hàm service, mã lỗi theo cách doc_bundles báo lỗi sẵn có).
- F6: `incidents.js` chỉ nhận `ci` khi khớp `/^\d+$/`.
Tiêu chí: `cd backend && python -m pytest tests -q -k "filetext or doc_bundle or licens"` pass; pyflakes; `npx -y -p typescript@5.6.3 tsc -p frontend/jsconfig.json` sạch. Không commit.
