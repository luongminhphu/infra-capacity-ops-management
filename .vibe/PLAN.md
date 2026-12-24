# Mục tiêu
VP-1 (PR 1/3 của "Tối ưu hiệu suất VM gắn với Dọn rác", chủ sản phẩm duyệt thiết kế 24/12): đề xuất giảm vCPU dựa trên số đo CPU nhiều ngày thay cho một lần đọc quickStats với giả định 2 GHz / vCPU. Merge: CHƯA có uỷ quyền, chờ chủ sản phẩm duyệt.
# Ngoài phạm vi
Chẩn đoán nguyên nhân chậm, đề xuất tăng vCPU / RAM, counter khác (limit, RAM active, mạng) = VP-2. Chặn đề xuất khi VM nghẽn, kế hoạch theo VM, so trước / sau = VP-3. Luật VM không dùng (`vm_idle`) giữ nguyên.
# Ràng buộc & quyết định
- D1: đọc `cpu.usage.average` realtime 20 s × 180 mẫu (60 phút) bằng `QueryPerf` (đã có trong quy tắc 1), lượt riêng SAU các counter nghẽn, trong ngân sách thời gian còn lại. Counter nghẽn giữ 45 mẫu / 15 phút để ngưỡng Nghẽn không đổi.
- D2: bảng `vm_cpu_day`, một dòng / VM (instanceUuid) / ngày VN: vCPU, mặt nạ 48 khung 30 phút đã đo, khung bận nhất ngày (p95 các mẫu trong khung, đoạn < 30 mẫu bỏ). Đồng bộ chồng nhau lấy max nên không cần chống trùng. Đổi vCPU: xoá số của ngày đó, chỉ dùng ngày cùng mức vCPU. Giữ 30 ngày.
- D3 (sửa theo C-01): `cpuBusyPct` = p90 nearest-rank qua các ngày (30 ngày) của khung bận nhất mỗi ngày; bắt cả việc chạy lệch giờ. `cpuPeakPct` = khung cao nhất 30 ngày, là chặn dưới. `cpuDays` = ngày có ≥ 40 / 48 khung (C-02); NULL = chưa có số đo nào.
- D4: ghi 3 số vào `vm_snapshots` (cột mới nullable) lúc đồng bộ, tính từ bảng nên lượt perf lỗi không làm mất đề xuất; API, `capacity.py`, `core.js`, PDF, Excel đọc cùng một dòng.
- D5: đề xuất khi VM bật, vCPU ≥ 4, `cpuDays` ≥ 14; sau = max(⌈vCPU / 2⌉, ⌈vCPU × busy / 70⌉, ⌈vCPU × peak / 100⌉) làm tròn lên số chẵn, giảm ≥ 2. Một hàm `capacity.right_vcpu` ⇄ `core.js rightVcpu`; bỏ ngưỡng 100 / overcommit và `reclaim.rightsize_vcpu`. Mã đối soát OVP giữ nguyên.
- D6: Proxmox, Nutanix, file import: không có số đo, không đề xuất (đúng thiết kế đã duyệt).
- D7: Dọn rác hiện số VM ≥ 4 vCPU đang tích luỹ và số VM không có số đo. DEMO sinh sẵn 30 ngày qua đúng đường ghi / tính thật.
- D8: `reclaim_track` không bỏ item `rightsize` đang mở khi VM còn đang tích luỹ số đo.
# Tiêu chí hoàn thành
- [ ] Test: VM bận 1 giờ mỗi ngày, đồng bộ lúc rảnh → không đề xuất; giờ bận lệch mỗi ngày → không; 16 vCPU busy 12 % → 8; 8 vCPU busy 60 % → không; 13 ngày → không; đổi vCPU → đếm lại; poll 120 phút → không đủ ngày.
- [ ] `python -m pytest tests -q` pass, gồm parity `core.js` ⇄ `capacity.py`; pyflakes sạch.
- [ ] Trang Dọn rác ở demo 1440 + 390 px.
# Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| T-01 | perf đọc CPU + bảng + tính + lưu + demo | — | Cao | doing |
| T-02 | Công thức capacity / core.js / reclaim + ghi chú trang + tài liệu + test | T-01 | Cao | todo |
