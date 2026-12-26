# RV-2, Gate 2 (26/12): PASS WITH CONCERNS
- F1 [Major] sự cố CPU đã có người nhận bị đóng cùng volume → Accepted: mở trước volume > 6 giờ thì để riêng, có test.
- F2 [Major] VM báo trước volume vài phút thì sự cố không thành của volume → Accepted: đổi nhãn mỗi vòng, có test.
- F3 [Minor] nguồn đã tắt vẫn báo chập chờn → Accepted; dồn tin lần đầu và giờ yên lặng > 6 giờ → chấp nhận, ghi tài liệu / PR.
- F4 [Minor] dựng CiResolver hai lần → Accepted; cache điểm sức khoẻ → Rejected: cả trang 25 ms trên demo.
- F5 [Minor] docstring ngược → Accepted.
