# Critique A — "Nhu cầu hạ tầng" (#/demand, /annual, /plan, /provision)

Ảnh: `crit11/A1/demand*-{d,m}.png`, `dark_plan.png`, crop `plan_cut.png`, `dm_combo.png` (390 px Đối soát + Nhu cầu năm sau). DEMO, admin.

## Điểm heuristic (tổng 21/40)

| # | Heuristic | Điểm | Lý do |
|---|---|---|---|
| H1 | Trạng thái hệ thống | 2 | Panel "Chất lượng đọc phiếu" nạp sau và chèn **lên trên** danh sách → nội dung nhảy xuống; không tab nào có câu kết luận. |
| H2 | Khớp thực tế | 2 | "Precision / Recall", "Phiếu SDP"; tab kế hoạch 2027 có ô "Năm tổng kết 2026"; "0 / 0 · 0 ngày lịch sử" ở mọi dòng. |
| H3 | Kiểm soát | 3 | Lọc trạng thái / loại / tìm, chọn năm, liên kết chi tiết yêu cầu có đường quay lại. |
| H4 | Nhất quán | 2 | 3 dải KPI viết tay (`kpi-strip` thủ công) thay `uiKpiStrip`; ngày "11:48 25-02" không năm; ô tháng dùng `type="month"` gốc. |
| H5 | Phòng lỗi | 2 | `type="month"` hiện "--------- ----" (không theo `uiDateUpgrade`); ô "Dự án năm 2027" không có ràng buộc hiển thị. |
| H6 | Nhận ra hơn nhớ | 2 | Phải tự cộng tháng ở tab 1 để khớp KPI tab 2 (25 vs 22 yêu cầu, 302 vs 310 vCPU). |
| H7 | Linh hoạt | 2 | Không chọn nhiều để ghép dự án → hệ thống; 6 select riêng lẻ. |
| H8 | Tối giản | 2 | Bảng Precision/Recall 9 dòng toàn "—" chiếm 300 px đầu trang; tag "Yêu cầu đã duyệt, chưa cấp" lặp 15+ dòng. |
| H9 | Phục hồi lỗi | 2 | Thiếu dữ liệu hiện thành số 0 ("0 / 0 · 0 VM", "— · —") thay vì trạng thái rỗng có hướng dẫn. |
| H10 | Trợ giúp | 2 | Panel-sub dài giải thích công thức, gần như không có ⓘ trên KPI. |

## AI-slop / độ đặc thù thiết kế
**Không slop** — nội dung rất đặc thù (template "System Service - VM Provisioning", To-be − As-is, X07, hệ số dùng thật / xin). Nhưng là **trang dữ liệu, chưa thành trang quyết định**: bốn tab đều mở bằng panel/KPI, không tab nào theo nguyên tắc "kết luận trước" của PRODUCT.md (§Positioning) và MASTER §6 (`uiVerdict`).

## 3 điểm mạnh
1. Thống kê 12 tháng tách rõ Cấp phát mới / Nâng cấp / Xoá VM với vCPU · RAM · disk từng tháng, số vi-VN ("6.851 GB disk").
2. Nhu cầu năm sau đi thẳng tới hành động "Đưa vào Kế hoạch ngân sách" + nói rõ trạng thái "Chưa đưa vào Kế hoạch ngân sách" — nối vận hành với chi phí đúng định vị sản phẩm.
3. Bảng "Nhu cầu ròng theo cluster" minh bạch công thức (Hiện tại + tự nhiên + đã biết − thu hồi = Ròng) — kiểm toán được.

## Vấn đề ưu tiên

**[P1] Không tab nào có khối kết luận**
- Ở đâu: `frontend/js/views/itsm.js` — không có lời gọi `uiVerdict` (grep 0 kết quả); render tab 1 ở `itsm.js:29`, tab kế hoạch `itsm.js:425`, Đối soát `itsm.js:550`.
- Thấy: tab Nhu cầu năm sau mở bằng 4 ô KPI ("Host cần thêm 1 · Ngân sách —"); Đối soát mở bằng 7 ô pill; người đọc phải tự kết luận "PROD-CLUSTER-A · vc2 cần 1 host vì RAM 83 %".
- Vì sao: MASTER §1.2 + §6 khối kết luận; lãnh đạo IT "cần kết luận một câu".
- Sửa: `uiVerdict` mỗi tab: VD "2027 cần thêm 1 host 2×16 core / 512 GB cho PROD-CLUSTER-A · vc2 (RAM 83 % ngưỡng); chưa có đơn giá." / "25 phiếu cấp VM đã đóng chưa thấy VM thật."
- Lệnh: `/impeccable clarify`

**[P1] Panel QA "Chất lượng đọc phiếu" đứng đầu trang và nạp sau làm nhảy bố cục**
- Ở đâu: `itsm.js:29-32` (`<div data-itsm-quality>` chèn trước stats, điền sau).
- Thấy: bảng Precision / Recall 9 trường toàn "—", "Phải sửa tay —", sau đó mới tới thống kê và danh sách; khi panel nạp xong mọi thứ bị đẩy xuống ~350 px.
- Vì sao: thứ tự ưu tiên sai (chất lượng parser là việc của admin, không phải câu trả lời chính) + layout shift khi đang đọc.
- Sửa: chuyển panel xuống cuối hoặc vào `details` đóng sẵn; giữ chỗ chiều cao cố định khi nạp; ẩn bảng khi chưa có phiếu duyệt.
- Lệnh: `/impeccable layout`

**[P1] `% ngưỡng CPU / RAM` không có trạng thái 4 mức**
- Ở đâu: `itsm.js:436` (bảng Nhu cầu ròng theo cluster).
- Thấy: "PROD-CLUSTER-A · vc2 … 30% / 83%" cùng màu với "9% / 26%"; 83 % là THEO DÕI theo `getStatusForPct`.
- Vì sao: MASTER §3 — chỉ số % ngưỡng phải mang trạng thái; đây là dòng duy nhất cần hành động mà nhìn không ra.
- Sửa: thêm `uiPill` mức của max(CPU, RAM) cho cột "% ngưỡng" và "Sau bổ sung".
- Lệnh: `/impeccable polish`

**[P1] Ô "Tháng đóng phiếu" dùng `type="month"` gốc**
- Ở đâu: `itsm.js:556`.
- Thấy: "--------- ----" + icon lịch của trình duyệt (ngôn ngữ theo locale máy).
- Vì sao: MASTER §7 "Ô ngày — không dùng type=date / datetime-local / month".
- Sửa: select tháng (12 tháng gần nhất có phiếu) hoặc `data-date` + chọn tháng.
- Lệnh: `/impeccable harden`

**[P1] Bảng nhập "Dự án năm 2027" cuộn ngang ngay ở 1440 px; tiêu đề dính vào bảng cuộn**
- Ở đâu: `itsm.js:439-443`, `itsm.js:444` ("Nhu cầu đã biết").
- Thấy: chỉ thấy Dự án · Phòng ban · Cluster · Số VM · vCPU, cột RAM/disk/nút xoá ở ngoài khung; "Thu hồi đã cam kết" dính sát dòng bị cắt nửa "#110035 mobileap-dev-01" (plan_cut.png).
- Vì sao: MASTER §6 "Bảng có ô nhập: cột số rộng cố định"; người nhập không thấy hết cột phải điền.
- Sửa: form dòng 2 tầng hoặc ô số hẹp cố định; thêm khoảng cách trên tiêu đề sau `.table-scroll`.
- Lệnh: `/impeccable layout`

**[P1] Số đếm lệch giữa các tab không được giải thích**
- Ở đâu: KPI `itsm.js:110` ("Tổng yêu cầu 70 · Vào thống kê 65") vs stats `itsm.js:267` (20 + 2 + 3 = 25 yêu cầu từ 01/2026) vs Tổng kết năm `itsm.js:378` ("Yêu cầu 22", "vCPU xin 310").
- Thấy: 70 / 65 / 25 / 22 — bốn con số "yêu cầu" trên hai tab liền nhau; Cấp phát mới 302 vCPU vs vCPU xin 310 (đã gộp +8 của nâng cấp nhưng không nói).
- Vì sao: PRODUCT nguyên tắc 2; người làm ngân sách sẽ chép nhầm số.
- Sửa: ghi danh từ đầy đủ ("65 yêu cầu mọi thời gian vào thống kê", "22 yêu cầu năm 2026: cấp mới + nâng cấp") và đặt câu đối chiếu dưới KPI.
- Lệnh: `/impeccable clarify`

**[P2] Đối soát cấp mới: pill trạng thái trên ô KPI bằng 0**
- Ở đâu: `itsm.js:548-554` (`kpi-strip` thủ công).
- Thấy: "◉ THEO DÕI Đang xử lý 0", "◉ THEO DÕI Thiếu dữ liệu 0" — 7 ô, 5 có pill màu dù 3 ô là 0; xếp 5 + 2 lệch hàng.
- Vì sao: MASTER §7 KPI "ô chỉ tô khi có vấn đề".
- Sửa: `uiKpiStrip` với `status` chỉ khi > 0.
- Lệnh: `/impeccable polish`

**[P2] Dữ liệu chưa đủ hiện như số 0**
- Ở đâu: `itsm.js:381-390` (Xin → cấp → dùng thật), `itsm.js:395` (tăng tự nhiên).
- Thấy: "Dùng 90 ngày 0 / 0 · 0 VM", "— · —"; "0 / 0 · 0 ngày lịch sử" ở cả 6 cluster.
- Sửa: một dòng `uiNote` "Chưa đủ 90 ngày dữ liệu dùng thật — hệ số mặc định 1" thay cho bảng số 0.
- Lệnh: `/impeccable clarify`

## Vấn đề nhỏ
- "Năm tổng kết 2026" trên tab "Kế hoạch hạ tầng ảo hoá năm 2027" (`itsm.js:352`) — đổi nhãn "Năm dữ liệu".
- Ngày "11:48 25-02" (`itsm.js:107`, `uiDateTime(...,'short')`) không có năm, giờ đứng trước ngày.
- Ô "Tìm" trong danh sách yêu cầu không có placeholder (tab Lệch cấu hình có "host, VM, IP…").
- 6 select "— chưa gán —" rộng khác nhau (Core Banking rộng hơn), "Có gợi ý" là tag còn "Chưa khớp" có glyph.
- "Lấy cấu hình chuẩn từ báo giá" nút ghost trông như chữ thường.
- KPI Tổng kết năm 6 ô → ô "Xử lý trung vị" rớt một mình xuống hàng 2.
- Bảng "Nhu cầu đã biết" liệt kê tên VM (#110028 thanhtoá-prod-01) không có IP — quy tắc 9 (nếu phiếu có IP thì hiện).
- "Precision", "Recall", "Phiếu SDP" — nên "Độ chính xác", "Độ phủ", "Phiếu ServiceDesk".

## Persona
- **Nhân sự chi phí & mua sắm:** cần một con số "2027 mua mấy host, bao nhiêu tiền" — thấy "1 host · Ngân sách —", nhưng tab Dự phóng tăng trưởng (mục bên cạnh) nói 17 node; không có câu nào nối hai số.
- **Alex (kỹ sư trực):** mở tab mặc định phải cuộn qua bảng Precision/Recall rỗng mới tới 5 phiếu "Chờ duyệt"; ghép 6 dự án → hệ thống bằng 6 select từng cái.
- **Casey (390 px):** Đối soát cấp mới — 7 ô KPI chiếm cả màn trước khi tới danh sách, ô tháng gốc trình duyệt; bảng Nhu cầu ròng chỉ thấy Cluster + Hiện tại, cột "Host thêm" ở ngoài khung.
