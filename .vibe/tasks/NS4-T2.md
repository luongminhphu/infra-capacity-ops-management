# NS4-T2: Giao diện nhập file AOP của FAD + tài liệu
## Mục tiêu
Trên trang Tài chính → Ngân sách → Ngân sách năm sau (`frontend/js/views/spend_plan.js`), kế hoạch nháp có nút "Nhập file FAD" mở hộp
thoại: chọn file → xem trước → chỉnh lựa chọn → nhập. Dùng 2 hàm API đã sinh `api.spendPlans.importFadPreview` / `importFadCommit`.
## Bối cảnh cần biết
- PLAN.md mục NS-4 (D-NS4-1..13); backend đã xong ở `backend/app/spend/aop_import.py` (đọc `preview()` để biết đúng các khoá trả về,
  và `commit()` để biết `choices`: `{sha256, rowVersion, unit, categories: {tên nhóm: categoryId}, rows: {"<số dòng>": {action: ico|fad|skip, target: [lineIds]}}, confirmScale}`;
  dòng không gửi dùng `defaultAction` / `suggest`). Route nhận multipart: preview `file` + `unit` (tuỳ chọn); commit `file` + `choices` (chuỗi JSON).
- Mẫu hộp thoại nhập Excel có sẵn: `frontend/js/views/spend_import.js` (uiDropzone, FormData, preview → commit). Làm theo cùng kiểu.
- Quy tắc CLAUDE.md: 5 (tiếng Việt có dấu, ngắn), 6 (MASTER §6, skill `web-layout`: nhãn một dòng, không cuộn ngang 390 px, `uiDropzone`),
  7 (mọi chuỗi từ file / server qua `esc()`), 12 (CSS mới vào cuối `modules.css`, dùng helper có sẵn `spMoney`, `uiPanelDialog`, `uiSetStatus`, `uiPill`/`uiTag`…),
  13 (chỉ gọi qua `api.*`, không chuỗi `/api/`).
- Skill: `web-layout`, `spend-module`.
## Phạm vi
- Được sửa: `frontend/js/views/spend_plan.js`, `frontend/css/modules.css` (nếu cần, thêm cuối file), `docs/huong-dan-chi-tiet.md` (mục Kế hoạch năm sau / Ngân sách năm sau).
- KHÔNG sửa backend, `api_client.js`.
## Yêu cầu chi tiết
1. `BP_SOURCE.fad = 'FAD'`; mọi chỗ `l.source === 'new'` / `isNew` coi `fad` như `new` (sửa được tiêu đề, loại, loại chi phí, số; xoá được). Dòng có
   `l8Code` hiện "Mã L8: …" trong chi tiết dòng (`bpOpenLine`) và một `uiTag` nhỏ "L8" ở danh sách.
2. Nút "Nhập file FAD" cạnh "Làm mới gợi ý" khi kế hoạch nháp + quyền sửa (`editable`).
3. Hộp thoại bước 1: `uiDropzone` file .xlsx → gọi preview → bước 2:
   - Dòng tóm tắt: số dòng, đơn vị phát hiện (hoặc "Không thấy dòng Đvt — chọn đơn vị"), select đơn vị (đổi → gọi lại preview với `unit`),
     "Số FAD là trước VAT" theo `fadAmounts` (net → "trước VAT", gross → "sau VAT", novat → "không VAT"), VAT áp cho dòng mới `vatPct`.
   - Tổng: FAD sau quy đổi, kế hoạch ICO hiện tại, ICO đã nhận số FAD, ICO Opex chưa là đích; `scaleWarning` → hộp cảnh báo + ô xác nhận (bắt buộc tick mới nhập).
   - `replaceCount` > 0 → câu "N dòng FAD hiện có sẽ được thay (sửa tay trên đó sẽ mất)."
   - `errors` → danh sách lỗi, khoá nút Nhập. `skipped` → một dòng ghi chú.
   - Bảng nhóm: tên nhóm, số dòng, select loại chi phí (`categories`, mặc định `categoryId`; bắt buộc chọn nếu nhóm có dòng `fad`).
   - Bảng dòng (cuộn dọc trong hộp thoại, ≤ 2000 dòng): Dòng · Mã L8 · Nội dung · Số tiền (spMoney của `amountNet`) · Lựa chọn (select ico / fad / skip với nhãn
     "Ghi vào dòng ICO" / "Thêm dòng FAD" / "Bỏ qua"; `fad` bị vô hiệu khi có `suggest` hoặc `blockedBy`) · Đích (khi ico: select các dòng ICO từ `lines`
     (tiêu đề · nguồn · số), mặc định dòng đầu của `suggest`; gửi `target: [id]` — backend gom committed + renewal của cùng khoản).
     Lọc nhanh: Tất cả / Ghi vào ICO / Thêm dòng / Bỏ qua. Ở 390 px bảng thành thẻ (theo mẫu bảng responsive có sẵn trong spend_*.js).
   - Nút "Nhập vào kế hoạch" → commit; thành công: đóng, vẽ lại kế hoạch từ dữ liệu trả về, thông báo "Đã nhập: thêm N, ghi vào M dòng ICO, bỏ qua K, thay R".
     Lỗi 400 / 409 → hiện thông báo của server trong hộp thoại (409 file khác / kế hoạch đổi → gợi ý xem trước lại).
4. Tài liệu `docs/huong-dan-chi-tiet.md`: mục ngắn "Nhập file AOP của FAD" ở phần Ngân sách năm sau: cấu trúc file nhận (sheet Ngân sách, L8 Code, cột Y<năm>, Đvt),
   ba lựa chọn, dòng FAD không sinh Opex / Capex khi Áp dụng và không có số thực tế, nhập lại thay dòng FAD, khấu hao mặc định bỏ qua, Làm mới giữ số đã nhập.
## Tiêu chí hoàn thành (phải chạy được)
- [ ] `cd backend && /home/user/venv/bin/python -m pytest tests/test_frontend_api_usage.py tests/test_api_catalog.py tests/test_report_center.py -q` pass
- [ ] `node --check frontend/js/views/spend_plan.js`
- [ ] Không chuỗi `/api/` mới trong view; mọi giá trị từ server qua `esc()`
## Ghi chú / bẫy đã biết
- Hook Impeccable chạy sau mỗi lần sửa file giao diện: lỗi thật thì sửa.
- Không dùng `type="date"`; không hard-code màu (token CSS).
- Opus sẽ tự chạy demo + ảnh 1440 / 390 sau khi bạn xong.
