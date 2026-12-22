# RG — Gate 1 (22/12/2026): PASS WITH CONCERNS, không có Blocker
- F1 [Major] luật site hai nguồn khác nhau → Accepted, D8b + test.
- F2 [Major] màu ghi cứng ngoài sprite → Accepted, D5b, T-05.
- F3 [Major] nhãn không đi qua `calc.elevation` → Accepted, D6b + test.
- F4 [Major] số có thể lệch trang Thiết bị / báo cáo 5 năm → Accepted, D8c + test.
- F5 [Minor] sprite: cache, nguồn sinh, metadata lạ → Accepted, D1b.
- F6 [Minor] thời gian dựng PDF → Accepted một phần, D7b (trên 30 tủ bỏ bản vẽ lớn); đo khi code. Chưa đo trên pod thật.
- F7 [Minor] PNG dựng lúc chạy → Accepted, D9b (file tĩnh).
- F8 [Minor] bẫy trong mã mẫu → Accepted, D3b, D6b, D7b; chép vào brief.
- Q1 giữ bản vẽ trong danh mục (chủ SP xin "danh mục thiết bị, tủ rack"); Q2 → D7b; Q3 → D3b; Q4 Excel không có mã hợp đồng.
- A5 `<use>` file ngoài qua App Proxy: chưa thử được ở cloud, thử sau khi deploy.

# RG — Gate 2 (23/12/2026): PASS WITH CONCERNS, không có Blocker
- G1 [Major] thời gian PDF đo trên tủ thưa, `elevation.pdf` không có trần → Accepted: trần 20 tủ cho hình chi tiết, trên đó vẽ khối trơn; hình nhỏ chi tiết khi ≤ 6 tủ. Đo lại với 20 máy / tủ: danh mục 4 tủ 10,0 giây, 20 tủ 29,5 giây, 21 tủ 11,6 giây; bản vẽ 20 tủ 19,9 giây, 60 tủ 30,3 giây.
- G2 [Minor] thụ động cả thân nhìn từ sau thành lưng máy chủ → sửa (Python + JS) + test.
- G3 [Minor] tên tấm trong JS không so với sprite → thêm test.
- G4 [Minor] U / W theo loại không theo `qty` và lệch tổng tủ → sửa: U chỉ cộng dòng có trên tủ, W nhân `qty`; test tổng U = tổng `usedU`.
- G5 [Minor] cột Site trái phạm vi → sửa: thiết bị trên tủ lấy mã site của tủ.
- Q2 giữ mặt sau trong danh mục (như bản mẫu đã gửi).
