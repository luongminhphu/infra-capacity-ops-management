# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Theo thứ tự quan trọng (chủ sản phẩm xác nhận 23/11/2026):

1. **Kỹ sư hạ tầng trực vận hành**: người dùng hằng ngày. Mở ICO đầu ca để biết việc gì gấp nhất trên VMware / Proxmox / Nutanix,
   storage, backup, phần cứng Dell; xử lý hộp việc, sự cố, lệch cấu hình; tra một VM / host / IP / serial bằng Ctrl K.
2. **Trưởng nhóm / lãnh đạo IT**: xem trang Điều hành, điểm sức khoẻ, báo cáo tháng; cần kết luận một câu, không cần dữ liệu thô.
3. **Nhân sự chi phí & mua sắm IT**: ngân sách Opex / Capex, kế hoạch năm sau, nhà cung cấp, so sánh báo giá, tờ trình,
   hợp đồng và đợt thanh toán; hướng pre-sale / sale SI ở mục *Giải pháp & báo giá*.
4. **System owner** (chủ hệ thống nghiệp vụ): vào cổng Owner riêng, chỉ thấy hệ thống của mình; xác nhận rà soát owner 6 tháng.
5. **Kiểm toán ISO 27001**: nhận gói bằng chứng (A.5.30, A.8.6, A.8.8, A.8.9, A.8.13, A.8.32, A.5.9–A.5.18) xuất từ ICO.

Máy bàn là chính; điện thoại dùng khi trực (khổ 390 px phải dùng được).

## Product Purpose

ICO gom trạng thái hạ tầng IT (capacity, sức khoẻ, backup & DR, sự cố & thay đổi, cấu hình & bản vá, quy hoạch, license,
sổ CI & owner) và chi phí IT vào một chỗ, đọc chỉ-đọc từ các hệ thống nguồn, lưu lịch sử và trả lời "việc gì cần làm, vì sao".

Thành công (cả bốn, chủ sản phẩm xác nhận):
- **Trực ca nhanh hơn**: mở Trang chủ là biết việc gì gấp nhất, không phải mở vCenter / NetBackup / OME từng cái.
- **Thay báo cáo làm tay**: báo cáo capacity, backup, tháng, ISO 27001 xuất từ một nguồn số, không chép Excel tay.
- **Quyết định chi phí có căn cứ**: ngân sách năm sau, so sánh báo giá, showback dựa trên số liệu hạ tầng thật.
- **Truy vết được trách nhiệm**: mỗi VM có owner, mỗi sự cố gắn CI, mỗi thay đổi có nhật ký — phục vụ kiểm toán.

## Positioning

- **Chỉ đọc, nhiều nguồn, một khoá chung**: đọc vCenter / Proxmox / Nutanix, NetBackup, Pure / NetApp, Dell OME, GestióIP,
  ServiceDesk Plus bằng tài khoản quyền tối thiểu, không bao giờ ghi ngược; hợp nhất theo serial / service tag / IP / NAA vào
  sổ CI để một sự cố, một VM, một máy chủ vật lý nhìn được qua mọi nguồn.
- **Kết luận trước, dữ liệu sau**: mỗi trang mở bằng câu kết luận tính từ số liệu, rồi mới tới bảng.
- **Nối vận hành với chi phí**: số liệu capacity / vòng đời / bảo hành đi thẳng vào kế hoạch ngân sách năm sau và showback.
- **Viết cho người Việt vận hành hạ tầng Việt**: giao diện, báo cáo, số vi-VN, quy trình (tờ trình, năm tài chính) theo thực tế HSC.

## Operating Context

- Chạy on-prem trên Kubernetes (Rancher / RKE) hoặc Docker Compose; image build qua GitHub Actions → GHCR; PostgreSQL 16.
- Truy cập qua Microsoft Entra ID App Proxy (SSO OIDC); tài khoản cục bộ có passkey.
- Job nền (poll nguồn, dựng sổ CI, gán owner, cảnh báo, báo cáo tháng) chạy ở pod leader / worker.
- Kênh cảnh báo: Discord, Teams, Slack, Telegram, email. Báo cáo PDF / Excel gom về Trung tâm báo cáo + Kho báo cáo.
- Mọi nguồn có chế độ DEMO để chạy thử và test không cần hạ tầng thật.

## Capabilities and Constraints

- **Chỉ đọc tuyệt đối** với mọi hệ thống nguồn; ngoại lệ phiên đăng nhập được liệt kê trong `CLAUDE.md` quy tắc 1.
- Trạng thái luôn 4 mức AN TOÀN / THEO DÕI / CẢNH BÁO / VƯỢT NGƯỠNG; nhãn trung tính cho trạng thái quy trình.
- Mọi chỗ liệt kê VM có IP cạnh tên VM.
- Mô hình capacity ở backend (`capacity.py`) và trình duyệt (`core.js`) phải cho cùng số.
- Báo cáo mới phải có mặt ở Trung tâm báo cáo.
- AI (Anthropic) chỉ chạy khi admin bật và cho phép gửi ra ngoài; che tên host / người trước khi gửi; mọi tác vụ qua `ai_platform.run()`.
- Thuật ngữ: *Hộp việc*, *Sự cố*, *Sổ CI*, *Hệ thống & Owner*, *Rà soát owner*, *Gói báo giá*, *Tờ trình*, *Kho báo cáo*.
- Chưa quyết: đa tổ chức (multi-tenant), đổi thương hiệu theo khách hàng và đóng gói bán cho khách khi chuyển sang thương mại.

## Brand Commitments

- Tên sản phẩm **ICO — Infra Capacity Ops Management**; giao diện và báo cáo **tiếng Việt có dấu**, văn phong ngắn, nêu vấn đề → quyết định.
- Nguồn sự thật thiết kế web: `design-system/ico/MASTER.md` (+ `pages/*.md`); báo cáo PDF / Excel theo HSC Design System.
- **Bảng màu và font web không phải cam kết thương hiệu** (chủ sản phẩm, 23/11/2026): chọn theo đề xuất thiết kế, tiêu chí là
  đẹp, cân đối, hài hoà với thị giác; vẫn đạt WCAG 2.2 AA và hiển thị đủ dấu tiếng Việt.
- Hiện dùng nội bộ HSC; sẽ bán cho khách hàng khác sau này — thiết kế mới không gắn cứng vào HSC ở chỗ khách sẽ thấy
  (logo, tên công ty, quy trình riêng) mà đi qua cấu hình (vd logo ở Cài đặt → Thương hiệu).

## Evidence on Hand

- Tài liệu: `README.md`, `docs/huong-dan-chi-tiet.md`, `docs/huong-dan-su-dung.md`, `docs/design/*.md`.
- Dữ liệu demo đủ mọi module (`*/demo_generator.py`); fixture thật đã che tên: `backend/tests/fixtures/` (OME, báo giá CMC /
  SVTECH / HPT tháng 10/2026).
- Chưa có: khách hàng ngoài HSC, case study, số đo thời gian trực trước / sau, testimonial — không được bịa.

## Product Principles

1. **Không bao giờ làm thay đổi hạ tầng.** Mọi tính năng đọc; tin cậy của đội vận hành phụ thuộc vào điều này.
2. **Một nguồn số cho mọi nơi hiển thị.** Trang, PDF, Excel, email, MCP lấy cùng một hàm; số không được lệch giữa các nơi.
3. **Kết luận trước, chi tiết khi cần.** Người trực và lãnh đạo đọc câu đầu là đủ; kỹ sư mở sâu khi muốn.
4. **Người quyết định cuối.** AI và tự động hoá đề xuất (đọc báo giá, gán owner, phân loại) — người kiểm tra xác nhận, và hệ thống học từ xác nhận đó.
5. **Sẵn sàng ra khỏi HSC.** Quy trình, tên, thương hiệu riêng của HSC đi qua cấu hình, không viết cứng.

## Accessibility & Inclusion

- WCAG 2.2 AA cho chữ và thành phần; trạng thái không chỉ dựa vào màu (glyph + nhãn).
- Dùng được bằng bàn phím (Ctrl K, J / K, Esc), có focus rõ; dùng được ở 390 px không cuộn ngang.
