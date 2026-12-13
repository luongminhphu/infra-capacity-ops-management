# P1c-2f: một "khung trang danh sách → chi tiết" (critique 3 = 29/40 → ≥ 36)
## Vì sao
Ba lần chấm đều kẹt ở Nhất quán (H4 = 2): mỗi lần sửa xong, người chấm lại thấy một trang làm khác. Lần này **chốt khung chung bằng helper + kiểm tự động** (cột mới trong detail_audit), không vá từng chỗ. Chủ sản phẩm cho phép sửa quy tắc MASTER khi cách mới tốt hơn (13/12): ghi quyết định + lý do vào MASTER §6.
Critique 3: .impeccable/critique/2026-12-13T03-53-12Z__frontend-js-views-infra-js.md; ảnh .vibe/shots/crit3-a-*.png.
## Khung chốt (Opus quyết, ghi vào MASTER §6 mục "Trang danh sách → chi tiết")
1. Thứ tự trang: **kết luận một câu** (`uiVerdict` — mọi trang, kể cả Flex thay "Nhận định", Kế hoạch năm sau thay insight-box, NCC thêm mới) → **khung danh sách → chi tiết** (một card: tiêu đề panel + thanh lọc + split, không tách card) → khối phụ (KPI, biểu đồ, bảng, cấu hình; dài thì `<details>`). Trên 390 px danh sách là thứ đầu tiên sau kết luận (xcheck đang để 4 KPI trước).
2. Thanh lọc: ô tìm **luôn có nhãn "Tìm"** hiện; trang có mức thì có công tắc **"Chỉ mục cần xử lý"** (mặc định theo trang hiện có); chọn nhiều / hành động hàng loạt nằm trong hàng đầu danh sách, không thành dòng lẻ.
3. Sắp xếp + chọn mặc định: danh sách sắp theo mức (xấu nhất trước) rồi số chính; ≥ 1024 px tự chọn **dòng xấu nhất** (dòng đầu sau sắp xếp).
4. Dòng: glyph mức + nhãn chỉ khi danh sách có mức; danh sách không có mức (NCC, dòng kế hoạch không cảnh báo) **không có cột glyph** (biến thể `.hm-rows.no-lv` hoặc tương đương) — không chấm tròn đứt vô nghĩa. Số tiền / số chính luôn có nhãn ngắn ("Opex … · Capex …").
5. Sheet điện thoại: nút "Về danh sách" **không kéo giãn** (align-self:flex-start ở `.hm-split.hm-open .hm-back`, giống `.ui-sheet-back`), có nút **Trước / Sau** (đi dòng trước / sau như J/K, giữ sheet mở) ở cả `.hm-open` và `#spDialog.ui-sheet-dlg`; không viền thừa dưới thanh hành động.
6. Khung chi tiết: head → mô tả / số liệu → **việc cần làm** (nếu có) → bằng chứng / lịch sử; mục "không áp dụng" thì ẩn. Mọi đối tượng nhắc tới (VM, host, datastore, mã Opex / Capex / hợp đồng) là link có IP với VM (quy tắc 9). Có ít nhất một hành động hoặc link đi tiếp (Flex: link node / trang thiết bị).
## Việc theo trang
- ui.js: helper khung (ví dụ `uiListPage({verdict, title, sub, toolbar, split})` hoặc nhỏ hơn) đủ để các trang không tự dựng lại; Trước / Sau trong sheet; `.no-lv`.
- contention.js: một danh sách sắp theo mức (Host / VM là `uiTag` trên dòng, không chia nhóm host trước), chọn dòng xấu nhất, có "Chỉ mục cần xử lý".
- xcheck.js: bằng chứng là VM → `uiEntityLink` + `uiVmIp` (nếu API thiếu IP thì backend gắn bằng `vm_ip.attach` ở `correlation/service.py`, có test); dòng meta ngắn; 390 px danh sách trước KPI.
- infra.js: hai alarm cùng tên phân biệt ngay ở dòng tiêu đề (đối tượng trong tiêu đề hoặc dòng 2, không phải dòng 3).
- dc_assets.js: bớt thanh lọc (gom select ít dùng vào "Lọc thêm" hoặc giữ ≤ 3 select hiện), "Chọn tất cả" vào hàng đầu danh sách, gợi ý dài → `uiInfo`.
- backup_appliance.js: `uiVerdict` thay "Nhận định"; khung chi tiết "Việc cần làm" ngay sau mô tả, ẩn "Job lỗi cùng thời gian" khi không áp dụng; hành động đi tiếp.
- dr.js: dòng meta chỉ giữ lần diễn tập mới nhất + cảnh báo.
- spend_plan.js: `uiVerdict` có tổng năm tài chính trước danh sách; header + split cùng một card; dòng không cảnh báo không glyph.
- spend_quote.js (NCC): `uiVerdict`; không cột glyph; số tiền có nhãn; mã OPX / HD / CPX là link tới hồ sơ (dùng cơ chế link sẵn có của Chi phí); "Chưa khai" có nút "Sửa hồ sơ".
- detail_audit.js: cột mới **(h) khung**: có `.verdict`/uiVerdict trước split; ô tìm có nhãn hiện; nút back không rộng hơn 50 % khung ở 390 px; có nút Trước / Sau trong sheet; dòng được chọn mặc định có mức xấu nhất trong danh sách. FAIL nếu sai. Chạy cho 9 trang P1c-2 + 4 trang P1c-1 (nếu P1c-1 trượt thì sửa luôn cho khớp khung).
- MASTER §6 + DESIGN.md (chạy `/impeccable document` không cần; sửa tay đoạn tương ứng nếu DESIGN.md có nhắc) — ghi khung + lý do.
## Tiêu chí hoàn thành
- [ ] node --check; `python -m pytest tests/test_frontend_*.py tests/test_report_center.py tests/test_api_catalog.py -q` (+ test backend nếu sửa) pass; check_api_usage OK; pyflakes file .py đã sửa.
- [ ] detail_audit toàn bộ PAGES pass, kể cả (h); ui_audit 1440 + 390 = 0 — SAU chỉnh cuối, dán output.
- [ ] Ảnh `.vibe/shots/p1c2f-<trang>-{1440,390}.png`.
## Bẫy
Khoá theme `vco.theme`; đổi theme ghi /api/me/prefs → trả "system". Chạm dòng 390 px: cuộn vào giữa trước. Không git stash/checkout/commit, không in biến môi trường; tắt demo của bạn. Hook Impeccable: lỗi thật thì sửa.
