# CHALLENGES — RL

## Gate 1 (22/12): BLOCK → viết lại PLAN, nhận hết F1–F11
- F1 unregister ≠ xoá: phần disk `unsure` tới khi quét datastore xác nhận. F2 nguồn không nhật ký → `unsure`, bỏ nhập tay, Proxmox khoá theo tên. F3 idle → tắt: luật riêng theo nguồn điện VM.
- F4 `last_seen` = giờ lần đọc, chờ 3 / 7 ngày. F5 file so danh sách thô, cùng transaction. F6 chỉ nhận mức > 0, cỡ đọc được, giữ qua thời gian chờ. F7 luật thoát D5. F8 `decided_at`. F9 khoá datastore theo NAA / NFS. F10 dấu ngày riêng, chỉ leader. F11 giảm tiền theo tỷ lệ, không FK.
- Q1 nhãn "mức mỗi tháng", không luỹ kế. Q2 người làm không vào PDF. Q3 ghi trong hướng dẫn. Q4 không tính backup. A1–A4 chưa kiểm trên hạ tầng thật.
- Không chạy vòng Gate 1 thứ hai: các điểm chặn đã đổi thiết kế theo đúng hướng gợi ý; Gate 2 soi lại trên code.

## Gate 2 (23/12): PASS WITH CONCERNS → nhận hết
- F1 VM chuyển vCenter đếm đôi → dòng cũ bỏ, đề xuất lại ở vCenter mới. F2 đĩa nhiều datastore → cột `vm_snapshots.ds_count`, khác 1 thì không bao giờ xác nhận đĩa; ca VM đổi tên + chạy nơi khác ghi thành giới hạn.
- F3 đĩa xác nhận muộn → `late_saving` / `late_at`, tính vào tháng xác nhận. F4 VM biến mất không căn cứ đếm riêng `unsureCount`. F5 hook trong savepoint, lỗi không mất lượt quét; `report()` chạy trước khi ghi. F6 vCPU = 0 không phải "đã tắt". F7 lọc loại, bỏ nhánh chết, test index unique.
- Q1 còn nguồn không đọc được lúc kết luận → không xác nhận gì. Q2 giữ, tự ra khỏi số 12 tháng sau một năm. A1–A3 chưa kiểm vCenter thật.
- Vòng 2: F8 dòng không xác nhận bỏ `place` để lượt quét không nâng thành xác nhận; F9 `flush` trước savepoint. /simplify: một nhãn trạng thái, bỏ cột `first_seen`, dừng kiểm lại sau 1 năm; phần chưa sửa ghi ở HISTORY RL.
