# P-3a: Một mẫu đầu khung chi tiết Tài chính
## Mục tiêu
Mọi khung chi tiết Tài chính (Opex, Capex, Hợp đồng, Đợt thanh toán, Tờ trình, Hồ sơ chứng từ) mở đầu cùng một mẫu: đúng một nút chính "Bước tiếp: …" khi người xem làm được; "Chờ <vai trò>: <việc>" khi việc kế cần vai trò khác; "Đã xong — <trạng thái>" khi không còn việc. Kiểm form không còn phụ thuộc class màu nút.
## Bối cảnh
- PLAN.md: bảng "Mức 4" dòng H4 / H1; CHALLENGES Gate 1 PR3 F5, A3.
- Critique `.impeccable/critique/2026-12-07T16-50-42Z__frontend-js-views-spend-js.md` priority 3: Tờ trình nháp và Hồ sơ "Đã tách" không có nút chính, "Lưu" đứng đầu; HĐ dùng "Nộp hồ sơ đợt 2" không tiền tố.
- Quy tắc CLAUDE.md 5, 6, 12, 13. Skill `spend-module`, `web-layout`. Hook Impeccable bật.
## Phạm vi
- Được sửa: `frontend/js/views/spend.js` (`spOnce`, `spNext`, `spActionsHtml`), `spend_capex.js`, `spend_contract.js`, `spend_payment.js`, `spend_proposal.js`, `spend_docs.js`, `frontend/css/modules.css` (cuối file nếu cần).
- KHÔNG sửa: `spend_quote.js`, backend, `routes.js`, `app.js`, `spend_plan.js` (P-2 đang sửa song song); `ui.js` chỉ khi thật cần 1–2 dòng.
## Yêu cầu
1. `spOnce`: chạy `uiFormValid` + `uiDatesValid` cho nút có `data-validate` (không dựa `btn-primary`). Gắn `data-validate` cho mọi nút lưu form hiện có (Lưu Opex / Capex / HĐ / Đợt / Tờ trình / Hồ sơ, Ghi nhận đã trả…). Nút bước tiếp không có form thì không gắn → không bị chặn bởi ô sai của form khác trong cùng khung.
2. Một helper dùng chung (mở rộng `spNext` / `spActionsHtml`) cho 3 dạng: nút chính "Bước tiếp: <việc>"; dòng "Chờ <vai trò>: <việc>" (tag trung tính, không nút); dòng "Đã xong — <trạng thái>". Opex / Capex / HĐ lấy từ `wf.next` (backend workflow) — khi người xem thiếu quyền thì hiện "Chờ <vai trò>", không phải "đã xong".
3. Tờ trình, Hồ sơ chứng từ, Đợt thanh toán: bước kế theo trạng thái của chính hồ sơ, một bảng hằng số mỗi loại (vd Tờ trình: nháp → "Soạn file"; đã trình → "Chờ duyệt"; đã duyệt → bước kế sẵn có; Hồ sơ: đã tách → "Gắn vào đợt"; Đợt: theo các bước sẵn có trong `spend_payment.js`). Không suy chuỗi workflow ở JS.
4. Nhãn nút chính cùng dạng "Bước tiếp: <động từ> <đối tượng>" ở mọi khung (cả `ctNext`). "Lưu" là nút phụ khi khung có nút bước tiếp; khi khung chỉ có form sửa thì "Lưu" là nút chính (vẫn `data-validate`).
5. `uiMoreMenu`: chỉ truyền nhãn cố định (label không escape).
## Tiêu chí hoàn thành
- [ ] `node --check` các JS sửa; `cd backend && python -m pytest tests -q -k "frontend or spend or report_center or api_catalog"` pass
- [ ] Demo (`.claude/skills/web-layout/scripts/run_demo.sh <port ≠ 8000, vd 8821>` + `seed_spend.py --url`, `ICO_PASS` đọc từ file `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/demo_pass`, không in): ở 1440 mở một hồ sơ mỗi loại (6 loại) — đầu khung có đúng một trong 3 dạng; Tờ trình nháp có "Bước tiếp: …"; khoản cần vai trò cao hơn hiện "Chờ …" (kiểm bằng user quyền thấp nếu tạo được, không thì bằng đọc code + nêu rõ). Ngày sai trong form Đợt / Hồ sơ vẫn bị chặn khi bấm Lưu.
- [ ] `ui_audit.js` web-layout 1440 + 390 trên Opex / HĐ / Tờ trình không lỗi mới. Dừng demo.
