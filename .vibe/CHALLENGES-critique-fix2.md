# Gate 1 (Fable, PR-A) — PASS WITH CONCERNS
## C-1 [Major] D3 mức 1–2 crit ngay khi quá RPO → nhiễu theo nhịp backup đêm (Inbox / sự kiện / điểm sức khoẻ / Điều hành)
- Quyết định: Accepted. Giữ biên crit = RPO mục tiêu + (rpo_crit_hours − rpo_hours) cho MỌI client (cả có hệ thống); quá RPO → warn "Quá RPO". Không crit tức thì. test_dr.py:38 giữ nguyên (warn).
## C-2 [Major] D3 mức 3–4 bỏ min() nới lỏng
- Quyết định: theo Q2 của chủ sản phẩm (RPO theo mức). Có biên crit (C-1) nên mức 3 crit sau 94 giờ, mức 4 sau 214 giờ; lịch hụt đêm vẫn bắt ở tab Tuân thủ lịch. Ghi rủi ro trong báo cáo cho chủ sản phẩm.
## C-3 [Major] D3 các chỗ chữ / số theo rpoHours
- Accepted → brief A-2: report_backup.py:209, :898-902; analysis.py:453 (tiêu đề finding — alertKey đổi một lần, chấp nhận), :735; backup.js:309; excel_backup.py:80,:211; services/entities.py:481; test_dr.py:124-125 (client_rpo trả cặp giờ + mức).
## C-4 [Major] D1 pill đổi nhưng headline / điểm 1 vẫn capacity
- Accepted: khi điểm sức khoẻ kéo xuống, headline web = câu về mảng kéo xuống; câu capacity thành điểm có nhãn "Capacity:"; sửa comment executive.js:127-129; dòng ghi chú "Báo cáo PDF Điều hành là báo cáo capacity".
## C-5 [Major] D1 khác phạm vi vCenter / thời điểm
- Accepted: lọc cluster điểm sức khoẻ theo vCenter đang chọn; nhãn "Kết luận chung" chỉ khi đã có điểm; lỗi / chưa tải → giữ "Kết luận capacity". Chữ nói rõ "capacity + điểm sức khoẻ cluster".
## C-6 [Minor] D5 "—" chỉ ở web
- Accepted: summary.line() shortfall/shortfallMax = None khi status no_entitlement (web + PDF + Excel); assess giữ số, đổi hiển thị ở web + report_license.py. Sophos chưa khai: missing = [], coverageSub, protected/coveragePct None.
## C-7 [Minor] D4 ghi "(mặc định mức 3)"; kiểm test đếm systemLevels. Accepted.
## C-8 [Minor] D7 deep link — Opus đã sửa enTabs (wantTab khi tab chưa có); kiểm bằng trình duyệt ở Verify.
## C-9 [Minor] D6 dùng c["label"] nếu đã kèm vCenter. Accepted → brief.
