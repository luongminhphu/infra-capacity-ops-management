# Thiết kế: Giải pháp & báo giá — báo giá hãng chuẩn hoá, phương án giải pháp, so sánh A / B / C + TCO

Trạng thái: **đã duyệt 23/11/2026** (quyết định ở mục 7). Phạm vi do chủ sản phẩm chốt cùng ngày:

1. **Chuẩn hoá báo giá của hãng** (Cisco, HPE, Dell, …) về một định dạng chuẩn.
2. **Thiết kế giải pháp kỹ thuật** dựa trên sizing và license calculator **đã có**.
3. **So sánh phương án A / B / C và TCO 3–5 năm.**

Ngoài phạm vi (không làm): pipeline bán hàng, báo giá gửi khách có margin, deal registration, assessment khách hàng.

## 1. Đã có gì để dùng lại

| Cần | Đã có | Ghi chú |
|---|---|---|
| Đọc quote của hãng | `bom.py` — Dell Solutions Configurator, Cisco CCW, HPE / dạng dòng; tách cấu hình, phân loại 11 nhóm, trích CPU / RAM / disk / NIC / port… | Hiện **không lưu**: tải lên → xem → xuất Excel |
| Định dạng chuẩn | `excel_bom.py` — Excel có công thức, nhóm I. II. …, bảng tóm tắt cấu hình, sheet dữ liệu gốc | Thêm phần thương mại (mục 3.1) |
| Đọc PDF / scan | engine báo giá `spend/quote_layout.py` + `quotes.read_pdf` + AI chép dòng | Cho quote hãng gửi PDF |
| Nhu cầu VM | `sizing.py` — `VmSpec`, `parse_vm_file` (Excel / CSV), `SizingParams` (overcommit, HT, headroom, N+1, tăng trưởng) | Dùng nguyên |
| Kiểm cấu hình host đủ / thiếu | `sizing.size_profile(profile, demand, params, force_hosts)` | Profile lấy từ cấu hình máy chủ trong quote |
| License hypervisor | `platforms.py` — VMware VVF / VCF (theo core, tối thiểu 16 core / socket), Nutanix, Hyper-V, Proxmox | `license_price_per_core` |
| License Windows Server | `licensing/assess.py` — `_packs`, luật Datacenter / Standard theo core host | Dùng lại hàm thuần |
| TCO theo năm | `sizing_advisory._costs` — phần cứng năm 1, bảo hành kèm N năm, gia hạn theo năm (số tiền hoặc % giá host), license hằng năm | Mở rộng thêm khoản định kỳ từ quote (mục 3.3) |
| Báo cáo | `pdf_kit`, `excel_style`, `exports.py`, Trung tâm báo cáo | Quy tắc 10 |

## 2. Trang và luồng

Mục **Giải pháp & báo giá** có 3 tab (hết ngoại lệ một tab của MASTER §6):

1. **Chuẩn hoá BOM** (giữ nguyên, nhanh, không lưu).
2. **Báo giá hãng** — danh sách quote đã chuẩn hoá và **lưu lại**.
3. **Phương án giải pháp** — hồ sơ: nhu cầu → các phương án A / B / C → so sánh + TCO.

Luồng chính của presale:

```
Quote hãng (Excel / PDF) ──► Báo giá hãng (chuẩn hoá, kiểm công thức, lưu)
Nhu cầu VM (nhập / Excel / lấy từ cluster đang chạy) ──┐
                                                         ├──► Phương án A / B / C ──► So sánh + TCO 3–5 năm ──► PDF / Excel
Báo giá hãng (1..n mỗi phương án) ──────────────────────┘
```

## 3. Chi tiết

### 3.1 Báo giá hãng — định dạng chuẩn

Một bản ghi = một file quote của một hãng / nhà phân phối:
- **Đầu đề**: hãng, nhà phân phối, số quote, ngày, hiệu lực, tiền tệ + tỷ giá, điều khoản.
- **Cấu hình** (từ `bom.split`): tiêu đề, số lượng, nhóm (server / network / storage / license / service…), tóm tắt kỹ thuật
  (CPU, socket × core, RAM, disk, port…).
- **Dòng**: P/N, mô tả, SL (theo 1 thiết bị và tổng — `qtyMode`), **giá list, % giảm, giá net**, thành tiền.
- **Phân loại chi phí** cho TCO, tự gán theo mô tả / P/N từng dòng (`bom.cost_class`), người kiểm tra sửa được:
  - `hw` — phần cứng mua một lần;
  - `sw` — license vĩnh viễn;
  - `subscription` — license theo kỳ, kèm số tháng (vd "3 Year Term" → 36);
  - `support` — hỗ trợ / bảo hành theo kỳ, kèm số tháng (ProSupport 60 Month(s), SNTC, Tech Care 5Y…);
  - `service` — dịch vụ một lần (triển khai, đào tạo).
  Số tháng của `subscription` / `support` cho biết năm nào phải gia hạn trong TCO (S3).
- **Kiểm tra**: SL × đơn giá ↔ thành tiền từng dòng, dòng thiếu giá, tổng option ≠ giá thiết bị (lưu ý của bộ đọc BOM).
  Bộ đọc BOM bỏ dòng tổng của hãng nên chưa đối chiếu được với tổng hãng ghi.
- **Xuất**: Excel chuẩn hiện có + cột thương mại. PDF một trang tóm tắt.
- **Đầu vào: .xlsx** (Dell Solutions Configurator, Cisco CCW, HPE One Config / IRIS, bảng kê thường) **hoặc PDF có kẻ bảng**
  (cùng bộ đọc). PDF không kẻ bảng / bản scan: từ chối, không đoán. Không cần ghi nhớ cách đọc theo hãng như báo giá mua sắm
  (`spend_quote_layouts`): định dạng của công cụ hãng được nhận ra theo cột / dòng tiêu đề, không có nhiều cách hiểu bảng.

### 3.2 Phương án giải pháp

Một **hồ sơ giải pháp** gồm:
- **Nhu cầu chung** cho mọi phương án: danh sách VM (`VmSpec`) + `SizingParams` (overcommit, HT, headroom, N+1, tăng trưởng,
  số năm TCO). Nguồn: nhập tay, file Excel (`parse_vm_file`), hoặc **lấy từ cluster đang chạy** trong ICO.
- **Phương án** (2–4, đặt tên A / B / C): nền tảng (`platforms.py`), một hoặc nhiều báo giá hãng đã lưu, và các tham số TCO.
  - **Profile host** lấy từ cấu hình máy chủ trong quote (socket × core, RAM, disk, số lượng), người dùng sửa được.
  - **Kiểm đủ / thiếu**: `size_profile` với số host trong quote. Kết quả: đủ / thiếu N host / thừa, mức dùng CPU / RAM / disk
    sau headroom và N+1, dự phóng theo `annual_growth_pct` tới hết kỳ TCO (`projection`).
  - **License**:
    - hypervisor theo `platforms.py`, số core × giá / core / năm — hoặc lấy dòng license có sẵn trong quote, nếu có thì không tính trùng;
    - Windows Server Datacenter / Standard theo core host (`_packs`) khi bật.

### 3.3 So sánh + TCO

- **TCO năm 1…N** (N = 3 hoặc 5), mở rộng `sizing_advisory._costs`:
  - năm 1: `capex_hw` + `capex_sw` + `service`;
  - mỗi năm: `subscription` (chia theo số năm của dòng) + license hypervisor / Windows tính theo năm;
  - từ năm `warranty_included_years` + 1: `warranty_ext` (theo quote, hoặc số tiền / % giá host như sizing hiện nay).
  - Quy về VND theo tỷ giá của từng quote.
- **Bảng so sánh**:
  - mỗi phương án một cột: kỹ thuật (số host, core, RAM, dung lượng, mức dùng, đủ / thiếu theo N+1, còn đủ tới năm nào);
  - chi phí: Capex, định kỳ / năm, TCO N năm, TCO / VM / tháng, TCO / vCPU;
  - chênh lệch so với phương án rẻ nhất.
- **Kết luận trước** (MASTER §1): một câu, ví dụ *"Phương án B rẻ nhất trong 5 năm (−12 % so với A), đủ cho tăng trưởng 15 % / năm
  tới năm thứ 4"*. Phương án không đủ năng lực thì không được chọn là rẻ nhất.
- **Biểu đồ**: chi phí luỹ kế theo năm, một đường mỗi phương án (≤ 3 màu series, MASTER §8, có "Xem bảng").
- **Xuất PDF / Excel** "So sánh phương án & TCO": khai trong `exports.py` + thẻ ở Trung tâm báo cáo (quy tắc 10).

## 4. Dữ liệu (bảng mới, quy tắc 4)

| Bảng | Nội dung |
|---|---|
| `sol_vendor_quote` | đầu đề quote hãng, file, tiền tệ / tỷ giá, trạng thái (đã đọc / đã kiểm tra), người tạo |
| `sol_vendor_quote_config` | cấu hình: tiêu đề, SL, nhóm, tóm tắt kỹ thuật (JSON đăng ký `stored_text`) |
| `sol_vendor_quote_line` | dòng: P/N, mô tả, SL, list, % giảm, net, thành tiền, loại chi phí, số năm của dòng |
| `sol_case` | hồ sơ giải pháp: tên, khách / dự án (chữ tự do), nhu cầu VM + `SizingParams` (JSON), số năm TCO |
| `sol_option` | phương án: hồ sơ, tên A / B / C, nền tảng, profile host, tham số license / bảo hành (JSON), thứ tự |
| `sol_option_quote` | phương án ↔ báo giá hãng (nhiều – nhiều), cấu hình nào là host |

Tiền lưu số nguyên VND (`shared/money.py`), ngoại tệ lưu kèm tỷ giá.

## 5. Quyền và tính năng

- Dùng lại cờ `bom` (nhãn "Giải pháp & báo giá"), ẩn cả mục khi tắt.
- Quyền: dùng `get_current_user` để xem; sửa cần quyền `editor` của module, theo cách `spend/roles.py` làm. Phương án mở
  rộng: tách quyền xem giá net / % giảm của hãng.
- File upload đi qua `spend/files.py` (kiểm nội dung, giới hạn kích thước) như báo giá mua sắm.

## 6. Chia PR (mỗi PR có test số liệu cụ thể)

| PR | Nội dung |
|---|---|
| S1 | Báo giá hãng: lưu quote đã chuẩn hoá (dùng lại `bom.parse` + engine báo giá), phân loại chi phí, kiểm công thức, xuất Excel / PDF chuẩn, tab mới — **xong**; bổ sung: PDF có kẻ bảng (`bom.parse_pdf`, cùng bộ đọc), tổng hãng ghi (`bom.stated_total`) → phát hiện `TOTAL` |
| S2 | Hồ sơ giải pháp: nhu cầu VM (tay / Excel), phương án A / B / C, profile host từ quote, kiểm đủ / thiếu bằng `size_profile` + `projection` — **xong** (`solution/cases.py`; hypervisor reserve theo nền tảng của phương án, kỳ đánh giá = số năm TCO) |
| S3 | License (`platforms.py`, Windows `_packs`) + TCO 3–5 năm + bảng so sánh + kết luận + biểu đồ + PDF / Excel ở Trung tâm báo cáo — **xong** (`solution/tco.py` thuần; giá host theo số host; storage SAN / HCI; chỉ phương án AN TOÀN được chọn) |

## 7. Quyết định của chủ sản phẩm (23/11/2026)

1. **Nguồn nhu cầu VM**: nhập tay và file Excel. **Không** lấy từ cluster đang chạy.
2. **Định dạng chuẩn**: giữ Excel hiện tại của Chuẩn hoá BOM, trau chuốt cho chuẩn chỉnh, chuyên nghiệp. Thêm cột thương mại
   (giá list, % giảm, loại chi phí) khi quote có số liệu đó.
3. **TCO**: chỉ chi phí từ quote, license và bảo hành. **Không** tính điện / rack / vận hành.
4. **Tiền tệ**: **một tỷ giá cho cả hồ sơ** giải pháp (S2 / S3). Báo giá hãng lưu theo tiền tệ gốc, không có tỷ giá riêng.

Ghi chú khi làm S1:
- Dùng lại cờ tính năng `bom` (đổi nhãn thành "Giải pháp & báo giá"), không thêm cờ `solution`.
- Quyền đi theo vai trò Chi phí: xem = `viewer`, sửa = `editor`. Lý do: báo giá hãng có giá net / % giảm.
