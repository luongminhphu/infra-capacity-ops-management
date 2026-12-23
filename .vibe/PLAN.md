# PLAN — chuỗi "bớt nhập tay" (chủ sản phẩm chọn 23/12/2026)
Làm tuần tự, mỗi mục một PR. Merge: chủ sản phẩm duyệt trước cho mục 4 và 7 (24/12/2026, thẻ "Merge #407, tự merge cả mục 4 và 7"), merge khi test + /security-review đạt.

| Mục | Mô tả | Trạng thái |
|-----|-------|------------|
| 1 NB | Nhận thiết bị theo lô | done (#405) |
| 2 HD | Hộp đề xuất điền dữ liệu | done (#406) |
| 3 ND | Bộ nhân bản: tủ rack, Opex, Capex, gói báo giá, cửa sổ bảo trì lặp lại | done (#407) |
| 4 DD | Dán là điền: serial hoặc dòng Excel vào form thiết bị | done (#408) |
| 7 KT | Kiểm kê tủ bằng điện thoại | doing |

Bỏ, không đề xuất lại: 5 (nhật ký diễn tập khôi phục tự ghi), 6 (thanh lý khép vòng).

# Mục 7 KT — Kiểm kê tủ bằng điện thoại
**Mục tiêu**: đứng trước tủ, admin mở tủ trong ICO trên iPhone, quét mã vạch / QR trên máy; ICO so ngay với sơ đồ: máy có mặt, máy còn thiếu, máy thuộc chỗ khác, mã lạ. Bấm *Lưu kết quả* thì tủ ghi ngày kiểm kê gần nhất và số lệch.
**Ngoài phạm vi**: tự dời / tự xoá thiết bị; thiết bị thụ động và thiết bị đối tác (không có serial); chạy không mạng; in tem QR; xuất file; người không phải admin.

## Quyết định
- D1 Giải mã bằng `zxing-wasm` 3.1.9 bản reader (MIT, lõi zxing-cpp Apache-2.0), tự host ở `frontend/vendor/`: iOS Safari không có BarcodeDetector. Đo trên 128 ảnh nhãn giả lập (nghiêng, mờ, nhiễu): wasm đọc 61, `@zxing/library` thuần JS đọc 11, không đọc sai mã 1D nào.
- D2 WebAssembly cần `'wasm-unsafe-eval'` trong CSP. Không nới CSP của trang: giải mã chạy trong worker `/js/scan_worker.js`, chỉ riêng phản hồi file đó mang CSP có `'wasm-unsafe-eval'` (worker dùng CSP của chính nó). `Permissions-Policy` đổi `camera=()` → `camera=(self)`.
- D3 Ba đường nhập cùng một danh sách mã: camera trực tiếp (cần HTTPS), chụp ảnh nhãn (`<input type=file capture>`, chạy cả HTTP), gõ tay / máy quét cầm tay + Enter. Ảnh và video không rời điện thoại, chỉ gửi chuỗi mã.
- D4 Camera: một mã phải đọc giống nhau 2 khung liên tiếp mới nhận (Code 39 không có số kiểm tra); tắt camera khi đóng hộp thoại, khi hộp thoại đổi nội dung, khi trang ẩn; nút đèn nếu máy hỗ trợ.
- D5 So khớp ở máy chủ, một hàm `racks/check.py::compare(db, rack, codes, ticked)`. Mỗi mã sinh ứng viên: cả chuỗi, từng phần khi là URL / nhiều trường, bỏ tiền tố `S` (nhãn HPE / Cisco); so với `serial_key`, `serial_alias`, asset tag. Cả chuỗi trước, từng phần chỉ khi cả chuỗi không khớp và chỉ so SN; ưu tiên máy đang dùng, còn hơn một máy thì báo trùng.
- D6 Kết quả: `expected[]` (máy trong tủ, chưa thanh lý; `found` | `missing`, có / không có mã để quét), `extra[]` (máy có trong sổ nhưng ở tủ khác / chưa đặt / đã thanh lý), `unknown[]` (không có trong sổ, kèm nguồn nào biết serial đó qua `serial_index`). Quét serial của thành phần (controller) = thấy thiết bị cha.
- D7 Máy không có nhãn hoặc nhãn bị che: admin tích *Thấy tận mắt*, kết quả ghi rõ số máy đánh tay.
- D8 `POST /api/racks/{id}/check` `{codes, ticked, save}`, `require_admin`; `save=false` chỉ so. Lưu: 5 cột nullable trên `dc_rack` (`checked_at`, `checked_by`, `check_total`, `check_found`, `check_extra`) cho lần gần nhất + một dòng `audit_log` `racks.check` có danh sách thiếu / lạ. Không đổi vị trí thiết bị nào.
- D9 Đang quét dở: danh sách mã giữ ở localStorage theo tủ, mở lại thì tiếp tục; xoá khi lưu hoặc bấm *Làm lại*.
- D10 Xử lý lệch dùng form có sẵn: máy ở chỗ khác → `rkPlaceForm` tủ này; mã lạ → form *Thêm thiết bị* với ô *Dán là điền* điền sẵn mã.

## Tiêu chí
- [ ] `tests/test_rack_check.py`: khớp serial, alias, asset tag, URL QR, tiền tố S, thành phần → cha, tủ khác, chưa đặt, đã thanh lý, mã lạ + nguồn, không mã, đánh tay, trùng mã, giới hạn, lưu ghi 4 cột + audit, không lưu không ghi, 403 / 404
- [ ] test CSP: trang chủ không có `wasm-unsafe-eval`, `/js/scan_worker.js` có; `camera=(self)`
- [ ] Playwright với camera giả phát ảnh nhãn: đọc được mã, máy chuyển sang có mặt, lưu; 390 px không cuộn ngang, không lỗi CSP
- [ ] toàn bộ test, pyflakes, `/simplify`, `/security-review`

## Task
| ID | Mô tả | Phụ thuộc | Rủi ro | Trạng thái |
|----|-------|-----------|--------|------------|
| T-01 | `racks/check.py`, route, cột, CSP, test | — | Cao (schema, endpoint, CSP) | review |
| T-02 | Hộp thoại kiểm kê, worker quét, tài liệu | T-01 | TB | review |
