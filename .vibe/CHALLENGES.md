# LK-3 Gate 1 (26/12/2026): PASS WITH CONCERNS, 7 Major, 2 Minor
| | Vấn đề | Quyết định |
|---|---|---|
| F1 | Hop cache theo host, D8 / D9 theo VM; thiếu số hàng đợi gây TypeError | Nhận: ghép ở lớp ngoài, trường `vmMs` riêng, test |
| F2 | D9 đổi tập VM chậm của mảng NFS | Nhận: ghi là đổi có chủ đích, chỉ NFS, test |
| F3 | Mẫu số lẫn số cũ, thiếu VM không rõ tên, nhiều extent | Nhận cả ba |
| F4 | Pass mới có thể đói hoặc ăn vào CPU giờ | Nhận: đọc theo datastore chậm trước, vẫn trong 60 %; chưa có log thật nên giữ tắt mềm khi hết ngân sách |
| F5 | Gộp hai phần trăm vượt 100 %; bỏ chính VM | Nhận |
| F6 | Tên VM trong việc nên làm dễ hiểu là nguyên nhân | Nhận: thêm điều kiện 2/3 IOPS mảng, nâng ngưỡng |
| F7 | Trung bình 15 phút so với tức thời | Nhận: chỉ hiện hai số |
| F8 | `share` lưu sẵn lệch; "thường ngày" sai nghĩa | Nhận: bỏ cả hai; giữ bảng (lịch sử không bù lại được, LK-4 cần) |
| F9 | Dọn nguồn mồ côi, FlexVol không có lịch sử | Nhận |
| Q1, Q2 | Chưa thử counter trên vCenter thật | Không có vCenter thật ở đây; bằng chứng là danh mục counter trong simulator govmomi và telegraf; thiết kế chịu được khi thiếu |
| Q3 | Cắt phần lịch sử VM đứng đầu | Không cắt: ghi sớm mới có lịch sử |

# LK-3 Gate 2 vòng 1 (26/12/2026): PASS WITH CONCERNS, 2 Major, 5 Minor
| | Vấn đề | Quyết định |
|---|---|---|
| F1 | Lịch sử 30 ngày lấy trung bình ngày rồi tra VM đứng đầu theo giờ | Nhận: một mức cho cả ba chuỗi (thô hoặc giờ), không bao giờ mức ngày; route tối đa 30 ngày; test |
| F2 | Ghi VM đứng đầu khi datastore mới đọc một phần | Nhận: `loadWhole` = datastore đọc được ≥ 80 % VM đang bật, tính trên mọi VM (cả phần bị cắt); test |
| F3 | ActiveCluster: tải VM so với một bản của volume | Nhận: so với tổng IOPS các bản, hộp thoại ghi chú |
| F4 | `for_vm` không có `hops` tính phần trăm trên VM của một host | Nhận: đọc đường đi với toàn bộ inventory |
| F5 | Lời văn sai ngữ cảnh (cả mảng, NFS, vSAN) | Nhận |
| F6 | Kích thước `ds_top_vm` khi poll 5 phút; VM ở hai datastore lấy max | Nhận: ghi cách nhau ≥ 14 phút, cộng theo lượt; trùng tên trong một vCenter: chấp nhận |
| F7 | JS mới gặp API cũ lúc rollout | Nhận |
| Q1 | NFS ghi chậm bị đọc nhanh che | Nhận: lấy chiều chậm hơn ở cả VM và mảng; test |

# LK-3 Gate 2 vòng 2 (26/12/2026): PASS WITH CONCERNS, 4 Minor
N1 (so hai chiều chậm có thể khác chiều): câu chữ nêu rõ chiều của mảng; lưu chiều của VM hoãn. N2, N3, N4: đã sửa.
