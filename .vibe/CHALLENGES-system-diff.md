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

# Gate 2 — SD-1 + SD-2 (Fable)
## C-62 [Major] Mốc = kỳ hiện tại khi nhãn tự đặt / đổi chu kỳ (F1) — Accepted → SD-3: loại kỳ hiện tại theo thời gian (opened_at giờ VN ≥ ngày đầu chu kỳ hiện tại), không theo nhãn.
## C-63 [Major] D7 quá rộng (F2) — Accepted → `baselineMissing` chỉ khi mốc chưa đầy đủ: `base.batched and base.status != "closed"`. Mốc đầy đủ: hệ thống không có item → mọi VM là Mới.
## C-64 [Major] newMoved lệch giữa file toàn bộ và theo owner (F3) — Accepted → một truy vấn theo lô ReviewItem (campaign mốc, ci_id ∈ added, system_id NOT NULL, không lọc phạm vi) quyết định newMoved.
## C-65 [Minor] Mốc batched trống / draft (F4) — Accepted → mốc tự động = kỳ gốc gần nhất (ngoài kỳ hiện tại) có ít nhất một item.
## C-66 [Minor] Nhãn không tồn tại trả 200 (F5) — Accepted → 404 ở route, thông báo tiếng Việt.
## C-67 [Minor] Item ci_id NULL luôn "đã xoá" (F6) — Accepted → reason None → nhãn trung tính "Đã bỏ".
## C-68 [Minor] Thiếu test IP dòng Đã bỏ + F1–F3 (F7) — Accepted.
## Q1 (luồng chỉ dùng bản nháp email) — Deferred: báo người dùng; file ghi rõ "Chưa có kỳ rà soát trước".
## Q2 (kỳ hiện tại mở lâu vẫn so với kỳ trước) — Rejected thay đổi: đúng ý "so với lần review trước"; ghi trong tài liệu.
