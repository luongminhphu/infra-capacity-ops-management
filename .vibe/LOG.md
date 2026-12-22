# LOG
- 22/12 QN: chủ SP yêu cầu nút Quét ngay → PLAN, Gate 1.
- 22/12 Gate 1 PASS WITH CONCERNS (F1, F2, F4 accepted; F3 rejected). T-01 Opus tự làm (sửa nhỏ).
- 22/12 Gate 2 PASS WITH CONCERNS (F1, F3, F5, F6 sửa; F2, F4 rejected). /simplify 4 góc: sửa — `jobruns.run_state`, `uiFollowRun` dùng chung cho Đồng bộ ngay / Dọn dữ liệu / Quét ngay, `rcPaintScan`, bỏ tham số thừa. Chưa sửa (ghi PR): helper chung "chạy nền + 202 + runId" cho 3 router, giãn nhịp hỏi trạng thái. /security-review: không có phát hiện.
- 22/12 pytest đủ bộ 3.406 pass / 7 skip (4 tiến trình song song). Ảnh DEMO 1440 + 390, ui_audit 0 lỗi.
