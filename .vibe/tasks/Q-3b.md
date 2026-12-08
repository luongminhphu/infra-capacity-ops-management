# Q-3b: Gộp helper giao diện Tài chính (sửa đúng tầng, hành vi giữ nguyên)
## Mục tiêu
Bốn đoạn đang chép lặp ở từng trang Tài chính về một chỗ trong `spend.js`; hành vi người dùng không đổi.
## Bối cảnh cần biết
- PLAN.md §6 F3-5 (nguồn: /simplify PR #302). Quy tắc CLAUDE.md 12 (sửa đúng gốc ở tầng dùng chung), 13. Hook Impeccable bật.
## Phạm vi
- Được sửa: `frontend/js/views/spend.js`, `spend_capex.js`, `spend_contract.js`, `spend_payment.js`, `payments.js`, `spend_docs.js`, `spend_proposal.js`, `spend_renovation.js`.
- KHÔNG sửa: `ui.js`, `spend_report.js`, `spend_import.js` (task khác), `spend_quote.js` (cấm), backend.
## Yêu cầu chi tiết
1. `spMsg` thử `uiFieldError` trước: hiện các nơi viết `if (!uiFieldError(form, err)) spMsg(...)` (`spend.js` ~951, ~983; `spend_capex.js` ~368; `spend_contract.js` ~161, ~357; `spend_payment.js` ~171 — grep lại số dòng). Cho `spMsg` nhận thêm `form` (theo chữ ký options hiện có của `spMsg` — đọc trước) và tự gọi `uiFieldError`; bỏ các nhánh lặp.
2. Một handler tìm cho `.sp-search-row` (`spSearchRow` ở `spend.js` ~53): debounce 250 ms, đặt state, render lại, trả focus + đưa caret về cuối — hiện chép ở `payments.js` (~131), `spend_docs.js` (~85), `spend_capex.js` (~97), `spend_contract.js` (~116), `spend.js` (~431), có thể `spend_proposal.js` / `spend_renovation.js`. Tạo `spSearchBind(mount, id, onSearch)` (hoặc tương đương) xử lý debounce + giữ focus; mỗi trang chỉ truyền callback. Giữ đúng hành vi từng trang (payments: lọc lại dữ liệu đã tải, không gọi API — `renderPaymentsPage(true, true)`).
3. `spActionsHtml` (~499) nhận object `{attr, label, cls}` thay vì parse lại HTML bằng regex; cập nhật mọi nơi gọi (grep `spActionsHtml(`), output HTML giữ như cũ.
4. `spOverHtml` gộp `spOverSchedule` (~154): `spOverHtml(x)` tự kiểm và trả `''` khi không vượt; bỏ `spOverSchedule`, nơi gọi (`payments.js` ~50, ~104; `spend_contract.js` ~46; `spend_payment.js` ~130) không tính hai lần.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `node --check` mọi JS sửa; `cd backend && python -m pytest -q -k "frontend or spend or api_usage"` pass
- [ ] grep: không còn `spOverSchedule`, không còn regex parse trong `spActionsHtml`, không còn `if (!uiFieldError(` trong views Tài chính
- [ ] Playwright (demo cổng riêng, seed `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/seed8850.js` đổi cổng; mật khẩu đọc trong script, không in): gõ tìm ở Opex / Capex / Hợp đồng / Đợt / Hồ sơ → lọc đúng, focus còn ở ô; lỗi máy chủ (vd tạo Opex thiếu trường bắt buộc qua bỏ `required` trong DOM) hiện ở đúng ô; `ui_audit.js` các trang Tài chính 1440 + 390 sạch. Tắt demo khi xong.
## Ghi chú
- Coder khác sửa song song file ngoài phạm vi; không git stash / checkout. Không commit. Không in biến môi trường / bí mật.
