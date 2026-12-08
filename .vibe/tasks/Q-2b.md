# Q-2b: Lời văn + một dạng dòng bước trong danh sách Tài chính
## Mục tiêu
Danh sách Capex, Opex, Hợp đồng, Đợt thanh toán hiện dòng bước cùng một dạng; sửa 3 câu mà critique vòng 2 nêu.
## Bối cảnh cần biết
- Critique vòng 2 (`.impeccable/critique/2026-12-07T20-59-12Z__frontend-js-views-spend-js.md`). Hiện có 3 dạng: Capex / Opex `spStepLine` → "Bước 4/9 · <nhãn>" (`spend.js:152`, dùng ở `spend.js:363`, `spend_capex.js:55`); Hợp đồng "Bước tiếp: <nhãn>" (`spend_contract.js:45`); Đợt "… · Chưa đến bước thanh toán · <nextStep>" (`payments.js:49`).
- Quyết định PR2 (HISTORY D2 của PR3): nút chính giữ "Bước tiếp: …". Dòng trong danh sách là thông tin, không phải nút.
- Quy tắc CLAUDE.md 5 (tiếng Việt ngắn, nêu thẳng), 12; skill `web-layout`. Hook Impeccable bật.
## Phạm vi
- Được sửa: `frontend/js/views/spend.js` (chỉ `spStepLine` và chỗ gọi), `spend_contract.js`, `payments.js`, `spend_docs.js`, `spend_capex.js` (chỉ chỗ gọi `spStepLine`), `frontend/css/modules.css` (cuối file nếu cần).
- KHÔNG sửa: `spend_report.js`, `ui.js` (task Q-2a), backend.
## Yêu cầu chi tiết
1. Một dạng dòng bước cho danh sách: `spStepLine` là nguồn duy nhất, dạng "Bước i/n · <nhãn>" khi có chỉ số, còn lại "<nhãn>" (hoàn tất → "Hoàn tất"). Hợp đồng dùng `spStepLine` (nếu API hợp đồng không có index/total thì hiển thị "<nhãn>" không có tiền tố "Bước tiếp:"); Đợt: thay "Chưa đến bước thanh toán · <nextStep>" bằng một mẩu "Chờ hợp đồng: <nextStep>" (hoặc dạng thống nhất tương đương, ngắn) — giữ nghĩa: hợp đồng chưa ký nên chưa cần đủ hồ sơ. Cập nhật tip ở `payments.js:62` cho khớp chữ mới.
2. Đợt: dòng không lặp "Chưa có hạn" 3 lần (nhóm đã tên "Chưa có hạn" thì dòng không cần nói lại; kiểm nơi lặp thật trên demo).
3. Ô KPI "Thiếu hồ sơ bắt buộc" (`payments.js:62`): phụ đề nói rõ phạm vi (vd "Đợt đã đến bước thanh toán") thay cho "Chưa nộp được hồ sơ" đặt dưới số 0.
4. Hồ sơ chứng từ khi AI tắt (`spend_docs.js:68`): thay "tự chia" bằng câu nói rõ người dùng tự chia bằng cách bấm vạch giữa hai trang (cùng cách diễn đạt ở dòng 279).
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `node --check` các JS sửa; `cd backend && python -m pytest -q -k "frontend or spend or api_usage"` pass (test nào kiểm chuỗi cũ thì cập nhật cho chữ mới)
- [ ] grep: không còn "Chưa đến bước thanh toán" trong frontend (trừ khi giữ có lý do)
- [ ] `ui_audit.js` các trang `budget/opex, budget/capex, contracts, contracts/payments, docbundles` 1440 + 390 sạch (demo cổng riêng, tắt khi xong; mật khẩu đọc trong script)
## Ghi chú
- Coder khác sửa song song file ngoài phạm vi; không git stash / checkout. Không commit. Không in biến môi trường / bí mật.
