# ND-3: Nhân bản Opex, Capex, yêu cầu báo giá
## Bối cảnh cần biết
- Đọc `.vibe/PLAN.md` (mục *Sau Gate 1* đè lên quyết định phía trên) và CLAUDE.md quy tắc 5, 7, 12, 13. UI tiếng Việt có dấu; code, comment tiếng Anh. Thay đổi nhỏ nhất, dùng helper có sẵn.
- Các coder khác đang sửa file khác cùng cây làm việc: chỉ đụng file trong *Phạm vi*, không `git add / commit / stash / checkout`. Không sinh lại `api_client.js`, không sửa docs / CLAUDE.md.
- Test: `cd backend && /tmp/venv/bin/python -m pytest <file> -q -p no:cacheprovider`; không chạy cả bộ. pyflakes: `/tmp/venv/bin/python -m pyflakes <file>`.
- Căn hàng ô nhập theo skill `web-layout` (chủ sản phẩm từng phàn nàn ô bị lệch).
- Skill: `spend-module`, `web-layout`. Helper tên `uiCloneName(name, max)` do ND-1 thêm vào `ui.js` ngay lúc bắt đầu; nếu chưa có thì cứ gọi, đừng tự thêm.
## Phạm vi
- Được sửa: `frontend/js/views/spend.js`, `spend_capex.js`, `spend_quote.js`, `backend/tests/test_spend_clone.py` (mới). KHÔNG sửa backend/app, ui.js, css (cần css thì ghi vào báo cáo).
## Yêu cầu
1. Mỗi form nhận thêm `(…, prefill, from)`: `spOpenForm(null, spCloneOf(it, meta), it)`, `cpxOpenForm(null, cpxCloneOf(p, meta), p)`, `qtOpenForm(null, qtCloneOf(r), r)`. Trong form `v = it || prefill || mặc định`; KHÔNG thêm cờ clone vào các nhánh `it ?` (chúng phải tự đi đường tạo mới: POST, không rowVersion, không hoàn tác kiểu sửa). Tiêu đề "Nhân bản từ <mã>", khung ghi chú (cùng kiểu `osForm` ở owners.js) nói đã chép gì và không chép gì; focus + select ô tên.
2. `…CloneOf` là hàm thuần, whitelist trường, bỏ id loại / trung tâm chi phí không còn `active`:
   - Opex: categoryId, title, description, vendorId, billingCycle, amountNet, vatPct (nhiều kỳ → VAT kỳ cuối như form đang làm), costCenterId, ownerName, ownerEmail; status `planned`. Không: ngày, fiscalYear, periods, amountGross, contractRef, poRef, assets, contracts. Khoản gốc nhiều kỳ: kiểm `amountNet` của gốc là tổng các kỳ. Ghi chú có câu "Cùng hợp đồng, kỳ tiếp theo thì dùng Gia hạn." và nếu gốc có kỳ: nhắc tách kỳ lại.
   - Capex: name, description, costCenterId, ownerName, items (categoryId, description, vendorId, quantity, amountNet, vatPct, coverageYears, renewalPct, renewalAmount) KHÔNG `id`, không startDate. Không goLiveDate, fiscalYear, thiết bị.
   - Báo giá: title, workstream, description, estimateAmount, minQuotes. Không ngân sách gắn kèm.
   Tên qua `uiCloneName` đúng `maxlength` của ô.
3. Capex: ô "Số lượng" (số nguyên ≥ 1) thấy được trong `cpxItemRow`, đi qua `cpxCollect` và `cpxBodyOf`. Đọc `backend/app/spend/capex.py::apply_item` để ghi đúng nghĩa `quantity` × đơn giá hay thành tiền, và cho nhãn đúng nghĩa đó; "Xem trước Opex" và tổng tiền trên form phải khớp máy chủ.
4. Nút *Nhân bản* (icon `copy`): Opex và Capex trong `more` của `spActionsHtml` trước mục xoá, ở mọi trạng thái; báo giá trên thanh công cụ, ngoài điều kiện `qtLocked()`. Quyền: `spCan('editor')`. Lưu xong mở bản mới như đường tạo.
5. Khoá nút khi đang gửi nếu form chưa làm.
## Tiêu chí hoàn thành
- [ ] `test_spend_clone.py`: chạy ba hàm `…CloneOf` bằng node (kỹ thuật ở `tests/test_frontend_navigation.py:44`) với dữ liệu lấy từ API GET thật, kiểm đúng tập khoá, rồi POST body tương ứng thành công, bản gốc không đổi; `quantity` 3 giữ nguyên qua `cpxBodyOf`
- [ ] `tests/test_spend_opex.py tests/test_spend_capex.py tests/test_spend_quotes.py tests/test_frontend_*.py` pass
