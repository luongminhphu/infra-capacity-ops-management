# P1d-fix: sửa theo Gate 2 P1d
## Mục tiêu
Sửa F1–F7 + Q1 trong .vibe/CHALLENGES.md mục "Gate 2 P1d" (đọc kèm hướng xử lý dưới đây). Hành vi khác giữ nguyên.
## Bối cảnh
- Quy tắc CLAUDE.md 5, 6, 8, 11, 12, 13. Skill `web-layout`, `netbackup-api`.
## Phạm vi
- Được sửa: backend/app/backup/diagnose.py, backend/app/backup/service.py, backend/tests/test_backup_heatmap.py, frontend/js/views/{infra.js, backup_diagnose.js, backup.js (chỉ chỗ dispose), hardware.js, itsm.js}.
## Yêu cầu
1. F3: `heatmap(units, day, owner_clients=None, top=30)` nhận units đã qua `_units`; `diagnose()` tính `out["heatmap"] = heatmap(units, day, owner_clients)` từ chính `units` nó đã có (đọc `diagnose` để dùng đúng biến). service.py bỏ lời gọi `dg.heatmap`, giữ `scopeNote` + `vm_ip.attach` trên `out["heatmap"]["rows"]`. Test sửa theo (truyền `_units(jobs)` hoặc đọc `diagnose(...)["heatmap"]`), vẫn giữ mọi ca và số cụ thể. Kiểm PDF / Excel chẩn đoán không vỡ (chúng có thể bỏ qua khoá mới).
2. F1: `infraTmData`: mỗi vCenter giữ tối đa 60 ô lớn nhất theo dung lượng + mọi datastore mức bad / crit; phần còn lại gộp "Khác (N datastore)" (mức xấu nhất nhóm). Bỏ ngưỡng 1 %.
3. F2: lưu `infraState.tmOpen` trong sự kiện `toggle`, dựng lại details theo nó (và vẽ chart nếu mở). Màn ≤ 480 px: details ngoài theo `tmOpen` (mặc định đóng), chỉ bảng bên trong mở sẵn.
4. F5: dispose `bkdState().hm` khi Backup render lại / đổi tab (cạnh `bkDestroyCharts` trong backup.js) và dispose `infraState.tm` khi rời trang nếu có hook rời trang sẵn (nếu không có hook chung thì bỏ phần rời trang, chỉ giữ dispose lúc render lại). Đọc `bg` (`--bg-elevated`) bên trong hàm build của uiEChart ở bkdHeatDraw.
5. F6 + Q1: `infraSparkCache.clear()` khi tải lại dữ liệu (infraLoad(true) hoặc tương đương); lỗi giữ `null` trong cache (không gọi lại mỗi phím); sparkline mảng dùng `{ min: 0, max: 100 }`.
6. F4: hwWarrantyQuarters: "Đã hết" = `warranty.daysLeft < 0` (đọc backend `hardware/service.py` ~184-201 để chắc tên trường), quý theo ngày VN (`uiTodayVn()` ở ui.js — kiểm chữ ký).
7. F7: bảng tháng ITSM dựng từ `itsmMonths(s.since)` (tháng 0 hiện dòng 0, vẫn sắp mới nhất trước như cũ). Kiểm `itsmKindCell` chịu được ô rỗng (truyền đối tượng 0 phù hợp).
## Tiêu chí
- [ ] `cd backend && /tmp/claude-0/venv/bin/python -m pytest tests/test_backup_heatmap.py tests -k "diagnose or heatmap" -q` pass; pyflakes 3 file Python sạch.
- [ ] `node --check` các file JS sửa; `pytest tests/test_frontend_api_usage.py -q` pass.
- [ ] Báo cáo diff + output.
## Ghi chú
- Một bộ pytest đầy đủ đang chạy nền: không chạy cả bộ. Hook Impeccable: lỗi thật thì sửa.
