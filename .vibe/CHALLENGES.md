# RV-1, Gate 1 (26/12)
- F7 [Major] fastapi ≥ 0.118 giữ phiên DB tới khi client nhận hết response (đo: 3,00 s so với 0,01 s) → Accepted: `Depends(get_db, scope="function")` mọi nơi + test chặn chỗ quên.
- F8 [Major] nhóm test cố định bỏ sót file mới → Accepted: chia theo thứ tự file mod 4.
- F9 [Major] test đỏ theo lịch chặn bản vá → Accepted: `skip_tests` khi chạy tay; thử ngày 01/01/2027 thấy 9 test hỏng vì dữ liệu test, ứng dụng không sai → cố định ngày ở conftest.
- F12 [Minor] starlette mới từ chối ô form > 1 MB với 400 → Accepted, ghi vào PR.
# RV-1, Gate 2 (26/12): PASS WITH CONCERNS
- F1 [Major] chia 4 phần chưa chứng minh → chạy đúng 4 lệnh của CI: 4.171 đạt, 7 bỏ qua; merge chỉ sau khi 4 job trên PR xanh. Băm tên file: Rejected, bốn phần đều đạt.
- F2 build khẩn bị lượt push mới huỷ → ghi trong hướng dẫn. F3 tiến trình con thấy giờ thật → chấp nhận. F5 → ghim pydantic.
