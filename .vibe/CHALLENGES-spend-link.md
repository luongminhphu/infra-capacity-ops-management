## C-69 [Major] "Giá trị hợp đồng" trùng nghĩa với contract_value (= ngân sách); đợt theo %
- Nguồn: Gate 1
- Quyết định: Accepted → SL-1. Không gọi "giá trị hợp đồng"; số mới là "Lịch thanh toán" (scheduled = Σ amount đợt, cùng nghĩa plannedTotal). Ngân sách tái dùng định nghĩa contract_value (đưa vào helper, router payments gọi lại).
## C-70 [Major] Hợp đồng chưa khai đợt cho 0 / ok
- Quyết định: Accepted → helper trả noSchedule (số HĐ chưa có đợt); có HĐ, chưa đợt, chưa trả → mức na "chưa khai đợt".
## C-71 [Major] Tổng quan: tử số cả dự án, mẫu số hạng mục đã lọc; nhân N lần
- Quyết định: Accepted → so với budgetBase = ngân sách đầy đủ của đúng tập khoản Opex / dự án Capex có trong dòng lọc (gom theo id trước). Test dự án 2 hạng mục + lọc loại.
## C-72 [Major] Opex gia hạn / hợp đồng nhiều năm
- Quyết định: Deferred. Ghi giới hạn vào docs (tiền gán theo khoản Opex mà hợp đồng gắn).
## C-73 [Minor] Ca biên mức
- Quyết định: budget 0 & paid 0 → na; paid > budget → bad (kể cả budget 0); dùng shared/levels; không vẽ "trả / ký".
## C-74 [Minor] Trùng truy vấn paid ở renovation.it_money
- Quyết định: Accepted → it_money gọi helper.
## C-75 [Minor] PDF/Excel không có số mới; tính ở budget_json
- Quyết định: Accepted → chỉ budget_json gắn execution; ghi LOG / PR. Danh sách hợp đồng: helper theo id trang hiện tại.
