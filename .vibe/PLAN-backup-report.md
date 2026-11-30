# Mục tiêu
Viết lại báo cáo PDF Backup theo đúng phương pháp báo cáo Capacity (người dùng 30/11): **bản Điều hành 3 trang** (tóm tắt · đề xuất có hình Hiện tại → Sau khi thực hiện + ô Ý kiến · chi tiết) và **bản Kỹ thuật** đầy đủ; chữ gần gũi, ngắn, có hình / sơ đồ khối / biểu đồ. Chạy SAU khi Capacity R-07 xong (dùng lại helper thẻ đề xuất + `svg_as_is_to_be`).

# Hiện trạng (khảo sát 30/11, `scratchpad/bkrpt/old-*.png`, 8 trang)
- Một bản duy nhất `report_backup.py` (10 mục + 2 phụ lục). Thuật ngữ NetBackup dày (policy, schedule, SLP, HWM, mã lỗi, bpcd…); tỷ lệ thành công / RPO / độ phủ lặp 3–5 chỗ; lỗi trình bày (SVG tràn, nhãn đè, tiêu đề mồ côi cuối trang, trang trống nửa); câu "đạt RPO 26 giờ" sai nghĩa (RPO theo từng client); phần DR (WORM, diễn tập, VCSA) không có trong PDF này.

# Ngoài phạm vi
- Đổi logic chấm (`backup/analysis.py`, `dr/rules.py`) — chỉ trình bày + chữ; trang web Backup; Excel Backup; `report_dr.py` (DR riêng vẫn giữ).
- Chi phí backup (showback) — Deferred như Capacity (Q2).

# Ràng buộc & quyết định
- B1: Một endpoint, tham số `view=executive|technical` (giống Capacity); mặc định `technical` để bằng chứng ISO (`evidence/service.py:143`) và lời gọi cũ giữ nguyên nghĩa; `build_backup_pdf(..., view="technical")` giữ chữ ký cũ + thêm kwarg. `exports.py` `backup-pdf` center `["bk-exec","bk-tech"]`; Trung tâm báo cáo 2 nút (thẻ Backup) — `test_report_center.py`. Nút trang Backup: thêm lựa chọn bản (Điều hành / Kỹ thuật).
- B2: Một nguồn chữ: `backup_brief(rep, dr)` thuần (headline, points, đề xuất với `title / meaning / impact / action / timeframe / priority / needsDecision / visual`, stats) — đặt trong `report_backup.py` (hoặc `backup/brief.py` nếu > 200 dòng). Dữ liệu: `build_summary` (một lần) + `dr.service.report` (một lần) — không tính lại.
- B3 Bản Điều hành (3 trang, chữ theo bảng thuật ngữ mới — copy deck B-01):
  - Trang 1: headline + đèn mức; 4 thẻ số (VM được bảo vệ % · hệ thống đạt RPO x/y · có bản không xoá được (WORM) % · đêm backup đúng lịch %); **sơ đồ khối "Dữ liệu được bảo vệ thế nào"**: VM đang chạy → có backup → có bản sao DR → có bản không xoá được → đã diễn tập khôi phục (mỗi khối số + %, khối hụt tô mức + chữ); **khối theo hệ thống mức 1–2** (RPO, WORM, diễn tập, mức) — gộp khối an toàn như Capacity; xu hướng 30 ngày tỷ lệ thành công (hoặc độ phủ từ metrics `backupCoveragePct` nếu có lịch sử).
  - Trang 2 "Cần anh/chị quyết": thẻ đề xuất (tối đa 4, mỗi thẻ Tình hình / Ảnh hưởng nếu chưa xử lý / Đề xuất thực hiện / Thời hạn / Ý kiến + hình Hiện tại → Sau khi thực hiện). Đề xuất: VM chưa backup (độ phủ % → 100 %); hệ thống vượt RPO (số hệ thống vượt → 0; giờ từ bản gần nhất vs RPO); thiếu bản WORM (% → 100 %); quá hạn diễn tập (số hệ thống → 0); kho lưu trữ sắp đầy (ngày tới đầy → sau mở rộng / dọn — giả định ghi rõ); lỗi lặp lại (job lỗi nhóm hàng đầu → giảm theo hành động); đêm không đúng lịch (% → mục tiêu); backup VCSA lỗi. `needsDecision` như R-C11.
  - Trang 3 "Chi tiết": độ phủ theo cluster (thanh), nguyên nhân lỗi bằng lời thường (nhóm, số client, việc cần làm), kho lưu trữ (thanh đã dùng / ngưỡng + ngày tới đầy), "Việc của chủ hệ thống" (5 dòng client / VM + IP).
- B4 Bản Kỹ thuật: tóm tắt nửa trang + "Đọc báo cáo này" (RPO, policy, schedule, SLP, HWM, WORM, mã lỗi); các mục cũ giữ dữ liệu, sửa lỗi trình bày (a)–(j); thêm mục DR (WORM, diễn tập, VCSA từ `dr.report`); phụ lục có giới hạn + trỏ Excel (R-C10); bỏ chỗ lặp (§10 → gộp vào "Đọc báo cáo này").
- B5 Chung với Capacity: dùng lại `_exec_decision_cards_html`, `svg_as_is_to_be`, `_exec_compact_css`, `status_pill`, `svg_donut`, `svg_line_chart`, `pdf_kit`; marker `exec-brief` cho hộp AI (`?ai=1`); 4 mức glyph + nhãn (R-C6); escape; VM kèm IP (quy tắc 9); HSC.
- B6 Lọc Owner: như hiện tại (`build_summary(osc=)`); `dr.report(osc=)`.

- B7 (Gate 1): áp toàn bộ quyết định ở `.vibe/CHALLENGES-backup-report.md` B-C1..B-C9 + Q1..Q4 — ghi đè chỗ mâu thuẫn ở B3 (sơ đồ phễu, thẻ đêm đúng lịch, xu hướng độ phủ).

# Tiêu chí hoàn thành
- [ ] `tests/test_backup_report.py` (mới): bản Điều hành đúng 3 trang (pdfplumber) cho demo + dữ liệu lớn (500 client, 30 cluster); không từ cấm (policy, schedule, SLP, HWM, status code, client… theo B-01) ở bản Điều hành; số trong thẻ khớp `build_summary` / `dr.report`; hình as-is / to-be đúng số; escape; VM có IP.
- [ ] `test_backup.py` (sửa test cấu trúc cũ), `test_report_center.py`, `test_ai_platform.py`, `test_ai_advanced.py`, evidence ISO pass.
- [ ] PNG trước / sau; Gate 2 có ảnh; gửi người dùng ảnh.

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| B-01 | Bộ chữ (copy deck) Backup — Opus viết `.vibe/tasks/B-01-copy.md` | — | Thấp | todo |
| B-02 | `backup_brief` + visual as-is / to-be + test | B-01, Capacity R-07 | TB | todo |
| B-03 | Bản Điều hành 3 trang + test | B-02 | TB | todo |
| B-04 | Bản Kỹ thuật + test + sửa lỗi (a)–(j) | B-02 | TB | todo |
| B-05 | `view` endpoint, exports, Trung tâm báo cáo, nút trang Backup, docs | B-03, B-04 | Thấp | todo |

# Bố cục (người dùng 30/11)
- Lấp đầy trang: mỗi trang bản Điều hành ≥ 85 % vùng in, lấp bằng thông tin có ích (theo R-09 của Capacity); test đo bằng pdfplumber.
