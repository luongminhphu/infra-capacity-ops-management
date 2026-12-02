# Mục tiêu
Sửa mọi phát hiện P0–P2 của critique 6 mục ngày 02/12/2026 (`.impeccable/critique/2026-12-02T13-*.md`), theo thứ tự chủ sản phẩm chọn:
(A) số liệu khớp nhau → (B) bố cục / 390 px → (C) biểu đồ, khối trống, chữ máy. Xong thì critique 11 mục còn lại.

# Ngoài phạm vi
- Đổi định nghĩa nghiệp vụ của một chỉ số (vd độ phủ Sophos tính lại theo P01 ở Tổng hợp tài sản) — chỉ làm cho mọi nơi nói cùng một số
  hoặc ghi rõ danh từ / phạm vi khi hai số đo hai thứ khác nhau.
- `capacity.py` / `core.js` (quy tắc 3): không đổi phép tính.
- 11 mục chưa critique.

# Ràng buộc & quyết định
- D1: Một PR cho mỗi nhóm A / B / C, merge khi CI xanh.
- D2: Hai con số đo hai thứ khác nhau thì giữ cả hai nhưng **mỗi số mang danh từ đơn vị** (việc / nhóm / VM / client / cluster) và câu nối;
  hai con số đo cùng một thứ thì phải bằng nhau (một nguồn số).
- D3: Chưa tính được ≠ 0. Khi dữ liệu đang chờ (ghép agent chưa chạy, chưa có lịch sử) hiện "—" + lý do + thời điểm, không pill CẢNH BÁO.
- D4: Kết luận trang = mức xấu nhất của những gì trang hiển thị; meta ghi rõ thành phần ("Capacity AN TOÀN · điểm sức khoẻ VƯỢT NGƯỠNG").
- D5: Sửa ở tầng chung khi lỗi lặp (vd `homeVerdictInbox`, `uiKpiStrip`), không vá từng trang.

# Tiêu chí hoàn thành (nhóm A)
- [ ] `licensing/summary.py`: khi mọi agent còn sống đều `pending` → `coveragePct = None`, `pending = True`; test có số.
- [ ] Trang Tổng hợp tài sản: ô Sophos hiện "—" + "chờ ghép agent ↔ VM", không CẢNH BÁO khi pending.
- [ ] OME: dòng phụ "Cần xử lý" cộng đủ crit + bad + warn.
- [ ] Endpoint: không còn câu "(0 / 0 VM)"; ghi chú chờ ghép nằm trong khối kết luận, không lơ lửng phía trên.
- [ ] Capacity Tổng quan: số nghẽn có danh từ đúng ("việc nghẽn" = badge) và dải KPI có ô Nghẽn cùng số với tab Nghẽn (VM + host).
- [ ] Capacity Phát hiện: KPI "VM cần rà soát" khớp số dòng danh sách mặc định, hoặc ghi rõ bộ lọc đang ẩn bao nhiêu.
- [ ] Backup Tổng quan: 3 số (nhóm / client / việc) có câu nối hiển thị, không chỉ trong ⓘ.
- [ ] Điều hành: tông kết luận = xấu nhất của capacity và điểm sức khoẻ; câu quyết định không nói "không có đề xuất" khi có đề xuất.
- [ ] Trang chủ: số đếm Inbox / chip / KPI SLA có danh từ và câu nối; mũi tên xu hướng nói "tốt lên / xấu đi" đúng chiều.
- [ ] Sự cố gộp: tiêu đề theo CI gốc mới (cùng mức với `peak_level`); test `test_events*`.
- [ ] SLA: câu nối giữa SLA % và số sự cố (chỉ sự cố VƯỢT NGƯỠNG ngoài bảo trì mới trừ SLA); khối "10 đối tượng nhiều sự cố nhất" ẩn khi rỗng.
- [ ] Đối soát: cột Dell OME / Phát hiện không "—" toàn bộ khi có dữ liệu (tìm nguyên nhân; nếu do sổ CI chưa dựng → ghi lý do thay "—").
- [ ] `cd backend && python -m pytest tests -q` pass; `npx -p typescript@5.6.3 tsc -p frontend/jsconfig.json` pass; ui_audit 1440 + 390 trên các trang đã sửa.

# Task (nhóm A)
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| A-01 | Kiểm kê: Sophos pending (summary.py + licensing_summary.js), Đối soát cột OME / Phát hiện | — | TB | todo |
| A-02 | Sức khoẻ: OME số cộng + khối kết luận OME; endpoint 0/0 + ghi chú vào kết luận | — | Thấp | todo |
| A-03 | Capacity: nghẽn danh từ + ô KPI Nghẽn; Phát hiện KPI ↔ danh sách | — | TB | todo |
| A-04 | Backup câu nối 3 số; Điều hành tông + câu quyết định (report_pdf.py dùng chung PDF); Trang chủ số đếm + SLA ↘ | — | TB | todo |
| A-05 | Sự cố: tiêu đề theo sự kiện đặt peak_level (events/service.py + test); SLA mũi tên, câu nối, top-10 rỗng | — | Cao (events) | todo |
| A-06 | Spike: Đối soát cột Dell OME (dellEnd ← HwWarranty) / Phát hiện "—" — dữ liệu đúng hay lỗi | — | Thấp | todo |

# Nhóm A: xong — PR #264 (merge 02/12/2026).

# Nhóm B — bố cục / 390 px (+ chữ máy, ô ngày nằm cùng file)
Gate 1 bỏ qua: chỉ giao diện, không chạm vùng nhạy cảm (LOG). Mỗi task chạy `ui_audit.js` ở 1440 + 390 trên trang của mình, cổng demo riêng.
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| CB-01 | Thanh trên tràn 75 px ở 1440: chip nhóm nguồn chỉ hiện nhóm không ok + chip tổng; `.topbar-actions` co được; sidebar cắt chữ ở 900 px | TB (mọi trang) | todo |
| CB-02 | Host & VM ở 390: VM + IP lên cột đầu; chữ máy "hosts" / "Power" / "Disk prov" (capacity.js, index.html) | Thấp | todo |
| CB-03 | Backup: Lưu trữ backup ở 390 + pill Disk pool cắt ở 1440; ô ngày kiểu Mỹ (backup.js, dr.js) | Thấp | todo |
| CB-04 | Sức khoẻ: hàng điều khiển nhất quán giữa tab (infra.js); OME 390 (cột Bảo hành), lý do lỗi OME / controller tiếng Anh thô | Thấp | todo |
| CB-05 | Sự cố: form Cửa sổ bảo trì thẳng hàng, không cắt chữ, 390; thanh hành động chi tiết 390; nhãn phím (N)(E) ẩn trên điện thoại | Thấp | todo |
| CB-06 | Trang chủ: đầu Inbox gọn (9 điều khiển, nút "Đánh dấu xong tất cả" thường trực) | Thấp | todo |

# Nhóm B: xong — PR #265. Style infra-ops: xong — PR #266.

# Nhóm C — biểu đồ, khối trống, chữ máy (P1 + P2 còn lại của critique 02/12)
Gate 1 bỏ qua (giao diện + chỉnh nhỏ ở service đọc, không vùng nhạy cảm trừ ghi chú ở CC-03). 5 task song song, khác file.
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| CC-01 | Sự cố: timeline glyph đúng MASTER §3 + chú giải, trục cố định 30 ngày, điểm chồng gom; "Xem bảng" thành bảng thật (incidents.js) | Thấp | todo |
| CC-02 | Xu hướng & biến động khi chưa có lịch sử: một khối hướng dẫn thay 5 bảng rỗng, ±0 trung tính, bỏ viền màu, tiêu đề cột không cắt (history.js, pages.css) | Thấp | todo |
| CC-03 | IP cạnh tên VM: hộp thoại Nghẽn (contention.js) + Backup → Dung lượng (backup_size.js; backend gắn ip qua vm_ip.attach) | TB (quy tắc 9) | todo |
| CC-04 | Chữ máy / số không vi-VN: thẻ VM (entity.js), Tổng hợp tài sản (needs_verification / confidence), CSV / Excel Host & VM ("Power", "Idle") | Thấp | todo |
| CC-05 | Thiết bị DC (trạng thái trống, cột host ESXi, kết luận thay 17 dòng cùng mức); Đối soát gom phát hiện theo quy tắc + khung chi tiết; Lịch hạn pill "hôm nay"; Điều hành / KPI khối trống khi chưa có lịch sử | TB | todo |
