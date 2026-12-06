# Gate 1 — PLAN-system-diff (Fable)

## C-55 [Blocker] Mốc "kỳ mở gần nhất" về 0 khi kỳ mới tự mở (F1)
- Quyết định: Accepted → D1 sửa: mốc = kỳ gốc gần nhất có `period_label != review.period_label(today)`; tham số `compare=<nhãn kỳ>` chọn tay (API). Test: kỳ hai vừa mở vẫn so với kỳ một.
## C-56 [Blocker] Kỳ batched chưa đóng không đủ ảnh (F2)
- Quyết định: Accepted → hệ thống không có item nào trong mốc: không tô từng VM là Mới, `baselineMissing=True`, sheet Tổng hợp ghi "Không có trong kỳ <nhãn>".
## C-57 [Major] D5 tắt so sánh ở file đính kèm email rà soát (F3)
- Quyết định: Accepted → bật so sánh cho cả file đính kèm mail_drafts (đã lọc owner / systems). Dòng Đã bỏ chỉ ghi lý do chung, không ghi hệ thống đích. Q1 tự quyết: cả hai (yêu cầu nói "mỗi đợt sau lần review trước").
## C-58 [Major] "Đã bỏ" gộp VM xoá và VM chuyển (F4)
- Quyết định: Accepted → nhãn: "Đã bỏ — đã xoá" (CI retired / không còn) / "Đã bỏ — chuyển hệ thống khác" / "Đã bỏ — chưa gán"; "Mới" / "Mới — chuyển đến". Một truy vấn theo lô.
## C-59 [Minor] removed không vào vms / totals (F5) — Accepted, assert trong test.
## C-60 [Minor] Tô sau `_write_rows`, dòng Đã bỏ lấy số từ `review_items.signals` (F6) — Accepted.
## C-61 [Minor] Thiếu ca test (F7) — Accepted, đưa vào tiêu chí SD-1.
## Q3 dry-run làm mốc — Opus: có tính (ảnh thành viên vẫn đúng); nhãn ghi tên kỳ, không khẳng định ngày (A2).
