# VN, Gate 1 và Gate 2 (26/12): PASS WITH CONCERNS, mọi góp ý đã xử lý
- Gate 1 F1–F10 → Accepted hết: hạn giờ QueryNetworkHint, giữ card khi đọc lỗi, NIC tham chiếu từ CI, bỏ uplink, cắt chuỗi + esc, ghép theo device key, đọc tách, baseline chỉ VM bật, `vmsWithNic`, card không cắm.
- Gate 2 F1 [Major] danh sách VLAN trunk dài vượt 255 ký tự trên PostgreSQL → Accepted: cột `vlan` là Text, không cắt; test 70 VLAN.
- F2 thứ tự host có thể không xoay → Accepted: ngẫu nhiên. F3 switch hàng xóm cũ không có tuổi → Accepted: bỏ sau 24 giờ hoặc khi mất link. F4 "VLAN PVLAN" → Accepted.
- F5 pod cũ ghi đè card trong lúc rollout → tự hết sau rollout, ghi trong PR.
# IP360, Gate 1 hai vòng và Gate 2 (26/12): PASS WITH CONCERNS, mọi góp ý đã xử lý
- Gate 2 F1 [Major] cờ ghép theo tên mất ở liên kết chạm đối tượng đang xem → Accepted: `_Walk.weak_ids`, test với tâm host, máy chủ, datastore, VM.
- F2 nhãn gắn sai ô → Accepted cùng F1. F3 CI không còn thấy vẫn vẽ liên kết cũ → Accepted: nhánh rỗng, ẩn sơ đồ.
- F4 trường IPAM thừa → Accepted, bỏ `comment`. F5 nguồn Sophos chặn ở một nơi → Accepted: lọc ở `_readable`, trang nói rõ có nguồn không được xem (`closed`).
- Q1 người chỉ có `capacity` thấy ô máy chủ vật lý → giữ, giống `/impact`; không trả serial riêng.
