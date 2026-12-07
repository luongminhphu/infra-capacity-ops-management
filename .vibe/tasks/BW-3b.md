# BW-3b: Sửa theo Gate 2 của BW-1 + BW-3 (backend)

## Mục tiêu
Sửa các finding C-97..C-103, Q2, A4 trong `.vibe/CHALLENGES-budget-wizard.md`. Hành vi khác giữ nguyên.

## Bối cảnh
- Đọc C-82, C-83, C-87, C-88, C-91, C-97..C-103 trong CHALLENGES.
- Một agent khác đang sửa frontend song song. KHÔNG đụng `frontend/`.
- Quy tắc CLAUDE.md áp dụng: 8, 11, 12.

## Phạm vi
- Được sửa:
  - `backend/app/spend/workflow.py`
  - `backend/app/spend/importer.py`
  - `backend/app/routers/spend_import.py`
  - `backend/tests/test_spend_workflow.py`
  - `backend/tests/test_spend_import_contracts.py`
- KHÔNG sửa: schema / models, router khác, frontend.

## Yêu cầu
1. **C-97, kế thừa hợp đồng theo chuỗi gia hạn.**
   - Phạm vi: Opex không có hợp đồng riêng nhưng có `renewed_from_id`.
   - Đi ngược chuỗi tối đa 5 bậc, dừng ở dòng gần nhất có hợp đồng. Dùng các hợp đồng đó (kèm đợt và chứng từ) như hợp đồng của dòng để tính bước contract / schedule / payment / docs.
   - Mỗi bước này có `note` "Hợp đồng ở <mã Opex nguồn>".
   - `next` trỏ `ct-goto` tới hợp đồng nguồn như thường.
   - Không tính note phủ % cho dòng kế thừa.
   - Không thêm truy vấn theo từng dòng: nạp chuỗi theo lô, mỗi bậc một truy vấn cho cả lô (≤ 5).
   - Nguồn kế thừa là Capex (`capex_project_id` có hợp đồng, không có `renewed_from`): giữ C-83 (optional + note).
2. **Q2, điều kiện next "Gia hạn".**
   - Thêm điều kiện `billing_cycle != 'one_time'`.
   - Giữ điều kiện `status == active` và `daysLeft <= reminderDays`. Đã quá hạn vẫn được gia hạn, giống nút hiện có.
3. **A4:** `filter_ids` dùng `flows.get`; dòng thiếu thì bỏ.
4. **C-98, importer kind `contract`.**
   - Các khoá `paidAt`, `paidAmount`, `amount` chỉ khớp chính xác alias đã chuẩn hoá, không qua lượt "chứa". Các khoá khác giữ nguyên.
   - Preview trả `headers` = ánh xạ khoá → tiêu đề gốc trong file, ngoài `columns` sẵn có.
   - Test: file có cột "Ngày thanh toán dự kiến" (không có cột "Ngày trả") → không đợt nào thành `paid`.
5. **C-99:** có `paidAmount` hoặc `paymentRef` mà thiếu `paidAt` → dòng `error` "Thiếu ngày trả".
6. **C-100.**
   - Số tiền đợt `amount <= 0` → lỗi dòng.
   - `paidAmount` khác `amount` → vẫn nhập, nhưng thêm cảnh báo vào `reason`, kiểu "Đã trả khác số tiền đợt".
   - Cùng hợp đồng (cùng khoá gộp) mà NCC khác nhau giữa các dòng có NCC → cả hợp đồng `error`.
   - Dòng đầu trống NCC thì lấy NCC của dòng sau.
   - Cột "Đợt" là số → tiêu đề "Đợt N".
   - Câu trong template `spend_import.py` sửa thành "Ngày trả phải trước hôm nay".
7. **C-101:** kiểm trùng hợp đồng chỉ truy vấn các hợp đồng của các Opex / Capex xuất hiện trong file, chỉ lấy các cột cần dùng.
8. **C-103, test.**
   - `test_query_count_is_fixed`: cả 1 dòng lẫn 30 dòng đều có hợp đồng, đợt paid và một dòng `renewed_from`. Số truy vấn bằng nhau.
   - Lọc `step`: thêm ca trang 2 và ca `step=done`.
   - Kế thừa:
     - A `renewed` có hợp đồng 3 đợt (1 paid, 2 pending);
     - B gia hạn từ A, C gia hạn từ B;
     - B và C ra `current = payment`, next `ct-goto` hợp đồng của A, note chứa mã A;
     - summary không đếm B / C vào `done`.
   - Importer:
     - hai dòng cùng hợp đồng, một dòng lỗi → cả hợp đồng `error` và không tạo gì;
     - ca C-99;
     - ca NCC khác nhau.

## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests/test_spend_workflow.py tests/test_spend_import_contracts.py tests/test_spend_import.py tests/test_spend_legacy.py -q -p no:warnings` pass.
- [ ] `timeout 1500 python -m pytest tests -q -m "not slow" -p no:warnings` pass; báo dòng tổng kết cuối.
- [ ] `python -m pyflakes` các file app đã sửa sạch.
- Không commit.
