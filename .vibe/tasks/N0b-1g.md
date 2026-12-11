# N0b-1g: /simplify N0b — frontend
## Mục tiêu
Dọn phần frontend của Flex, giữ nguyên hành vi. Backend do task N0b-1f làm song song: KHÔNG sửa `backend/`.
## Phạm vi
- Được sửa: `frontend/js/views/backup_appliance.js`, `frontend/js/views/sources.js`, `frontend/css/modules.css` (khối `.bka-*`).
## Yêu cầu
1. **Glyph mức của ô linh kiện:** bỏ `BKA_GLYPH` và glyph chữ. Dùng hệ glyph mức dùng chung `<span class="hm-lv lv-${level}" aria-hidden="true">` (xem `css/shell.css` dòng ~46–52, cách dùng ở `views/backup.js` ~310). Linh kiện không rõ mức → `lv-na`. Xoá các luật `.bka-glyph` / `.bka-cell.is-warn*` thừa; giữ nền / viền theo mức nếu vẫn cần. Ô vẫn đạt WCAG AA. aria-label giữ nguyên.
2. **Bảng job mẫu** trong `bkaDeep` dùng `bkdJobsTable(rows, false)` của `views/backup_diagnose.js`, nếu cùng dạng `sampleJobs`. Nếu khác trường thì ánh xạ trước khi gọi, không viết bảng riêng.
3. Thêm `stale: 'Dữ liệu cũ'` vào `BKA_STATE`. Backend sẽ trả `state = "stale"`.
4. Sửa vặt:
   - `bkaTakeQuery`: `if (q.get('s')) g.source = q.get('s');`;
   - `bkaTrend`: tính `days` sau lệnh `return` sớm.
5. `sources.js`: thay `if (kind === 'pure' || kind === 'flex') p.apiKey = …` (và các nhánh cùng ý nếu có) bằng `if (SRC_FIELDS[kind].includes('key')) p.apiKey = …`. Trước khi sửa, kiểm chắc nhánh nào dùng ô `#srcApiKey`, để không đổi hành vi kind khác.
## Tiêu chí hoàn thành
- [ ] `node --check` hai file JS pass.
- [ ] `cd backend && python -m pytest tests/test_frontend_api_usage.py tests/test_frontend_markup.py tests/test_report_center.py -q -p no:cacheprovider -W ignore` pass.
- [ ] Chạy `.claude/skills/web-layout/scripts/run_demo.sh`, đặt `FLEX_1_KEY=flex-demo FLEX_1_HOST=flex.demo FLEX_1_DEMO=true`, rồi chạy `ui_audit.js` cho `#/backup/appliance` ở 1440 và 390 px, cả sáng và tối: 0 lỗi. Chụp ảnh lưu vào `.vibe/shots/N0b-1g-*.png`, chụp **sau khi dữ liệu đã nạp**, chờ đến khi có selector `.bka-node`. Báo đường dẫn ảnh. Tắt server demo khi xong (chỉ process do mình mở).
## Bẫy
- Hook Impeccable chạy sau khi sửa CSS / JS: lỗi thật thì sửa.
- Không chạy git stash / checkout / commit. Không in biến môi trường.
