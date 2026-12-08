# Q-3c: Menu ⋯ của Kế hoạch năm sau, J / K không ghi "Gần đây", một nơi đọc recentSpend
## Mục tiêu
Ba chỗ nhỏ còn lệch: `spend_plan.js` dùng `<details class="bp-menu">` riêng thay cho menu ⋯ chung; duyệt danh sách bằng J / K ghi mọi mục lướt qua vào "Gần đây" của Ctrl K; pref `recentSpend` được đọc / parse ở hai nơi với trần 8 chép lặp.
## Bối cảnh cần biết
- `uiMoreMenu` (ui.js) là menu ⋯ chung (đọc chữ ký); `spActionsHtml` (spend.js) đã dùng nó.
- `spRecent(type, code, title)` ở `spend.js:12` (ghi), gọi khi mở chi tiết ở `spend.js:736`, `spend_capex.js:138`, `spend_contract.js:163`, `spend_docs.js:241`, `spend_proposal.js:188`, `spend_workspace.js:89`, `payments.js:101`. J / K dùng `uiListSelect` (ui.js) — mở chi tiết qua cùng hàm, nên ghi luôn.
- `entity.js:641 palRecent` đọc `uiPref('recentSpend')` với try / JSON.parse / Array.isArray riêng; `spend.js` chỉ tải khi mở trang Tài chính (`uiRequire('spend')`), `entity.js` luôn tải → reader chung đặt ở `entity.js` (hoặc `ui.js` nếu hợp hơn) và `spRecent` dùng nó. Backend `routers/home.py` `RECENT_SPEND_MAX` = 8.
- Quy tắc CLAUDE.md 12, 13. Hook Impeccable bật; skill `web-layout`.
## Phạm vi
- Được sửa: `frontend/js/views/spend_plan.js`, `spend.js` (chỉ `spRecent`), `entity.js` (chỉ phần recent), `payments.js` / `spend_capex.js` / `spend_contract.js` / `spend_docs.js` / `spend_proposal.js` / `spend_workspace.js` chỉ nếu cần đổi lời gọi `spRecent`, `frontend/css/modules.css` (xoá luật `.bp-menu*` không còn dùng).
- KHÔNG sửa: `ui.js` trừ khi thật cần một tham số nhỏ (báo lại), backend.
## Yêu cầu chi tiết
1. `spend_plan.js` (~81, ~366): thay `bp-menu` bằng `uiMoreMenu` / mẫu `spActionsHtml` sẵn có; giữ đúng các thao tác + quyền; xoá CSS `.bp-menu*` không còn ai dùng (grep).
2. J / K: chỉ ghi "Gần đây" khi người dùng thật sự mở / chọn bằng chuột, Enter hoặc deep link — không khi lướt bằng J / K. Cách gợi ý: `spRecent` hoãn ghi (vd 1,5 s sau lần chọn cuối, hoặc chỉ khi chọn không do phím J / K — đọc `uiListSelect` để biết có phân biệt được nguồn không). Chọn cách nhỏ nhất, ghi lý do.
3. Một reader `recentSpend` (parse an toàn + trần 8 một hằng số) dùng cho cả `palRecent` và `spRecent`.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `node --check` JS sửa; `cd backend && python -m pytest -q -k "frontend or spend or api_usage or home"` pass
- [ ] Playwright (demo cổng riêng, seed `/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/seed8850.js` đổi cổng; mật khẩu đọc trong script, không in): Kế hoạch năm sau menu ⋯ mở được, thao tác chạy (chặn request ghi, chỉ kiểm menu mở + mục có mặt); bấm J 3 lần trên Opex rồi Ctrl K → Gần đây không có 3 mục lướt qua; mở một khoản bằng chuột → có trong Gần đây; `ui_audit.js` `budget/plan` 1440 + 390 sạch. Tắt demo khi xong.
## Ghi chú
- Không git stash / checkout. Không commit. Không in biến môi trường / bí mật.
