# Critique A — "Quy hoạch capacity" (#/simulate, /planning, /sizing, /outage)

Ảnh: `crit11/A1/simulate*-{d,m}.png` (trạng thái mở), `run_whatif-*`, `run_planning-*`, `run_sizing-*` (+ crop `sz1.png`, `sz2.png`), `run_outage-*` (sau khi bấm chạy, DEMO).

## Điểm heuristic (tổng 19/40)

| # | Heuristic | Điểm | Lý do |
|---|---|---|---|
| H1 | Trạng thái hệ thống | 2 | Kết quả hiện dưới form, phải cuộn mới thấy; Dự phóng hiện "Đang tính…" bằng `uiNote` (không `role="status"`); Mô phỏng capacity mở ra không cho biết cluster đang ở mức nào trước khi chạy. |
| H2 | Khớp thực tế | 2 | "Before / After", "cores", "Import Excel/CSV" trộn Anh–Việt; ô "Tăng trưởng %/quý = 5,10,20" dùng dấu phẩy làm phân cách trong app số vi-VN. |
| H3 | Kiểm soát | 3 | Lịch sử mô phỏng, kịch bản đã lưu, URL giữ mục tiêu sự cố. |
| H4 | Nhất quán | 1 | 4 tab, 4 thanh phạm vi khác nhau; N+1 trượt = VƯỢT NGƯỠNG ở What-if nhưng CẢNH BÁO ở Sizing; chỉ 2/4 tab có khối kết luận; pill trạng thái dùng cho quý/ưu tiên. |
| H5 | Phòng lỗi | 1 | Nhãn "Mục tiêu: Tất cả" khi chưa chọn gì → bấm chạy báo "Chọn ít nhất một mục tiêu"; "Xoá lịch sử" hiện khi lịch sử rỗng; CSV phần trăm dễ gõ sai. |
| H6 | Nhận ra hơn nhớ | 2 | Phải nhớ số node ở tab Dự phóng để so với tab Nhu cầu năm sau (mục khác). |
| H7 | Linh hoạt | 2 | Có "Nạp ví dụ", kịch bản mẫu, lưu kịch bản; không phím tắt chạy. |
| H8 | Tối giản | 1 | Sizing: ~27 ô giả định một cột 200 px, trang kết quả 5.263 px; Dự phóng: cột phải "Nội dung báo cáo" chiếm chỗ trong khi bảng kết quả bị cắt. |
| H9 | Phục hồi lỗi | 2 | Lỗi API hiện chữ; thiếu dữ liệu đơn giá thì hiện "0 đ" như số thật (Sự cố). |
| H10 | Trợ giúp | 3 | ⓘ trên hầu hết giả định, đoạn giải thích công thức N+1. |

## AI-slop / độ đặc thù thiết kế
**Không slop về hình thức**, nhưng **chắp vá về cấu trúc**: 4 tab là 4 thế hệ giao diện khác nhau (What-if kiểu thẻ "Before → After" + 💡, Dự phóng kiểu danh sách trang chủ, Sizing kiểu ứng dụng riêng có khối kết luận, Sự cố kiểu mới với chuỗi đổ + biểu đồ). Emoji 💡 trong `insight-box` là dấu hiệu template cũ, không thuộc hệ glyph lucide.

## 3 điểm mạnh
1. Mô phỏng sự cố: kết luận "Mất 72 giờ để chạy lại toàn bộ. 2 hệ thống vượt RTO, 35 VM mất dữ liệu." + chuỗi đổ (mục tiêu → 13 host / 9 datastore → 82 VM) + biểu đồ RTO + bảng VM có cột IP (quy tắc 9) — mẫu mực.
2. Sizing: khối kết luận "Có thể đặt vào PROD-CLUSTER-A · vc1 và 1 cluster khác; nếu tách riêng: 3 host 2×24C / 768 GB." trả lời đúng câu hỏi mua hay không mua.
3. Rủi ro & khuyến nghị của Sizing tách "Nguyên nhân" / "Khuyến nghị" theo hàng — người duyệt ngân sách đọc thẳng.

## Vấn đề ưu tiên

**[P0] Trạng thái sai ngưỡng: RAM 261 % khi mất 1 host vẫn là "CẢNH BÁO"**
- Ở đâu: `frontend/js/views/sizing_result.js:133` (`uiPill('bad','CẢNH BÁO','Không đạt N+1')`); so với `whatif.js:352` (`uiPill('crit','VƯỢT NGƯỠNG','Không đạt N+1')`).
- Thấy (sz1.png): "DR-CLUSTER · vc1 … 40,4% / 261,3% ⚠ CẢNH BÁO"; ngay trong cùng mục, chú giải tab Mô phỏng capacity ghi "VƯỢT NGƯỠNG — trên 100 %", "CẢNH BÁO — chạm đúng 100 %".
- Vì sao: MASTER §3 — nhãn lấy từ `getStatusForPct`/`combineStatus`, không tự đặt; người duyệt thấy 261 % mà mức chỉ là CẢNH BÁO sẽ hoặc mất tin vào trạng thái, hoặc chọn sai cluster. Cùng một điều kiện (trượt N+1) cho hai mức khác nhau giữa hai tab.
- Sửa: tính pill bằng `getStatusForPct(max(cpuPct, ramPct))` cho cột "Khi mất 1 host" ở cả Sizing và What-if.
- Lệnh: `/impeccable harden`

**[P0] Hai câu trả lời "cần bao nhiêu host" mâu thuẫn trong cùng miền Quy hoạch**
- Ở đâu: `planning.js:19-21` (Dự phóng tăng trưởng) vs `itsm.js:425-430` (Nhu cầu năm sau).
- Thấy: Dự phóng: "Cần bổ sung 17 node … node đầu tiên cần vận hành từ Q3/2027", DR-CLUSTER "bổ sung 4 node … Q2/2027" (cluster đang 10 % CPU / 54 % RAM). Nhu cầu năm sau (kế hoạch 2027): "Host cần thêm 1", DR-CLUSTER · vc1 "Host thêm 0".
- Vì sao: PRODUCT.md nguyên tắc 2 "một nguồn số"; lãnh đạo mở hai tab cạnh nhau thấy 17 vs 1 cho cùng năm 2027 — mất tin vào cả hai. Khác phương pháp (36 tháng, +10 %/quý giả định vs tăng tự nhiên thật) là hợp lý nhưng giao diện không nói.
- Sửa: ghi phương pháp + liên kết chéo ngay dưới kết luận mỗi bên ("Theo giả định +10 %/quý; xem dự báo theo yêu cầu thật ở Nhu cầu năm sau"), hoặc dùng chung tăng trưởng đo được làm mặc định.
- Lệnh: `/impeccable clarify`

**[P1] Trang tràn ngang ở 390 px sau khi bấm "Xem kết quả"**
- Ở đâu: kết quả `planning.js:18-33` (danh sách `home-list` + bảng).
- Thấy: ảnh `run_planning-m.png` rộng 690 px — topbar dừng ở 390, nội dung tràn; ở 1440 px bảng "Theo cluster" cũng bị cắt cột "Đặt hàng trước" và cột nút "Tạo Capex nháp" trong khi cột phải 300 px là "Nội dung báo cáo".
- Vì sao: MASTER §6 "không cuộn ngang trang ở 390 px".
- Sửa: `min-width:0` cho `.home-item-main`, bảng nằm trọn trong `.table-scroll`; ở desktop ẩn/thu gọn thẻ "Nội dung báo cáo" khi đã có kết quả.
- Lệnh: `/impeccable adapt`

**[P1] Pill trạng thái mang nhãn là quý / ưu tiên**
- Ở đâu: `planning.js:20` (`uiPill({cao:'bad',tb:'warn',thap:'ok'}[r.priority], r.timeframe)`).
- Thấy: "⚠ Q2/2027", "◉ Q1/2028", "✓ Q4/2028" — glyph trạng thái + chữ là ngày.
- Vì sao: MASTER §3 "Mức ưu tiên không phải trạng thái: không có glyph"; pill phải là AN TOÀN / THEO DÕI / CẢNH BÁO / VƯỢT NGƯỠNG.
- Sửa: `uiTag(timeframe)` + nhãn ưu tiên chữ mực; nếu muốn mức thì dùng nhãn 4 mức thật.
- Lệnh: `/impeccable polish`

**[P1] Số không định dạng vi-VN**
- Ở đâu: `planning.js:24-25` (`esc(t.addCores)`, `esc(t.addRamGB)`).
- Thấy: "+ RAM (GB) 1024 / 6400 / 34176".
- Vì sao: MASTER §4 — mọi số qua `uiNumber`/`fmtNum` ("34.176").
- Sửa: `uiNumber()` cho mọi ô số.
- Lệnh: `/impeccable typeset`

**[P1] Ô mục tiêu Sự cố hiện "Tất cả" khi chưa chọn**
- Ở đâu: `outage.js:70` → `uiMultiSelect(... emptyText='Tất cả')` (`ui.js:1106`); `outage.js:228`.
- Thấy: "Mục tiêu: Tất cả" + nút "Chạy mô phỏng" chính; bấm thì hiện "Chọn ít nhất một mục tiêu".
- Vì sao: nhãn hứa một việc nguy hiểm (mô phỏng mất *tất cả*) rồi từ chối — người mới không biết phải làm gì.
- Sửa: truyền `emptyText: 'Chưa chọn'`, khoá nút chạy khi rỗng.
- Lệnh: `/impeccable harden`

**[P1] Thanh phạm vi khác nhau ở mỗi tab**
- Ở đâu: shell của `#viewSimulate` (`index.html`) theo tab.
- Thấy: Mô phỏng capacity = "Phạm vi"; Dự phóng = "Phạm vi" + "Owner" + nút "Phạm vi báo cáo" thứ hai trong form; Sizing = "Phạm vi" (vô nghĩa cho dự án mới); Sự cố = chỉ "Owner".
- Vì sao: H4 — người dùng không đoán được bộ lọc nào có hiệu lực; "Phạm vi" và "Phạm vi báo cáo" là hai khái niệm trên cùng màn hình.
- Sửa: một quy tắc: thanh phạm vi chỉ hiện ở tab dùng nó, và gộp "Phạm vi báo cáo" vào chính thanh đó.
- Lệnh: `/impeccable distill`

**[P1] Form Sizing 27 ô trong cột hẹp, mở sẵn "nâng cao"**
- Ở đâu: `index.html` khối giả định sizing (khoảng dòng 450-520), `sizing.js`.
- Thấy: cột trái ~200 px chứa Hyperthreading → Loại license (≈27 trường), "Giả định nâng cao" đang mở; cột phải trống dưới "Cấu hình host ứng viên".
- Vì sao: rubric tải nhận thức (≥ 8 lựa chọn cùng lúc); người mới không biết ô nào bắt buộc.
- Sửa: đóng mặc định nhóm nâng cao + "Tư vấn & chi phí"; đặt form giả định thành lưới 2–3 cột ở desktop.
- Lệnh: `/impeccable distill`

**[P2] What-if: không có kết luận đầu trang, kết quả dùng "Before/After" + 💡**
- Ở đâu: `whatif.js:94,103,112`.
- Thấy: "Before / After", "💡 Cluster DR-CLUSTER · vc1: sau thay đổi vẫn AN TOÀN" — chữ, không pill.
- Sửa: dùng `uiVerdict` cho kết quả (pill + câu), "Trước / Sau", bỏ emoji; khi mở tab hiện mức hiện tại của cluster mục tiêu.
- Lệnh: `/impeccable polish`

**[P2] Chi phí "0 đ" khi chưa có đơn giá (Sự cố)**
- Ở đâu: `outage.js` KPI "Chi phí hạ tầng ước tính".
- Thấy: "0 đ — showback, không phải thiệt hại".
- Sửa: "—" + "chưa nhập đơn giá" như tab Nhu cầu năm sau.
- Lệnh: `/impeccable clarify`

## Vấn đề nhỏ
- "Xoá lịch sử" hiện khi "Chưa có lần mô phỏng nào" (`index.html:401`).
- "Kịch bản mẫu ▸" — mũi tên sau chữ, khác các `details` khác (▶ trước chữ).
- Ngày lịch sử "20:04 2 thg 12, 2026" khác "20:00 02-12" ở dòng cập nhật.
- Dự phóng: "DR-CLUSTER" và "PROD-CLUSTER-B" mỗi tên xuất hiện 2 lần trong danh sách khuyến nghị không kèm vCenter.
- "Cơ sở [cơ sở]" — tag lặp tên kịch bản.
- Sizing trộn TB và TiB ("3,0 TB" / "11,3 TiB").
- "Mua sắm + triển khai 3" không có đơn vị (tháng?) trên nhãn.
- Bảng "Theo hệ thống" (Sự cố) bị cắt cột "Diễn tập (R…" ở 1440 px.
- Nút "×" xoá host mới duy nhất vẫn bấm được.

## Persona
- **Trưởng nhóm IT (dự án):** đọc 17 node ở Dự phóng và 1 host ở Nhu cầu năm sau — không biết tin số nào; ở Sizing thấy 261 % mà chỉ CẢNH BÁO.
- **Jordan (lần đầu):** mở Sự cố thấy "Mục tiêu: Tất cả", bấm chạy thì bị từ chối; mở Sizing thấy 27 ô không biết ô nào phải điền, "Import Excel/CSV" lẫn tiếng Anh.
- **Riley (thử biên):** gõ "5,5" vào Tăng trưởng %/quý — trong app vi-VN đó là 5,5 %, nhưng ô hiểu là hai kịch bản 5 % và 5 %; ở 390 px kết quả Dự phóng làm trang tràn 690 px.
