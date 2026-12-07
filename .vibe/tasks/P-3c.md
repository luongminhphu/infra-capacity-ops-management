# P-3c: Sửa Gate 2 của P-3a (đầu khung 3 trạng thái)
## Mục tiêu
Đầu khung Tài chính không bao giờ nói sai việc còn lại, nút chính nói đúng việc nó làm, mẫu 3 trạng thái nằm ở một helper.
## Bối cảnh cần biết
- Commit P-3a: `1ea1010` (đọc `git show 1ea1010` trước).
- `.vibe/CHALLENGES.md` mục "Gate 2 P-3a": F1–F6, A1, A2 (quyết định đã chốt, làm đúng như ghi).
- Quy tắc CLAUDE.md 5, 7 (escape), 12. Skill `spend-module`, `web-layout`.
- Không thêm liên kết / nút cho Giải pháp & báo giá.
## Phạm vi
- Được sửa: `frontend/js/views/spend.js`, `spend_capex.js`, `spend_contract.js`, `spend_payment.js`, `spend_proposal.js`, `spend_docs.js`, `docs/huong-dan-chi-tiet.md`.
- KHÔNG sửa: `ui.js`, `app.js`, `routes.js` (task khác đang sửa), backend.
## Yêu cầu chi tiết
1. F3: một helper ở `spend.js` (vd `spHead({next, role, canAct, doneLabel, open})`) trả `{primary label | state}`; dùng `spNextLabel` cho tiền tố "Bước tiếp: ". Thay 5 chỗ: `spStateText` (spend.js, spend_capex.js), `ctOpenDetail` state, `payStateText`, `ppOpenDetail` state, `spend_docs.js` state. `PP_STEPS` / `PAY_STEP` / `DB_STEPS` chỉ giữ dữ liệu. Vai trò không có trong `SP_ROLE` → "Chờ người có quyền: …" (A2).
2. F2: helper không ghi "Đã xong —" khi: `wf.terminal` (chỉ in `wf.label`), có `wf.note`, hoặc có bước `state === 'warn'` (khi đó state = note hoặc "Còn việc cần kiểm: <nhãn bước warn>"). Opex `planned` (gồm sinh từ Capex): approver thấy nút chính "Bước tiếp: Xác nhận" (gọi đúng handler `spConfirm` hiện có); người khác thấy "Chờ người duyệt: Xác nhận". Capex còn lệnh theo `status` (vd `approved` → "Bắt đầu triển khai") xử lý cùng cách.
3. F1: `PP_STEPS.gen` nhãn theo `ppState.ai.enabled`: bật → "Soạn bằng AI", tắt → "Soạn file (chỉ dữ liệu)". Hàng phụ không còn nút trùng nhãn nút chính, và vẫn còn lối soạn chỉ dữ liệu khi AI bật.
4. F4: nút `split`, `retry` và "Tách" / "Tách lại" phụ ở `spend_docs.js` có `data-validate`.
5. F5: `payItemHtml` (không phải pane): nút đợt `pending` nhãn trần ("Nộp hồ sơ") + `btn-secondary`, không tag "Chờ …" / "Đã xong …" theo từng đợt; tiền tố "Bước tiếp:" chỉ ở đầu khung.
6. F6: `docs/huong-dan-chi-tiet.md` ~dòng 2540: nhãn đúng giao diện mới (Bước tiếp: …, Chờ <vai trò>: …, nhánh hồ sơ lỗi "Phân tích lại bằng AI"); sửa câu "chia tay" sai trong ghi chú hồ sơ lỗi nếu có ở `spend_docs.js`.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `node --check` mọi JS sửa; `cd backend && python -m pytest tests/test_frontend_api_usage.py tests/test_report_center.py -q` pass
- [ ] `grep -c "Đã xong —" frontend/js/views/*.js` chỉ còn trong helper
- [ ] Demo (`.claude/skills/web-layout/scripts/run_demo.sh <cổng>`, seed `seed_spend.py --url`; mật khẩu đọc từ file `$S/demo_pass` trong script, KHÔNG in ra) + Playwright: Opex `planned` (admin = approver) có nút chính "Bước tiếp: Xác nhận"; Opex đã ngừng không có "Đã xong"; tờ trình nháp khi AI tắt nút chính "Bước tiếp: Soạn file (chỉ dữ liệu)"; khung HĐ chỉ một nút "Bước tiếp:"
- [ ] `ui_audit.js` 1440 + 390 trên khung Opex / HĐ / Hồ sơ: tag "Chờ …" dài không bị cắt, không đẩy cuộn ngang (A1)
## Ghi chú / bẫy đã biết
- Tag `state` đi qua `uiTag` (đã escape); giữ escape cho mọi nhãn từ dữ liệu.
- Hook Impeccable chạy sau mỗi lần sửa file giao diện: lỗi thật thì sửa.
