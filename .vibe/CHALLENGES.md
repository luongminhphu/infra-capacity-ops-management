# CHALLENGES — DX-6 Vòng đời → ngân sách khép vòng (21/12)
Gate 1 (Fable): PASS WITH CONCERNS, không Blocker.
- Q1 [hóc búa] `replaces_id` chỉ 1:1, dòng kế hoạch thường "3 cũ → 2 mới" → Accepted: bỏ `replaces_id`, một bảng `capex_asset` vai `replaced` / `new`, cũ ↔ mới suy qua Capex (D1).
- F1 [Major] luật "chưa thanh lý" chặn vòng đời thật → Accepted: PUT `{role, add, remove}`, chỉ kiểm id thêm mới, máy thanh lý được thêm / gỡ (D4).
- F2 [Major] nhập lại Excel đổi tên làm liên kết dính dòng cũ → Accepted D9 (carry + repoint + test).
- F3 [Major] ghép serial mơ hồ / rác → Accepted D2 (helper duy nhất, `usable_serial`, ưu tiên chưa thanh lý, mơ hồ bỏ qua + báo).
- F4 [Major] dòng đã áp dụng trước bản này không có liên kết → Deferred (không đếm được production; tính năng áp dụng từ 17/12; khối Capex thêm tay; ghi PR + hỏi chủ SP).
- F5 [Major] lộ mã / tiền, tiền dễ hiểu sai, nhiều phiên bản → Accepted D5 (nhánh backend, cờ cho người không quyền, `deviceCount` + nhãn "cả dòng / cả dự án", phiên bản mới nhất mỗi năm, test JSON thô).
- F6 [Minor] PUT ghi đè / thiếu audit → Accepted (add / remove + audit `spend.capex.assets`).
- F7 [Minor] SQLite không CASCADE → Accepted D10.
- F8 [Minor] refresh đầu đánh dấu updated, dossier bỏ sót máy không serial → Accepted ghi PR; dossier Deferred.
- Q2 thanh lý trước apply → vẫn ghi (D3). Q3 gỡ tay khỏi Capex khi dòng kế hoạch còn liệt kê → chấp nhận: khối kế hoạch hiện `appliedCode` của dòng, khối Capex theo bảng nối.
- A3 khôi phục file cũ → test (D11). A4 tờ trình AI → kiểm `proposal_doc` không nhận chi tiết (D6). A1 / A2 dữ liệu production → không kiểm được ở cloud.

Gate 2 (Fable): PASS WITH CONCERNS, không Blocker.
- F1 [Major] `assetId` đóng băng trỏ dòng cũ đã `removed` sau nhập lại Excel đổi tên → Accepted: helper theo dòng sống khi serial có đúng một dòng sống (test dòng 4).
- F2 [Minor] `dcSwapRows` thiếu chốt khi pod cũ trả item không có khoá → Accepted (`|| []`).
- F3 [Minor] `_lifecycle` tính cả dòng đã bỏ tick → Accepted: lọc `included`.
- F4 [Minor] PUT assets không khoá → Rejected (hậu quả hiển thị, gỡ tay được; ghi PR).
- F5 [Minor] khôi phục file trước DX-6 trên SQLite giữ dòng nối cũ → Accepted: xoá `capex_asset` khi khôi phục `dc_assets` / `capex_projects` mà file không có bảng nối (test ghi đè).
- Q1 dọn dữ liệu sai cũ → không cần (tính năng mới, chưa có dữ liệu). Q2 bản nháp mới nhất bỏ dòng → giữ D5 "mới nhất", ghi PR. A2 xác nhận: `replace` không thuộc `USER_SOURCES`.
