# CF-C10: Giả định khôi phục + Sizing (C-4 phần còn lại, C-8)
## Mục tiêu
Hộp thoại giả định khôi phục không cho so sánh khi chưa sửa và có cột chênh lệch; Sizing sau khi có kết quả thu form thành tóm tắt.
## Bối cảnh chung
- Plan: .vibe/PLAN-critique-fix2.md (mục PR-C, task C-x); challenges: .vibe/CHALLENGES-critique-fix2.md (C-32, C-35, C-37 đã chốt).
- Nguồn phản biện chi tiết (đọc trước): /tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/crit/R-*.md và /tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/crit/*-A.md / *-B.md tương ứng.
- Quy tắc CLAUDE.md: 5 (tiếng Việt có dấu), 6 (MASTER §6 form/nhãn, 4 mức glyph + nhãn), 7 (esc), 12 (helper sẵn có: uiConfirm, uiVerdict, uiNote, uiEmpty, spPaneOrDialog, uiDropzone…). Skill: web-layout (+ spend-module nếu chạm spend).
- CSS: chỉ thêm ở CUỐI frontend/css/modules.css; đọc lại file ngay trước khi sửa (task khác có thể đang thêm song song), không sửa dòng cũ của người khác.
- Không đổi API / schema trừ khi brief ghi rõ. Không commit.
- Kiểm chứng: node --check các .js đã sửa; npx --yes -p typescript@5.6.3 tsc -p frontend/jsconfig.json; nếu có backend: pytest test liên quan + pyflakes. Giao diện: dựng demo riêng ở port 8780+ (ICO_PASS=$(cat /tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad/demo_pass) bash .claude/skills/web-layout/scripts/run_demo.sh <port>) rồi ICO_PASS=... node .claude/skills/web-layout/scripts/ui_audit.js --base http://localhost:<port> (xem --help) ở 1440,390 cho route đụng tới; tắt demo của mình khi xong (không đụng :8765). Hook Impeccable báo lỗi thật thì sửa.
- Skill: capacity-math (chỉ đọc — không đổi phép tính).
## Phạm vi: frontend/js/views/backup_restore.js, frontend/js/views/sizing*.js, frontend/index.html (khối #viewSizing nếu cần), modules.css cuối.
## Yêu cầu
1. backup_restore.js hộp thoại giả định: nút So sánh khoá (disabled + lý do "Sửa ít nhất một giả định để so sánh") khi chưa đổi gì so với baseline; bảng so sánh có cột Δ (sau − trước, có dấu, số vi-VN qua uiNumber).
2. Sizing: khi đã có kết quả, form giả định thu thành một dòng tóm tắt (các giả định chính) + nút "Sửa giả định" mở lại form; chưa có kết quả thì form như cũ. Khối "Tuỳ chỉnh báo cáo" gập (details) mặc định.
3. Không đổi số liệu / API.
## Tiêu chí
- [ ] ui_audit sizing (route trong routes.js) và trang Backup → Client & RPO 1440 + 390 sạch.
- [ ] cd backend && python -m pytest tests -q -k "sizing or restore or dr" pass.
