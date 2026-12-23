# CHALLENGES
## Gate 1 mục 4 DD (PASS WITH CONCERNS, 5 Major, 4 Minor)
- F1 Accepted: "SN đã có trong sổ" đọc thẳng `dc_assets`, không qua `serial_index`.
- F2 Accepted: chỉ ô có cột và có giá trị mới là dữ liệu của dòng; nhóm "Khác" do thiếu cột bị bỏ.
- F3 Accepted: một ô luôn là serial; cột nhớ chỉ áp khi số ô vừa, ô SN hợp lệ, không ô khác là serial đã biết, ngày đọc được; form nói rõ và có nút quên.
- F4 Accepted: báo khi chỉ mục không được dựng trong 24 giờ.
- F5 Accepted: thêm alias tiêu đề của file ICO xuất, chỉ cho đường dán (Gate 2 F1–F3).
- F6 Accepted: từ chối SN dạng số mũ. Ngày kiểu Mỹ mơ hồ: form hiện ô lấy từ đâu, người dùng kiểm.
- F7, F8, F9 Accepted. Q1: khi đọc theo cột nhớ, nguồn thắng dòng dán.
## Gate 2 mục 4 DD (PASS WITH CONCERNS, 3 Major, 3 Minor)
- F1, F2, F3 Accepted: alias mới và luật Site / Vị trí làm nhập Excel đổi tên, nhóm, vị trí thiết bị cũ → chỉ dùng cho đường dán (`_PASTED_FIELD_OF`), nhập Excel giữ nguyên, có test.
- F4 Accepted: dán lần sau thay hẳn nội dung ô. F5 Accepted: SN trong form khác SN dán thì không điền gì. F6 Accepted: Nhóm lấy theo loại.
