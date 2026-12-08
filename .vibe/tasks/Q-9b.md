# Q-9b: /simplify §6 — frontend (hành vi giữ nguyên)
## Mục tiêu
Sửa các điểm `/simplify` ở frontend của thay đổi §6. Giao diện / hành vi giữ nguyên.
## Quy tắc: CLAUDE.md 12, 13. Skill `web-layout`, `spend-module`. Hook Impeccable: lỗi thật thì sửa.
## Phạm vi
- Được sửa: `frontend/js/views/{spend,spend_capex,spend_contract,spend_proposal,spend_plan,spend_report,spend_payment,spend_docs}.js`.
- KHÔNG sửa: backend (Q-9a chạy song song), `ui.js`, `spend_quote.js`.
## Việc
1. **`spBtn(attr, label, cls = 'btn-secondary', extra)`** cạnh `spActionsHtml` trong `spend.js`; thay 4 bản `const btn = (attr, label, cls…) => ({attr, label, cls})` ở spend.js / spend_capex.js / spend_contract.js / spend_proposal.js, và `payBtn` / biến thể ở spend_payment.js / spend_docs.js nếu cùng shape (khác shape thì để nguyên).
2. **`spend_plan.js`**: dùng `s.deltaText` của server cho câu kết luận (~115) và ô KPI (~146); bỏ nhánh tự dựng câu (D1: server luôn trả `deltaText`). Giữ `esc()`.
3. **`spend_capex.js`**: bấm tab trạng thái (`data-cpx-view`) không gọi lại API — lưu bộ lọc, lọc `cpxState.all` rồi vẽ lại. Nếu được, tính `list` từ `all` thay vì lưu song song (không bắt buộc).
4. **`spend.js`**: chuyển `spSearchHandler` + comment của nó lên trên comment "The search row of every list…" để comment nằm đúng `spSearchRow`. `spPickToggle`: một `Map(code → item)` cho cả kiểm và vòng Shift; một `spPickEntry(it)` dùng chung với `spPickSync`.
5. **`spend_report.js`**: server (Q-9a) sẽ thêm `scheduled` / `paid` vào mỗi dòng `r.byYear` khi `r.execution.itemScope` (không có khi lọc). `srYearsHtml` đọc `y.scheduled` / `y.paid` khi có, bỏ tham số `paidByYear` và phần tự suy `itemScope` từ bộ lọc (dùng `r.execution.itemScope`; thiếu khoá = coi như lọc hẹp). Câu ghi chú "Đang lọc…" hiện khi `itemScope === false`.
## Tiêu chí
- [ ] `node --check` mọi file đã sửa.
- [ ] `cd backend && python -m pytest -q -k "frontend or api_usage or report_center"` pass.
- [ ] Demo (cổng 8899, `run_demo.sh`, mật khẩu không in): Playwright mở Opex (Chọn nhiều + Shift), Capex (đổi tab: không có request `/api/spend/capex` mới), Kế hoạch năm sau, Báo cáo chi phí → không `pageerror`; `ui_audit.js` các trang đó 1440 + 390 px = 0. Phần byYear chỉ đúng sau khi Q-9a xong — nếu backend chưa có field thì kiểm bằng `node` / đọc code và ghi rõ. Tắt demo khi xong.
## Bẫy: không git stash / checkout / commit; không in env / secret.
