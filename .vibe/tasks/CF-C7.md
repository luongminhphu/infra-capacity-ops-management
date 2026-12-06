# CF-C7: Dự án cải tạo (C-3)
## Mục tiêu
Trang chi tiết dự án (frontend/js/views/spend_renovation.js) có luồng rõ: soạn tờ trình từ dự án, So sánh nằm ngay sau Tiền, thao tác nguy hiểm có xác nhận.
## Bối cảnh chung
- Plan: .vibe/PLAN-critique-fix2.md (mục PR-C, task C-x); challenges: .vibe/CHALLENGES-critique-fix2.md (C-32, C-35, C-37 đã chốt).
- Nguồn phản biện chi tiết (đọc trước): /tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/crit/R-*.md và /tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/crit/*-A.md / *-B.md tương ứng.
- Quy tắc CLAUDE.md: 5 (tiếng Việt có dấu), 6 (MASTER §6 form/nhãn, 4 mức glyph + nhãn), 7 (esc), 12 (helper sẵn có: uiConfirm, uiVerdict, uiNote, uiEmpty, spPaneOrDialog, uiDropzone…). Skill: web-layout (+ spend-module nếu chạm spend).
- CSS: chỉ thêm ở CUỐI frontend/css/modules.css; đọc lại file ngay trước khi sửa (task khác có thể đang thêm song song), không sửa dòng cũ của người khác.
- Không đổi API / schema trừ khi brief ghi rõ. Không commit.
- Kiểm chứng: node --check các .js đã sửa; npx --yes -p typescript@5.6.3 tsc -p frontend/jsconfig.json; nếu có backend: pytest test liên quan + pyflakes. Giao diện: dựng demo riêng ở port 8780+ (ICO_PASS=$(cat /tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/demo_pass) bash .claude/skills/web-layout/scripts/run_demo.sh <port>) rồi ICO_PASS=... node .claude/skills/web-layout/scripts/ui_audit.js --base http://localhost:<port> (xem --help) ở 1440,390 cho route đụng tới; tắt demo của mình khi xong (không đụng :8765). Hook Impeccable báo lỗi thật thì sửa.
## Phạm vi: frontend/js/views/spend_renovation.js, frontend/css/modules.css (cuối file). Đọc spend_proposal.js để dùng `ppOpenCreate` (không sửa nó trừ khi bắt buộc — nếu cần, ghi lý do).
## Yêu cầu (C-3 + C-35)
1. Nút "Soạn tờ trình" trong chi tiết dự án: có `d.capex` → `uiRequire('spend')` nếu cần rồi `ppOpenCreate({capexCode, subject})` điền sẵn; không có Capex → nút khoá (disabled) + lý do "Gắn Capex để soạn tờ trình" (data-tip / field-help).
2. Khối So sánh đặt ngay sau khối Tiền; thêm một dòng tóm tắt dưới tiêu đề dự án (giai đoạn · tổng dự toán · thực chi nếu có); khối rỗng thành một dòng uiNote thay vì panel trống.
3. Đổi giai đoạn (phase) phải qua uiConfirm nêu từ → tới.
4. "Chốt thực chi": primary chỉ ở giai đoạn Nghiệm thu / Bàn giao, các giai đoạn khác secondary (không ẩn). Xoá dự án chuyển vào menu "Khác ▾" (hoặc nút phụ cuối) có uiConfirm.
## Tiêu chí
- [ ] Demo: dự án có Capex → Soạn tờ trình mở form điền sẵn; không Capex → nút khoá có lý do.
- [ ] ui_audit route dự án (spend/renovation hoặc route tương ứng trong routes.js) 1440 + 390 sạch.
