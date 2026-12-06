# CF-C9: Chi phí (C-6)
## Mục tiêu
Chi phí nhất quán: Capex mở chi tiết như Opex, thanh nút Kế hoạch gọn, chọn liên kết hồ sơ không mất lựa chọn, đơn giá showback rõ.
## Bối cảnh chung
- Plan: .vibe/PLAN-critique-fix2.md (mục PR-C, task C-x); challenges: .vibe/CHALLENGES-critique-fix2.md (C-32, C-35, C-37 đã chốt).
- Nguồn phản biện chi tiết (đọc trước): /tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/crit/R-*.md và /tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/crit/*-A.md / *-B.md tương ứng.
- Quy tắc CLAUDE.md: 5 (tiếng Việt có dấu), 6 (MASTER §6 form/nhãn, 4 mức glyph + nhãn), 7 (esc), 12 (helper sẵn có: uiConfirm, uiVerdict, uiNote, uiEmpty, spPaneOrDialog, uiDropzone…). Skill: web-layout (+ spend-module nếu chạm spend).
- CSS: chỉ thêm ở CUỐI frontend/css/modules.css; đọc lại file ngay trước khi sửa (task khác có thể đang thêm song song), không sửa dòng cũ của người khác.
- Không đổi API / schema trừ khi brief ghi rõ. Không commit.
- Kiểm chứng: node --check các .js đã sửa; npx --yes -p typescript@5.6.3 tsc -p frontend/jsconfig.json; nếu có backend: pytest test liên quan + pyflakes. Giao diện: dựng demo riêng ở port 8780+ (ICO_PASS=$(cat /tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/demo_pass) bash .claude/skills/web-layout/scripts/run_demo.sh <port>) rồi ICO_PASS=... node .claude/skills/web-layout/scripts/ui_audit.js --base http://localhost:<port> (xem --help) ở 1440,390 cho route đụng tới; tắt demo của mình khi xong (không đụng :8765). Hook Impeccable báo lỗi thật thì sửa.
- Skill: spend-module.
## Phạm vi: frontend/js/views/spend_capex.js, spend_plan.js, spend.js (chỉ nếu cần helper chung), file chứa `dbLinkPicker` (grep), showback.js (chỉ placeholder + xác nhận), modules.css cuối.
## Yêu cầu
1. Capex: mở chi tiết bằng `spPaneOrDialog` như Opex (cùng hành vi danh sách → chi tiết, giữ URL / focus như Opex).
2. Kế hoạch năm sau: thanh nút có một nút chính theo trạng thái (vd Chốt / Mở lại) + menu "Khác ▾" cho phần còn lại; Xoá tách riêng, có uiConfirm.
3. `dbLinkPicker`: chọn một mục là thêm vào danh sách đã chọn (không thay), một nút Lưu duy nhất ở cuối.
4. showback.js đơn giá: ô tầng disk chưa lưu có placeholder "Theo GB disk mặc định"; xác nhận (uiConfirm) tách hai trường hợp: đổi giá đã lưu / xoá giá đã lưu (ô đã lưu bị xoá trống) — nêu đúng dòng.
## Tiêu chí
- [ ] Demo: Capex mở chi tiết cạnh danh sách ở 1440, dialog ở 390.
- [ ] ui_audit spend, spend/plan, owners/showback (route Capex trong routes.js) 1440 + 390 sạch.
- [ ] cd backend && python -m pytest tests/test_report_center.py tests/test_showback.py -q pass.
