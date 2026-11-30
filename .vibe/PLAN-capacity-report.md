# Mục tiêu
Viết lại báo cáo PDF Capacity — bản **Điều hành** (lãnh đạo) và bản **Kỹ thuật** — câu chữ gần gũi, ngắn, dễ hiểu; thêm hình minh hoạ, sơ đồ khối, biểu đồ trực quan, đặc biệt ở bản Điều hành. Chạy song song với "Mô phỏng sự cố" (PLAN.md) — không chung file.

# Hiện trạng (bản demo 30/11/2026, `scratchpad/caprpt/`)
- Điều hành 2 trang: dải kết luận + 4 dòng quyết định; 5 thẻ số; 2 gauge CPU / RAM + 2 thẻ; biểu đồ "bao lâu chạm ngưỡng" + thanh theo cluster; bảng "Vấn đề cần quyết định" (4 dòng × 6 cột, chữ dày); xu hướng 12 tháng; trang 2: bảng cluster, donut + 2 bar điểm cần Owner xử lý, bảng 7 VM.
- Kỹ thuật 12 trang: tóm tắt lặp lại bản Điều hành + 5 thẻ kỹ thuật; bảng + bar overcommit theo cluster; headroom; bảng runway; N+1 dạng bảng; top-10 host hai cột; bảng chi tiết host 26 dòng tràn chữ (tên host / cluster gãy dòng); phần còn lại là danh sách phát hiện / VM.
- Vấn đề chữ: thuật ngữ (overcommit, pCPU logic, headroom, N+1, right-size, footprint, finding) dùng không giải thích; câu dài nhiều mệnh đề ("Không cần ngân sách — theo dõi tiến độ"); cùng một ý lặp 3 chỗ (dải kết luận, thẻ số, bảng quyết định); nhãn "Ưu tiên trung bình" cho "12 cảnh báo nghiêm trọng" mâu thuẫn; Executive dùng "Báo cáo Vận hành".

# Ngoài phạm vi
- Báo cáo "Quy hoạch" (`plan-pdf`, cùng endpoint) và trang web Capacity / Điều hành.
- Đổi công thức / ngưỡng / mã đối soát (`capacity.py` ⇄ `core.js` — quy tắc 3); dữ liệu mới.
- Đổi màu / font báo cáo (giữ HSC — quy tắc 6); AI viết chữ.
- Đổi khoá / cấu trúc trả về của `build_management_brief` (dùng chung web / AI). CHỮ trong brief được đổi (R-C1) → web Điều hành đổi chữ theo.

# Ràng buộc & quyết định
- C1: Số liệu giữ nguyên nguồn (`capacity.py`, `history`, `build_management_brief`); chỉ đổi trình bày + câu chữ. Test: mọi con số chính (dư địa VM, tháng chạm ngưỡng, N+1, VM thu hồi, số vượt ngưỡng) xuất hiện y hệt ở bản mới cho cùng dữ liệu.
- C2: Văn phong (áp cho cả hai bản): câu ≤ ~20 từ, một ý một câu; động từ mở đầu cho việc cần làm; thuật ngữ thay bằng lời thường ở bản Điều hành (overcommit → "mức chia sẻ CPU / RAM", headroom → "còn chứa thêm", N+1 → "chịu được mất 1 máy chủ", right-size → "giảm cấu hình cho vừa", finding → "điểm cần xử lý"), bản Kỹ thuật giữ thuật ngữ nhưng giải thích một lần ở ô "Đọc báo cáo này". Mỗi ý chỉ nói một lần.
- C3 Bản Điều hành (2 trang A4, ĐỌC TRONG 2 PHÚT):
  - Trang 1 "Một trang cho lãnh đạo": (a) câu kết luận lớn + đèn trạng thái; (b) 4 thẻ số có biểu tượng (còn chứa thêm ~VM · bao lâu chạm ngưỡng · chịu được mất 1 máy chủ · tài nguyên thu hồi được); (c) **sơ đồ khối hạ tầng** (SVG): vCenter → cluster dạng khối, tô theo trạng thái, trong khối có thanh CPU / RAM + số host / VM, khối N+1 không đạt có viền đậm; (d) **dòng thời gian dư địa** (SVG): trục quý hiện tại → 3 năm, điểm chạm ngưỡng theo 3 kịch bản tăng trưởng, mốc "hôm nay".
  - Trang 2 "Cần anh/chị quyết": thẻ quyết định (tối đa 4) mỗi thẻ: việc · vì sao (1 câu) · cần duyệt gì · khi nào · ô ký; **biểu đồ "tài nguyên đang đi đâu"** (thanh xếp chồng: đang dùng / thu hồi được / còn trống, cho CPU và RAM); xu hướng 12 tháng (giữ, rút gọn); nhóm điểm cần Owner xử lý (donut giữ) + 5 dòng đầu.
- C4 Bản Kỹ thuật (giữ đủ chi tiết, đọc theo tầng): (1) tóm tắt 1/2 trang (không lặp bảng quyết định — trỏ sang bản Điều hành) + ô "Đọc báo cáo này" (định nghĩa thuật ngữ, ngưỡng); (2) theo cluster: small-multiples mỗi cluster một khối (CPU / RAM % ngưỡng, sau khi mất host lớn nhất, VM / host); (3) **sơ đồ N+1** (thanh trước / sau mất host); (4) **bản đồ nhiệt host** (lưới ô theo cluster, màu theo mức) thay top-10 hai cột; (5) việc cần làm theo cluster (bảng ngắn, có chủ thể); (6) phụ lục: bảng host / VM / phát hiện (cột hẹp, tên không gãy giữa chữ — `word-break` hợp lý, cỡ chữ bảng nhỏ hơn).
- C5 Thiết kế PDF theo skill `hsc-design-system` + `pdf-report` (màu `COLORS`, Inter, số vi-VN qua `vn`, 4 mức trạng thái glyph + nhãn, `level_pill`); SVG nội tuyến, không tải URL ngoài (quy tắc 7); escape mọi tên (quy tắc 7). SVG helper mới đặt trong `report_pdf.py` cạnh helper sẵn có (hoặc `pdf_kit` nếu dùng chung) — không file vá riêng (quy tắc 12).
- C6 Quy tắc 9: mọi danh sách VM có IP. Quy tắc 10: endpoint / thẻ Trung tâm báo cáo không đổi (chỉ đổi nội dung PDF).
- C7 Kiểm chứng trực quan: render bản demo trước / sau ra PNG (pdftoppm) ở `scratchpad/caprpt/`, Opus xem từng trang; bản Điều hành đúng 2 trang với dữ liệu demo (≤ 3 cluster) và với dữ liệu lớn (12 cluster, 300 host — test sinh dữ liệu) không tràn / chồng chữ.

- C8 (Gate 1, xem CHALLENGES-capacity-report.md R-C1..R-C9): áp toàn bộ quyết định ở đó; R-01 phải phủ mọi nhánh chữ của brief + trạng thái rỗng, mỗi chuỗi có khoá.

# Tiêu chí hoàn thành
- [ ] `pytest tests/test_capacity_report.py` (mới): C1 (số giữ nguyên), bản Điều hành 2 trang (đếm trang PDF) cho demo và dữ liệu 12 cluster, có SVG sơ đồ khối / dòng thời gian / thanh xếp chồng, không còn thuật ngữ cấm trong bản Điều hành (overcommit, headroom, right-size, footprint, finding, pCPU), escape tên có `<script>`.
- [ ] `python -m pytest tests -q` pass; pyflakes sạch.
- [ ] PNG trước / sau từng trang; Fable review cả bản render (Gate 2 có ảnh).

# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| R-01 | Bộ chữ (copy deck) hai bản: tiêu đề mục, câu kết luận theo trạng thái, nhãn thẻ, chú thích biểu đồ, bảng thay thuật ngữ — Opus viết vào `.vibe/tasks/R-01-copy.md` | — | Thấp | todo |
| R-02 | SVG helper mới: sơ đồ khối cluster, dòng thời gian dư địa, thanh xếp chồng tài nguyên, bản đồ nhiệt host, thanh N+1 trước / sau + test | R-01 | TB | todo |
| R-03 | Viết lại `render_executive_html` theo C3 + test 2 trang / số giữ nguyên | R-02 | TB | todo |
| R-04 | Viết lại `render_technical_html` theo C4 + test | R-02 | TB | todo |
