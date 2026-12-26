# IP360, Gate 1 hai vòng và Gate 2 (26/12): PASS WITH CONCERNS, mọi góp ý đã xử lý
- Gate 2 F1 [Major] cờ ghép theo tên mất ở liên kết chạm đối tượng đang xem → Accepted: `_Walk.weak_ids`, test với tâm host, máy chủ, datastore, VM.
- F2 nhãn gắn sai ô → Accepted cùng F1. F3 CI không còn thấy vẫn vẽ liên kết cũ → Accepted: nhánh rỗng, ẩn sơ đồ.
- F4 trường IPAM thừa → Accepted, bỏ `comment`. F5 nguồn Sophos chặn ở một nơi → Accepted: lọc ở `_readable`, trang nói rõ có nguồn không được xem (`closed`).
- Q1 người chỉ có `capacity` thấy ô máy chủ vật lý → giữ, giống `/impact`; không trả serial riêng.
