# CF-C8: Cài đặt (C-5 + C-32)
## Mục tiêu
Cài đặt dễ đi: tab nhóm hiện trong menu con, trang Nguồn một thẻ, AI tắt thì gọn, form nguồn gợi ý theo loại.
## Bối cảnh chung
- Plan: .vibe/PLAN-critique-fix2.md (mục PR-C, task C-x); challenges: .vibe/CHALLENGES-critique-fix2.md (C-32, C-35, C-37 đã chốt).
- Nguồn phản biện chi tiết (đọc trước): /tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/crit/R-*.md và /tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/crit/*-A.md / *-B.md tương ứng.
- Quy tắc CLAUDE.md: 5 (tiếng Việt có dấu), 6 (MASTER §6 form/nhãn, 4 mức glyph + nhãn), 7 (esc), 12 (helper sẵn có: uiConfirm, uiVerdict, uiNote, uiEmpty, spPaneOrDialog, uiDropzone…). Skill: web-layout (+ spend-module nếu chạm spend).
- CSS: chỉ thêm ở CUỐI frontend/css/modules.css; đọc lại file ngay trước khi sửa (task khác có thể đang thêm song song), không sửa dòng cũ của người khác.
- Không đổi API / schema trừ khi brief ghi rõ. Không commit.
- Kiểm chứng: node --check các .js đã sửa; npx --yes -p typescript@5.6.3 tsc -p frontend/jsconfig.json; nếu có backend: pytest test liên quan + pyflakes. Giao diện: dựng demo riêng ở port 8780+ (ICO_PASS=$(cat /tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/demo_pass) bash .claude/skills/web-layout/scripts/run_demo.sh <port>) rồi ICO_PASS=... node .claude/skills/web-layout/scripts/ui_audit.js --base http://localhost:<port> (xem --help) ở 1440,390 cho route đụng tới; tắt demo của mình khi xong (không đụng :8765). Hook Impeccable báo lỗi thật thì sửa.
## Phạm vi: frontend/js/app.js (renderSubNav), frontend/js/routes.js (chỉ đọc PAGE_TAB_GROUPS / thêm dữ liệu nhóm nếu thiếu — KHÔNG đổi MENU hay path), frontend/js/views/sources.js, frontend/js/views/ai.js (phần cài đặt AI), frontend/index.html (khối Cài đặt), modules.css cuối.
## Yêu cầu
1. C-32: giữ MENU; `renderSubNav` vẽ các tab theo `PAGE_TAB_GROUPS` vào menu con khi entry hiện tại có nhóm (Cài đặt: 4 nhóm), ẩn `#pageTabs` khi đó; < 1024 px giữ select "Mục" hiện có. Đường dẫn `#/settings/<tab>` không đổi; test routes / test_owner_access vẫn pass.
2. Trang Nguồn: một thẻ danh sách nguồn (bỏ bảng vCenter lặp lại); nhập thủ công (CSV / JSON) thành mục phụ gập (details) cuối trang.
3. AI tắt (chính sách tắt) → danh sách tác vụ thu gọn (details đóng, một dòng "AI đang tắt — N tác vụ").
4. Form thêm nguồn: placeholder / field-help gợi ý theo loại nguồn (vd vCenter: https://vcenter.local, user chỉ đọc; NetBackup; Pure; OME…) — chỉ text gợi ý, không đổi trường gửi đi.
## Tiêu chí
- [ ] Demo: #/settings có menu con 4 nhóm; trang Nguồn không còn bảng vCenter lặp.
- [ ] cd backend && python -m pytest tests -q -k "route or owner_access or report_center" pass.
- [ ] ui_audit settings/sources, settings/ai, settings/users 1440 + 390 sạch.
