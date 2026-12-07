# DOC-1: Checklist đợt thanh toán lấy file từ Hồ sơ chứng từ

## Mục tiêu
Trên checklist của một đợt thanh toán đang chờ hồ sơ (`pending`), mỗi dòng còn thiếu file có nút "Chọn từ hồ sơ". Nút này liệt kê các tài liệu đã tách trong Hồ sơ chứng từ gắn với:
- chính đợt đó, hoặc
- hợp đồng của đợt, hoặc
- khoản Opex / dự án Capex của hợp đồng.

Tài liệu khớp loại với dòng checklist được xếp lên đầu. Chọn một tài liệu thì bản sao được gắn vào dòng checklist.

## Bối cảnh
- Hiện chỉ trang Hồ sơ chứng từ có gợi ý: `GET /api/doc-bundles/{code}/payment-suggest?payment_id=`, và chỉ khi hồ sơ gắn thẳng vào đợt. Gắn bản sao dùng `POST /api/doc-bundles/{code}/attach-to-payment {itemId, documentId}`, tái dùng `spend_payments.attach_bytes` (chỉ đợt `pending`, có audit).
- Người dùng gắn hồ sơ vào khoản Opex (`doc_links.opex_id`), nên checklist không thấy file.
- Quy tắc CLAUDE.md:
  - 7: `require_spend("viewer")` cho endpoint đọc mới; escape mọi chuỗi.
  - 8: không N+1.
  - 11: test có số liệu.
  - 12: dùng lại logic khớp loại của `payment_suggest`, đưa về một helper chung, không chép.
- Skill: `spend-module`.

## Phạm vi
- Được sửa:
  - `backend/app/routers/spend_docs.py`;
  - `backend/app/spend/doc_bundles.py` (helper);
  - `frontend/js/views/spend_payment.js`;
  - `frontend/js/views/spend_docs.js` (tái dùng `dbFileBtns` / quick view `data-db-view`);
  - `frontend/css/modules.css` (cuối file);
  - test mới `backend/tests/test_doc_bundles_payment_pick.py`, hoặc thêm vào test doc bundles sẵn có.
- KHÔNG sửa: schema, quyền, `attach_bytes`.

## Yêu cầu
1. **Backend: endpoint `GET /api/doc-bundles/for-payment/{payment_id}`** (viewer)
   - Đăng ký trước các route `/{code}`; kiểm thứ tự route.
   - Đợt không tồn tại → 404.
   - Lấy các bundle có `DocLink` tới:
     - `payment_id`;
     - `contract_id` của đợt;
     - `opex_id` / `capex_project_id` của hợp đồng (nếu có).
     Gom bằng một truy vấn với `or_`.
   - Lấy item hiện hành (`superseded_at IS NULL`, `file_id IS NOT NULL`) của các bundle đó trong một truy vấn.
   - Trả về:
     - `{"payment": {id, seq, status}, "lines": [{id, name, required, hasFile}], "items": [{bundleCode, bundleTitle, itemId, title, category, categoryLabel, pageFrom, pageTo, fileName, matchDocumentIds: [...]}]}`;
     - `matchDocumentIds` = các dòng checklist khớp loại, dùng cùng quy tắc khớp tên với `payment_suggest`. Đưa quy tắc này về một hàm chung, vd `doc_bundles.match_lines(category, lines)`, và cho `payment_suggest` dùng lại.
   - Sắp item: bundle mới trước, rồi theo `seq`.
2. **Frontend** (`spend_payment.js`)
   - Đợt `pending`, quyền editor: dòng checklist chưa có file có thêm nút "Chọn từ hồ sơ" cạnh "Đính kèm".
   - Bấm nút mở hộp thoại (`uiDialog`), nạp `for-payment` một lần cho mỗi lần mở.
   - Hộp thoại liệt kê tài liệu:
     - tài liệu có `matchDocumentIds` chứa dòng đang chọn xếp trước, gắn `uiTag('Khớp loại')`;
     - mỗi tài liệu có tên, loại, mã hồ sơ, nút xem nhanh (`data-db-view`, cần `data-db-pages` và `data-db-name`, giống `dbFileBtns`) và nút "Gắn vào dòng này".
   - "Gắn vào dòng này" gọi `attach-to-payment` với `bundleCode` của item, rồi đóng hộp thoại và tải lại checklist (dùng hàm reload sẵn có của trang đợt).
   - Không có tài liệu nào thì hiện `uiEmpty`, kèm hướng dẫn: "Gắn hồ sơ vào hợp đồng / khoản Opex ở Hồ sơ chứng từ, rồi tách file."
   - Module Hồ sơ chứng từ cùng gói `spend`, nên listener `data-db-view` đã có sẵn ở `spend_docs.js`.
3. **Test backend**, có số liệu cụ thể:
   - Bundle gắn Opex của hợp đồng, có 2 item `contract` và `invoice` đã tách; checklist có dòng "Hóa đơn GTGT".
     - `for-payment` trả 2 item;
     - item `invoice` có `matchDocumentIds` là id dòng "Hóa đơn GTGT".
   - Bundle gắn hợp đồng khác thì không xuất hiện.
   - Viewer đọc được; người không có quyền spend nhận 403.
   - `payment_suggest` cũ vẫn pass.
   - Xem fixture tạo bundle / tách trong test doc bundles sẵn có (`grep -l doc-bundles backend/tests`).

## Tiêu chí hoàn thành
- [ ] `cd backend && python -m pytest tests -q -m "not slow" -p no:warnings -k "doc or payment or spend"` pass, và test mới pass.
- [ ] `python -m pyflakes` các file .py đã sửa sạch; `node --check` các file JS đã sửa.
- [ ] `test_owner_access` pass (route mới không lọt owner scope).
- [ ] Demo (web-layout `run_demo.sh`; mật khẩu đọc từ `$S/demo_pass`, không in; `S=/tmp/claude-0/-home-user-infra-capacity-ops-management/d2c4499f-a6a7-5eaa-8abd-27d974bad1e7/scratchpad`; có thể tham khảo `$S/qv.js` để tạo Opex + bundle 2 trang gắn Opex rồi tách):
  - tạo hợp đồng cho Opex đó;
  - thêm 1 đợt (checklist mặc định);
  - mở đợt, bấm "Chọn từ hồ sơ" ở dòng "Hóa đơn GTGT", gắn;
  - kết quả: dòng có file.
  - Chụp `$S/doc1-*.png` ở 1440 / 390.
- Không commit. Báo cáo: file sửa, kết quả kiểm chứng, sai lệch.
