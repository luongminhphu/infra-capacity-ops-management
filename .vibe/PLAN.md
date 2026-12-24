# Mục tiêu
VP-3 (PR 3/3 của "Tối ưu hiệu suất VM gắn với Dọn rác", thiết kế: Claude Doc 3HThWZGJwcVUxyRDNNdLKP): mỗi VM có một kế hoạch theo thứ tự kèm tiền; Dọn rác không đề xuất cắt vCPU khi số đo CPU bị bóp méo; sau khi cắt, ICO so trước / sau và cảnh báo nếu VM xấu đi. Merge PR này: CHƯA có uỷ quyền, chờ chủ sản phẩm duyệt.
# Ngoài phạm vi
ICO không đổi cấu hình VM, không chọn host đích, không gửi email. Proxmox / Nutanix không có số đo nên không có chặn và so sánh. Không đổi mức nghẽn (`rules.assess`).
# Ràng buộc & quyết định
- D1 Chặn tính LÚC ĐỒNG BỘ, lưu ở cột mới `vm_snapshots.cpu_hold` (chuỗi lý do, NULL = không chặn), trường `cpuHold`; `capacity.right_vcpu` ⇄ `core.js rightVcpu` trả None khi có → Phát hiện, PDF, Dọn rác, Hiệu suất VM cùng một kết quả. Tính ở `contention/hold.py`, chỉ cho VM đang có đề xuất, một truy vấn mỗi lô:
  - Dấu theo ngày ở cột mới `vm_cpu_day.held` (bit 1 = `limitedPct` ≥ 1 %, bit 2 = balloon / swap ≥ 3 lần đồng bộ liên tiếp): chặn khi trong 7 ngày gần nhất có ≥ 2 ngày bị limit giữ hoặc ≥ 1 ngày thiếu RAM. Dính 7 ngày nên không chập chờn; sau đó p90 đã lấy các ngày sạch.
  - Cấu hình: có `cpuLimitMhz` mà lần đo này không có `limitedPct`; `memLimitMB` < RAM cấp. KHÔNG chặn vì RAM trong HĐH ≥ 90 % (cache DB).
  - Storage: độ trễ ≥ 20 ms ở ≥ 1/4 số lần đo và ≥ 3 lần trong 7 ngày, đếm trong SQL (một lần chậm trong giờ backup không chặn).
  - Hai VM trùng tên không có instanceUuid: không chặn (giống VP-2). File import không có `cpuDays` nên vốn không có đề xuất.
- D2 Dọn rác liệt kê VM bị chặn riêng (`held`: VM, IP, hệ thống, vCPU, lý do), không gắn tiền. `reclaim_track`: đề xuất đang mở mà bị chặn thì giữ như VM đang tích luỹ số đo (45 ngày). `diagnose`: co-stop cao + bị chặn → `too_many_vcpu` "có thể", việc cần làm = xử lý lý do trước.
- D3 Tiền không cộng trùng: VM đã đề xuất thu hồi cả VM thì dòng snapshot còn (để theo dõi *Đã dọn*) nhưng `saving` = 0, ghi "đã tính trong thu hồi VM". Phần dòng theo VM của `reclaim.report` tách thành `reclaim.vm_items(...)`, dùng chung cho Dọn rác, trang, thẻ và báo cáo.
- D4 Kế hoạch = hàm thuần `showback/plan.py::steps(items, causes, hold, prices)`: (1) thu hồi cả VM → chỉ một bước; còn lại (2) xoá snapshot / gộp disk, (3) gỡ CPU / memory limit, (4) một lần tắt máy: giảm hoặc tăng vCPU, giảm hoặc tăng RAM, tắt hot-add. Mỗi bước {key, text, saving, cost, off}; tổng `saving` và `cost` để riêng, không trừ nhau; `needsOff`. Không có đơn giá thì để trống tiền, không ghi 0 đ. Nguyên nhân thuộc host / mảng / mạng vẫn chỉ ở phần nguyên nhân.
- D5 `advice.report` gắn `plan` cho từng VM + `others` = VM có kế hoạch mà chưa có số đo (VM tắt, chưa đo). Thẻ VM: `plan` cho mọi VM, chỉ đọc VM đó (`vm_inputs(db, [v])`), không có `helps`.
- D6 Tác dụng hiệu suất: `helps` trên dòng `rightsize` (VM tự co-stop ≥ 3 %, hoặc có VM khác cùng host chờ CPU: ready − limit ≥ 5 % / co-stop ≥ 3 %) và `rightsize_ram` / `idle` (host có VM balloon / swap ≥ 3 lần). Dọn rác thêm lựa chọn lọc "Giúp giảm nghẽn" và ghi dưới lý do; Excel thêm cột.
- D7 So trước / sau, chỉ cho giảm vCPU / RAM: cột mới `reclaim_item.perf` (JSON {since, before, after, worse}). `busy` trước ghi ở mỗi vòng làm mới đề xuất; p95 ready / co-stop trước chụp lúc `noticed_at` từ điểm thô tới lần đọc cuối còn cấu hình cũ, cần ≥ 24 điểm. Sau: p95 7 ngày gần nhất, tính lại mỗi ngày từ ngày 7 tới ngày 30 sau `since`. Bỏ `noticed_at` thì xoá phần đã chụp; trả lại một phần thì đặt `since` = lúc đó. CHỈ hai dấu hiệu quy được cho việc cắt là "xấu đi": `cpuBusyPct` sau ≥ 90 % khi đã có ≥ 10 ngày đo (đề xuất nhắm ≤ 70 %, dưới 10 ngày p90 = đỉnh), đỉnh RAM trong HĐH ≥ 90 % (đề xuất nhắm ≤ 80 %). Ready / co-stop tăng là do host: chỉ ghi số và câu "host đang chật". Thiếu số đo → "chưa so được".
- D8 VM xấu đi → mục Inbox nguồn MỚI `reclaim` mức CẢNH BÁO, không thuộc `events.SOURCES` (không mở sự cố, không trừ điểm sức khoẻ, như `anomaly`), kênh Discord mặc định tắt; tới khi trả lại cấu hình, hết xấu hoặc quá 30 ngày; hiện ở *Đã dọn* và Excel.
- D9 Báo cáo PDF + Excel "Kế hoạch tối ưu VM" (`report_vm_plan.py`, `excel_vm_plan.py`, `GET /api/contention/plan.pdf|xlsx`, theo bộ lọc owner), thẻ ở Trung tâm báo cáo, `exports.py`, PDF vào Kho báo cáo. Mọi dòng VM có IP.
- D10 DEMO: có VM bị chặn, VM có kế hoạch nhiều bước, mục *Đã dọn* xấu đi: không gieo cố định trong bản demo (job hằng ngày sẽ xoá), kiểm bằng test + gieo tạm vào DB demo.
# Tiêu chí hoàn thành
- [ ] Test số: từng lý do chặn và ca không chặn; parity Python ⇄ JS có `cpuHold`; kế hoạch (thứ tự, tiền giảm và tiền tăng riêng, thu hồi cả VM không cộng snapshot); so trước / sau tốt, xấu, thiếu số đo, trả lại; VM trùng tên không 500.
- [ ] Tổng tiền Dọn rác = tổng `saving` của mọi kế hoạch theo VM (cùng bộ lọc).
- [ ] Số truy vấn không tăng theo số VM.
- [ ] pytest đầy đủ, pyflakes, ui_audit 1440 + 390, `test_pdf_fill`, /simplify, /security-review.
# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| T-01 | Cột, `hold.py`, parity, `vm_items`, `plan.py`, `helps`, D2–D6 + test | — | Cao | done |
| T-02 | So trước / sau, Inbox, test | T-01 | Cao | done |
| T-03 | Trang, thẻ, Dọn rác, báo cáo, tài liệu | T-01, T-02 | TB | review |
# Hoãn
(xem HISTORY VP-1, VP-2)
