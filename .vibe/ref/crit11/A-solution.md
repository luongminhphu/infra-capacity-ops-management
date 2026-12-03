# Assessment A — Giải pháp & báo giá (`#/solution`, `/quotes`, `/cases`)

Ảnh chụp: `crit11/A3/solution*-{d,m}.png`. Dữ liệu demo:
- **Chuẩn hoá BOM:** form trống, chưa có file. Đây là trạng thái lần dùng đầu.
- **Báo giá hãng:** có **1 báo giá demo** (DEMO Dell PowerEdge R770, 71.600,00 USD, “Đã kiểm tra”).
- **Phương án giải pháp:** **trống**, chưa có hồ sơ.

Khối kết luận `uiVerdictBand` của trang chi tiết báo giá / hồ sơ (`solution.js:128`, `:315`) **không chấm**, vì không mở chi tiết. Không cuộn ngang ở 390 px.

## Điểm heuristic (tổng 26 / 40)

| # | Heuristic | Điểm | Lý do một dòng |
|---|---|---|---|
| H1 | Trạng thái hệ thống | 3 | Dropzone đổi thành tên file khi đã chọn, báo giá có nhãn “Đã kiểm tra”. Nút “Xuất Excel” khoá mà không nói vì sao. |
| H2 | Khớp với thực tế | 3 | Đúng ngôn ngữ pre-sale (BOM, CCW, One Config, list / net, TCO). Còn lẫn Anh – Việt: “quote”, “No …”, “NONE”, “Factory Integrated”. |
| H3 | Quyền kiểm soát | 3 | Dòng bảng mở bằng bàn phím (`tabindex`, `role="link"`), không thấy chỗ nào bẫy người dùng. |
| H4 | Nhất quán & chuẩn | 2 | Chuẩn hoá BOM có dropzone viết tay, icon file và cao hơn. Báo giá hãng dùng `uiDropzone`, icon upload. Phương án giải pháp tạo bằng form nội tuyến, hai tab kia tạo bằng tải file. |
| H5 | Phòng lỗi | 3 | Giới hạn VAT 0–20, `accept` lọc loại file, có ghi chú “PDF cần có kẻ bảng (không phải bản scan)”. |
| H6 | Nhận ra hơn nhớ | 3 | Câu dẫn mỗi tab nói rõ đầu vào → đầu ra. Placeholder ghi chú có ví dụ. |
| H7 | Linh hoạt & hiệu quả | 2 | Không có tìm / lọc trong danh sách báo giá và hồ sơ. Khi số báo giá hãng lên vài chục thì khó tìm. |
| H8 | Thẩm mỹ & tối giản | 3 | Bảng báo giá sạch, số căn phải kiểu vi-VN. Form BOM có một ô VAT đứng lẻ một hàng. |
| H9 | Nhận diện & phục hồi lỗi | 2 | Lỗi đọc file không kiểm được vì demo không có file sai. Trạng thái trống của Phương án giải pháp không có bước tiếp. |
| H10 | Trợ giúp & tài liệu | 2 | Câu dẫn dài 4 dòng ở tab BOM chứa thứ lẽ ra là trợ giúp. Không có ⓘ cho VAT hay tiền tệ. |

**Tải nhận thức:** trượt 2 / 8 mục (công bố dần ở form BOM, thứ bậc ở hai tab có hai đường tạo khác nhau). Mức trung bình.

## Độ đặc thù của thiết kế
**Khá đặc thù cho pre-sale SI.** Tên đúng các bộ cấu hình của hãng (Dell Solutions Configurator, Cisco CCW, HPE One Config / IRIS), số USD kiểu vi-VN, tag “Đã kiểm tra”. Trang không giống mẫu SaaS chung chung. Điểm yếu là trang tạo đối tượng chưa dắt được người dùng theo chuỗi BOM → báo giá → phương án, dù câu dẫn có nhắc chuỗi này (“đầu vào cho phương án và TCO”).

## 3 điểm mạnh
1. Bảng Báo giá hãng gọn và đọc đúng thói quen: tên đậm kèm nguồn ở dòng phụ, số tiền căn phải “71.600,00 USD”, trạng thái bằng `uiTag` trung tính đúng MASTER §3 (trạng thái quy trình, không phải mức).
2. Dropzone ghi rõ giới hạn đầu vào (PDF phải có lớp chữ hoặc kẻ bảng), nên lỗi thường gặp nhất được chặn trước khi tải lên.
3. Dòng bảng có `aria-label="Mở báo giá …"`, mở được bằng bàn phím. Đạt yêu cầu dùng bàn phím của PRODUCT.md.

## Vấn đề ưu tiên

### P1-1: Ô chọn file của Chuẩn hoá BOM không theo `uiDropzone`
- **Vị trí:** `frontend/js/views/bom.js:47` (so với `solution.js:84` dùng `uiDropzone`).
- **Người dùng thấy:** hai tab cạnh nhau có hai ô tải file khác icon (file-text và upload), khác chiều cao, khác bố cục chữ.
- **Vì sao:** MASTER §6 bắt chọn file qua `uiDropzone`. Quy tắc 12 không cho viết bản riêng. H4.
- **Sửa:** dựng bằng `uiDropzone('bomFile', …)`. Phần “đã chọn file X — chọn file khác” cho vào tham số hoặc nhánh sẵn có của helper.
- **Lệnh:** `/impeccable polish`.

### P1-2: Nhãn và tuỳ chọn trái MASTER §6
- **Vị trí:** `bom.js:54` (“VAT % (để trống = không tính)”), `bom.js:57` (“Ẩn các dòng "No …" / "NONE" / Factory Integrated giá 0 trong file xuất”).
- **Người dùng thấy:** nhãn VAT có giải thích trong ngoặc. Ô VAT đứng một mình một hàng. Nhãn checkbox dài 70 ký tự, nửa Anh nửa Việt.
- **Vì sao:** §6 quy định nhãn chỉ gồm tên trường + đơn vị, khoảng ≤ 24 ký tự. §10 không trộn Anh – Việt.
- **Sửa:** đổi nhãn thành “VAT (%)”, phần “để trống = không tính” vào `placeholder` hoặc `data-tip`. Đưa ô VAT lên hàng 1, thay ô “Người lập” vốn đã tự điền admin. Checkbox ghi “Ẩn dòng giá 0 của hãng”, chi tiết “No… / NONE / Factory Integrated” vào ⓘ.
- **Lệnh:** `/impeccable clarify` → `/impeccable layout`.

### P1-3: Nút “Xuất Excel” khoá mà không có lý do
- **Vị trí:** `bom.js:58`.
- **Người dùng thấy:** nút xám ở cuối form đã điền, không nói còn thiếu gì.
- **Vì sao:** H1 / H9. Tab Tờ trình bên Mua sắm đã làm đúng việc này bằng hộp giải thích.
- **Sửa:** thêm dòng `.field-help` cạnh nút: “Chọn file BOM để bật xuất Excel.” Hoặc để nút luôn bật, khi bấm thì báo lỗi.
- **Lệnh:** `/impeccable harden`.

### P2-1: Phương án giải pháp: trạng thái trống không dẫn bước tiếp, tạo hồ sơ khác hai tab kia
- **Vị trí:** `solution.js:274` (`uiEmpty('Chưa có hồ sơ giải pháp nào.')`), form nội tuyến ở đầu tab.
- **Người dùng thấy:** hai ô trống nằm trên cùng, bên dưới chỉ có “Chưa có hồ sơ giải pháp nào.” Không nói rằng nên có báo giá hãng trước khi tạo hồ sơ.
- **Vì sao:** H9 / H10. Đây là bước cuối của chuỗi BOM → báo giá → phương án.
- **Sửa:** lời nhắn trống ghi “Nhập tên hồ sơ rồi bấm Tạo hồ sơ. Cần ít nhất một báo giá hãng (đang có N).” Kèm link sang tab Báo giá hãng khi N = 0.
- **Lệnh:** `/impeccable onboard`.

### P2-2: Danh sách báo giá và hồ sơ không có tìm hoặc lọc theo hãng
- **Vị trí:** `solution.js:76-84`, `:272`.
- **Người dùng thấy:** bảng phẳng. Khi số báo giá lên vài chục thì không lọc được theo hãng hay theo hiệu lực.
- **Vì sao:** H7. `pages/danh-sach.md` (Báo giá) yêu cầu ô tìm và chip.
- **Sửa:** thêm một ô tìm và chip hãng, theo mẫu `sp-search-row` sẵn có.
- **Lệnh:** `/impeccable layout`.

## Vấn đề nhỏ
- Câu dẫn tab BOM dài 4 dòng ở 1440 px và 9 dòng ở 390 px. Câu này đẩy dropzone xuống dưới màn đầu trên điện thoại. Nên rút còn một câu.
- Cột “Hiệu lực đến” hiện “—” khi không có ngày. Nên ghi “Không ghi”, để người dùng không hiểu nhầm là đang lỗi.
- Ở 390 px, bảng Báo giá hãng cắt ở cột “Số báo giá”, nên cột “Tổng (chưa VAT)” nằm ngoài màn. Trên điện thoại nên đổi sang dạng dòng thẻ (tên · hãng · tổng).
- Thứ tự ô chọn “Mục” trên điện thoại (Chuẩn hoá BOM, Phương án giải pháp, Báo giá hãng) khác thứ tự tab trên máy bàn (Chuẩn hoá BOM, Báo giá hãng, Phương án giải pháp). Suy ra từ ảnh chụp, cần kiểm lại.

## Cờ đỏ theo persona
- **Pre-sale cần ra báo giá nhanh (“Alex”):** tải file BOM xong, form vẫn hỏi lại tên dự án, khách hàng, VAT. Không có cách lấy lại giá trị lần trước, và nút xuất không nói còn thiếu gì.
- **Người mới (“Jordan”):** không biết tab nào làm trước. Ba tab là ba đường vào khác nhau (tải BOM, tải quote, gõ tên hồ sơ) và không có sơ đồ chuỗi.
- **Lãnh đạo xem phương án (persona 2):** chưa có hồ sơ demo nên không thấy được khối kết luận “N / M phương án đủ”. Demo nên có ít nhất một hồ sơ mẫu để trang này không trống ở lần xem đầu.
