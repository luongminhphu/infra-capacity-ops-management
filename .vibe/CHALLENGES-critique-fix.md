# Gate 1 — nhóm A (Số liệu khớp nhau)

## C-1 [Major] Tiêu đề sự cố: CI gốc ≠ mức xấu nhất
- Quyết định: Accepted → A-05. Luật: tiêu đề sự cố = tiêu đề của sự kiện đã đặt `peak_level` (đổi khi lưu). Ba đường: nhánh `worse` (service.py ~116), nhánh else của `_incident_for`, `_merge` (lấy `other.title` khi `other.peak_level` xấu hơn). Không sửa `join()`. `_merge` không dùng `self.types` / `rank()` (test dựng `_Correlator.__new__`). Không đổi `source`.
## C-2 [Major] Tác động phụ đổi tiêu đề — Accepted, chấp nhận Discord flap có thể thấy tiêu đề mới.
## C-3 [Major] Sophos pending sai cả dòng license + PDF / Excel
- Accepted → A-01: `pending` phát một lần trong summary; web / PDF / Excel rẽ nhánh; dòng `sql`, `sophos_server`, `win_client` thêm gap "chờ ghép agent ↔ VM", hạ độ tin cậy, SQL demand = None khi pending. Test có số.
## C-4 [Major] Định nghĩa pending dùng chung + ca 0 agent
- Accepted → A-01: helper `match_pending(...)` trong endpoint/service.py cho cả report() và summary; alive == 0 với nguồn đã khai → "—" + "chưa đồng bộ".
## C-5 [Major] Điều hành sai chỗ sửa
- Quyết định: giữ tông capacity (PDF dùng chung brief; đưa healthscore vào brief = rủi ro cao, Deferred). Sửa: meta ghi rõ "Capacity", dòng điểm sức khoẻ nổi bật có pill; bảng "Danh mục quyết định cần phê duyệt" chỉ liệt kê thẻ needsDecision hoặc đổi tiêu đề. Không sửa `decision_line`.
## C-6 [Minor] Giữ định nghĩa Sophos của summary, thêm danh từ riêng — Accepted (A-01).
## C-7 [Minor] Chia task — Accepted: phần SLA (sla.js: mũi tên, câu nối, top-10) gom vào A-05; Đối soát cột OME thành spike A-06; Capacity ô Nghẽn lấy `/api/contention` summary.hotVms + hotHosts, sửa câu "N VM / host" thành "N việc nghẽn".
- Q2: pending một phần → ghi chú "N agent chờ ghép", không đổi số.

# Gate 2 — nhóm A
## C-8 [Major] sophos_server mất khoảng khi pending — Fixed: `ss_min` dùng danh sách VM chưa ghép thật (`unmatched_vms`), chỉ `missing` hiển thị rỗng; test assert demandMax > demand.
## C-9 [Major] callback async làm mất dòng Inbox ở Capacity + race — Fixed: callback đồng bộ, câu không số (số ở ô Nghẽn), `box.dataset.gen` bỏ kết quả cũ.
## C-10 [Minor] /api/contention mỗi lần render — Fixed: chia sẻ promise 60 s, sub ghi "toàn tổ chức".
## C-11 [Minor] mọi agent mất liên lạc ≠ chờ ghép — Fixed: pending = chưa đồng bộ, hoặc có agent sống mà tất cả chờ; mọi agent stale → 0 % thật.
## C-12 [Minor] tổng Trang chủ / nhóm chip lệch badge — Fixed: nhóm chip quay lại `per[e].n`, "Đang mở" = số việc mở (= badge).
## C-13 [Minor] câu dự phòng sai ngữ pháp — Fixed cùng C-9.
- A1 (endpoint_id trùng giữa hai nguồn Sophos): Rejected — id Sophos là UUID theo tenant.
