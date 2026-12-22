# RL — Dọn rác khép vòng (22/12/2026)

Chủ SP chọn: AD (#387) → TL-2 (#388) đã merge → **RL (PR này)**. Chủ SP uỷ quyền tự mở và merge PR này khi đã kiểm chứng xong (22/12 23:24).
Chủ SP đã bỏ, không đề xuất lại: gợi ý chỗ đặt VM cho phiếu ServiceDesk, email gộp cho owner, tự chấm điểm dự báo.

## Mục tiêu
Trang Dọn rác hiện chỉ liệt kê đề xuất. Sau RL: ICO tự nhận ra mục nào **đã dọn thật** (VM đã xoá, đã giảm vCPU / RAM, snapshot đã xoá, file mồ côi không còn trên datastore, datastore trống đã gỡ), ghi ngày, người làm (nếu event vCenter có) và tiền tiết kiệm thật mỗi tháng; cộng vào báo cáo tháng.

## Ngoài phạm vi
Xoá / đổi gì trên hạ tầng; người dùng tự đánh dấu "đã dọn"; license vSphere (không gắn tiền, key đổi vì nhiều lý do); đối chiếu quyết định của kỳ rà soát owner (đã có `verified_at`); tính ngược quá khứ trước ngày bật.

## Quyết định (sau Gate 1)
- D1 Bảng `reclaim_item` (`showback/models.py`), module `showback/reclaim_track.py`, job `reclaim` cạnh `kpi` trong vòng leader, một lần mỗi ngày VN (dấu ngày ở `cache_entry`). Mỗi dòng: loại, vCenter, khoá đối tượng, tên / IP / hệ thống chép lại, mức trước / sau, tiền, trạng thái `open` | `done` | `unsure` | `reverted`, `noticed_at` (lần đầu thấy đã dọn), `done_at` (giờ xảy ra), `decided_at` (giờ ICO kết luận), `reverted_at`. Partial unique khi `open`.
- D2 Bằng chứng trước tiền. Thấy điều kiện "đã dọn" → `noticed_at`; phải còn đúng sau **3 ngày** (7 ngày nếu có nguồn ảo hoá không đọc được trong 24 giờ) mới kết luận. Hết đúng thì xoá `noticed_at`. Chỉ xét khi vCenter của đối tượng có lần đọc tốt ≤ 24 giờ và mới hơn `last_seen` (= giờ lần đọc cuối còn thấy, không phải giờ job). Bỏ nguồn nhập tay và VM trùng tên trong một vCenter.
- D3 Điều kiện:
  - *VM đã xoá* (decommission / idle): uuid không còn ở vCenter nào, tên không còn ở vCenter nào. Có event `vm_removed` → phần CPU / RAM / license của VM đang bật = `done`; phần **disk = `unsure`** vì vCenter phát cùng một event cho cả unregister. Lần quét datastore sau đó không còn file nào mang tên VM → `done`; còn file → giữ `unsure`, ghi "file còn". Không event (kể cả Proxmox / Nutanix) → toàn bộ `unsure`. Tiền backup không tính (image còn tới hết retention).
  - *VM không dùng → đã tắt*: VM còn, đang tắt → `done` phần CPU / RAM / license; phần disk chờ đề xuất *VM tắt lâu* sau này.
  - *vCPU / RAM*: 0 < mức hiện tại < mức trước → `done`, tiền = phần giảm thật × đơn giá. VM mất → xoá dòng, không tiền.
  - *Snapshot*: VM còn và đọc được (vCPU > 0), snapshot cũ nhất mất hoặc mới hơn > 1 ngày và cỡ đọc được → phần dung lượng giảm.
  - *File*: trong `dsfiles.store()`, cùng transaction, so với danh sách file **thô** theo ds_key + đường dẫn tương đối (đổi tên datastore không ảnh hưởng). Không còn → `done` ngay, chỉ GB; còn → xoá dòng. `prune()` → xoá dòng.
  - *Datastore trống*: khoá = NAA / NFS; không còn ở vCenter nào, vCenter đó vẫn đọc được datastore khác → `done`, chỉ GB.
- D4 Đảo: VM xuất hiện lại / bật lại, vCPU / RAM về mức cũ → `reverted`, thôi cộng tiền; tăng một phần thì giảm tiền theo tỷ lệ. Dòng `unsure` mà VM hiện lại → xoá.
- D5 Thoát: dòng `open` chưa `noticed` mà 7 ngày không còn trong đề xuất (file 45 ngày), hoặc nguồn đã gỡ khỏi cấu hình → xoá. Dòng đã đóng giữ 36 tháng.
- D6 Hai con số luôn tách: **đã xác nhận** (`done`) và **chưa kiểm được** (`unsure`), là mức đ / tháng theo đơn giá showback lúc kết luận, không phải tiền mặt và không phải tiền luỹ kế. Khoảng 12 tháng = tổng các mức kết luận trong 12 tháng.
- D7 Trang Dọn rác: khối *Đã dọn*; `GET /api/showback/reclaim` thêm `cleaned`; sheet *Đã dọn* trong Excel. Lọc Owner theo hệ thống. Người làm chỉ hiện trên trang và Excel, không vào PDF báo cáo tháng.
- D8 Báo cáo tháng: mục *7. Đã dọn trong tháng* theo `decided_at`, có dòng đảo trong tháng; một ý ở câu tổng kết.
- D9 Không cộng số này với tiền ở kết quả rà soát owner (hai cách nhìn cùng một VM), ghi trong hướng dẫn.

## Tiêu chí hoàn thành
- [ ] Test số cụ thể cho từng nhánh D3, D4: xoá có event, xoá không event trước / sau 7 ngày, mất quyền hàng loạt không ra tiền, chuyển vCenter, đổi tên, idle → tắt, giảm 8 → 4 vCPU khi đề xuất 5, thừa tiếp, usage tăng, snapshot thay mới, file mất / file được dùng lại, vCenter đọc lỗi.
- [ ] Chạy hai lần trong ngày không nhân đôi; hai pod không tạo hai dòng open.
- [ ] Báo cáo tháng và Excel cùng số với trang; lọc owner.
- [ ] `pytest tests -q`, pyflakes, `gen_api_client.py`, `ui_audit.js` 1440 + 390.

## Task
| ID | Mô tả | Rủi ro | Trạng thái |
|----|-------|--------|------------|
| T-01 | Bảng, `reclaim_track.py`, job, móc `dsfiles`, test | Cao (schema, tiền) | todo |
| T-02 | Trang, Excel, báo cáo tháng, hướng dẫn, CLAUDE.md | TB | todo |
