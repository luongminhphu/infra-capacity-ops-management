# ICO — Hướng dẫn chi tiết

> Tài liệu tham khảo đầy đủ từng tính năng và quy trình vận hành. Tổng quan và triển khai nhanh: [`README.md`](../README.md).

Ứng dụng theo dõi capacity, compliance, mô phỏng what-if cho hạ tầng ảo hoá và **giám sát backup
Veritas NetBackup**, hỗ trợ **truy vấn live tới 4 vCenter và 4 NetBackup primary server (tài khoản chỉ đọc)** song song với import CSV/JSON thủ công, lưu lịch sử theo thời
gian bằng PostgreSQL, và giao diện **điều hướng theo luồng công việc** (icon rail bên trái + menu con luôn hiện). App web theo
phong cách infra-ops (nền sáng, một màu nhấn xanh logo, font Inter); báo cáo PDF / Excel giữ HSC Design System (`design-system/ico/MASTER.md`).

### Cấu trúc giao diện (super app — `docs/design/super-app.md`)

Vỏ app: **thanh miền (icon rail)** bên trái chọn miền, **menu con** bên cạnh liệt kê mục của miền đang mở (kèm số việc).
Menu chia theo **công việc**, không theo nguồn dữ liệu (gom lại 21/11/2026): **Vận hành** (theo dõi sống, cảnh báo, sự cố),
**Quy hoạch** (mô phỏng, nhu cầu, license), **Tài sản & Tuân thủ** (kiểm kê, hệ thống & owner, bảo mật & tuân thủ), **Tài chính** (ngân sách, mua sắm,
hợp đồng), cùng nhóm **Hệ thống** (báo cáo, cài đặt). Tính năng giống nhau nằm cùng một mục; không còn mục chỉ có một tab.
- Mỗi mục menu gom nhiều trang thành **tab trong trang**.
- Địa chỉ có dạng `#/<mục>/<tab>`, vd `#/backup/jobs`, `#/procure/quotes`, `#/settings/sources`. Địa chỉ giữ được khi
  F5 / chia sẻ link. **Link cũ** (`#/bk-jobs`, `#/spend-opex?code=…` trong email nhắc hạn) vẫn mở đúng trang và tự
  đổi sang địa chỉ mới.
- Thanh **Phạm vi** trên cùng chỉ hiện các bộ lọc mà trang đó dùng.

| Miền | Mục menu | Tab |
|---|---|---|
| — | **Trang chủ** | Hôm nay (Inbox chung) · Điều hành (tóm tắt, KPI, xu hướng, quyết định) · Lịch hạn (mọi mốc có ngày) |
| Vận hành | **Capacity** | Tổng quan · Phát hiện (vi phạm ngưỡng, VM idle / tắt lâu / thừa cấu hình) · Xu hướng & biến động · Hiệu suất VM |
| | **Sức khoẻ hạ tầng** | Datastore · Snapshot VM · Alarm vCenter · Mảng lưu trữ (Pure / NetApp) · Đường đi storage · Cảm biến host |
| | **Backup** | Tổng quan · Client & RPO · Job backup · Chẩn đoán lỗi · Tuân thủ lịch · Độ phủ VM |
| | **Kho backup & DR** | Lưu trữ backup (disk pool & policy) · Dung lượng · Flex Appliance · Giả định (chuyển policy ra NAS) · Khôi phục & DR |
| | **Sự cố & thay đổi** | Sự cố · Nhật ký thay đổi · Kiểm tra trước thay đổi · Cửa sổ bảo trì · SLA hệ thống · Kế hoạch nâng cấp |
| Quy hoạch | **Quy hoạch capacity** | Mô phỏng capacity · Dự phóng tăng trưởng · Sizing máy chủ |
| | **Nhu cầu hạ tầng** | Yêu cầu ServiceDesk · Tổng kết năm · Nhu cầu năm sau · Đối soát cấp mới |
| | **License** | Đánh giá & quyền sử dụng · Mô phỏng license · Ảnh chụp đánh giá |
| Tài sản & Tuân thủ | **Kiểm kê** | Host & VM · Tổng hợp tài sản · Thông số host · HĐH guest · Đối soát dữ liệu · Tra IP |
| Tài sản & Tuân thủ | **Trung tâm dữ liệu** (DX-1) | Tổng quan · Sơ đồ & tủ · Thiết bị · Máy chủ · Giữ chỗ |
| | **Hệ thống & Owner** | Hệ thống · VM chưa có owner · Chi phí theo hệ thống (showback) · Dọn rác hệ thống |
| | **Bảo mật & tuân thủ** | Lệch cấu hình (baseline) · Vòng đời & bản vá (EoGS, VMSA, chứng chỉ TLS) · Quyền quản trị vCenter · Agent tiêu chuẩn (ma trận VM × agent, miễn trừ, agent không khớp VM) · Bảo vệ endpoint (Sophos) · Sẵn sàng ransomware |
| | **ISO 27001** | Việc cần làm (quá hạn, sắp đến hạn, biện pháp còn thiếu) · Khắc phục (điểm không phù hợp, nguyên nhân gốc, kiểm tra hiệu quả) · Lịch định kỳ (việc phải làm lại, hạn, bằng chứng) · Biện pháp (bằng chứng theo kỳ, xuất gói) · Tài liệu (danh mục quy trình, biểu mẫu) |
| Tài chính | **Ngân sách** | Tổng quan ngân sách · Opex · Capex · Ngân sách năm sau |
| | **Mua sắm** | Nhà cung cấp · So sánh báo giá · Mẫu báo giá đã học · Tờ trình · Quản lý dự án (dự án IT + cải tạo văn phòng) |
| | **Giải pháp & báo giá** | Chuẩn hoá BOM · Báo giá hãng · Phương án giải pháp (pre-sale: quote của hãng ở dạng chuẩn, phương án A / B / C kiểm đủ / thiếu host) |
| | **Hợp đồng & thanh toán** | Hợp đồng · Đợt thanh toán · Hồ sơ chứng từ |
| Hệ thống | **Báo cáo** | Trung tâm báo cáo · Kho báo cáo |
| | *Cài đặt* → **Ngưỡng & thông báo** | Tiêu chí & ngưỡng · Ngưỡng backup · Cảnh báo · Chi phí & nhắc hạn |
| | *Cài đặt* → **Dữ liệu & tích hợp** | Nguồn dữ liệu · Đối soát & mô phỏng · Tính năng · AI & MCP · Lưu trữ dữ liệu · Sao lưu & khôi phục |
| | *Cài đặt* → **Quy tắc owner** | Gán owner tự động · Rà soát owner |
| | *Cài đặt* → **Truy cập** | Người dùng & quyền · Đăng nhập & bảo mật · Thương hiệu · Thư viện API |

Nút **ⓘ** cạnh chỉ số, tiêu đề cột hoặc nhãn: bấm / chạm / Enter để xem công thức và ngưỡng, Esc hoặc bấm ra ngoài để đóng.

### Cách đọc và thao tác trên giao diện

Mọi trang theo cùng ba quy ước (chi tiết thiết kế: `design-system/ico/MASTER.md`, bối cảnh `docs/design/redesign/`).

**1. Kết luận trước, bằng chứng sau.** Trang chủ mở bằng **một dòng kết luận**; Điều hành và các trang khác mở bằng **khối kết luận**: vạch màu trạng thái, nhãn
trạng thái, một câu kết luận và câu dẫn. Mức của khối Điều hành trên web = mức xấu nhất giữa capacity và Điểm sức khoẻ
(cluster theo vCenter đang chọn; thêm hệ thống khi xem mọi vCenter) và **hạ tầng khác**: khi xem mọi vCenter còn tính sự kiện
đang mở không điểm nào đếm (VCSA, pool NetBackup, chứng chỉ TLS, Sophos, đối soát… — không gắn CI hoặc CI ngoài mọi cluster / hệ
thống) và nhóm nguồn mất kết nối như chip trên thanh trên; lọc theo owner thì bỏ hai phần này. Khi một mảng kéo xuống, câu kết luận
nêu mảng đó và dòng capacity đứng sau. **Thẻ đối tượng** (host, VM, datastore, máy chủ, cluster) cũng mở bằng một kết luận = mức
xấu nhất các phần của thẻ, nêu phần kéo xuống; mức datastore dùng cùng ngưỡng + dự báo đầy như danh sách Datastore. PDF Capacity vẫn chỉ kết luận theo capacity. Câu ở tab Điều hành trùng với hộp “Tổng kết — vấn đề & quyết định” của PDF Vận hành.
Dưới đó là dải KPI có **bullet bar** (vạch mảnh 80 % = bắt đầu THEO DÕI, vạch đậm 100 % = ngưỡng).
Các trang vận hành cũng mở bằng khối kết luận: Lệch cấu hình, Vòng đời & bản vá, Hiệu suất VM, Khôi phục & DR, Đối soát
dữ liệu và cổng Owner (chế độ "Mọi hệ thống"). Mức của khối là mức của chính trang; trang **chưa có dữ liệu** để kết luận
(chưa đồng bộ, chưa nhập bảng EoGS / VMSA, chưa có số đo, chưa có nguồn) không vẽ khối mà hiện một dòng nói thiếu gì.

![Trang chủ — dòng kết luận, việc làm trước, Inbox dạng danh sách → chi tiết](images/ui/trang-chu.png)

![Điều hành (giao diện sáng) — kết luận, danh mục quyết định, dải KPI](images/ui/dieu-hanh.png)

Ở các trang giả lập và sizing (Mô phỏng capacity, Sizing, Mô phỏng sự cố, Dự phóng, Mô phỏng license, Nhu cầu năm sau): đổi đầu vào sau khi tính thì kết quả cũ mờ đi kèm dòng “Giả định đã đổi”, nút xuất / đưa vào ngân sách bị khoá cho tới khi tính lại (hoặc trả đầu vào về như cũ).

**2. Trạng thái đọc được không cần màu.** 4 mức luôn có **biểu tượng + nhãn chữ**:

| Nhãn | Biểu tượng | Hình thức |
|---|---|---|
| AN TOÀN | vòng tròn có dấu ✓ | viền mảnh |
| THEO DÕI | con mắt | nền hổ phách nhạt |
| CẢNH BÁO | tam giác ! | nền cam nhạt + vạch trái |
| VƯỢT NGƯỠNG | bát giác ✕ | **khối đỏ đặc**, chữ trắng |

Ở danh sách, biểu tượng nằm đầu dòng. Trình đọc màn hình đọc kèm nhãn. Thẻ xám (vd “Đang bật”, “Từ policy”) là
**loại / thuộc tính**, không phải trạng thái.

**3. Danh sách → chi tiết, không rời trang.** Inbox, Compliance, Client & RPO, Opex, Hợp đồng, Đợt thanh toán dùng cùng
một khung: danh sách bên trái (nhóm theo mức hoặc theo hạn, mỗi nhóm có tổng), chi tiết bên phải.
- **Chế độ xem** (nút tròn trên đầu danh sách) thay cho ô chọn trạng thái, vd Opex: *Đang mở · Sắp hết hạn · Quá hạn · Tất cả*.
- **Bàn phím**: `J` / `K` (hoặc ↓ / ↑) chuyển dòng, `Enter` mở; Trang chủ có thêm `E` (Đánh dấu xong), `H` (Ẩn 7 ngày), `N` (Nhận việc).
  `Ctrl + K` tìm host / VM / mã ở mọi trang. `G` rồi một chữ mở thẳng một trang (danh sách ở bảng `?`).
- **Ghim trang**: nút ghim cạnh tên trang, tối đa 12 trang mỗi tài khoản; trang đã ghim đứng đầu menu con và đầu hộp `Ctrl + K` khi chưa gõ gì.
  - **Lưu bộ lọc** (nút cạnh *Ghim*): giữ trang kèm bộ lọc và phạm vi đang chọn dưới một cái tên, tối đa 8; hiện ở đầu menu con và trong `Ctrl + K`.
  - **Phạm vi nằm trong đường dẫn**: chép địa chỉ trang gửi cho đồng nghiệp thì họ thấy đúng vCenter / cluster / host đó. Bộ lọc owner không đi kèm.
    Ô phạm vi đang lọc được tô đậm, bấm *Bỏ lọc* để về toàn bộ. Số cạnh tên mục (“5 việc”) là số việc đang mở trong Inbox của toàn tổ chức, không phải mức của trang.
  Hộp này cũng liệt kê 6 thẻ đối tượng và 4 hồ sơ chi phí vừa mở.
- **Mọi thẻ đối tượng (VM, host, cluster, máy chủ, datastore, CI khác) là một trang**: tên + mức + một câu → *Cần xử lý* (mảng xấu hơn AN TOÀN, nặng trước) → *Thông tin* → *Các phần khác*. Mỗi mảng một
  dòng (mức, câu tóm tắt, nút chính), bấm *Chi tiết* để mở tại chỗ. *Sự kiện & thay đổi* chỉ lên *Cần xử lý* khi nặng hơn mọi mảng khác,
  để một chuyện không nằm hai chỗ. Đang đọc hoặc không đọc được sự kiện thì không kết luận AN TOÀN. Link cũ `?tab=events|config|inventory`
  mở đúng mảng. Mở thẻ từ đâu thì menu cũng sáng *Kiểm kê*, đường dẫn ghi “Kiểm kê / Host / <tên>”.
- **Mức của thẻ host** gồm cả phát hiện theo ngưỡng capacity và Dell OME, không chỉ cấu hình và sự kiện. Máy chủ: Dell OME, đối soát, sự kiện.
  Datastore: mức của datastore và sự kiện. Cluster: điểm sức khoẻ và sự kiện; sự kiện luôn ở *Các phần khác* vì điểm đã tính.
- **Số trên menu** `✖ 40 / 114` = 40 việc vượt ngưỡng trong 114 việc đang mở. Bộ lọc Inbox chỉ giữ trong phiên; mở lại Trang chủ là thấy đủ,
  khi đang lọc thì danh sách ghi “Đang hiện 5 / 288” và có nút *Bỏ lọc*.
- **Kết luận trên thẻ VM** là mức xấu nhất của mọi khối trên thẻ: backup, agent, Sophos, Zabbix (cả phân vùng đầy), nghẽn, cấu hình, phát hiện tuân thủ, sự kiện.
- **Trợ giúp ngay trong app**: nút ⓘ cạnh tên trang nói trang dùng để làm gì; nút *Hướng dẫn sử dụng* (sách, chân thanh bên
  hoặc trong bảng `?` phím tắt) mở `docs/huong-dan-su-dung.md` (viết cho người dùng, mỗi mục `##` = một mục menu, kiểm
  bằng `test_home.py`) ở đúng mục của trang đang xem (`GET /api/help/guide`).
- **Lỗi luôn có lối đi tiếp**: hộp lỗi nêu nguyên nhân (mất kết nối, không có quyền, không còn dữ liệu, máy chủ lỗi kèm
  *Mã yêu cầu* để quản trị viên tra nhật ký) và có nút *Thử lại* / *Tải lại trang* hoặc nút về danh sách.
- Màn hình **dưới 1024 px**: danh sách chiếm toàn màn; bấm một dòng thì chi tiết mở bên dưới (Compliance, Client & RPO,
  Trang chủ) hoặc trong hộp thoại (Opex, Hợp đồng).

![Compliance — phát hiện nhóm theo mức độ, chi tiết có “Nên làm gì” và mã đối soát](images/ui/compliance.png)

![Opex — chế độ xem, nhóm theo mốc hết hạn kèm tổng tiền, chi tiết có hành động chính ở đầu](images/ui/opex.png)

Các trang tổng quan khác:

![Capacity — dải KPI có bullet bar, small multiples theo cluster](images/ui/capacity.png)

![Backup — kết luận, dải KPI, biểu đồ số job và dung lượng tách riêng](images/ui/backup.png)

![Client & RPO (giao diện sáng) — nhóm theo đánh giá, chi tiết có nút “Xem job của client”](images/ui/backup-client-rpo.png)

![Hợp đồng (giao diện sáng) — chế độ xem theo trạng thái, chi tiết version / thanh toán bên phải](images/ui/hop-dong.png)

![Đợt thanh toán — nhóm theo hạn kèm tổng tiền; chọn một đợt mở hợp đồng với đợt đó đã mở rộng](images/ui/dot-thanh-toan.png)

**Sáng / tối và điện thoại.** Nút giao diện ở thanh trên chọn **Theo hệ thống** (mặc định, theo hệ điều hành), **Sáng** hoặc **Tối**
(lưu theo máy). Dưới 1024 px menu con thành dải cuộn ngang dưới thanh trên; dưới 640 px thanh miền chuyển xuống đáy màn hình.
**Ô ngày** gõ theo dạng `dd/mm/yyyy` (chấp nhận `5/12/2026`, dấu `-` hoặc `.`), hoặc bấm nút lịch để chọn (popover lịch, phím mũi tên / Enter / Esc); ngày sai hoặc ngoài khoảng cho phép
báo lỗi ngay dưới ô sau khi rời ô.

<img src="images/ui/trang-chu-dien-thoai.png" alt="Trang chủ trên điện thoại (390 px)" width="260">

**Trang chủ "Hôm nay cần làm"** (chung cho mọi người, lọc theo quyền):
- **Một dòng kết luận**: mức cao nhất trong việc mới 24 giờ + câu + số việc đang mở (kèm việc tồn từ trước) + capacity. Không đọc được
  Inbox hoặc một nguồn thì nói rõ chưa kết luận được, không hiện số 0 hay AN TOÀN.
- **Lọc theo miền** (ô *Mọi miền*): nhóm theo mục menu, mục nặng nhất trước, mỗi lựa chọn kèm số việc và mức; nhóm cuối là nguồn không có việc.
  Nút "Xử lý N việc của mục này trong Inbox" ở các trang mở Inbox với đúng N việc đó (`#/home?entry=<mục>` hoặc `?source=<nguồn>`).
- **Inbox** gom từ mọi module:
  - cluster vượt ngưỡng / ≥ 90%;
  - phát hiện backup, tỷ lệ thành công / độ phủ / RPO dưới 90%;
  - license và Opex sắp hết hạn;
  - đợt thanh toán đến hạn;
  - báo giá chờ kiểm tra (Biên tập) / chờ chọn NCC (Duyệt);
  - tờ trình chờ duyệt (Duyệt).
- Mỗi mục mở chi tiết ngay bên phải: **Nên làm gì**, số liệu, nút **Mở trang nguồn** (tới đúng trang, kể cả mở chi tiết
  khoản Opex). Đánh dấu **Xong** hoặc **Ẩn 7 ngày** (*Ẩn khác*: 1 hoặc 30 ngày) theo từng người.
- **Nhận và giao việc**: *Nhận việc* (phím `N`) giao cho chính mình; chọn nhiều dòng thì *Nhận N việc* hoặc *Giao cho…*. Dòng đứng
  yên tại chỗ tới khi làm mới hoặc đổi bộ lọc; thông báo có **Hoàn tác** trả lại người xử lý cũ. Tự nhận
  một việc thì sự cố đang mở của việc đó cũng được nhận (Hoàn tác trả lại cả hai).
- **Điều hành**: chưa có điểm sức khoẻ thì ghi *Đang tính…*, đọc lỗi thì *Chưa rõ* kèm *Thử lại* (không bao giờ tạm hiện AN TOÀN).
  Đề xuất cần lãnh đạo nằm ngay dưới câu kết luận, sau đó 3 mục nặng nhất; snapshot lẻ xếp sau cluster / dịch vụ.
- **Thẻ đối tượng**: mọi phần từ THEO DÕI trở lên nằm ở *Cần xử lý*.
- **Đi sâu tới nguyên nhân** (alarm vCenter, sức khoẻ host, snapshot, datastore, storage, phần cứng Dell OME, backup,
  capacity): khung chi tiết có thêm
  - **Chi tiết**: thông tin chính của đối tượng (vCenter, cluster, thời điểm kích hoạt, model, service tag, overcommit…);
  - **Sự kiện liên quan**: sự kiện cụ thể đứng sau mục, bấm để mở đúng đối tượng — mọi alarm đang kích hoạt trên cùng
    host / VM / datastore kèm cảm biến phần cứng của host; alert đang mở của mảng storage; linh kiện lỗi và alert OME 7 ngày
    (mã MessageId); job backup lỗi (job ID, mã status, policy); snapshot của VM; host tải cao nhất của cluster;
  - **Đi tới**: thẻ host / VM / máy chủ vật lý, trang sức khoẻ host.
- Nút mở trang nguồn đưa tới **đúng đối tượng**, không chỉ trang chung: `#/health/alarms?alarm=<vCenter>|<mã alarm>` mở
  hộp thoại alarm (alarm khác cùng đối tượng + cảm biến), `?ds=` mở biểu đồ datastore, `?host=` / `?vm=` / `?q=` lọc bảng,
  `?array=` cuộn tới mảng storage và mở danh sách alert, `#/backup/clients?client=` chọn client, `#/backup/jobs?q=` tìm job,
  `#/hardware?s=&d=` mở máy chủ OME. Trên trang Alarm vCenter, bấm một dòng cũng mở hộp thoại này.
- **Mở trên vSphere Client**: alarm của vCenter thật (không phải demo, không phải Proxmox / Nutanix) có thêm nút mở đúng
  host / VM / datastore / cluster trên vSphere Client (tab mới, cần đăng nhập vCenter). Link dựng từ mã đối tượng (moId), loại
  đối tượng và `about.instanceUuid` đọc cùng phiên vCenter (cột `entity_moid` / `vim_type` / `vc_uuid` của `vc_alarm_states`,
  có sau lần đồng bộ kế tiếp) và host khai báo ở Kết nối nguồn dữ liệu; phần nào không hợp lệ thì không hiện nút
  (`vcenter/links.py`). Xác nhận / xoá alarm vẫn làm trên vSphere Client — ICO chỉ đọc.
- **Giao việc / Ai xử lý**: bấm **Giao việc** để giao mục cho một người (ghi nhật ký). Người được giao phải có quyền xem
  module của mục đó. Chế độ xem: *Cần xử lý · Giao cho tôi · Chưa ai nhận · Xong / ẩn*. Chế độ cuối tách hai nhóm *Đang ẩn* (ghi “tới” ngày hiện lại) và *Đã đánh dấu xong*; dòng dưới kết luận có liên kết *N việc đang ẩn*. Cluster, host, datastore, VM trùng tên ở nhiều vCenter ghi kèm tên vCenter. Một việc có người xử lý khi đã giao trong Inbox, hoặc khi sự cố gắn với nó (chưa đóng) đã được bấm *Nhận xử lý* ở trang Sự cố — cùng nghĩa “chưa ai nhận” với trang Sự cố; trong mỗi mức, việc chưa ai nhận đứng trước. Ngay dưới dòng kết luận là hộp *Làm trước*: tối đa 3 việc ở mức cao nhất chưa ai nhận, mã độc / mất dữ liệu / cluster không chịu được mất 1 host xếp trước alarm, mỗi việc ghi lý do; bấm để chọn việc đó. Ô *Tìm* khớp tiêu đề, đối tượng, IP và nằm trong URL; các việc cùng nguồn, cùng nguyên nhân gom thành một dòng, bấm để mở.
  Mục xấu đi (lên mức cao hơn) sẽ hiện lại.
- Bộ lọc được nhớ phía máy chủ (`/api/me/prefs`).

**Lịch hạn**: mọi mốc có ngày, gồm cả mốc đã quá hạn trong 90 ngày, nhóm theo *Đã quá hạn / 7 ngày tới /
Trong 30 ngày / theo tháng*:
- Opex hết hạn
- Đợt thanh toán
- License hết hạn (quyền sử dụng đã khai và key vSphere đang dùng)
- Bảo hành Dell hết hạn (đọc từ OME, mỗi máy một dòng)
- Báo giá hết hiệu lực

Ai được biên tập nguồn nào thì có nút **Bỏ qua nhắc** ở dòng đó (xem *Nhắc hạn* ở mục Chi phí). Mục đã bỏ qua chỉ hiện
khi chọn *Loại mốc → Đã bỏ qua nhắc*, kèm nút **Nhắc lại**.

**Hợp đồng & thanh toán → Đợt thanh toán**: mọi đợt của mọi hợp đồng, nhóm theo hạn (Quá hạn · Trong 30 ngày · 31–90 ngày ·
Sau 90 ngày · Chưa có hạn · Đã thanh toán) kèm tổng tiền từng nhóm, tình trạng hồ sơ và tổng chưa thanh toán. Chọn một đợt là mở
hợp đồng của đợt đó ở bên phải để tick hồ sơ, nộp hồ sơ, ghi nhận thanh toán. Kết luận và KPI (chưa thanh toán, quá hạn, thiếu
hồ sơ) luôn đếm trên mọi đợt chưa trả, không theo bộ lọc danh sách.
Ô **Tìm** lọc theo mã / tên hợp đồng, tên đợt, nhà cung cấp. Đợt của hợp đồng chưa ký ghi bước cần làm ở hợp đồng; hợp
đồng có lịch đợt vượt giá trị được gắn THEO DÕI ở danh sách, chi tiết và Tổng quan ngân sách, và lưu đợt làm vượt phải xác nhận.
**Quy hoạch capacity → Dự phóng tăng trưởng**: nút **Xem kết quả** hiện ngay trên màn hình đề xuất, bảng theo kịch bản
và theo cluster (cùng engine với PDF).

**Cảnh báo vận hành qua Discord** (mức 90%):
- Ngưỡng: cluster có CPU hoặc RAM ≥ 90% ngưỡng overcommit, hoặc tỷ lệ backup thành công 7 ngày / độ phủ VM / client đạt
  RPO dưới 90%.
- Kiểm tra sau mỗi chu kỳ đồng bộ. Mỗi cảnh báo gửi **một lần**, báo "Đã hết" khi trở lại bình thường, rồi gửi lại nếu
  tái phát.
- Gửi tới các kênh Discord (Cài đặt → Cảnh báo) có tick *Nhận cả cảnh báo vận hành*.
- Admin chạy thử bằng `POST /api/admin/ops-alerts/run`.

**Tìm kiếm chung (Ctrl + K hoặc nút *Tìm* trên thanh trên cùng)**:
- Tìm được: host, VM (theo tên, IP, hostname guest), client backup, mọi mã nghiệp vụ (OPX / CPX / HD / BG / CTVP / TT,
  theo mã hoặc tên), nhà cung cấp (tên, tên viết tắt, tên gọi khác), mọi trang.
- Có sẵn thao tác nhanh: tạo Opex, tạo gói báo giá, tạo dự án cải tạo, xem kết quả quy hoạch, đồng bộ, chẩn đoán lỗi backup,
  kiểm tra trước thay đổi, khai cửa sổ bảo trì, tra IP. Chưa gõ gì thì thao tác của khu vực đang mở đứng trước.
- Kết quả lọc theo quyền: người không có vai trò Chi phí không thấy mã chi phí.
- Mở mã nào là vào đúng chi tiết của mã đó.
- **Tra cứu nhanh VM**: gõ tên VM, IP (cả IP phụ của NIC thứ hai, mạng backup…) hoặc hostname trong HĐH (đủ FQDN hay tên
  ngắn). VM khớp đúng đứng đầu: IP chính khớp đúng > tên / IP phụ / hostname khớp đúng > khớp đầu chuỗi > chứa chuỗi; cùng
  hạng thì VM đang bật trước. Dòng ghi rõ khi khớp theo *IP phụ* hay *hostname*. IP nhiễu (dải `XCHECK_NOISE_CIDRS`, mặc định
  docker `172.17.0.0/16`; loopback, link-local) không dùng để tìm. Gõ một IP đầy đủ mà không VM nào khớp đúng → dòng *IP* (Tra IP:
  ai đang giữ, lịch sử) lên đầu.
- **Khung xem trước** (màn ≥ 1024 px): chọn một VM bằng ↑ ↓ là thấy ngay *Hồ sơ nhanh VM* bên phải, kèm nút *Mở thẻ VM* (= Enter),
  *Sao chép IP / tên / hostname*, *Tra IP*, *Độ phủ backup*. Phần định danh hiện tức thì; phần còn lại nạp sau khi dừng ở dòng đó
  0,2 giây. Màn hẹp hơn không có khung — Enter mở thẻ VM. Tìm kiếm không áp bộ lọc Owner (toàn cục).

**Trang đối tượng (một đối tượng — một trang)**, mở từ bảng Host & VM, Compliance, Độ phủ backup và từ tìm kiếm:
- **Host**: capacity, phần cứng & ESXi, trạng thái cluster (HA / DRS), phát hiện compliance, VM trên host, và
  bảo hành / hợp đồng Opex có khai báo thiết bị này (nếu có vai trò Chi phí).
- **VM**: một trang, không tab. Đầu trang có tên, IP, mức chung và một câu kết luận; mức chung chỉ là AN TOÀN khi có phần đã đo được, nếu không
  ghi "chưa đủ dữ liệu". *Cần xử lý* gồm các phần nặng hơn AN TOÀN; *Thông tin* gồm định danh, nơi chạy (vCenter › cluster › host › máy chủ
  vật lý; mọi datastore có dữ liệu, *chính* đứng đầu), hệ thống & owner (gán); *Các phần khác* là phần còn lại. Bấm
  *Chi tiết* để mở từng phần: sự kiện, backup, agent tiêu chuẩn, Sophos, nghẽn, Zabbix, cấu hình & tuân thủ, phiếu ServiceDesk, tác động.
  Khung xem trước Ctrl + K dùng cùng dữ kiện.

**Quy hoạch → Capex nháp**: ở bảng kết quả theo cluster, nút **Tạo Capex nháp** tạo dự án Capex gồm n node theo kịch bản
cơ sở (năm tài chính = năm đặt hàng, đơn giá tuỳ chọn), rồi mở dự án vừa tạo.

**AI dùng chung (Cài đặt → AI & MCP, admin)** — một cấu hình cho mọi tính năng AI:
- **Kết nối**: nhà cung cấp (Anthropic), model (mặc định `claude-opus-5-5`), effort, API key (mã hoá, không trả về),
  *Cho phép gửi dữ liệu ra ngoài*.
- **Công tắc từng tác vụ**: soạn tờ trình, đọc báo giá PDF scan, tóm tắt khác biệt báo giá, **bản tin trang chủ**,
  **tổng kết báo cáo PDF**, **phân tích lỗi backup**, **ánh xạ cột file nhập**, **phân loại hệ điều hành**,
  **tóm tắt biến động VM**, **nhận định sizing**, **tóm tắt thay đổi hợp đồng**, **đọc hoá đơn**, **Hỏi ICO**.
- **Che tên** trước khi gửi (bật mặc định), thay bằng mã `<host:…>` / `<ip:…>` / `<email:…>`, rồi khôi phục trong
  kết quả. Phạm vi che:
  - host, IP, VM, client backup;
  - datastore, mảng / volume storage, thiết bị Dell OME, hostname IPAM;
  - **mọi địa chỉ email** (owner / backup / support là dữ liệu cá nhân).
- **Hạn mức được giữ chỗ trong DB**: mỗi lượt gọi giữ trước chi phí tối đa của nó trong một lệnh UPDATE có điều kiện, nên
  nhiều pod cùng gọi cũng không vượt hạn mức. Phần giữ chỗ được trả lại sau lượt gọi; phần còn sót do pod chết tự hết
  sau 15 phút.
- **Hạn mức 100 USD / tháng**: chạm hạn mức thì AI tạm dừng, các chức năng quay về văn bản theo luật.
  **Cảnh báo ở 50 USD**: gửi Discord (kênh có tick *Nhận cả cảnh báo vận hành*) và hiện trong Inbox của admin,
  mỗi tháng một lần. Có giới hạn số lượt gọi mỗi người mỗi giờ.
- **Nhật ký và thống kê**: mỗi lượt (tác vụ, người, model, token, chi phí, thời gian, mã request, phiên bản prompt,
  phản hồi 👍 / 👎; không lưu nội dung) vào `ai_runs`. Admin xem qua MCP `ico_ai_usage`.
  Thống kê theo tác vụ và 30 lượt gần nhất.
  - Chi phí tính theo giá niêm yết của model đã trả lời; model lạ tính theo giá cao nhất.
  - Cùng dữ kiện thì dùng lại kết quả trong 6 giờ, không tính phí lần sau.
- **Trang chủ → AI tóm tắt hôm nay**: tóm tắt Inbox của chính người bấm (theo quyền) cùng bản tin capacity.
- **Trung tâm báo cáo → Tổng kết bằng AI**: thêm hộp "Tổng kết (AI soạn)" vào PDF Vận hành / Kỹ thuật, Backup và Kế hoạch
  ngân sách. AI chỉ viết từ số liệu đã tính. Phần tổng kết theo luật vẫn giữ nguyên bên dưới để đối chiếu; AI lỗi
  hoặc tắt thì PDF ghi một dòng lý do.

**AI cho dữ liệu nhiều biến số** — chỉ là đề xuất; nút AI chỉ hiện khi tác vụ đang bật:
- **Backup → Tổng quan → AI phân tích lỗi**: gom job lỗi theo nguyên nhân gốc, giải thích mã lỗi chưa có trong bảng
  mã, đề xuất thứ tự xử lý. Chỉ gửi số job đã gom theo mã × policy × loại job (không gửi từng job). Mức độ ở các bảng
  vẫn theo luật; mã lỗi AI nêu mà không có trong kỳ bị bỏ. Tên policy được gửi nguyên văn (tên client trùng với
  danh mục được che).
- **Nhập file host / VM bố cục lạ** (không nhận ra cột tên / CPU): hộp **Chọn cột** hiện ra; bấm **AI đề xuất** để AI
  điền sẵn. AI chỉ nhận tiêu đề cột và tối đa 5 dòng mẫu đã che (chữ → `a`, số → `9`; số đo và từ trạng thái giữ
  nguyên; tiêu đề trông như dữ liệu — file không có dòng tiêu đề — cũng bị che). Cách ánh xạ đã xác nhận được **nhớ**
  theo bộ tiêu đề cột (bảng `import_mappings`); lần sau tự áp dụng. Chỉ người lưu hoặc admin sửa được một cách ánh xạ;
  admin xem / xoá qua `GET` / `DELETE /api/import-mappings`.
- **Kiểm kê → HĐH guest → AI gợi ý VM chưa rõ**: đề xuất họ / phiên bản / edition cho tối đa 60 VM *Other / Unknown*
  chưa ghi đè, kèm độ tin cậy và lý do. Chỉ đề xuất tin cậy cao được tick sẵn. Tick chọn rồi **Ghi đè các VM đã chọn** (dùng ghi đè thủ công sẵn có, ghi chú
  "AI đề xuất").
- **Capacity → Xu hướng & biến động → AI tóm tắt biến động**: tóm tắt VM thêm / bỏ / đổi cấu hình trong kỳ theo cluster.

**AI nâng cao và Kho báo cáo:**
- **Sizing → AI nhận định**: diễn giải phương án, rủi ro, câu hỏi cần làm rõ với khách hàng và một đoạn gửi khách
  (số liệu giữ nguyên từ bộ tính sizing).
- **Hợp đồng → So sánh version → AI tóm tắt thay đổi**: từng thay đổi gắn chủ đề (thanh toán, giá, phạt, bảo hành,
  SLA…) và mức rủi ro với bên mua; tối đa 60 thay đổi gửi AI. Quyền như xem so sánh (Chi phí — Xem).
- **Đợt thanh toán → AI đọc hoá đơn** (hồ sơ có file PDF, vai trò Biên tập): AI chép số hoá đơn, MST, số tiền; **hệ
  thống** đối chiếu với số tiền đợt, MST nhà cung cấp, mã / tên hợp đồng và kiểm tra tiền trước thuế + VAT = tổng.
  Không tự tick hồ sơ; có nhật ký. Cùng file thì dùng lại kết quả.
- **Hỏi ICO** (nút trên thanh trên cùng): hỏi bằng tiếng Việt. AI chỉ dùng công cụ **chỉ đọc**, chạy với quyền của người
  hỏi.
  - Công cụ có sẵn:
    - tìm kiếm, thẻ host / VM, capacity cluster;
    - client backup, VM chưa backup;
    - Inbox (đủ mọi nguồn, kể cả Phần cứng và Rà soát owner);
    - sổ CI và tác động;
    - **phần cứng Dell OME**: trạng thái, ổ dự báo hỏng, firmware, bảo hành;
    - **hệ thống & owner**: tìm hệ thống, hoặc VM thuộc hệ thống nào;
    - **trạng thái nguồn dữ liệu**;
    - **tra IP**: IPAM và đối tượng mang IP.
  - Module tắt hoặc dữ liệu chi phí không đủ quyền thì công cụ không trả.
  - Tối đa 5 vòng tra cứu mỗi câu; câu trả lời kèm link tới thẻ host / VM.
  - Mỗi câu trả lời có nút **👍 / 👎**: chỉ người hỏi bấm được, bấm lại để bỏ. Tỷ lệ hài lòng theo tác vụ hiện trong
    `ico_ai_usage`, dùng để so trước / sau khi đổi model hay prompt.
- **Báo cáo → Kho báo cáo**: tick *Lưu vào kho* ở Trung tâm báo cáo, mỗi PDF xuất ra (Capacity, Sức khoẻ hạ tầng, Phần cứng,
  VM theo hệ thống, Rà soát owner, Backup, License, Sizing, Ngân sách, Cải tạo) được lưu một bản trong DB kèm người xuất, thời điểm, tham số. Mỗi người giữ tối đa 100 bản (bản cũ nhất của chính
  người đó bị thay), 400 ngày, 25 MB mỗi bản; cùng nội dung không lưu hai lần. Chỉ các route báo cáo trong danh sách được lưu. Báo cáo chi phí chỉ người có vai trò Chi phí xem được; người lưu hoặc admin xoá được.

**Chuẩn hoá BOM (Giải pháp & báo giá)** — tải file Excel BOM thô, xuất một file Excel trình bày chuẩn, giống nhau cho mọi hãng:
- Nhận ra **Dell Solutions Configurator** (dòng sản phẩm + option, giá option tính cho 1 máy), **Cisco CCW estimate**
  (danh sách phẳng — thiết bị chính bắt đầu cấu hình mới — hoặc có số dòng 1.0 / 1.1; giá net, thời hạn dịch vụ),
  **HPE Aruba IRIS** (Line# 1.0 / 1.1, dòng "INCLUDED" giá incl. được ẩn), HPE One Config và bảng kê thông thường.
  Số lượng linh kiện của Cisco / HPE là tổng cho mọi thiết bị; hộp thông số quy về 1 thiết bị. Thiết bị giống hệt nhau
  ở nhiều dòng được gộp (cộng số lượng); cùng model khác option được đánh số "(cấu hình 1)", "(cấu hình 2)".
- Gom theo đầu mục: Máy chủ, Thiết bị mạng, Tường lửa, Lưu trữ, SAN Switch, Cân bằng tải, Sao lưu, Phụ kiện (module quang,
  cáp), Phần mềm & License, Dịch vụ.
  Sửa được tên, đầu mục, số lượng và từng thông số trước khi xuất.
- Mỗi cấu hình có **hộp thông số cho 1 thiết bị**: máy chủ (model, CPU, RAM tổng, ổ đĩa, cổng mạng, cổng HBA, module quang,
  nguồn, bảo hành); switch (cổng, tốc độ, module quang, license Basic / Advanced / DNA…); firewall (throughput, cổng,
  subscription, HA); storage (bộ điều khiển, ổ đĩa, dung lượng thô, cổng host); SAN switch; load balancer — kèm **giá 1 thiết bị,
  thành tiền theo số lượng và giá niêm yết trên file gốc** để đối chiếu.
- File xuất: sheet **BOM** (khối thông tin, mục La Mã, bảng hàng có công thức Thành tiền, cộng từng cấu hình / đầu mục, tổng,
  VAT tuỳ chọn; số không kèm đơn vị, tiền tệ ghi ở tiêu đề cột; số trang ở chân trang), **Tổng hợp** (theo đầu mục, **theo loại
  chi phí** — đầu vào TCO — và theo cấu hình) và **Dữ liệu gốc** (kèm loại chi phí, số tháng). Dòng "No …" / "NONE" / Factory
  Integrated giá 0 được ẩn. Quote có giá net thấp hơn giá list (Cisco CCW, HPE IRIS có chiết khấu) thêm cột **Giá list** và
  **% giảm** (công thức 1 − net / list); trang in khổ ngang.
- **Loại chi phí** từng dòng (tự gán, sửa được ở Báo giá hãng): *Phần cứng*, *License vĩnh viễn*, *License theo kỳ*
  (subscription, "3 Year Term"), *Hỗ trợ / bảo hành theo kỳ* (ProSupport, SNTC / `CON-`, Tech Care, Care Pack…), *Dịch vụ một lần*
  (triển khai, đào tạo). Số tháng đọc từ mô tả ("60 Month(s)", "5Y", "3-year", cột Service Duration của CCW).
- Trang Chuẩn hoá BOM không lưu file trên máy chủ. Tính năng bật / tắt ở Cài đặt → Tính năng (`bom`, nhãn *Giải pháp & báo giá*).

**Báo giá hãng (Giải pháp & báo giá → Báo giá hãng, `#/solution/quotes`)** — quote của hãng lưu ở dạng chuẩn, làm đầu vào
cho phương án giải pháp và TCO (thiết kế `docs/design/solution-quotes.md`):
- Tải file .xlsx hoặc **PDF có kẻ bảng** (cùng bộ đọc với Chuẩn hoá BOM: bảng của mọi trang PDF ghép thành một sheet; chữ "USD"
  ở tiêu đề trang được dùng để đoán tiền tệ). PDF không kẻ bảng hoặc bản scan bị từ chối kèm hướng dẫn xuất Excel — không đoán
  bảng từ căn lề chữ vì mô tả xuống dòng làm lệch số liệu. Hệ thống đoán **hãng** theo định dạng / model, lưu cấu hình, thông số,
  dòng hàng với giá list / % giảm / giá net, loại chi phí và số tháng. Tiền lưu theo tiền tệ gốc của quote (USD / VND); tỷ giá
  đặt ở hồ sơ giải pháp, một tỷ giá cho cả hồ sơ.
- **Tổng hãng ghi**: bộ đọc lấy tổng trước VAT hãng in trên file — "Sub total / Tổng trước VAT / Solution List Price", hoặc
  "Total / Quote Total / Tổng cộng" khi file không có dòng VAT (mô tả hàng như "Total Care 3Y" không bị nhận nhầm).
- **Cần xem trước khi xác nhận**: lưu ý của bộ đọc (vd tổng option khác giá 1 máy trên file Dell), **cộng các dòng ≠ tổng hãng
  ghi**, dòng không có giá, SL × đơn giá ≠ thành tiền (lệch quá 1.000 đ / 1 cent).
- Sửa được: tên, hãng, nhà phân phối, số / ngày / hiệu lực báo giá, điều khoản; tên, đầu mục, số lượng, cách ghi SL linh kiện
  của từng cấu hình (hộp thông số tính lại); loại chi phí và số tháng từng dòng. Giá không sửa ở đây — file của hãng là gốc, sai
  thì tải lại. Mỗi lần lưu đưa báo giá về *Chờ kiểm tra*; bấm **Xác nhận đã kiểm tra** khi đã đọc lại.
- Xuất **Excel chuẩn** (cùng định dạng Chuẩn hoá BOM, thêm hãng / số / ngày / hiệu lực báo giá) và **PDF tóm tắt** một trang
  (tổng, cấu hình, theo loại chi phí, điểm cần kiểm tra). Có lối tắt ở Trung tâm báo cáo → *Báo cáo theo hồ sơ*.
- Quyền theo vai trò Chi phí (vì có giá net / % giảm của hãng): *Xem* xem và xuất, *Biên tập* tải lên / sửa / xác nhận / xoá.

**Phương án giải pháp (Giải pháp & báo giá → Phương án giải pháp, `#/solution/cases`)** — một hồ sơ = một nhu cầu VM + một bộ giả
định sizing, chung cho 2–4 phương án A / B / C:
- **Nhu cầu VM**: nhập tay hoặc tải .xlsx / .csv cùng mẫu trang Sizing (Tên, SL, vCPU, RAM, Disk). Không lấy từ cluster đang chạy
  (quyết định 23/11/2026).
- **Giả định**: vCPU : luồng CPU, HT, vRAM : RAM, mức dùng tối đa, dự phòng nhu cầu, N+x, số host tối thiểu, tăng trưởng / năm,
  kỳ đánh giá 3 hoặc 5 năm — cùng ý nghĩa và giới hạn với trang Sizing. Phần dành cho hypervisor mỗi host lấy theo **nền tảng của
  từng phương án** (VMware / Hyper-V 2 core · 16 GB, Proxmox 4 core · 32 GB, Nutanix CVM 4 core · 48 GB).
- **Phương án**: tên, nền tảng, các báo giá hãng (tick ở danh sách Báo giá hãng) và **cấu hình host** chọn từ một cấu hình máy chủ
  của báo giá đã tick. Socket × core và RAM / host đọc từ hộp thông số của báo giá (vd "2 × … 16C/32T", "256 GB"); số host = số
  máy trong báo giá. Ô nhập tay thắng giá trị đọc được (để thử "nếu mua 5 máy").
- **Kiểm đủ / thiếu** (engine sizing, không tính riêng): số host cần (`size_profile`, kể cả N+x, nêu CPU hay RAM là giới hạn), mức
  dùng CPU / RAM với số host của phương án, mất x host còn gánh được không, số host cần theo từng năm khi tăng trưởng
  (`projection`) → năm phải mở rộng. Mức: **AN TOÀN** đủ hết kỳ · **THEO DÕI** đủ hiện tại, thiếu trước khi hết kỳ ·
  **CẢNH BÁO** thiếu ngay hoặc mất x host thì không gánh được.
- **Storage**: SAN — nhập *Storage dùng được (TB)* của phương án (sau RAID / giảm dữ liệu, tuỳ mảng), so với nhu cầu (disk × dự
  phòng × phần dư storage); dung lượng thô của báo giá storage (hộp thông số "Dung lượng thô") hiện làm gợi ý. HCI (storage
  local) — cộng ổ đĩa của các host trong báo giá (bỏ M.2 / BOSS) so với nhu cầu đã gồm hệ số bảo vệ. Thiếu storage → CẢNH BÁO.
- **Chi phí & TCO** (VND, kỳ 3 / 5 năm; quyết định 23/11/2026: không tính điện / rack / vận hành, **một tỷ giá cho cả hồ sơ**):
  - dòng báo giá trả ở năm 1; báo giá USD × tỷ giá hồ sơ (chưa nhập tỷ giá thì TCO báo thiếu);
  - cấu hình host **theo số host của phương án** (báo giá 2 máy, phương án 5 host → × 2,5); thiết bị khác giữ nguyên;
  - hỗ trợ / license theo kỳ: phủ ⌈số tháng / 12⌉ năm, hết kỳ thì gia hạn mỗi năm theo giá năm của dòng (không tăng giá —
    giá gia hạn thật khác thì sửa số tháng / thêm dòng); dòng không ghi số tháng coi là 12 tháng;
  - license hypervisor: *Đã có trong báo giá* / *Tính theo core (socket với nền tảng tính theo socket) / năm* (tối thiểu 16 core /
    CPU theo nền tảng) / *Không tính*;
  - Windows Server Datacenter (tuỳ chọn): mọi core vật lý của mọi host, ≥ 8 core / CPU, ≥ 16 core / host, pack 2 core, một lần.
- **So sánh phương án**: bảng cạnh nhau (nền tảng, cấu hình, số host / cần, core · RAM, mức dùng, N+x, năm mở rộng, kết luận, tổng
  báo giá, chi phí một lần, TCO, TCO / VM / tháng, % so với phương án chọn) và biểu đồ chi phí luỹ kế theo năm (có *Xem bảng*).
  **Phương án chọn = TCO thấp nhất trong các phương án AN TOÀN** (đủ cả kỳ): phương án CẢNH BÁO thiếu ngay, phương án THEO DÕI phải
  mua thêm host giữa kỳ mà TCO chưa gồm phần đó — không bao giờ là "rẻ nhất".
- **Trang hồ sơ** đọc theo thứ tự kết luận → biểu đồ chi phí luỹ kế + bảng so sánh → các phương án (mỗi phương án một dòng tóm
  tắt: mức, số host / cần, TCO, nhận định — bấm để mở form) → nhu cầu & giả định. Kết luận nêu phương án chọn, **đắt / rẻ hơn
  bao nhiêu so với phương án không đủ** và **khi các phương án không cùng phạm vi chi phí** (license / Windows ở phương án này,
  không ở phương án kia). Ô socket / core / RAM / số host để trống dùng giá trị *Từ báo giá* (ghi rõ dưới form); nhập số để ghi đè.
  Ô giá license / Windows chỉ hiện khi chọn tính. Thanh *Lưu & tính lại* bám đáy màn hình và báo *Có thay đổi chưa lưu*; rời trang
  khi chưa lưu thì hỏi lại; file xuất theo bản đã lưu. Mỗi hồ sơ / báo giá có địa chỉ riêng (`#/solution/cases?id=…`).
- **Báo giá hãng**: *Xác nhận đã kiểm tra* khi còn thay đổi chưa lưu sẽ **lưu rồi mới xác nhận** (trước đây thay đổi bị bỏ).
- **Xuất**: *PDF so sánh & TCO* (kết luận, so sánh kỹ thuật, chi phí & TCO + biểu đồ luỹ kế, nhu cầu & giả định, báo giá gắn) và
  *Excel* (So sánh · TCO theo năm có công thức cộng · Nhu cầu VM); có lối tắt ở Trung tâm báo cáo → *Báo cáo theo hồ sơ*.
- Quyền như Báo giá hãng (vai trò Chi phí). Lưu một lần bằng *Lưu & tính lại* (có khoá phiên bản).

Mục và tab của module đang tắt (Cài đặt → Tính năng) hoặc không đủ quyền (vai trò Chi phí) sẽ tự ẩn.
**Cài đặt** ở màn rộng (≥ 1024 px) liệt kê các tab theo 4 nhóm ngay trong menu con (Ngưỡng & thông báo · Dữ liệu · Owner · Truy
cập); màn hẹp dùng ô chọn *Mục*. Trang *Nguồn dữ liệu* chỉ còn một bảng nguồn; nhập thủ công (CSV / JSON) và dữ liệu mẫu nằm trong
mục gập cuối trang. AI tắt thì danh sách tác vụ AI thu gọn.
Các thành phần dùng chung (`frontend/js/ui.js`) giúp mọi trang thống nhất: pill 4 trạng thái, dòng trạng thái, hộp xác
nhận theo design system (thay `confirm()` của trình duyệt), trạng thái rỗng.

Giao diện web theo infra-ops (nền sáng và tĩnh, nét kẻ mảnh, một màu nhấn xanh logo; theme Theo hệ thống / Sáng / Tối), font Inter
và JetBrains Mono cho mã máy, tự host trong `frontend/vendor/`; số dùng tabular-nums, ngày `dd/mm/yyyy`.
Báo cáo PDF / Excel giữ màu và font Inter của HSC Design System. Nhãn AN TOÀN / THEO DÕI / CẢNH BÁO / VƯỢT NGƯỠNG
và ngưỡng giống nhau giữa web, PDF, Excel. Dưới 1024px menu con thành dải cuộn ngang, dưới 640px thanh miền xuống đáy. Xem mục
“Cách đọc và thao tác trên giao diện” ở trên.

### Thao tác giống nhau ở mọi trang (UI10)

- **Trang dài**: kết luận → việc cần làm → phần phụ gập, tiêu đề phần gập có số mục. Ở điện thoại, bộ lọc phụ / xuất / tải lại nằm trong
  một nút *Lọc và xuất*.
- **Form có thanh lưu**: báo “Đã lưu” cả khi dòng trạng thái ngoài màn hình; *Bỏ thay đổi* trả lại giá trị đang lưu.
- **Bàn phím**: Enter trên một dòng danh sách đưa con trỏ vào phần chi tiết; Esc đóng từng lớp (menu trước, rồi hộp thoại).
- **Hàng loạt** (ghi đè HĐH guest, duyệt yêu cầu ServiceDesk, giao sự cố, đề xuất owner…): ghi từng mục một, xong báo “n xong, m lỗi” kèm tên mục
  lỗi; mục lỗi vẫn được chọn để làm lại. Duyệt yêu cầu và đề xuất owner không hoàn tác được, hộp xác nhận nói rõ trước khi làm.
- **Chưa khai không phải là thiếu, cũng không phải là an toàn**: license chưa khai quyền sử dụng ghi *Chưa khai*; tủ rack trong ngưỡng nhưng thiếu
  kW / W / kg ghi *Chưa đủ dữ liệu* kèm lý do; khoản Opex chưa tới ngày bắt đầu ghi *Chưa bắt đầu · từ dd/mm/yyyy*. Web, PDF và Excel dùng
  cùng nhãn; cách tính mức, tổng tiền và mã đối soát không đổi.
- **Ảnh chụp license** không có tiêu đề, ghi chú mà trùng cả phạm vi lẫn kết quả với bản mới nhất thì không lưu thêm.

### VM luôn kèm IP

Tên VM trên VMware thường khác hostname mà system owner quản lý, nên **mọi danh sách VM đều có cột IP** (IP khách do
VMware Tools báo, lấy theo lần đồng bộ mới nhất):

| Nơi hiển thị | Danh sách VM có IP |
|---|---|
| Hệ thống & Owner | VM chưa có owner (ô lọc tìm được theo IP), VM của hệ thống; báo cáo VM theo hệ thống; email rà soát (thêm Cluster, IP và hostname trong máy ảo khi khác tên VM) |
| Rà soát owner | VM chưa có owner, VM chờ team hạ tầng quyết, hàng gán lại; cổng Owner (VM của hệ thống, phiếu rà soát); PDF / Excel kết quả rà soát |
| Sức khoẻ hạ tầng | Snapshot VM, alarm của VM; PDF / Excel Sức khoẻ hạ tầng |
| Compliance (VM idle / tắt lâu / over-provision) | Tab Compliance, CSV, PDF Kỹ thuật (cột IP), PDF Vận hành (IP dưới tên VM) |
| Biến động VM | Thêm mới / loại bỏ / di chuyển / đổi tên / đổi cấu hình, trên trang và trong PDF (IP của snapshot) |
| Backup | Client cần xử lý, Client & RPO (lọc theo IP), job backup; PDF (client, job lỗi), Excel (Client & RPO). IP lấy từ VM khớp client theo tên, hostname khách hoặc IP |
| Thẻ đối tượng | Datastore, máy chủ vật lý (Dell OME), host (có sẵn) |
| AI | Phân loại hệ điều hành |
| File CSV | `/api/export/csv` (VM, phát hiện) |

### Trung tâm báo cáo (Báo cáo → Trung tâm báo cáo)

Mọi file xuất của app ở một chỗ, chia theo nhóm. Ngoài các báo cáo này, **mọi danh sách có bộ lọc** (bảng hoặc danh sách → chi tiết, hộp thoại sau một con số) có nút
**Xuất Excel** ở thanh lọc: tải đúng các dòng đang lọc, cùng cột và chữ như màn hình (VM luôn kèm IP), sheet *Ghi chú* ghi bộ lọc
(kể cả bộ lọc Owner) và giờ xuất; mỗi lần xuất ghi nhật ký kiểm toán `export.xlsx`. Các danh sách này không có thẻ riêng ở đây.



| Nhóm | Báo cáo |
|---|---|
| Capacity | Báo cáo Vận hành / Kỹ thuật (PDF), danh sách host & VM (Excel), dữ liệu tổng hợp (CSV) |
| **Sức khoẻ & cấu hình hạ tầng** | **Báo cáo vận hành tháng** (PDF; chọn tháng), **Sự cố & SLA tháng** (PDF + Excel; chọn tháng), **Sẵn sàng chống ransomware** (PDF + Excel, lối tắt *Mở trang*), **Quyền quản trị vCenter** (PDF + Excel; chỉ admin, lối tắt *Mở trang*), **Kế hoạch nâng cấp theo đợt** (PDF + Excel của từng kế hoạch, lối tắt *Mở trang*), **Biên bản kiểm tra trước thay đổi** (PDF + Excel; mục tiêu + khung giờ), **Sức khoẻ hạ tầng** (PDF + Excel, mới), **Baseline cấu hình** (PDF + Excel), **Kế hoạch tối ưu VM** (PDF + Excel), **Vòng đời & bản vá** (PDF + Excel), **Phần cứng máy chủ Dell OME** (PDF + Excel; lọc mức, hạn bảo hành), **Đối soát dữ liệu hạ tầng** (PDF + Excel; lọc mức), **Bảo vệ endpoint (Sophos)** (PDF + Excel), **Tuân thủ agent tiêu chuẩn** (PDF kỹ thuật + PDF điều hành + Excel), **Sổ CI** (Excel, mới; lọc loại / trạng thái) |
| **Hệ thống & Owner** | **VM theo hệ thống** (PDF + Excel), **Chi phí hạ tầng theo hệ thống** (showback, PDF + Excel), **Dọn rác hệ thống** (Excel), **Hệ thống & Owner** (Excel nhập lại được), **Kết quả rà soát owner** theo kỳ (PDF + Excel; chỉ admin / quản trị Hệ thống & Owner) |
| Quy hoạch | Dự phóng tăng trưởng (PDF), Tổng kết năm & nhu cầu năm sau (PDF, Excel), **Đối soát VM cấp mới** (PDF, Excel; chọn tháng đóng phiếu), Sizing (PDF đầy đủ / bản đề xuất 2–4 trang, Excel, mẫu nhập) |
| License & kiểm kê | Tổng quan license (PDF), đánh giá license, cấu hình host, HĐH guest (Excel); **Tổng hợp tài sản & license** (PDF + Excel, mới), **Danh sách thiết bị Data Center** đang lọc (Excel, lối tắt *Mở trang*), **Biên bản kiểm kê tài sản Data Center** (PDF + Excel, lối tắt *Mở trang*), **Thiết bị Data Center dùng từ 5 năm** (PDF + Excel), **Liên thông dữ liệu thiết bị DC** (Excel), **Rack & điện: U trống, công suất** (PDF + Excel), **Bản vẽ mặt tủ: mỗi tủ một trang** (PDF), **Danh mục thiết bị: tuổi, bảo hành** (PDF + Excel) |
| Backup & DR | Báo cáo Backup Điều hành + Kỹ thuật (PDF), thống kê backup (Excel) — thẻ Kỹ thuật có tuỳ chọn *Policy giả định chuyển ra NAS* (tên policy, cách nhau dấu phẩy) áp cho cả ba file Backup, Chẩn đoán lỗi backup (PDF + Excel, ngày hôm nay; nút *Mở trang*), Flex Appliance (PDF + Excel; nút *Mở trang*), Khôi phục & DR (PDF + Excel), **Mô phỏng sự cố** (PDF + Excel; nút *Mở trang* tới Quy hoạch → Mô phỏng sự cố) |
| **Bằng chứng ISO 27001** (quyền Kiểm toán; nút *Mở trang* tới ISO 27001) | **Gói bằng chứng ISO 27001** theo kỳ (.zip) và **PDF tổng hợp** của gói; **Báo cáo kỳ** cho lãnh đạo xem xét (PDF, có ô ký); **Danh mục tài liệu**, **Lịch định kỳ** và **Khắc phục** (Excel, quyền *ISO 27001: tài liệu, lịch, khắc phục*) |
| Tài chính | Tổng quan ngân sách (PDF + Excel); **Danh mục dự án** (Excel, lọc loại / trạng thái); **Báo cáo theo hồ sơ**: lối tắt tới Ngân sách năm sau (Excel kế hoạch, **Tờ trình mua sắm PDF** — bìa, dự toán theo hạng mục, lý do bằng số, gợi ý giá + nguồn, phụ lục BOM host và danh sách thiết bị — và **Excel hồ sơ**: BOM × số host, Dự toán, Thiết bị; `GET /api/spend/plans/{id}/dossier.pdf`, `/dossier-bom.xlsx`, quyền xem Ngân sách), Hồ sơ dự án, Báo giá, BOM, Báo giá hãng, Phương án & TCO — mỗi hồ sơ xuất từ trang của nó |

- **Quy tắc:** tính năng nào có báo cáo (PDF / Excel / CSV) thì báo cáo đó cũng có ở đây. Báo cáo của một hồ sơ (kế hoạch, cải tạo,
  báo giá, BOM) được dẫn tới trang của hồ sơ qua thẻ *Báo cáo theo hồ sơ*. Test tự động chặn file xuất mới chưa gom về trang này.
- Nhóm của module đang tắt (hoặc thiếu vai trò Chi phí) bị ẩn; nút *Mở trang* chỉ hiện khi người dùng mở được trang đó.
- Mọi báo cáo theo **bộ lọc Owner** trên thanh trên.
- **Mã tài liệu và phân loại**: mọi PDF có cùng một khung: logo, tiêu đề, mã tài liệu, phiên bản ở đầu trang nhất; tên báo cáo + mã ở đầu các
  trang sau; mức phân loại, *Trang x / y* và giờ tạo ở chân mọi trang.
  - Excel dùng cùng mã: logo, tiêu đề, dòng *Mã tài liệu · Phiên bản · Phân loại* ở ba dòng đầu; khi in là khổ A4, chân trang có mã, mức phân loại, số trang và
    dòng tiêu đề bảng lặp lại ở mỗi trang. Bảng quá rộng thì in thành 2–3 trang ngang thay vì chữ quá nhỏ. Ngày giờ là ô ngày thật theo giờ Việt Nam, lọc và
    sắp xếp được. File dữ liệu (bảng đang xem, mẫu nhập, BOM) chỉ có mức phân loại, không có mã.
  - Email ICO gửi (cảnh báo, nhắc hạn, rà soát owner, báo cáo tháng, bản tin tuần) và bản nháp .eml dùng một khung: logo, tiêu đề, bảng có mức trạng thái, IP cạnh tên VM, nút mở
    ICO, mức phân loại ở chân. Trên điện thoại, bảng rộng xếp thành từng mục. Logo nằm trong email, không tải từ Internet. Email không có mã tài liệu. Nút chỉ hiện khi đã
    khai `PUBLIC_URL`.
  - Mã đi theo quy tắc `ITD-Loại-Lĩnh vực-Số`, ví dụ `ITD-BC-BK-01`. Loại: QT quy trình, HD hướng dẫn, BM biểu mẫu, BC báo cáo. Lĩnh vực: HT vận
    hành hạ tầng, BK backup, AT an toàn thông tin, TS tài sản, HS hệ thống và owner, TC tài chính.
  - Bốn mức: CÔNG KHAI, NỘI BỘ, HẠN CHẾ (mặc định), BẢO MẬT. Mức phân loại chỉ là nhãn trên tài liệu, không đổi ai được tải báo cáo.
  - ICO điền sẵn mã và phiên bản 0.1 (bản nháp, chưa ban hành). Admin sửa ở **Cài đặt → Truy cập → Thương hiệu → Mã tài liệu và phân loại**; để
    trống mã thì báo cáo in dòng chấm để điền tay. Mỗi lần sửa ghi nhật ký `documents.update`; các pod khác nhận sau tối đa 60 giây.
  - **Ô ký** ở cuối PDF, sửa cùng chỗ (mỗi dòng một vai trò, tối đa 4, để trống thì không in). Mặc định: báo cáo tháng, tổng kết năm = Kỹ sư Hạ tầng · Trưởng phòng Hạ tầng ·
    Giám đốc IT; kiểm tra trước thay đổi, kế hoạch nâng cấp = Người thực hiện · Người kiểm tra · Đại diện CAB; quyền quản trị vCenter, rà soát owner = Kỹ sư Hạ tầng · Trưởng phòng
    An toàn thông tin · Giám đốc IT; thiết bị từ 5 năm, hồ sơ dự án, so sánh phương án = Người đề xuất · Giám đốc IT, FAD · Cấp có thẩm quyền. Báo cáo khác không có ô ký.
    Biên bản kiểm kê và đề xuất Sizing giữ ô ký riêng.
- Sức khoẻ hạ tầng theo thêm vCenter / cluster / host ở khung *Phạm vi báo cáo Capacity*.
- Danh mục mọi file xuất (`GET /api/exports`, `backend/app/exports.py`) có thêm `infra-pdf` / `infra-xlsx` / `ci-xlsx` và so
  sánh / đánh giá báo giá.

**Sức khoẻ hạ tầng** (`GET /api/infra/report.pdf|xlsx?vcenter=&clusters=&hosts=` + bộ lọc owner) dùng cùng số liệu với các
trang Sức khoẻ hạ tầng.

PDF gồm:
- tổng kết việc cần làm;
- 1 Datastore: mức, % dùng, % cấp phát, tăng GB/ngày, đầy sau bao nhiêu ngày theo xu hướng 30 ngày;
- 2 Mảng lưu trữ: dung lượng, giảm dữ liệu, độ trễ, alert; số volume đã ghép datastore;
- 3 Snapshot VM, đánh dấu snapshot của phần mềm backup;
- 4 Alarm vCenter;
- 5 Host có vấn đề.

Mỗi bảng in tối đa 60 dòng. Excel có đủ mọi dòng, mỗi phần một sheet, thêm sheet Volume / LUN.

Bộ lọc owner chỉ giữ snapshot và alarm của VM thuộc các hệ thống đã chọn. Datastore, mảng và host dùng chung nên giữ nguyên.

**Sổ CI** (`GET /api/ci/export.xlsx?type=&status=active|retired|all`) gồm 3 sheet:
- Tổng hợp: CI theo loại × trạng thái, liên kết mạnh / yếu;
- CI: khoá chuẩn, số liên kết ra / vào, thuộc tính chính;
- Liên kết: quan hệ, độ tin cậy, ghép theo tên / IP.

Theo quyền như trang Sổ CI: client backup ẩn khi tắt Backup; dòng Opex chỉ hiện với vai trò Chi phí.

### Xuất báo cáo PDF (khổ A4)

Hai nút **Xuất PDF · Vận hành** và **Xuất PDF · Kỹ thuật** ở header tải báo cáo PDF khổ
A4 (in được trực tiếp) từ `GET /api/reports/pdf?view=executive|technical&vcenter=<key|all>`
(yêu cầu đăng nhập), theo scope vCenter đang chọn trên thanh lọc:

- **Báo cáo Vận hành** (`view=executive`) — **đúng 3 trang A4**, viết cho lãnh đạo (không dùng overcommit,
  headroom, finding… — bộ chữ ở `.vibe/tasks/R-01-copy.md`). Cùng một nguồn chữ với khối nhận định của trang
  Điều hành trên web (`report_pdf.build_management_brief`).
  - *Trang 1*: hộp kết luận (trạng thái, một câu, số đề xuất cần lãnh đạo cho ý kiến), 4 thẻ số (còn chứa thêm
    bao nhiêu VM · khi nào chạm giới hạn · dự phòng khi mất một host · thu hồi được), **Hạ tầng hôm nay** (mỗi cụm
    một khối: CPU / RAM so với giới hạn, mức bằng glyph + nhãn, ghi rõ cụm không đáp ứng dự phòng khi mất một host;
    tối đa 9 khối, cụm an toàn còn lại gom theo vCenter; quá nhiều cụm có vấn đề thì chuyển thành danh sách tối đa
    14 dòng + “+N cụm khác ở Báo cáo Kỹ thuật”) và **Khi nào cần mua thêm** (3 kịch bản tăng 5 / 10 / 20 %/quý,
    3 mốc: hôm nay · hạn đặt hàng = chạm giới hạn − 3 tháng · chạm giới hạn; vạch mốc tính theo mức tăng vừa;
    mốc đặt hàng đã qua thì ghi “Đã quá hạn đặt hàng”).
  - *Trang 2*: **Cần anh/chị quyết** — tối đa 4 thẻ đề xuất, mỗi thẻ chữ bên trái (*Tình hình / Ảnh hưởng nếu chưa xử lý /
    Đề xuất thực hiện / Thời hạn*) và hình **Hiện tại → Sau khi thực hiện** bên phải (hai thanh cùng thang, vạch giới
    hạn 100 %, số + glyph + nhãn mức, một dòng giả định; “Mục tiêu” 0 cho nhóm điểm vượt ngưỡng; đề xuất không có số
    tính được thì không có hình). Số “sau” tính lại bằng `capacity` trên phần cứng giả định (thêm máy chủ cỡ trung bình
    của cụm, bổ sung phần còn thiếu, thu hồi VM không hoạt động) — khoá `visual` của brief. Thẻ cần quyết (đề xuất ưu tiên cao / trung bình, trừ “điểm vượt ngưỡng chờ xử lý”, và đề xuất thu hồi)
    có ô *Ý kiến*, thẻ còn lại ghi *Để theo dõi* và không có ô ý kiến (khoá `needsDecision` của brief). 
  - *Trang 3*: **Tài nguyên đang được dùng thế nào** (thanh đang dùng · phần thu hồi được là VM đang bật không hoạt động ·
    còn trống hoặc “Vượt x”; VM đã tắt là một dòng riêng: số VM, GB ổ đĩa, “trả lại khi xoá”), **12 tháng qua**
    (hoặc “N ngày qua” khi dữ liệu dưới 300 ngày; ẩn khi chưa có lịch sử) và **Việc của chủ hệ thống** (donut + 5
    điểm đầu, cùng mức thì máy chủ / cụm trước VM).
- **Báo cáo Kỹ thuật** — mở đầu như bản Vận hành (kết luận + 4 thẻ số + số đề xuất cần lãnh đạo cho ý kiến), rồi:
  *Đọc báo cáo này* · *Theo cluster* (mọi cụm, không giới hạn) · *Dự phòng khi mất một host (N+1)* trước / sau ·
  *Bản đồ nhiệt host* · *Việc cần làm theo cluster* (cụm cần mở rộng + dòng *Thêm 1 host dự phòng* cho mọi cụm trượt
  N+1, ưu tiên cao, hạn trong 1 quý) · biến động tài nguyên (khi có lịch sử) · *Khi nào chạm giới hạn* · datastore
  (khi tính Storage) · **Phụ lục A — Host** (đủ mọi host) · **Phụ lục B — Findings** (chỉ mức vượt ngưỡng và theo dõi,
  tối đa 200 dòng, dòng VM có IP; phần còn lại “Còn N điểm — xem Excel / web”) · **Phụ lục C — VM thêm mới / loại bỏ**
  (khi có lịch sử). Danh sách đầy đủ VM kèm IP không nằm trong PDF: tải Excel “Bảng đang xem” hoặc CSV ở Trung
  tâm báo cáo.

### Kết luận trang Capacity và phạm vi vCenter

Câu kết luận nêu điều nặng nhất trong phạm vi, theo mức rồi theo thứ tự: phát hiện theo ngưỡng (host, overcommit cluster, VM tắt / idle),
cluster không chịu được mất 1 host, cluster vượt / sát ngưỡng, tổng toàn phạm vi. VM đang nghẽn là ý phụ; chỉ lên câu chính khi không
còn gì khác. Phạm vi không có host thì ghi “Không có host trong phạm vi này” và có nút *Về mọi vCenter*.

Phạm vi vCenter trên thanh trên được nhớ theo người dùng. *Chỉ dữ liệu import* không áp cho Sức khoẻ hạ tầng và Hiệu suất VM
(tuỳ chọn bị ẩn ở đó); *Mảng lưu trữ* không lọc theo vCenter. Bộ lọc của trang Phát hiện nằm trong URL nên gửi link được.

Cách làm việc:

1. *Phát hiện*: dòng đầu là chỗ vượt ngưỡng xa nhất (cột phải là % ngưỡng); mở dòng, làm theo *Nên làm gì*. Cluster không chịu được mất
   1 host nêu ở câu kết luận và thẻ số bên dưới (không phải phát hiện, không có mã đối soát).
2. *Xu hướng & biến động*: lịch sử dưới 30 ngày chỉ ghi số ngày đang có, không dự báo.
3. *Mảng lưu trữ*: *Chỉ mục cần xử lý* lọc volume theo mức dùng; *Có datastore VMware* là bộ lọc riêng.

### Khối “Khi mất 1 host” và bảng “Phân bổ theo cluster” (Tổng quan Capacity)

**Khi mất 1 host (N+1)** đứng trên bảng, một dòng mỗi cluster, nặng trước (5 dòng, *Xem thêm*; cluster không chịu được mất 1 host luôn hiện):

- Mỗi dòng vẽ chỉ số căng hơn trong CPU / RAM sau khi mất 1 host, theo % ngưỡng overcommit: vòng rỗng = hiện tại, chấm đặc = khi mất
  1 host, chấm xám = từng host. Chỉ số còn lại ghi bằng chữ. CPU tính khi mất host nhiều core nhất, RAM tính khi mất host nhiều RAM nhất
  (`capacity.evaluate_ha_headroom`, JS `evaluateHaHeadroom`; dữ liệu vẽ ở hàm thuần `capStrip`).
- Mức bên phải = cột *Trạng thái* của bảng: mức xấu hơn giữa hiện tại và khi mất 1 host.
- Cluster 1 host ghi “chưa đủ host”; không còn công suất ghi “hết chỗ”; số vượt trục nằm ở mép, số thật ghi bên cạnh.
- Mở một dòng để xem từng host và vào thẻ host. Khối này thay biểu đồ *10 host dùng nhiều nhất* và cột *Mất 1 host (N+1)* cũ.

Ngoài CPU / RAM / overcommit, bảng *Phân bổ theo cluster* có cột tham khảo:

- **Có thể thu hồi**: số VM · vCPU · GB RAM gom từ phát hiện VM tắt lâu, VM idle (cả VM) và VM cấp dư vCPU (cách tính ở mục
  *Dọn rác hệ thống*; VM đã tính cả VM thì không tính lại). Đây là ước tính theo cùng điều kiện với Dọn rác; bấm vào để mở trang *Phát hiện*
  đã lọc đúng cluster và các VM đó. Tiền xem ở Dọn rác hệ thống (đề xuất giảm vCPU chỉ hiện ở đó khi đã có đơn giá). Thẻ cluster có mục *Capacity* cùng số.

### Inbox — Capacity vượt ngưỡng

Nguồn Inbox *Capacity vượt ngưỡng*: một việc mỗi cluster có host VƯỢT NGƯỠNG hoặc không chịu được mất 1 host
(`build_host_rows` / `evaluate_ha_headroom`). Chỉ hiện trong Inbox (và badge menu): không vào kho sự kiện, quy tắc cảnh báo, SLA hay điểm sức khoẻ.
Bảng *Phân bổ theo cluster* lấy mức xấu hơn giữa hiện tại và “mất 1 host” làm trạng thái, xếp nặng trước.

### Inbox — Capacity sắp chạm ngưỡng

Nguồn Inbox *Capacity sắp chạm ngưỡng* cảnh báo sớm theo thời gian mua hàng: cluster dự kiến chạm 100 % ngưỡng overcommit
(CPU hoặc RAM, chiều nào tới trước) trong ≤ 90 ngày là **CẢNH BÁO**, ≤ 180 ngày là **THEO DÕI**.

- Tốc độ tăng lấy từ chính chuỗi % CPU / RAM của cluster trong 3 tháng, nên thêm host thì % không tăng và không báo.
- Cần lịch sử ≥ 60 ngày; cluster đã ≥ 90 % bỏ qua (đã có mục Capacity và cảnh báo Discord).
- Chỉ hiện trong Inbox, không gửi Discord, không ghi kho sự kiện.

### Báo cáo Quy hoạch tài nguyên (Resource Planning)

Nút **Xuất PDF · Quy hoạch** mở bảng giả định rồi tạo `view=planning` (3–4 trang) để làm căn cứ
đề xuất mở rộng hạ tầng. Tham số (đều là query param của `GET /api/reports/pdf`):
`horizon` (12–60 tháng, mặc định 36), `growth` (các kịch bản %/quý, mặc định `5,10,20` =
Thấp/Cơ sở/Cao), `node_cores` + `node_ram` (spec node mới; để trống = host lớn nhất của từng
cluster), `lead` (tháng mua sắm + triển khai, mặc định 3), `target` (% ngưỡng overcommit coi là
đủ năng lực, mặc định 80). Theo phạm vi vCenter/cluster đang chọn như các báo cáo khác.

- Logic (`backend/app/planning.py`): dự phóng vCPU/RAM **đã cấp phát** cho VM đang bật theo lãi
  kép quý; với mỗi cluster × kịch bản × tháng, tìm số node nhỏ nhất sao cho mức dùng ≤ `target`
  % ngưỡng **và** vẫn ≤ 100% khi mất 1 host lớn nhất (N+1: CPU so với host nhiều core nhất, RAM so với host nhiều RAM nhất). Nếu có lịch sử snapshot ≥ 30 ngày,
  thêm kịch bản "Xu hướng N tháng" từ tăng trưởng thực tế (toàn phạm vi và từng cluster).
  Khi chỉ RAM là ràng buộc, báo cáo nêu thêm phương án B nâng RAM (bội số 64 GB/host).
- Bố cục (`backend/app/report_planning.py`): cùng mở đầu với hai báo cáo kia — hộp **Tổng kết đề
  xuất** (số node theo kịch bản cơ sở, thời điểm cần/đặt hàng, ràng buộc CPU hay RAM, danh sách
  đề nghị phê duyệt theo cluster), rồi Hiện trạng & giả định, Dự phóng nhu cầu so với năng lực
  (toàn phạm vi + từng cluster, trục chặn ở 200%), Lộ trình bổ sung node theo mốc 6/12/…
  tháng kèm biểu đồ, Đề xuất theo cluster (phương án A thêm node / B nâng RAM).

### What-if Simulation — Upgrade Host (nâng cấp host hiện hữu)

Ngoài Add Host / Add VM / Resize VM / Decommission, kịch bản **Upgrade Host** mô phỏng nâng cấp tại
chỗ (thêm DIMM, đổi CPU) cho các host đang tick trong cluster mục tiêu. Quy tắc riêng cho CPU
cores và RAM: *Giữ nguyên / Đặt thành / Cộng thêm / Tăng theo %*; bảng host xem trước cấu hình
sau nâng cấp. Kết quả gồm before/after như các kịch bản khác, bảng Δ từng host, tổng cores/GB thêm
quy đổi ra "tương đương bao nhiêu host trung bình" để so với phương án mua host mới, và kiểm tra
N+1 sau nâng cấp (mất host lớn nhất mới) — vì nâng cấp tại chỗ không tăng số host nên không cải
thiện dự phòng N+1. Template nhanh **Host upgrade** (RAM ×2 toàn bộ host) cũng dùng logic này
(`getEffectiveData({ upgradeHosts })`).

Kịch bản **Upgrade + Add Host** gộp hai bước trong một kịch bản: (1) quy tắc nâng cấp cho host đang
tick, (2) danh sách host mới (nhiều dòng), chạy một lần ra một kết quả before/after chung. Bảng
chi tiết liệt kê cả host nâng cấp (Δ cores/RAM) lẫn host mới (nhãn "mới"), dòng tổng hợp tách
riêng phần năng lực đến từ nâng cấp và từ host mới, số host trước → sau, và N+1 tính trên cụm
sau thay đổi (mất host lớn nhất, kể cả host mới). Template **Upgrade + expansion** = RAM ×2 host
hiện hữu + 1 host mới bằng host lớn nhất sau nâng cấp.

### Sizing máy chủ (HW sizing từ danh sách VM của dự án)

Bài toán: team Dev gửi danh sách VM cho một ứng dụng/hệ thống mới (tên, số lượng, vCPU, RAM, Disk);
team Infra cần đề xuất số lượng và cấu hình máy chủ vật lý. Trang **Sizing máy chủ** (nhóm Quy hoạch):

- **Nhập liệu**: bảng sửa trực tiếp (Enter ở dòng cuối tạo dòng mới), hoặc **Import Excel/CSV**
  (`POST /api/sizing/import`, đọc `.xlsx`/`.csv`, nhận tiêu đề tiếng Việt lẫn tiếng Anh: Tên VM / VM name,
  Số lượng / Qty, vCPU / CPU, RAM / Memory, Disk / Storage, Ghi chú / Note; tự quy đổi "2 TB", "512 GB").
  Nút **Tải file mẫu** (`GET /api/sizing/template`) và **Nạp ví dụ** để thử nhanh. Danh sách, giả định và
  cấu hình ứng viên lưu trong trình duyệt (localStorage) nên không mất khi tải lại trang.
- **Giả định sizing** (cột trái): overcommit CPU mục tiêu (vCPU : pCPU logic, mặc định 3x), hệ số HT,
  overcommit RAM (mặc định 1.0), mức dùng tối đa mỗi host (80 %), dự phòng tăng trưởng (20 %), dự phòng
  hỏng hóc N+x, số host tối thiểu, phần ESXi chiếm (cores/RAM mỗi host), lưu trữ SAN dùng chung hoặc
  đĩa cục bộ/vSAN (có hệ số bảo vệ FTT/RAID) và overhead lưu trữ.
- **Cấu hình host ứng viên**: nhiều dòng (sockets × cores/socket, RAM, đĩa cục bộ nếu vSAN, đơn giá
  tuỳ chọn). Mặc định 2×16C/512 GB, 2×24C/768 GB, 2×32C/1 TB.
- **Kết quả** (`POST /api/sizing/calc`, logic trong `backend/app/sizing.py`): với mỗi cấu hình — số host
  theo CPU, theo RAM, +dự phòng → tổng host; ràng buộc chính; tổng cores/RAM; overcommit CPU/RAM sau khi
  lắp; % năng lực khi mất đúng số host dự phòng (đạt N+x hay chưa); số VM cỡ trung bình của dự án còn
  thêm được; ngân sách ước tính nếu có đơn giá. Phương án **Đề xuất** = ít host nhất → không sát ngưỡng → chi phí thấp nhất
  (khi so được) → điểm tổng hợp cao nhất. Ô số liệu nêu nhu cầu trước/sau tăng trưởng và **dung lượng SAN cần cấp**
  (đã gồm overhead). Khối **Hạ tầng hiện hữu có hấp thụ được không?** đưa toàn bộ nhu cầu vào từng
  cluster đang có (dữ liệu vCenter hiện tại), tính % ngưỡng trước → sau và N+1, kết luận có thể chưa
  cần mua host hay bắt buộc bổ sung. Ô **Cluster đích** ngay trong khối này: chọn một cluster thì dòng đó được tô và kết luận nêu riêng cluster
  đó (hấp thụ được / sát / vượt, N+1 khi mất 1 host); giá trị dùng chung với “Cluster tiếp nhận” của PDF (chọn ở đâu cũng đồng bộ). Mức từng cluster theo 4 mức như nơi khác (≥ 80 % THEO DÕI, ≥ 100 % CẢNH BÁO, > 100 % VƯỢT NGƯỠNG).
  Profile có VM không vừa một host (vượt core / RAM khả dụng) không bao giờ là phương án **Đề xuất**; nếu mọi profile đều không vừa,
  kết luận ghi “Không profile nào chứa được VM lớn nhất”. Chữ “TCO N năm” theo đúng số năm TCO của bảng chi phí.
- **Phân tích tư vấn** (`backend/app/sizing_advisory.py`, trả về trong khối `analysis` của `/api/sizing/calc`):
  - *Workload*: phân bố VM theo T-shirt size (S/M/L/XL/XXL), tỷ lệ GB RAM / vCPU → đặc tính compute /
    cân bằng / memory-intensive, nhóm VM chiếm tài nguyên lớn nhất (Pareto 80% RAM), VM lớn nhất, nhận diện
    workload CSDL/middleware nhạy độ trễ.
  - *Thác nước nhu cầu*: yêu cầu → +tăng trưởng → headroom → năng lực lắp đặt (CPU và RAM).
  - *Mỗi cấu hình*: kiểm tra NUMA (VM vượt cores/RAM của một socket, VM không vừa host), cân bằng CPU/RAM
    (% tài nguyên bị "kẹt" và RAM/cores cân bằng nên chọn), license theo core (tối thiểu 16 core/socket),
    TCO = phần cứng + license × số năm, chi phí / VM / tháng, / vCPU, dư địa tăng trưởng thêm, **bảng điểm
    0–100** trên 7 trục (số host, chi phí, hiệu suất, cân bằng, chịu lỗi, mở rộng, NUMA).
  - *Độ nhạy*: số host của từng cấu hình khi đổi dự phòng tăng trưởng / overcommit CPU / mức dùng tối đa.
  - *Dự báo nhiều năm*: số host cần theo năm với tăng trưởng hằng năm, năm cần mở rộng.
  - *Rủi ro & khuyến nghị* (mức Nghiêm trọng / Cảnh báo / Lưu ý / Đạt kèm hành động), mức sẵn sàng triển khai
    và *lộ trình triển khai* 6 giai đoạn.
  - **Ngưỡng tư vấn cấu hình được** (cột trái, mục **Ngưỡng tư vấn (nâng cao)**; API: `params.advisory`,
    model `AdvisoryThresholds` trong `sizing_advisory.py`): ngưỡng GB RAM/vCPU phân loại workload, % tài nguyên
    thừa, độ chênh coi là cân bằng, tải tối thiểu để xét cân bằng, overcommit CPU tối đa cho CSDL, overcommit
    CPU/RAM bị cảnh báo, dư địa tăng trưởng thấp, mức tải khi mất host đạt điểm tối đa, % TCO để gợi ý phương
    án rẻ hơn, số host gợi ý chia / cảnh báo cluster lớn, và danh sách từ khoá nhận diện VM CSDL. Mỗi đối tác /
    khách hàng có thể gửi bộ ngưỡng riêng theo từng yêu cầu; trường bỏ trống dùng mặc định
    (`GET /api/sizing/defaults` trả về giá trị mặc định + nhãn `advisoryMeta`). Giá trị lưu trên trình duyệt,
    có nút **Khôi phục mặc định**; PDF liệt kê ngưỡng đã áp dụng ở mục Giả định & phương pháp (đánh dấu * giá
    trị đã đổi), Excel ghi ở sheet Tóm tắt.
  - Tham số mới (cột trái, nhóm **Tư vấn & chi phí**): `optimize_for` (`hosts` = ít host nhất, `cost` = TCO
    thấp nhất), `annual_growth_pct`, `horizon_years`, `license_price_per_core`, `license_min_cores_per_socket`.
  Trên web, kết quả có thêm 9 biểu đồ Chart.js (phân bố VM, top nhóm VM, thác nước RAM, số host theo ràng
  buộc, điểm đa tiêu chí (thanh ngang, 3 cấu hình đầu; *Xem bảng* có đủ), phân bổ năng lực cluster, dự báo theo năm, độ nhạy chọn được, TCO), danh sách rủi ro
  và lộ trình.
- **Xuất Excel dạng dashboard** (`POST /api/sizing/export`, `backend/app/excel_sizing.py`): sheet **Dashboard**
  (dải tiêu đề kèm logo, mức sẵn sàng, 6 ô KPI, kết luận chính, 7 biểu đồ Excel gốc — số máy chủ theo phương án,
  phân bố kích thước VM, phân bổ năng lực, dự báo theo năm, nhóm VM lớn nhất, độ nhạy, TCO — và rủi ro chính), tiếp
  theo là các sheet chi tiết dạng Excel Table có lọc, tô màu điều kiện và data bar: So sánh phương án (+ bảng điểm),
  Rủi ro & khuyến nghị (+ lộ trình), Phân tích workload, Độ nhạy & dự báo, Giả định & ngưỡng, Danh sách VM (cột tổng
  là công thức); dữ liệu nguồn của biểu đồ ở sheet cuối "Dữ liệu biểu đồ". Đã thiết lập in A4 vừa khổ ngang.
- **Logo riêng cho báo cáo Sizing**: trong hộp Xuất PDF, mục **Logo trên báo cáo** → *Chọn logo…* (PNG/JPEG/SVG/WEBP,
  ≤ 2MB) để dùng logo khác cho PDF và Excel (`logoDataUrl`); không chọn hoặc bấm *Dùng logo mặc định* → dùng logo trong
  Cài đặt báo cáo. Logo đã chọn được nhớ trên trình duyệt. Excel không nhúng được SVG.
- **Giọng văn báo cáo đầy đủ**: viết theo góc nhìn đơn vị tư vấn tích hợp giải pháp (SI) gửi khách hàng — "chúng tôi
  khuyến nghị / triển khai", "Quý khách phê duyệt", hạn chế thuật ngữ và giải thích ngắn khi cần. Bản đề xuất
  (`detail=brief`) dùng cùng văn phong.
- **Báo cáo đầy đủ** (mặc định, `detail=full`, `backend/app/report_sizing_full.py`): trang bìa (thông tin tài liệu — khách hàng,
  đầu mối, dự án, mã tài liệu, phiên bản, ngày lập, người lập, người duyệt — mục lục có số trang, lịch sử phiên bản, ký duyệt), rồi
  1 Tóm tắt (một bộ KPI duy nhất, lý do chọn phương án) · 2 Phạm vi & dữ liệu đầu vào (nguồn, ngày nhận, trong/ngoài phạm vi, quy ước) ·
  3 Nhu cầu tài nguyên · 4 So sánh phương án (bảng điểm, không dùng radar) · 5 Cấu hình đề xuất (thông số cụm, BOM sơ bộ, kiến trúc
  logic, phân bổ năng lực) · 6 Khả năng mở rộng · 7 Rủi ro & khuyến nghị · 8 Kế hoạch triển khai · 9 Giả định & cách tính (bảng giả
  định + bảng tính từng bước) · Phụ lục A Danh sách máy ảo · B Thuật ngữ. Đầu trang:
  "<đơn vị tư vấn> · Đề xuất cấu hình máy chủ – <khách hàng>"; một lề duy nhất khai báo trong `@page`; số theo định dạng Việt Nam;
  dung lượng theo TiB (1 TiB = 1.024 GB). Trường mới của payload: `customerContact`, `version`, `versionNote`, `approvedBy`,
  `inputSource`, `inputDate`, `outOfScope`; tham số `license_edition`, `suggest_variants`.
- **Nền tảng ảo hoá** (`params.platform`: `vmware` · `nutanix` · `hyperv` · `proxmox` · `generic`, danh mục trong
  `backend/app/platforms.py`): phép tính sizing không đổi; tên gọi trong báo cáo (hypervisor, quản trị tập trung, HA, cân bằng tải,
  di chuyển VM, lưu trữ HCI), sơ đồ kiến trúc logic, BOM, kế hoạch triển khai và nhận định lấy theo nền tảng. License tính theo
  đơn vị của từng nền tảng (VMware: core, tối thiểu 16 core/CPU; Windows Server: tối thiểu 8 core/CPU và 16 core/host; Proxmox:
  CPU socket). Chọn nền tảng trên giao diện tự điền loại license, số core tối thiểu và phần tài nguyên dành cho nền tảng (Nutanix
  CVM, Ceph). `generic` dùng khái niệm chung khi chưa chốt nền tảng; Phụ lục B có bảng tên gọi tương ứng giữa các nền tảng.
- **TCO nhiều năm** (mặc định 5 năm, nhóm *Tư vấn & chi phí*): năm 1 mua phần cứng (đơn giá / host của từng cấu hình), bảo hành
  kèm theo phần cứng `warranty_included_years` năm (mặc định 3, đã gồm trong giá); các năm còn lại nhập **chi phí gia hạn bảo hành
  từng năm** — theo số tiền / host / năm hoặc % giá host / năm (`warranty_ext_mode`, `warranty_ext_values`); license tính theo từng
  năm. Kết quả `advisory.costs.yearly` (phần cứng, bảo hành, license, tổng năm, lũy kế); năm chưa nhập giá gia hạn được ghi chú.
  Bảng TCO trình bày dạng ma trận: cột = Năm 1 … Năm N + Tổng N năm; hàng = Phần cứng, License, Dịch vụ bảo hành HW, Tổng theo
  năm, Lũy kế (web, PDF và sheet Excel — Excel dùng công thức cho tổng và lũy kế).
  Hiển thị: bảng + biểu đồ theo năm trên web, mục **Chi phí & TCO** trong PDF (bật/tắt được), sheet **Chi phí TCO** trong Excel.
  Phương án tham khảo chưa có giá phần cứng không đưa vào so sánh TCO.
- **Tuỳ chỉnh báo cáo sau khi tính** (khung "Tuỳ chỉnh báo cáo" hiện sau nút *Tính sizing*, lưu trên trình duyệt):
  - *Chỉnh nhanh giả định*: thanh trượt tỷ lệ chia sẻ CPU/RAM, mức dùng tối đa, dự phòng / tăng trưởng hằng năm, N+x — tính lại khi
    thả tay, đồng bộ với cột Giả định.
  - *Phương án & số host*: chọn tay phương án đề xuất (kể cả phương án tham khảo), tăng số host so với tính toán, ghi lý do
    (`params.pick_profile` = "<socket>x<core/CPU>x<RAM GB>", `params.host_override`). Áp dụng cho màn hình, PDF và Excel; báo cáo ghi
    "Người lập điều chỉnh: …" và tính lại mọi số liệu (mất host, dư địa, dự báo, BOM, license).
  - *Mục in*: bật/tắt từng mục và mục con (Bảng điểm, TCO, BOM, Kiến trúc logic, Phân bổ năng lực, phụ lục…); số mục, mục lục và
    chữ cái phụ lục tự đánh lại.
  - *Nội dung*: sửa câu kết luận, thêm ghi chú của người lập, ẩn nhận định, thêm khuyến nghị riêng (số đếm và mức sẵn sàng tính
    theo nội dung thực in). Gửi trong `reportOptions` của `/api/sizing/pdf` (chỉ áp dụng cho báo cáo đầy đủ).
- **Quy tắc chọn phương án**: ít host nhất → không sát ngưỡng (mất host vẫn dưới mức tối đa, còn dư địa) → chi phí thấp nhất (TCO nếu mọi
  phương án có giá, nếu không thì ngân sách phần cứng, nếu không thì số core license) → điểm tổng hợp cao nhất. Phương án đạt
  N+1 nhưng tải khi mất host chạm mức tối đa được đánh dấu "Sát ngưỡng". Hệ thống tự thêm **phương án tham khảo** (không tham gia
  xếp hạng): ít core hơn khi CPU dư nhiều (giảm license), thêm RAM khi phương án được chọn sát ngưỡng.
- **Nhận định theo đặc thù workload**: nhận diện CSDL (gồm PI Data Archive / historian), Domain Controller (quy tắc tách host),
  máy chủ backup chạy chung cụm, rủi ro vSAN 3 host / dự trữ thấp / HA cần lưu trữ dùng chung; tỷ lệ chia sẻ CPU trình bày theo
  vCPU : core vật lý; ngưỡng CPU tính theo vCPU/core (`db_cpu_per_core_max`, `high_cpu_per_core_warn`).
- **Hướng tới dịch vụ độc lập**: `sizing.py` + `sizing_advisory.py` là Python thuần (không DB, không I/O),
  `report_sizing*.py` chỉ cần WeasyPrint — có thể tách thành micro-service/CLI riêng cho đối tác, khách hàng
  mà giữ nguyên API (`/calc`, `/pdf`, `/export`). Test: `cd backend && python -m pytest tests`.
- **Bản đề xuất** (`POST /api/sizing/pdf` với `detail=brief`, `backend/app/report_sizing_brief.py`, số liệu từ `sizing_brief.py`; tên file
  kết thúc bằng `_rut_gon`): 2–4 trang A4 để duyệt, mọi trang dùng từ 85 % vùng in trở lên — nội dung ít thì dồn về 2 trang và giãn khối, không
  để trang cuối nửa trống. Thứ tự: đầu trang + **kết luận một câu** (mức, lý do chọn, ghi chú của người lập) + thẻ số · **Từ nhu cầu tới số
  host** (nhu cầu → tăng trưởng → vùng an toàn → làm tròn → dự phòng → lắp đặt, cùng đơn vị host) · **Kiến trúc đề xuất** ·
  **So sánh phương án** (đề xuất / rẻ nhất / ít license nhất, cách chọn, cơ sở so sánh) · **Giả định chính** (kèm “nếu sai thì”, chỉ ba giả định
  có thử độ nhạy) · **Đề xuất tối ưu** (thẻ có số: giảm license, thêm RAM, phương án rẻ hơn) · **Mở rộng theo năm** · **Rủi ro cần lưu ý** ·
  **Kế hoạch triển khai** · **Nhu cầu theo nhóm VM**. Chế độ tận dụng hiện hữu thêm bảng cụm (tối đa 6 cụm; mức “khi mất 1 host” suy từ % đã lưu,
  không theo cờ `n1Ok` của trình duyệt); VM không vừa một host có trang riêng “VM không vừa một host / Hướng xử lý”. Chỉ nhận ghi chú, câu kết luận
  và nhận định tự thêm của khung Tuỳ chỉnh báo cáo; công tắc mục chỉ áp dụng cho bản đầy đủ. Bản đầy đủ (bìa, mục lục, 9 mục, phụ lục) giữ nguyên
  cấu trúc đã mô tả ở trên; phụ lục không ngắt trang cứng nên các trang trước vẫn đầy; sơ đồ “Từ yêu cầu đến số host lắp đặt” dùng cùng các
  bước và đơn vị host như bản đề xuất.
- **Xếp hạng khi thiếu giá**: TCO chỉ so được khi mọi phương án có cùng thành phần chi phí. Thiếu giá phần cứng ở một phương án thì xếp theo số host
  / số core license, lý do hiện dưới khuyến nghị (web, PDF), và báo cáo không gọi phương án nào “rẻ nhất”. Thứ tự in trong báo cáo là thứ tự
  thật của bộ tính (`sizing_brief.ranking_rule`): ít host → không sát ngưỡng → chi phí → điểm tổng hợp; chọn tối ưu theo chi phí thì chi phí đứng đầu.

#### Kịch bản đã lưu (Sizing)

- Khối **Kịch bản đã lưu** đầu trang Sizing: *Lưu kịch bản* (tên, tuỳ chọn chia sẻ; *Ghi đè bản này* khi đang mở bản của mình, hoặc *Lưu thành bản mới*) và *Mở kịch bản* (danh sách: tên, người tạo, số dòng VM, cập nhật, chia sẻ; Mở / Nhân bản / Xoá). Kịch bản gồm danh sách VM, giả định, cấu hình host, thông tin tài liệu và tuỳ chọn báo cáo; kết quả không lưu, mở xong tính lại nếu trước đó đã có kết quả.
- Nút **Tạo hồ sơ giải pháp** (module BOM + quyền Chi phí editor, cần ít nhất 1 VM): tạo Hồ sơ giải pháp mới mang danh sách VM và giả định sizing của bản nháp đang mở (không mang cấu hình host), kèm liên kết mở hồ sơ.
- **Quyền**: bản riêng chỉ tác giả (và quản trị viên) thấy; người khác mở bằng id thì nhận 404. Bản *chia sẻ cho mọi người dùng app* ai cũng mở được nhưng chỉ đọc (sửa / xoá → 403, muốn sửa thì *Lưu thành bản mới*); tác giả và quản trị viên sửa / xoá được, tác giả luôn giữ nguyên. **Bản chia sẻ lộ danh sách VM, đơn giá host / license và tên khách hàng** cho cả người không có quyền Chi phí — người lập tự quyết khi bật.
- Sửa cùng lúc ở hai nơi: lần lưu sau bị từ chối (409), mở lại rồi lưu tiếp. Tối đa 1 MB mỗi kịch bản (vượt → 413 kèm thông báo). Dữ liệu được dựng lại từ đúng các mô hình kiểm của trang Sizing: khoá lạ bị bỏ, id dòng luôn sinh lại ở trình duyệt, mọi chuỗi hiển thị đều escape. Tạo / sửa / xoá / đổi chia sẻ vào nhật ký (chỉ id, tên, chia sẻ).
- Khác **Hồ sơ giải pháp** (Giải pháp & báo giá): hồ sơ giải pháp gắn báo giá hãng, theo quyền Chi phí, dùng chung cho cả nhóm; kịch bản Sizing là bản nháp tính toán của từng người, riêng tư theo người, có cả tuỳ chọn báo cáo. Tạo hồ sơ giải pháp từ kịch bản: chưa làm.

### License & Inventory — Inventory & License Assessment

Nhóm trang **Inventory / License** (ESXi & phần cứng, Hệ điều hành guest, Đánh giá license, Mô phỏng license, Snapshot license) dùng lại kết nối vCenter read-only, collector theo lịch/thủ công
(mỗi vCenter đồng bộ và báo lỗi độc lập, credential chỉ nằm trong env/Secret), database, đăng nhập và bộ lọc
vCenter / cluster hiện có. Gồm 5 phần:

- **ESXi & phần cứng** — vendor/model, ESXi version/build, CPU model, **CPU socket**, **physical core**,
  **logical thread**, RAM, số VM, HA/DRS theo vCenter → cluster → host (drill-down), phân bố model/ESXi,
  xuất Excel. Collector lấy thêm `hardware.systemInfo`, `hardware.cpuInfo`, `config.product` của host và
  `configurationEx.dasConfig/drsConfig` của cluster; chỉ **physical core** được dùng để tính license
  (không phải vCPU, không phải thread).
- **Phân loại OS** — mỗi VM được xếp vào Windows Server / Windows Client / Linux / Appliance / Other-Unknown
  từ bằng chứng theo thứ tự ưu tiên *ghi đè thủ công → VMware Tools (`guest.guestFullName`) → cấu hình VM
  (`config.guestId`) → tên VM*, kèm **nguồn**, **độ tin cậy** (confirmed/high/medium/low) và OS version khi
  nhận diện được. Edition (Standard/Datacenter) không có trong vCenter API nên chỉ ghi khi người dùng
  **override** (có ghi chú bằng chứng, người và thời điểm). Bộ lọc theo phân loại/độ tin cậy/nguồn/cluster/tìm kiếm.
- **License assessment** — engine `backend/app/licensing/assess.py` tính theo **cluster** (HA/DRS/vMotion cho
  phép VM chạy trên mọi host):
  - Windows Server: core licensable mỗi host = max(physical core, 8 × socket, 16). **Standard**: số bộ
    license/host = ceil(số VM Windows Server trong cluster / 2), nhân với core licensable của từng host;
    **Datacenter**: core licensable mỗi host một lần, không giới hạn OSE. Đóng gói pack 2/16 core. VM
    Other/Unknown tạo **khoảng** nhu cầu [min; max] thay vì đoán. Windows Client không thuộc phạm vi.
  - VMware per-core (VCF/VVF/vSphere): max(physical core, 16 × socket) mỗi host, cộng mọi host trong
    phạm vi; tuỳ chọn rule per-CPU legacy (≤32 core/CPU). Tham số "core tối thiểu mỗi đơn hàng" mặc định 0
    vì không có trong tài liệu Broadcom hiện hành.
  - Kết quả: nhu cầu, entitlement, thiếu hụt, công thức, giả định, **danh sách thiếu dữ liệu** và so sánh
    chi phí Standard/Datacenter khi có đủ đơn giá. Trạng thái `ok / shortfall / insufficient_data /
    no_entitlement` — không kết luận compliance khi thiếu entitlement hoặc rule chưa active.
  - **Entitlement & đơn giá** do người dùng nhập (sản phẩm, đơn vị core/pack2/pack16/CPU, số lượng, đơn
    giá, SA, phạm vi vCenter/cluster, hạn). Không có giá mặc định. Tình trạng **Đang sở hữu** hoặc
    **Chưa có (chưa mua)**: dòng "Chưa có" xác nhận sản phẩm đó chưa có license — toàn bộ nhu cầu được tính
    là thiếu hụt phải mua, có thể nhập kèm đơn giá báo giá để ước chi phí.
  - **Phạm vi cluster cho đợt mua** — thanh chip *Phạm vi cluster* (theo `vcenterKey::cluster`) giới hạn
    đánh giá cho một số hệ thống (ví dụ production trước); các cluster còn lại được liệt kê rõ là "chưa
    tính". Lựa chọn lưu theo trình duyệt (`localStorage`). Trang License chỉ có một chỗ chọn cluster này; thanh trên chọn vCenter. Snapshot, what-if, Excel và PDF đều ghi phạm vi (`scope.clusterKeys`, `excludedClusterKeys`,
    `partial`).
  - **Xuất PDF tóm tắt** — `backend/app/report_license.py` dùng cùng kết quả engine để xuất
    2–3 trang: kết luận & quyết định đề nghị, phạm vi, **tổng quan license theo cluster**, nhu cầu ·
    entitlement · thiếu hụt · chi phí, cơ sở tính toán (rule/version/nguồn, công thức, thiếu dữ liệu).
    Xuất từ phạm vi hiện tại (trang Đánh giá license, hoặc trực tiếp từ Trung tâm báo cáo) hoặc từ một snapshot đã lưu (nút PDF ở bảng Snapshot).
  - **Rule licensing** có version, URL nguồn, ghi chú, trạng thái `needs_verification / verified`, người
    và ngày xác minh. Rule không sửa đè: mỗi thay đổi tạo version mới; seed từ tài liệu công khai của
    Microsoft (core-based licensing, Product Terms, virtualization guidance) và Broadcom (KB 313548, VCF
    licensing model, vSphere Standard SPD) và luôn ở trạng thái "Chưa xác minh" cho tới khi được đối chiếu.
- **Quản trị quy tắc** (khối gập cuối trang Đánh giá & quyền sử dụng): mở khối → *Xem / tạo version* để sửa tham số JSON,
  *Lưu phiên bản mới & kích hoạt* → đối chiếu tài liệu nguồn → *Xác minh* (ghi người, ngày). *Giảm host* trong mô phỏng tối
  đa bằng số host của cluster trừ 1.
- **Mô phỏng license** — Thêm host / Giảm host / Nâng cấp host / Thêm VM / Chuyển workload: tính lại license
  (before → after → Δ, kèm chi phí nếu có đơn giá) **và** capacity (overcommit CPU/RAM theo chính sách, khả
  năng chịu lỗi N+1 qua `capacity.evaluate_ha_headroom`). Kịch bản vượt ngưỡng hoặc làm mất N+1 bị gắn
  **Không đề xuất** dù tiết kiệm license.
- **Snapshot** — lưu toàn bộ đầu vào (inventory đã phân loại, override, version rule + tham số,
  entitlement) cùng kết quả và hash; nút **Tái lập** chạy lại engine trên đầu vào đã lưu và so hash.

API: `/api/licensing/clusters`, `/inventory`, `/overrides`, `/rules` (+`/versions`, `/activate`, `/verify`),
`/entitlements`, `/assess`, `/assessments` (+`/{id}/recompute`), `/whatif`, `/report/pdf`
(`?clusters=vc::cluster,...` hoặc `?snapshot=<id>`). Tất cả yêu cầu đăng nhập. Tạo version / kích hoạt /
tắt rule và thêm / sửa / xoá entitlement chỉ dành cho **quản trị viên**; link nguồn của rule phải là
`http://` hoặc `https://`.

#### License vSphere đọc từ vCenter (từ 14/12/2026)

Khối *License vSphere trên vCenter* ở License → Đánh giá & quyền sử dụng (không hiện khi đang xem ảnh chụp). ICO đọc license đang có trong từng
vCenter cùng lần đồng bộ kiểm kê, chỉ đọc, và đối chiếu với quyền sử dụng khai tay.

- **Quyền**: role *Read-Only* là đủ (thuộc tính `licenseManager.licenses` và `QueryAssignedLicenses` chỉ cần System.View). **Không cấp
  `Global.Licenses`**: đó là quyền ghi (thêm / gỡ / gán license); nếu tài khoản dịch vụ có quyền này, cảnh báo V01 ở Quyền quản trị vCenter vẫn báo.
- **Key**: ICO chỉ giữ và hiện 5 ký tự cuối (`…ZQ9X7`), không lưu / log / trả key đầy đủ. Key dùng thử hiện là *Dùng thử*. Nếu vCenter che toàn bộ key
  thì các key cùng edition gộp chung một dòng, cộng tổng / đã dùng, lấy hạn sớm nhất (không có 5 ký tự cuối để phân biệt).
- **Linked Mode**: key cùng mã ở nhiều vCenter mà cùng tổng / đã dùng được coi là một bản; nếu khác nhau thì lấy tổng lớn nhất, đã dùng cộng lại và
  ghi chú *Số đã dùng cộng từ N nhóm vCenter* (nhóm = các vCenter báo cùng số). Tổng ≤ 0 là không giới hạn (không có cột *Còn*).
- **Mức key** (ưu tiên từ trên): hết hạn mà không còn dùng (đã dùng 0, không host gán) = THEO DÕI và vào Dọn rác; hết hạn còn dùng hoặc dùng vượt
  số lượng = VƯỢT NGƯỠNG; dùng thử có host gán, hạn ≤ 30 ngày = CẢNH BÁO; hạn ≤ 90 ngày = THEO DÕI.
- **Host chưa có license chính thức**: host đang kết nối gán key dùng thử, gán key không có trong danh sách key của vCenter, hoặc không có dòng gán nào (CẢNH BÁO). vCenter không trả dòng gán host nào
  (VCF 9 cấp phép bằng file) thì không liệt kê host, chỉ ghi chú; vCenter chưa đọc được license, hoặc lần đọc license thành công gần nhất đã quá
  48 giờ, thì không xét (tránh báo oan host mới thêm).
- **Đối chiếu**: chỉ key ESXi chính thức (`esx.*`, không dùng thử, còn hạn), chỉ khi xem toàn bộ vCenter và mọi vCenter đã đọc được license (ngược lại
  ghi *chưa đủ dữ liệu để đối chiếu*). Đơn vị `core` / `cpuCore` so với tổng quyền core VMware khai tay (vSphere Std / Ent Plus / VVF / VCF);
  `cpuPackage` (kể cả `cpuPackage:Ncore` — tính theo CPU) so với per-CPU legacy; đơn vị khác không đối chiếu. Lệch = THEO DÕI. Bảng key và bảng host có nút *Xuất Excel*.
- **Giả định chưa kiểm trên vCenter thật**: A1 hạn nằm ở `properties.expirationDate`; A2 `entityId` của host trong dòng gán là moId; A3 nhận ra key dùng thử
  khi vCenter che key; A4 đơn vị tính lạ (`costUnit`) thì chỉ hiện, không đối chiếu; Q2 `used` ở Linked Mode là số của cả miền; Q4 VCF 9 cấp phép bằng file nên có thể
  không có dòng gán host. Sai lệch ở các điểm này chỉ làm khối hiển thị thiếu hoặc *không đối chiếu*, không ghi gì lên vCenter.

### Thiết bị Data Center — tuổi thiết bị, bảo hành và license theo số serial

**Trung tâm dữ liệu → Thiết bị** (`#/dcim/devices`; link cũ `#/assets/dc` vẫn mở) quản lý máy chủ, lưu trữ, thiết bị mạng của Data Center:

- **Nhập Excel** (quản trị viên): mỗi sheet một nhóm (tên sheet có *Server* / *Storage* / *Network* → Máy chủ / Lưu trữ / Mạng).
  - Dòng tiêu đề cần cột **SN** và vài cột trong số: No., BUSINESS FUNCTION, QTY, Type, Env, ID, BRAND, MODEL, ASSET TAG,
    ACQUISITION DATE, LOCATION (có tên tiếng Việt tương đương). Bảng phụ bên phải (Green Policy) không bị đọc.
  - Ô chức năng / Type / Env gộp (trống ở các dòng dưới) được điền xuống. Nhóm **REMOVED** = đã thanh lý (dòng đó và các dòng bên dưới).
  - Cột tuổi trong file không dùng: tuổi tính lại từ ngày đưa vào dùng.
  - **Kiểm tra** trước khi nhập: số dòng mới / cập nhật / không đổi, dòng lỗi (thiếu SN và asset tag, ngày sai), asset tag
    trùng giữa hai thiết bị (khi đó hai thiết bị được nhận diện theo SN + ID, không mất dòng nào), SN trùng giữa các dòng.
  - Nhập lại cùng file không tạo trùng (nhận diện theo asset tag). Tuỳ chọn *Đánh dấu đã thanh lý các thiết bị không có trong file*.
- **Thêm thiết bị / Sửa** (quản trị viên): nhập tay từng thiết bị cùng các trường như file Excel. Cần tên (ID) và SN hoặc
  asset tag. Thiết bị nhập tay không bị lần nhập Excel đánh dấu thanh lý.
- **Sửa hàng loạt** (quản trị viên): đánh dấu nhiều thiết bị → *Sửa hàng loạt*, bật từng trường muốn đổi rồi *Xem trước* (bảng cũ → mới theo từng thiết bị, kèm cảnh báo về Kế hoạch năm sau, rack, nhóm sổ CI, asset tag) và *Áp dụng*.
  - Được đổi: Nhóm, Chức năng, Môi trường, Khối, Hãng, Loại thiết bị, Địa điểm (Site), Ngày đưa vào dùng, Vị trí, Ghi chú (thêm vào cuối hoặc thay toàn bộ).
  - Không được đổi: tên, SN, asset tag, số lượng, tình trạng, model, thiết bị cha.
  - Trường đã bật mà để trống là xoá giá trị (trừ Nhóm và Ngày). Mỗi lần áp dụng ghi nhật ký kiểm toán kèm giá trị cũ.
  - Thiết bị đến từ Excel: lần nhập sau ghi đè Nhóm, Chức năng, Môi trường, Khối, Hãng, Ngày, Vị trí, Ghi chú theo file.
    Riêng ô trống ở Hãng, Model, SN và Ngày trong file thì giữ giá trị đang có trên ICO.
- **Đề xuất điền dữ liệu** (Trung tâm dữ liệu → *Đề xuất*, `#/dcim/suggestions`; chỉ quản trị viên): mọi ô của sổ thiết bị mà ICO suy ra được, gồm giá trị đang có, giá trị đề xuất và nguồn. ICO không tự ghi.

  | Nguồn | Trường điền | Khi nào không đề xuất |
  |---|---|---|
  | Từ khoá loại thiết bị | Loại thiết bị | đã có loại; không khớp từ khoá và không phải nhóm Máy chủ / Lưu trữ |
  | Opex đang hiệu lực (ghép theo SN) | Nhà cung cấp | người xem không có quyền Chi phí; ô đã có NCC; thành phần trong; nhiều NCC khác nhau |
  | Zabbix | SN (ô trống hoặc ghép theo tên), Model (khác sổ), Hãng (ô trống) | số đo cũ; nhiều thiết bị Zabbix cùng khớp một dòng |
  | Dell OME (ghép theo service tag) | Model (trống hoặc khác), Hãng “Dell” (ô trống), Ngày đưa vào dùng = ngày giao hàng Dell (ô trống) | nguồn OME không đồng bộ thành công gần đây; service tag trùng ở OME hoặc ở sổ; thành phần trong |

  - Thiết bị đã thanh lý không được đề xuất. Dòng được nhận diện theo SN (không có asset tag, hoặc asset tag trùng) không được đề xuất SN.
  - *Chọn tất cả* bỏ qua ô **cần xem riêng**: hai nguồn cho giá trị khác nhau, ghi đè Model / SN / Hãng đang có, SN đang thuộc thiết bị khác, hoặc model mới làm mất mẫu thiết bị đang khớp. Loại thiết bị suy từ bằng chứng yếu cũng nằm ở nhóm này: từ khoá chỉ khớp ở tên máy, chỉ suy từ nhóm thiết bị, hoặc hai ô gợi ý hai loại. Cột *Nguồn* ghi từ khoá đã khớp. Vẫn đánh dấu tay được; mỗi ô chỉ chọn một giá trị. Mỗi lần tối đa 500 ô. Đổi bộ lọc thì ô bị ẩn được bỏ chọn.
  - *Áp dụng* mở hộp xác nhận: số ô, số thiết bị, số lượng theo từng giá trị, cảnh báo như *Sửa hàng loạt*, danh sách ô ghi đè. Dữ liệu đã đổi trong lúc đó thì không ghi ô nào, danh sách được tải lại.
  - **Hoàn tác** trong 24 giờ ở khung *Đã áp dụng trong 24 giờ*: chỉ trả lại ô còn đúng giá trị đã ghi; ô đã sửa tiếp được giữ.
  - **Bỏ qua**: ẩn giá trị đề xuất đó của ô; nguồn đưa ra giá trị khác thì hiện lại. Bật *Hiện mục đã bỏ qua* → *Đưa lại*.
  - Đề xuất owner / hệ thống không duyệt ở đây (Cài đặt → Owner).
- **Nhân bản** (quản trị viên, khung chi tiết): mở form *Thêm thiết bị* chép nhóm, chức năng, môi trường, khối, hãng, model,
  vị trí, thiết bị cha (khi còn dùng) và ngày đưa vào dùng của thiết bị đang xem; tên, SN, asset tag, vị trí trong thiết bị và ghi chú để trống,
  số lượng = 1. Không chép quyết định vòng đời, vị trí rack, thành phần. Lưu xong trang chọn luôn thiết bị mới (xoá bộ lọc nếu nó che).
- **Dán là điền** (DD, quản trị viên; ô đầu form *Thêm thiết bị* và *Nhân bản*): dán một serial hoặc một dòng Excel, ICO điền các ô còn
  trống và ghi rõ ô nào lấy từ đâu. Chưa ghi gì cho tới khi bấm *Thêm*. `POST /api/assets/dc/lookup`.
  - **Nguồn**: chỉ mục serial của phần đối soát (Dell OME, ảo hoá, storage, Zabbix, IPAM) và Opex đang hiệu lực (người có quyền Chi phí).
    Chỉ dùng số liệu trong 24 giờ; cũ hơn thì chỉ liệt kê kèm lần thấy cuối. Ngày đưa vào dùng lấy theo ngày giao hàng Dell.
  - **Dòng Excel**: dán kèm dòng tiêu đề (có cột SN và ít nhất hai cột khác, cùng tên cột như file nhập; đọc được cả file Excel ICO xuất).
    ICO nhớ thứ tự cột cho lần sau; khi đọc theo cột đã nhớ thì giá trị từ nguồn được ưu tiên, bấm *quên thứ tự cột* nếu sai ô. Nhiều dòng thì dùng *Nhận theo lô*.
  - Ô đã gõ tay hoặc bản nhân bản đã chép được giữ nguyên, chỗ khác nhau liệt kê ở *Giá trị khác, chưa dùng*. Ô *Số serial* đang có SN khác SN vừa dán thì ICO không điền gì.
  - SN đã có trong sổ (kể cả máy đã thanh lý) thì báo tên thiết bị và không điền gì. SN của linh kiện thì chỉ báo.
- **Nhận theo lô** (NB, quản trị viên; nút cạnh *Thêm thiết bị*, hoặc ở khối *Thiết bị mua mới* của dự án Capex chưa đóng): nhập
  thông tin chung của một lô máy cùng model, dán danh sách serial (mỗi dòng một máy: SN, tên, asset tag, cách nhau bằng Tab hoặc dấu
  chấm phẩy; tối đa 200 dòng), bấm *Xem trước* rồi *Tạo*. Chọn dự án Capex thì form điền sẵn nhà cung cấp (khi mọi hạng mục cùng một
  nhà cung cấp), ngày go-live và model từ báo giá đã chốt, cho xem các máy được thay; ô đã gõ tay giữ nguyên, và máy tạo xong tự vào
  *Thiết bị mua mới*. Tên trống thì lấy SN. Dòng chưa có asset tag được sinh mã theo quy tắc mã tài sản; thiếu dữ kiện thì để trống và
  báo cảnh báo. SN đã có trong sổ (kể cả máy đã thanh lý), SN hoặc asset tag trùng là dòng lỗi: còn một dòng lỗi thì không tạo dòng nào.
  Bản ghi dùng đúng mã đã xem trước. Lô nhiều model thì nhận từng model; vị trí trong tủ đặt sau ở *Sơ đồ & tủ*.
- **Hồ sơ 360°** (khung chi tiết, mọi người dùng; `GET /api/assets/dc/{id}/profile`): trả lời trong một khung *máy này đang gánh gì, có backup không, ai chịu, phần cứng có lỗi không, tốn bao nhiêu*.
  - Đi theo sổ CI: thiết bị → máy chủ vật lý / mảng lưu trữ ghép theo SN (của chính thiết bị hoặc thành phần; thành phần không ghép thì theo thiết bị cha) → host → VM (mảng: volume → datastore → VM). Không ghép mới, không gọi nguồn dữ liệu. Thiết bị vừa sửa SN hiện sau lượt dựng sổ CI kế tiếp.
  - Số host / VM / hệ thống tính trên toàn bộ; bảng VM hiện tối đa 50 dòng (VM bật trước), mỗi dòng kèm IP, hệ thống và *Có client backup* (có client NetBackup trong policy, không phải đã backup thành công; để trống khi chưa khai NetBackup hoặc module Backup tắt). Host ghép theo tên HĐH (không khớp serial) ghi "chưa chắc chắn".
  - Bộ lọc Owner của trang chỉ lọc VM, hệ thống, sự kiện / sự cố của VM; ghi số VM bị ẩn.
  - Phần cứng: mức Dell OME (khi có nguồn OME khớp SN). Sự kiện / sự cố đang mở trên thiết bị, host, VM, datastore liên quan (tối đa 20 mỗi loại).
  - Chi phí (chỉ người có quyền xem Chi phí): từng Opex ghép theo SN, quy về đ / năm (giá trị sau VAT × 365 / số ngày kỳ; kỳ dưới một năm giữ nguyên), chia đều cho số SN khác nhau trên khoản; tổng chỉ cộng khoản *Đang hiệu lực* hoặc *Đã gia hạn* có kỳ phủ hôm nay (không cộng *Dự kiến*), tách bảo hành phần cứng / license / khác. Là ước tính theo SN của chính thiết bị (chưa gồm thành phần), chưa gồm giá mua (Capex). Bảng Opex ghép theo SN của khung chi tiết nằm trong khối này.
- **Loại thiết bị & mã tài sản**: mỗi thiết bị có *Loại thiết bị* (danh mục mặc định: Server, Switch, Firewall, Storage…, mỗi loại có *nhóm mã* SYS / NET / SEC và từ khoá nhận loại). Hiện ở danh sách, bộ lọc, chi tiết, form và Excel xuất. Quản trị viên mở **Loại & mã tài sản** để thêm / sửa / xoá loại, sửa quy tắc mã; *Xem đề xuất* mở trang *Đề xuất* đã lọc theo loại.
  - Nút *Sinh mã* cạnh ô Asset tag điền mã theo mẫu. Token: `{site}` (site của rack > ô *Địa điểm (Site)* lưu trên thiết bị > ô *Vị trí* trùng đúng mã hoặc tên site; *Đổi mã toàn bộ* dùng cùng thứ tự này), `{group}`, `{type}`, `{year}`, `{now}`, `{sn1}…{sn10}`. Thiếu dữ kiện thì báo thiếu gì; mã trùng được thêm hậu tố `-2`, `-3`.
  - *Đổi mã toàn bộ* luôn xem trước (đổi / giữ / bỏ qua kèm lý do) rồi mới áp dụng. Mã cũ được giữ ở cột *Mã cũ*; nhãn đã dán cần in lại. Chỉ chạy sau khi rollout xong (hai pod cũ và mới không cùng ghi).
  - Nhập Excel không xoá loại đã gán và không ghi đè mã ICO bằng mã cũ trong file.
  - Không có Hoàn tác cho *Đổi mã toàn bộ*: muốn quay lại thì khôi phục bản sao lưu cấu hình (Cài đặt → Sao lưu & khôi phục) lấy trước khi đổi. *Mã cũ* chỉ giữ mã đầu tiên; mã trung gian (đổi tay rồi đổi lô) không được giữ.
  - Thiết bị đã thanh lý giữ mã cũ, không bị đổi lô. Xoá hết loại thì danh mục quay về 9 loại mặc định.
- **Nhóm thiết bị**: ngoài 5 nhóm dựng sẵn (Máy chủ, Lưu trữ, Mạng, Văn phòng, Khác — không xoá, không đổi tên), quản trị viên thêm nhóm riêng ở **Loại & mã tài sản → Nhóm thiết bị** (mã `a-z`, `0-9`, `_` tối đa 16 ký tự; tên 1–64 ký tự, không trùng nhóm khác). Nhóm tự thêm sửa được tên, xoá được khi không còn thiết bị hoặc loại thiết bị dùng. Nhóm dùng ở bộ lọc, form thiết bị, form loại, nhập Excel (ô rồi tên sheet: trùng đúng tên / mã nhóm, không thì nhận theo từ khoá như trước; file không rõ nhóm — ra *Khác* — không kéo thiết bị đã chọn nhóm ở ICO về *Khác*), Excel / PDF và Rack & điện. Nhóm tự thêm hành xử như *Khác*: không ghép OME / storage array, không áp quy tắc riêng của Máy chủ / Lưu trữ.
  - Ghi chú rollback: pod bản cũ không đọc được nhóm lạ. Muốn quay lại bản cũ thì chuyển hết thiết bị và loại thiết bị của nhóm tự thêm (và *Văn phòng*) về nhóm gốc trước.
- **Báo cáo thiết bị dùng từ 5 năm** (nút *Xuất báo cáo* → *Thiết bị từ 5 năm (PDF)* / *(Excel)* ở trang Thiết bị, và Trung tâm báo cáo → License & kiểm kê; `GET /api/assets/dc/aged-report.pdf|xlsx`): thiết bị đang dùng đã đủ ngưỡng tuổi (`ASSET_AGE_LIMIT_MONTHS`, mặc định 60 tháng), không gồm thiết bị đã thanh lý / luân chuyển và thành phần trong. Mỗi dòng: thông tin thiết bị, đưa vào dùng và tuổi, bảo hành phần cứng (Opex ghép theo SN; Dell OME chỉ để tham khảo), license / firmware, mức và lý do (như trang), quyết định đã có và **đề xuất** kèm ưu tiên:
  - *Bắt buộc*: không có bảo hành phần cứng đang hiệu lực hôm nay (hết hạn, chưa ghép hợp đồng, bảo hành mới chưa bắt đầu), kể cả đã quyết định *Thay thế* hoặc *Dùng tiếp, gia hạn Opex*; khớp mức *Bắt buộc* của Kế hoạch năm sau. Chưa ghép Opex nhưng Dell còn bảo hành thì ghi thêm “Dell còn bảo hành đến …, chưa ghép Opex”.
  - *Nên có*: còn bảo hành và chưa quyết định dùng tiếp (lên kế hoạch thay trước ngày hết bảo hành), kể cả đã quyết định *Thay thế*.
  - *Xem lại khi đến hạn*: đang *Dùng tiếp* còn bảo hành, hoặc *Dùng tiếp, không mua bảo hành*, trước ngày xem lại.
  - *Dùng tiếp* đã quá ngày xem lại → “Quá hạn xem lại — quyết định lại”.
  Báo cáo ghi số thiết bị thiếu ngày đưa vào sử dụng (chưa đánh giá được tuổi). PDF không in mã hợp đồng Opex (bản PDF có thể lưu Kho báo cáo cho mọi người dùng); Excel có mã hợp đồng cho người được xem Chi phí. Toàn tổ chức, không lọc theo Owner.
- **Danh sách thiết bị (Excel)** (trang Thiết bị → *Xuất báo cáo* → *Danh sách đang lọc (Excel)*; `POST /api/assets/dc/list.xlsx`): file để gửi Audit, quản trị rủi ro, gồm đúng các thiết bị đang lọc trên trang, tối đa 5.000 dòng. 3 sheet: *Tổng quan* (bộ lọc, số dòng trên tổng sổ, người xuất, số theo nhóm / tuổi / bảo hành / trạng thái, số dòng còn thiếu thông tin), *Danh sách thiết bị* (lọc được, ngày là ngày thật, in A4 ngang) và *Giải thích* (cách tính từng trạng thái). Có quyết định vòng đời kèm lý do và ngày xem lại, **không có** ghi chú tự do và hợp đồng Opex; cột *Nhà cung cấp* chỉ có khi người xuất xem được Chi phí. Mỗi lần xuất ghi nhật ký kiểm toán `dc_assets.list.download`.
- **Biên bản kiểm kê** (trang Thiết bị → *Xuất báo cáo* → *Biên bản kiểm kê (PDF, Excel)*; `POST /api/assets/dc/inventory-form.pdf`, `.xlsx`): biểu mẫu A4 ngang để đi kiểm kê, điền tay và ký ba bên: đại diện IT (ITD), Hành Chánh (ADM), Kế Toán (FAD). Lấy đúng các thiết bị đang lọc trên trang, bỏ thiết bị đã thanh lý hoặc luân chuyển; muốn kiểm kê toàn bộ thì bỏ bộ lọc.
  - Danh sách gom theo địa điểm (DC, DR, HO…), xếp theo tủ và U, để đi dọc phòng máy mà đếm. Cột: mã tài sản, thiết bị, hãng và model, serial, địa điểm, vị trí đặt, SL, kết quả (Khớp / Lệch / Không thấy), ghi chú. Không có bảo hành, Opex, mức trạng thái.
  - Có bảng trống cho tài sản có thực tế nhưng không có trong sổ, phần kết luận, và câu xác nhận ghi rõ số dòng của biên bản trên tổng số dòng của sổ. Khung ký luôn nằm trọn trên một trang.
  - Kỳ và ngày kiểm kê nhập trong hộp thoại, để trống thì in dòng chấm. Mã biểu mẫu, phiên bản, số biên bản luôn để trống để ghi tay. Logo lấy ở *Cài đặt → Thương hiệu*; logo SVG chỉ hiện trên PDF.
  - Excel có ô chọn kết quả và tự đếm số dòng Khớp, Lệch, Không thấy, Chưa kiểm.
  - Danh sách dựng từ sổ thiết bị, không gồm vật thụ động và thiết bị đối tác khai trong tủ. Dùng để rà soát danh mục tài sản theo ISO/IEC 27001:2022 A.5.9, không phải kết luận đạt chuẩn. **ICO không lưu kết quả kiểm kê và không ký điện tử**; bản có giá trị là bản giấy đã ký. Mỗi lần xuất ghi nhật ký kiểm toán `dc_assets.inventory_form.download`.
- **Danh mục thiết bị: tuổi, bảo hành** (PDF / Excel, nút *Xuất báo cáo* ở trang Thiết bị và ở Sơ đồ & tủ — theo site đang chọn, và Trung tâm báo cáo → License & kiểm kê; `GET /api/assets/dc/catalog.pdf|xlsx?site=`): mọi thiết bị đang dùng (kể cả chưa đặt tủ, ghi *Chưa đặt tủ*), không gồm thiết bị đã thanh lý và thành phần trong; đếm theo *Số lượng* nên tổng khớp trang Thiết bị và báo cáo từ 5 năm.
  - **PDF**: tổng kết, cơ cấu theo loại, hình thu nhỏ các tủ, bản vẽ từng tủ, danh mục theo loại. Trên 20 tủ chỉ in hình thu nhỏ, bản vẽ từng tủ xem báo cáo *Bản vẽ mặt tủ*. Mất khoảng 10 giây cho 4 tủ, 30 giây cho 20 tủ đầy máy.
  - **Excel**: 4 sheet *Tổng quan*, *Danh mục thiết bị* (lọc được, ngày là ngày thật), *Tủ rack*, *Mặt tủ* (vẽ bằng ô gộp, màu theo loại).
  - **Lọc site**: thiết bị trên tủ theo site của tủ, thiết bị chưa đặt tủ theo ô *Địa điểm*; báo cáo ghi rõ số thiết bị chưa xác định site nằm ngoài.
  - **Bảo hành** ghi riêng *hết hạn*, *chưa ghép hợp đồng* và *không mua bảo hành*. Không in mã hợp đồng Opex.
- **Hình và biểu tượng thiết bị**: sơ đồ tủ (web, PDF) và danh sách vẽ theo loại: máy chủ, lưu trữ, thiết bị mạng, router, load balancer, firewall, khác. Loại lấy từ *Loại thiết bị*; để trống thì suy từ tên / model, rồi tới nhóm. Hình chỉ cho biết loại, **đèn trên hình không phải trạng thái**; trạng thái xem ở nhãn mức cạnh tên.
- **Soạn email trình** (nút trên trang, hiện khi có thiết bị đủ ngưỡng; `POST /api/assets/dc/aged-mail/preview`, `POST /api/assets/dc/aged-mail`): nháp email gửi cấp trên về các thiết bị trong báo cáo ở trên, gồm hiện trạng, đề xuất và nội dung xin phê duyệt, danh sách (30 dòng đầu, đủ trong Excel) và mục ISO/IEC 27001:2022 liên quan (6.1.3, A.5.9, A.7.13, A.7.14, A.8.8 — chỉ là tham chiếu, không phải kết luận tuân thủ). Điền người nhận (≤ 10), CC (≤ 20), người được kính gửi, hạn xin ý kiến, kinh phí dự kiến, ghi chú; *Xem trước*, rồi *Tải .eml*, mở bằng Outlook, xem lại và tự gửi. **ICO không tự gửi.** PDF và Excel đính kèm không có mã hợp đồng Opex. Email gom thiết bị theo việc cần quyết, khác cách xếp ưu tiên của PDF:
  - *Thay thế*: đã quyết định thay thế trên ICO, hoặc chưa quyết định và đã hết hợp đồng bảo hành. Chỉ số này đứng cạnh chữ “thay thế” ở tiêu đề email.
  - *Xác minh bảo hành*: chưa ghép hợp đồng, hoặc hợp đồng đã hết nhưng Dell còn bảo hành (kể cả khi đã quyết định *Dùng tiếp, gia hạn Opex*).
  - *Mua / gia hạn bảo hành*: quyết định *Dùng tiếp, gia hạn Opex* mà hợp đồng bảo hành đã hết.
  - *Lên kế hoạch thay thế*: còn bảo hành (hoặc bảo hành mới chưa bắt đầu), chưa quyết định.
  - *Quyết định lại*: *Dùng tiếp* đã quá ngày xem lại. *Dùng tiếp*: còn trong hạn xem lại.
  Số thiết bị ở email khác Kế hoạch năm sau vì kế hoạch tính cả thiết bị sẽ đủ 5 năm trong năm tới.
- **Xoá mã cũ**: cột *Mã cũ* giữ mã tài sản trước khi đổi. Quản trị viên xoá một mã ở chi tiết thiết bị (*Xoá mã cũ*) hoặc mọi mã ở **Loại & mã tài sản → Xoá mọi mã cũ**. Có hỏi xác nhận, nhật ký ghi đủ mã đã xoá; sau khi xoá không tìm thiết bị theo mã cũ được nữa. Nhập lại file Excel cũ còn mã cũ vẫn giữ mã mới của ICO, không tạo thiết bị trùng.
  - Ô *Địa điểm (Site)* không có trong file Excel; xoá một Site thì thiết bị gán Site đó quay về lấy theo rack / ô *Vị trí*.
- **Mức trạng thái** (ngưỡng `ASSET_AGE_LIMIT_MONTHS` = 60, `ASSET_AGE_WARN_MONTHS` = 48):
  - dùng từ 5 năm → CẢNH BÁO; từ 5 năm mà không còn bảo hành phần cứng (hết hạn hoặc chưa ghép) → VƯỢT NGƯỠNG;
  - từ 4 năm → THEO DÕI (kèm tháng đủ 5 năm); hết bảo hành phần cứng (dưới 5 năm) hoặc hết license / firmware → THEO DÕI.
- **Ghép với Opex theo số serial**: SN của thiết bị so với SN trong mục *Thiết bị* của Opex (bỏ khoảng trắng, dấu gạch,
  không phân biệt hoa thường). Opex loại *Bảo hành* → cột Bảo hành HW; loại *License* → cột License / FW. Hiện trạng thái
  (còn hiệu lực / chưa bắt đầu / hết hạn / chưa ghép), ngày hết hạn, mã Opex, số hợp đồng. Chi tiết Opex chỉ hiện với
  người có quyền xem Chi phí.
- Mức CẢNH BÁO trở lên vào Inbox Trang chủ (gộp theo mức) và cảnh báo Discord (nguồn "Thiết bị Data Center",
  mặc định chỉ VƯỢT NGƯỠNG).
- **Kế hoạch thay thế**: thiết bị đủ 5 năm trong năm kế hoạch được gợi ý ở Kế hoạch năm sau, nhóm *Thay thế thiết bị* (Capex).
- **Quyết định vòng đời — Thay thế / Dùng tiếp** (quản trị viên hoặc Biên tập Chi phí; ở thẻ thiết bị hoặc nút
  *Không thay — dùng tiếp* trên dòng *Thay thế thiết bị* của kế hoạch). Dùng khi không thay được (vượt ngân sách, thiết
  bị còn tốt, hãng còn hỗ trợ, chờ dự án khác):
  - chọn lý do, ghi chú và *Dùng tiếp đến* (để trống = tới khi đổi quyết định);
  - thiết bị rời dòng Capex; bảo hành được gia hạn ở Opex: Opex bảo hành đang có của SN đó ra dòng *Gia hạn* như thường,
    thiết bị chưa có Opex bảo hành gom thành dòng *Dùng tiếp thiết bị* (Opex, nhập giá dự toán). Khi kế hoạch được duyệt,
    dòng này tạo Opex *Dự kiến* kèm danh sách SN, nên thiết bị tự ghép bảo hành. Danh sách SN chốt ở lần *Làm mới* cuối
    trước khi duyệt (dòng *Gia hạn bảo hành Dell* của OME cũng vậy): đổi quyết định sau khi duyệt không làm đổi Opex được tạo;
    dòng quá 500 thiết bị bị bỏ qua lúc áp dụng, cần tách dòng;
  - *Dùng tiếp đến* rơi vào giữa năm kế hoạch → thiết bị quay lại dòng *Thay thế* từ ngày hôm sau;
  - thiết bị dùng tiếp còn bảo hành phần cứng hạ xuống THEO DÕI; không có bảo hành vẫn VƯỢT NGƯỠNG. Mọi quyết định ghi nhật ký.
  - **Dùng tiếp, không mua bảo hành**: thiết bị dùng tiếp có chủ đích, không gia hạn bảo hành / license (vd chỉ chạy dữ
    liệu lạnh, chờ thanh lý). Tới *Dùng tiếp đến*: mức AN TOÀN, không vào Inbox / Discord, không có dòng Capex hay Opex
    trong kế hoạch. Qua ngày đó thiết bị được đánh giá lại như thường (quay lại cảnh báo và dòng *Thay thế*).
  - **Thanh lý**: thiết bị chuyển sang *Đã thanh lý* từ *Ngày thanh lý* (mặc định hôm nay), rời cảnh báo, Inbox và
    kế hoạch. Lần nhập Excel sau (file cũ vẫn còn thiết bị đó) không đưa nó trở lại; chọn quyết định khác (hoặc *Chưa
    quyết định*) để đưa lại vào dùng.
  - **Luân chuyển cho HN**: như Thanh lý (rời DC từ *Ngày luân chuyển*, rời cảnh báo và kế hoạch, giữ qua lần nhập Excel)
    nhưng ghi là *Đã luân chuyển HN*; thẻ số liệu tách riêng số thiết bị đã thanh lý và đã luân chuyển.
- **Chọn nhiều thiết bị**: đánh dấu ô đầu dòng (hoặc ô tiêu đề = mọi thiết bị đang hiện theo bộ lọc), rồi **Cập nhật
  quyết định** để áp một quyết định (thay thế, dùng tiếp, không mua bảo hành, thanh lý) cho tất cả trong một lần,
  ghi một dòng nhật ký.

### Rack & điện — U trống, công suất và chỗ đặt máy mới

**Trung tâm dữ liệu → Sơ đồ & tủ** (`#/dcim/racks`; link cũ `#/assets/racks` vẫn mở) cho biết mỗi rack còn bao nhiêu U trống liền nhau, công suất đang dùng so với kW dùng được, và rack nào còn chỗ cho một máy mới.

- **Khai báo** (quản trị viên): *Thêm rack* (tên, phòng / vị trí, số U, **Công suất dùng được (kW)**, ngưỡng theo dõi %). Rack chưa khai nhánh điện thì nhập kW tay (rack 2N nhập công suất một nhánh); khai nhánh A / B (RD-4) thì kW tính từ nhánh. Vị trí thiết bị (rack, U bắt đầu, chiều cao U) nhập tay ở *Đặt thiết bị* hoặc nút sửa trên dòng thiết bị; *Đặt thiết bị* chỉ liệt kê thiết bị chưa có tủ thuộc đúng site của tủ đang chọn (đổi tủ thì danh sách đổi theo; tủ chưa gắn site thì hiện mọi site), không có thiết bị nhóm Văn phòng và loại Access Point; thiết bị chưa khai địa điểm được đếm bên dưới và chỉ hiện khi tích chọn; chiều cao 0 U dành cho PDU. Vị trí không nằm trong file Excel của Thiết bị Data Center nên nhập lại Excel không xoá vị trí. Thiết bị có số lượng > 1 phải tách dòng trước khi đặt.
- **Site** (RD-1): quản trị viên tự thêm / sửa / xoá site ở nút *Site* (mã ≤ 16 ký tự như DC, DR, HO + tên; số site không cố định). Ô *Site* đầu trang lọc danh sách tủ, sơ đồ, thẻ số, *Tìm chỗ đặt máy* và PDF / Excel (`?site=<id>|none`, *Chưa gán site* = tủ chưa chọn site; tủ có sẵn trước bản này nằm ở đây). Tên tủ chỉ cần không trùng trong cùng site (DC và DR đều có thể có B1). Xoá site còn khu vực / tủ bị chặn. Khi lọc một site, *Thiết bị chưa đặt rack* và *Máy OME chưa có trong danh sách* không tính theo site (chỉ hiện ở Tất cả site); PDF / Excel ghi rõ điều này và tên file có mã site. Site ở đây là site vật lý, khác danh sách site của Mô phỏng sự cố.
- **Sơ đồ khu vực** (RD-1): khu vực lồng quây thuộc một site, gồm tên, phòng, số hàng (1–20) × số cột (1–30). Lưới đánh số hàng / cột ở lề (không đặt nhãn kiểu A3 để khỏi lẫn với tên tủ), mỗi ô một tủ: tên, mức, U dùng / tổng, W và % kW (hoặc *Chưa khai kW* / *Thiếu n thiết bị*). Bấm ô mở chi tiết tủ; quản trị viên bấm ô trống để gán tủ hoặc *Thêm rack mới* vào ô, *Bỏ khỏi ô* ở chi tiết tủ. Tủ trong khu vực luôn mang site của khu vực (chuyển sang khu vực site khác thì site đổi theo; đổi site của khu vực thì các tủ đổi theo). Một ô một tủ (DB chặn), thu nhỏ khu vực còn tủ ngoài lưới bị từ chối, xoá khu vực giữ tủ và site, chỉ bỏ vị trí ô. Lưới rộng cuộn trong khung riêng, trang không cuộn ngang. PDF / Excel cột *Vị trí* ghi "Site · khu vực · Hàng · Cột".
- **Lớp phủ sơ đồ** (DX-4): thanh nút trên sơ đồ khu vực đổi nội dung mỗi ô tủ, lựa chọn được nhớ theo người dùng. *Tổng* (mặc định) như trước; *U* và *Điện* tách riêng mức U / công suất. *Tuổi*: mức theo luật tuổi của trang Thiết bị (hạn dùng, quyết định dùng tiếp / thay), số là máy già nhất, số máy đủ hạn và số máy thiếu ngày; tủ chỉ có máy thiếu ngày hiện *Chưa đủ dữ liệu*, không hiện AN TOÀN. *Bảo hành*: hợp đồng Opex ghép theo serial như trang Thiết bị, đếm máy hết / chưa ghép / đã lên kế hoạch / còn; mức là mức xấu nhất (theo trang Thiết bị) của các máy chưa còn bảo hành; máy có quyết định không mua bảo hành không tính; không hiện tiền. *Sự cố*: sự cố và sự kiện đang mở trên thiết bị, máy chủ, mảng storage, host ESXi của tủ (sự kiện đã thuộc một sự cố không đếm lại; cảnh báo riêng của VM không tính). *Owner*: hệ thống có VM chạy trên máy chủ (qua máy chủ) hoặc lưu trên mảng storage (qua lưu trữ) của tủ, mức quan trọng cao nhất và tối đa 3 hệ thống; một VM gánh bởi hai tủ được đếm ở cả hai. Thiết bị con (blade, controller) chưa đặt vị trí riêng tính theo tủ của thiết bị cha, đã đặt ở tủ khác thì tính ở tủ đó; máy đã thanh lý không tính. Số đếm theo toàn tổ chức, kể cả khi bộ lọc Owner đang bật. Đồ thị liên kết quá lớn (trần 20.000 đối tượng cho cả site) thì trang ghi "Đồ thị quá lớn, số có thể thiếu" và ô Sự cố / Owner không có số hiện *Chưa đủ dữ liệu* thay vì "không có".
- **Liên thông dữ liệu thiết bị** (DX-5, Trung tâm dữ liệu → *Liên thông*, `#/dcim/linkage`; `GET /api/assets/dc/linkage`, Excel `…/linkage.xlsx` ở nút *Xuất Excel* và Trung tâm báo cáo → License & kiểm kê): mỗi dòng thiết bị đang dùng (không gồm thành phần trong và máy đã thanh lý) được xét 6 liên kết — *Vị trí tủ*; *Đang chạy* (máy chủ có serial ở vCenter / Dell OME, storage có serial ở mảng storage, kể cả qua serial của thành phần; chưa khai nguồn loại đó hoặc finding S02 đã bỏ qua → không áp dụng; host vừa gỡ khỏi nguồn có thể còn ✓ tới `CMDB_RETIRE_DAYS` ngày); *Dell OME* (chỉ máy chủ hãng Dell khi có nguồn OME); *IP trong IPAM* (chỉ khi nguồn GestióIP có cột serial, không thì cột ẩn); *Bảo hành còn hạn* (Opex bảo hành phần cứng còn hiệu lực như trang Thiết bị, hoặc bảo hành Dell qua OME; máy đã quyết định dùng tiếp không mua bảo hành → không áp dụng); *Hệ thống & owner* (VM chạy trên / lưu trên thiết bị có hệ thống; không gánh VM → không áp dụng). Serial đi qua bảng bí danh của Đối soát. Dòng số lượng > 1 không serial: liên kết theo serial không áp dụng; một máy không serial → gợi ý *Bổ sung serial*. Câu kết luận "x/y dòng thiết bị đủ liên kết" + 2 liên kết thiếu nhiều nhất; bảng độ phủ (bấm *Thiếu N* để lọc); bảng thiết bị thiếu kèm gợi ý (finding S03 / S04 / S05 đang mở, Đặt vào tủ, Chưa thấy ở vCenter / OME / storage…); khối *Đang chạy nhưng chưa có trong danh mục* (finding S01, trừ serial đã có trong sổ; admin có nút *Tạo thiết bị*, hoặc tích nhiều serial cùng model rồi *Tạo … thiết bị theo lô*). Người có quyền Chi phí thấy thêm cột *Opex bảo hành*, mã khoản và các dòng chỉ thiếu Opex; Opex không tính vào "đủ" nên x/y như nhau với mọi người. Trang chỉ đọc, không tự ghép; sửa ở trang Thiết bị (bấm tên). Số tính trên toàn tổ chức, không áp bộ lọc Owner.
- **Nhà cung cấp của thiết bị** (DX-9): ô *Nhà cung cấp* (NCC phụ trách — bán / bảo trì, chọn trong danh mục NCC của Chi phí) tách khỏi *Hãng* (nhà sản xuất). Chỉ người có quyền xem Chi phí thấy NCC ở danh sách, khung chi tiết, Excel; admin có quyền Chi phí sửa ở form, *Sửa hàng loạt* và trang *Đề xuất* (mục menu *Đề xuất điền dữ liệu* ở trang Thiết bị). Gợi ý = NCC của khoản Opex bảo hành phần cứng *đang hiệu lực* phủ hôm nay có cùng serial (kể cả kỳ cũ đã bấm *Gia hạn* mà chưa hết hạn; không có thì Opex license); Opex Dự kiến / hết hạn / đã ngừng không tính; nhiều NCC khác nhau → không gợi ý; chỉ điền ô trống, không ghi đè. NCC đã gán khác NCC của hợp đồng Opex đang hiệu lực → khung chi tiết báo *Lệch Opex*. Nhân bản thiết bị chép cả NCC; nhập lại Excel đổi tên (cùng serial) giữ NCC. Hồ sơ NCC (Mua sắm → Nhà cung cấp) có mục *Thiết bị Data Center* (thiết bị đang dùng, không gồm thành phần trong) và cột số thiết bị ở danh sách / Excel. NCC không nhập từ file Excel thiết bị.
- **Vòng đời → ngân sách** (DX-6): mỗi dự án Capex có hai danh sách *Thiết bị được thay* (máy cũ) và *Thiết bị mua mới*. Áp dụng Kế hoạch năm sau thì dòng *Thay thế thiết bị* tự gắn các máy cũ của dòng vào Capex vừa tạo (ghép theo thiết bị; dòng lưu trước bản này ghép theo SN, SN rác / mơ hồ bỏ qua và báo ở kết quả áp dụng). Người có quyền Chi phí (Sửa) thêm / gỡ tay ở chi tiết Capex; máy đã thanh lý vẫn giữ trong danh sách (lịch sử); dự án đã đóng không sửa. Máy cũ ↔ máy mới suy qua Capex (thay 3 máy bằng 2 máy được). Hồ sơ 360° có mục *Vòng đời & thay thế*: mọi người thấy máy thay / máy được thay và việc thiết bị đã có trong kế hoạch / Capex; người có quyền Chi phí thấy thêm dòng kế hoạch (bản mới nhất mỗi năm, tiền là của cả dòng) và Capex (tiền cả dự án, số yêu cầu báo giá / hợp đồng). Khung chi tiết thiết bị có dòng *Đã có máy thay* / *Thay cho thiết bị*; chi tiết báo giá và tờ trình gắn Capex hiện "Thay cho N thiết bị · mua mới M thiết bị". Máy cũ không tự chuyển trạng thái khi đã có máy thay. Nhập lại Excel đổi tên giữ liên kết; xoá thiết bị gỡ nó khỏi Capex (ghi vào nhật ký).
- **Mặt trước / sau và thiết bị thụ động** (RD-2): mỗi thiết bị có *Mặt* — *Cả thân* (mặc định, chiếm U ở cả hai mặt), *Trước* hoặc *Sau* (thiết bị nông như switch). Hai thiết bị cùng U chỉ chồng khi một bên là *Cả thân* hoặc cùng mặt. Nút *Thêm thiết bị thụ động* ở chi tiết tủ (quản trị viên): Patch Panel, ODF, Quản lý cáp, Tấm che, Khay, Nguồn, Diskshelf, Khác — nhãn, U bắt đầu, cao 0–10 U, mặt (mặc định: Patch Panel / ODF / Quản lý cáp mặt sau, Nguồn mặt sau, Tấm che mặt trước, Khay / Diskshelf / Khác cả thân), ghi chú. Thiết bị thụ động không vào danh sách Thiết bị Data Center. **Công suất của thiết bị thụ động** (mọi loại): có ghi *Công suất (W)* thì cộng vào tổng điện, nhánh A / B, BTU của tủ và *Tìm chỗ đặt máy* như thiết bị thường (nguồn số *Khai tay*); để trống là không dùng nguồn, tính 0 W (nguồn số *Thụ động*), không báo thiếu dữ liệu. *Khối lượng (kg)* cũng vậy: có ghi thì vào tải sàn, để trống thì không tính. Mục đã khai loại *Khác* thì mở ra đổi *Loại*, không cần khai lại. **Nguồn** là thanh nguồn ngang: điện của máy cắm vào đã tính ở từng máy nên thường để trống công suất. Diskshelf hoặc thanh nguồn cần theo dõi serial / bảo hành thì khai ở Thiết bị Data Center, không khai cả hai nơi (sẽ cộng đôi điện). Bảng *Loại thiết bị* của Danh mục chỉ cộng thiết bị Data Center, không gồm thiết bị thụ động. **Tấm che không tính là U đã dùng** (U che trống vẫn là chỗ đặt máy được) nhưng vẫn báo chồng U. PDU gắn hông (0 U) giữ ở Thiết bị Data Center như trước. Máy chủ, lưu trữ, thiết bị mạng cao 4 U, 5 U hoặc 6 U có hình mặt máy riêng; chiều cao khác và loại khác ghép từ các mặt thấp hơn. Sơ đồ U có nút *Mặt trước / Mặt sau*; thẻ số ghi thêm U dùng từng mặt. PDF / Excel thêm cột *Mặt* và các dòng thụ động. Khôi phục file sao lưu cấu hình cũ (trước RD-2) xoá thiết bị thụ động và đưa mặt về *Cả thân*.
- **Kiểm kê tủ bằng điện thoại** (KT, quản trị viên; nút **Kiểm kê** ở chi tiết tủ): đứng trước tủ, đọc serial trên nhãn và so với sơ đồ.
  - Ba cách đưa mã vào: **Bật camera** (quét liên tục, cần mở ICO qua HTTPS), **Chụp nhãn** (chụp từng nhãn, chạy cả qua HTTP), nhập tay hoặc
    máy quét cầm tay. Đọc được Code 128, Code 39, QR, Data Matrix ngay trên điện thoại; ảnh không gửi lên máy chủ.
  - Mã khớp theo SN, SN thay thế (*Đối soát dữ liệu*), mã tài sản hiện tại và mã cũ; QR chứa đường link hoặc nhãn có chữ `S` đứng trước SN cũng nhận ra. Quét SN của
    controller / blade thì tính là đã thấy khung máy. Một SN nằm trên nhiều thiết bị đang dùng thì báo *Trùng trong sổ*, không tự chọn.
  - Kết quả: **Chưa thấy** (tích *Thấy tận mắt* cho máy không có nhãn), **Lạ trong tủ** (sổ ghi ở nơi khác → *Đặt vào tủ này*; nguồn đồng bộ biết mà sổ
    chưa có → *Tạo thiết bị*), **Đã thấy**, và *Mã không có trong sổ* (P/N, MAC trên nhãn; không tính vào kết quả).
  - ICO không tự dời thiết bị. *Lưu kết quả* ghi ngày, người, thấy X/Y, số lạ lên chi tiết tủ và một dòng nhật ký `racks.check` kèm danh sách thiếu / lạ.
    Khoá màn hình hay đóng hộp thoại không mất mã đã quét (giữ trên máy đó tới khi lưu; quá 24 giờ thì hỏi làm tiếp hay làm lại).
- **Nhân bản tủ rack** (ND, quản trị viên; Sơ đồ & tủ → menu ⋯ của tủ): mở form *Thêm tủ rack* điền sẵn site, phòng, số U, công suất,
  ngưỡng, tải sàn, ghi chú và nhánh điện A / B của tủ gốc; tên thêm “(bản sao)”. Ô *Chép N thiết bị thụ động* (mặc định chọn) chép tấm che,
  patch panel, thanh nguồn, diskshelf… đúng vị trí U. Không chép thiết bị, thiết bị đối tác, giữ chỗ và ô trên sơ đồ. Giảm số U thì món nằm
  quá U cuối vẫn được chép và có cảnh báo sau khi lưu.
- **Thiết bị đối tác** (PD, Trung tâm dữ liệu → *Đối tác*, `#/dcim/partners`): máy của bên thứ ba đặt trong tủ HSC. Quản trị viên thêm ở tab *Đối tác* (chọn tủ) hoặc nút **⋯** của tủ → *Thêm thiết bị đối tác*: tên đối tác (bắt buộc), nhãn, U bắt đầu, cao 0–10 U, mặt, công suất, nhánh, khối lượng, ghi chú. Máy chiếm U và cộng vào điện, nhánh, BTU, tải sàn, *Tìm chỗ đặt máy* theo cùng quy tắc thiết bị thụ động; để trống công suất thì tính 0 W và tab *Đối tác* đếm số máy chưa ghi. Không vào danh sách Thiết bị Data Center, báo cáo tuổi, bảo hành, Opex hay kế hoạch thay thế. Danh mục thiết bị và tủ rack (gửi Audit): bảng thiết bị không có máy đối tác, số theo tủ thì có và ghi rõ phần này. Muốn chuyển sang tủ khác thì xoá rồi thêm lại; máy đối tác đã khai ở Thiết bị Data Center thì xoá ở đó trước, nếu không điện bị cộng đôi.
- **Mẫu thiết bị theo model** (RD-3): nút *Khác* → *Mẫu thiết bị theo model* (quản trị viên) lưu theo model: hãng, model, cao U, mặt, W định mức một PSU, kg. So khớp theo tên model chuẩn hoá (không phân biệt hoa thường / khoảng trắng). Tab *Model chưa có mẫu* liệt kê model đang dùng mà chưa có mẫu, gợi ý U theo dòng Dell (R6xx = 1 U, R7xx = 2 U) và W đọc từ OME. Đặt thiết bị có model khớp mẫu thì Cao (U) và Mặt điền sẵn; W định mức lấy từ mẫu khi OME không có; kg của tủ lấy từ mẫu.
- **Nhập vị trí thiết bị từ Excel** (RD-3): tải *file mẫu* (liệt kê thiết bị chưa có tủ; sheet *Hướng dẫn* có danh sách site / tủ), điền Rack, U bắt đầu, Cao (U), Mặt, Nhánh, rồi *Xem trước* → *Ghi*. Tìm thiết bị theo **định danh đầu tiên có giá trị** theo thứ tự Mã ICO > Asset tag > Serial > Tên; không rơi xuống định danh sau, các cột định danh khác nếu có phải cùng thiết bị. Một thiết bị ở hai dòng → lỗi cả hai. Dòng y hiện trạng là *Không đổi*. Thiết bị đã có vị trí chỉ được dời khi bật *Cho phép dời*; tắt thì dòng đó bị bỏ qua và đếm riêng. Tối đa 500 dòng, 5 MB; Site trống thì tìm tủ theo tên trên mọi site (trùng tên → phải ghi Site). Mỗi lần ghi để lại nhật ký `racks.import` gồm thiết bị nào được đặt / dời.
- **Nhánh điện A / B** (RD-4): mỗi tủ khai tối đa hai nhánh: CB (A), điện áp dây (V), số pha, hệ số dùng (mặc định **80 %** — quy tắc tải liên tục của CB, khác ngưỡng theo dõi %). kW một nhánh = V × A (3 pha × √3) × hệ số. Chế độ **2N** (mặc định): mỗi nhánh phải gánh được cả tủ, kW tủ = nhánh nhỏ hơn; thiết bị cắm A+B tính đủ vào **mỗi** nhánh (ca mất một nhánh). Chế độ **Cộng tải**: kW tủ = tổng nhánh, thiết bị A+B chia đôi. Mức công suất tủ = nhánh xấu nhất. Thiết bị chưa khai nhánh được tính như A+B và đếm "n thiết bị chưa khai nhánh"; nhánh khai sai (tủ không có) có ghi chú trên dòng. *Dự phòng A/B*: Đủ / Mất một nhánh sẽ quá tải / Chưa đủ dữ liệu. Lưu nhánh ghi kW hiệu lực vào ô kW của tủ.
- **Nhiệt và tải sàn** (RD-4): BTU/h = W × 3,412 (ghi "thiếu n" khi còn thiết bị chưa rõ công suất). Khối lượng = tổng kg thiết bị chủ động theo mẫu (gồm thiết bị thụ động có ghi kg, chưa gồm vỏ tủ); khai *Tải sàn tối đa (kg)* thì có % và mức (CẢNH BÁO từ 90 %, VƯỢT NGƯỠNG từ 100 %).
- **Giữ chỗ** (RD-5): quản trị viên giữ U / W / kg cho dự án sắp tới (U bắt đầu, số U — 0 = chỉ giữ điện, mặt, W, kg, dự án, người giữ, hạn). Chỗ giữ **không** tính vào U dùng hay lỗi chồng, nhưng bị trừ khi *Tìm chỗ đặt máy* và khi tính điện còn dùng được; hai chỗ giữ còn hạn chồng U bị chặn, chồng thiết bị chỉ cảnh báo. Hết hạn thì thôi giữ. Trang chủ (Inbox, nhóm tài sản) nhắc chỗ giữ đã quá hạn hoặc hết hạn trong 7 ngày.
- **Thiết bị nhiều thành phần** (RD-7, vd storage = chassis + 2 controller + disk shelf rời): ở form Thiết bị Data Center chọn *Thuộc thiết bị* (thiết bị cha, chỉ một tầng — cha chưa thuộc thiết bị nào, chưa thanh lý; thiết bị đã có thành phần thì không thuộc thiết bị khác) và *Vị trí trong thiết bị* (vd *Controller A*).
  - **Thành phần trong** = có *Vị trí trong thiết bị*, cha còn dùng và không đặt rack (controller): không chiếm U, không tính điện, không vào số *chưa đặt*, không vào tổng / Inbox / kế hoạch thay thế của Thiết bị Data Center (tuổi và bảo hành xem ở thiết bị cha). Dòng chassis ở Rack & điện, PDF, Excel ghi *Thành phần: Controller A · SN …, Controller B · SN …*.
  - Thiết bị con **đặt rack** (disk shelf) là thiết bị riêng (U, điện, serial) và ghi *Thuộc <chassis>*. Con không có *Vị trí trong thiết bị*, hoặc cha đã thanh lý, tính như thiết bị thường (vào số *chưa đặt* nếu chưa có rack).
  - Chi tiết thiết bị cha có bảng *Thành phần*; chi tiết thiết bị con ghi *Thuộc thiết bị*. Sổ CI nối con —thuộc (member_of)→ cha, nên tìm Ctrl + K theo serial nào cũng ra hệ thống; chassis chưa ghép được mảng storage thì nhận liên kết qua serial của controller. Cửa sổ bảo trì và gom sự cố trên chassis phủ cả thành phần.
  - Nhập lại Excel giữ quan hệ (không có trong file); khoá thiết bị đổi (vd thêm asset tag) thì quan hệ chuyển sang dòng mới. Xoá thiết bị cha thì con thành thiết bị độc lập. Giới hạn: chưa nhập quan hệ từ Excel; blade trong chassis (con không U) không cộng điện vào tủ.
- **Hoàn tác xoá** (UI13): xoá thiết bị hoặc xoá kế hoạch năm sau có thông báo kèm nút *Hoàn tác*. Bản ghi về đúng như cũ (vị trí tủ, thành phần,
  liên kết Capex; các dòng kế hoạch), một lần, chừng nào thông báo còn hiện; dữ liệu trùng phát sinh sau đó thì báo lý do và không ghi đè.
- **Bản vẽ tủ** gập từ 6 U trống liền nhau ở đầu tủ; bấm dòng *U… trống* để hiện đủ.
- **Điện còn dùng được và điện kẹt** (RD-5): *Điện còn dùng được* = W của thêm một máy A+B mà tủ còn nhận dưới 90 %, tính theo nhánh chật nhất, sau chỗ giữ. *Điện kẹt*: tủ không còn 1 U liền nào (sau chỗ giữ) mà điện còn dùng được ≥ 500 W. *U kẹt*: còn ≥ 2 U trống mà điện còn dùng được < 300 W. Thẻ số đầu trang cộng hai số này cho cả site.
- **Đầu trang** (gọn lại 21/12): câu kết luận nêu tủ xấu nhất và lý do (lỗi vị trí U, hoặc U / công suất / tải trọng ở đúng mức của tủ), khớp nhãn mức; thẻ số luôn có *Rack*, các thẻ khác (chưa đặt rack, OME thiếu, lỗi phần cứng, điện kẹt, chỗ giữ quá / sắp hết hạn) chỉ hiện khi khác 0. Thanh nút có *Thêm tủ rack*, *Xuất báo cáo* và *Khác* (*Mẫu thiết bị theo model*, *Nhập vị trí thiết bị từ Excel*, *Tải lại*); Thêm / Sửa / Xoá khu vực nằm trong nút **⋯** cạnh ô chọn khu vực.
- **Màn hình**: danh sách rack bên trái (mức, thanh U %, thanh công suất %), khung chi tiết bên phải (màn hẹp mở thành sheet toàn màn hình): sơ đồ U (U1 ở dưới, thiết bị chồng U viền đỏ có glyph), thẻ số liệu, lỗi vị trí, bảng thiết bị kèm nguồn số công suất.
- **Công suất của một thiết bị** lấy theo thứ tự: **Khai tay** (quản trị viên nhập, vd số PDU; ưu tiên cao nhất) > **Đo qua OME** > **Chưa có**. Số đo đọc qua Dell OME `GET /api/DeviceService/Devices(<Id>)/Power` (OME lấy từ iDRAC; chỉ GET, không khai iDRAC riêng), mỗi `OME_POWER_HOURS`; dùng **đỉnh** khi cửa sổ đo bắt đầu cách đây ≤ 35 ngày, ngoài ra dùng **trung bình**; số đo cũ hơn 3 ngày không dùng. Định mức PSU chỉ hiện là “trần định mức” để tham khảo, không dùng để chấm mức. Ô *Công suất khai* để trống nghĩa là dùng số đo qua OME.
- **Mức rack**: công suất % = tổng W ÷ (kW × 1000); U % = U dùng ÷ số U. AN TOÀN dưới ngưỡng (mặc định 80 %), THEO DÕI từ ngưỡng, CẢNH BÁO từ 90 %, VƯỢT NGƯỠNG từ 100 % hoặc có thiết bị chồng U / vượt rack. Rack còn thiết bị chưa rõ công suất hoặc chưa khai kW: **chưa đủ dữ liệu** (nhãn “Thiếu n thiết bị” / “Chưa khai kW”), không tính là an toàn.
- **Tìm chỗ đặt máy**: nhập số U, W và kg (máy mới giả định cắm A+B), kết quả bốn nhóm — *Phù hợp* (đủ U liền sau chỗ giữ, sắp theo W còn dư dưới 90 %), *Không đạt* (Vượt điện — theo nhánh chật nhất — hoặc Quá tải sàn), *Thiếu dữ liệu công suất*, *Sửa vị trí trước* (rack có lỗi vị trí).
- **Sức khoẻ phần cứng trên tủ** (DX-3): thiết bị có service tag khớp máy trong Dell OME mang mức phần cứng theo đúng luật của trang *Máy chủ* (trạng thái OME, linh kiện / bộ nguồn lỗi, ổ đĩa dự báo hỏng, firmware lệch baseline). Bảng chi tiết tủ có cột *Phần cứng (OME)* (mức, tối đa 3 lý do, số cảnh báo OME mức theo dõi trở lên trong 7 ngày; bấm mức để mở trang máy chủ). Chỉ máy **CẢNH BÁO / VƯỢT NGƯỠNG** được đếm là *máy lỗi phần cứng* (firmware lệch baseline thôi chỉ là THEO DÕI, chỉ hiện trong bảng): mặt tủ có icon chip riêng (khác dấu *Lỗi vị trí*), danh sách tủ và ô sơ đồ ghi "n máy lỗi phần cứng", khung chi tiết có dòng *Lỗi phần cứng (Dell OME)*, kết luận trang nêu tên máy, thêm thẻ số *Máy lỗi phần cứng* kèm giờ đọc OME cũ nhất. Mức phần cứng **không** đổi mức U / điện của tủ. Serial trùng: chỉ dòng đầu mang mức (như số đo). Chỉ tính nguồn OME đang khai.
- **Máy OME chưa có trong danh sách thiết bị DC**: máy Dell đọc từ OME mà service tag chưa có ở Thiết bị Data Center; nút *Tạo thiết bị* mở form điền sẵn hãng, model, service tag, tên. Khung này và *Tìm chỗ đặt máy* gập sẵn cuối trang; `?open=ome` / `?open=fit` mở thẳng.
- **Xuất báo cáo** — chọn theo việc cần: tủ nào còn chỗ, còn điện → *Rack & điện: U trống, công suất*; in hình từng tủ để lắp hoặc đối chiếu tại chỗ → *Bản vẽ mặt tủ: mỗi tủ một trang*; danh sách mọi thiết bị đang dùng → *Danh mục thiết bị: tuổi, bảo hành*.
- **Nội dung xuất**: *Rack & điện: U trống, công suất*, PDF + Excel (rack kèm nhánh / dự phòng / BTU / kg, thiết bị kèm nguồn số, lỗi vị trí, máy OME chưa có, sơ đồ mặt sàn theo khu vực — khu vực rộng cắt dải ≤ 15 cột, tổng hợp theo khu vực, Excel thêm sheet *Chỗ giữ*) và **Bản vẽ mặt tủ** (PDF, RD-6: mỗi tủ một trang, mặt trước · tên, model, công suất · mặt sau, 1 dòng = 1 U, thanh U / kW / kg; phần không vẽ được liệt kê dưới tủ; lọc site như trang) ở trang và ở Trung tâm báo cáo → License & kiểm kê; `GET /api/racks/report.pdf|xlsx`, `GET /api/racks/elevation.pdf?site=&rack=`. Bản vẽ dựng ~1 giây mỗi tủ đầy máy; trên 20 tủ trong một file thì thiết bị vẽ dạng khối trơn có vạch màu loại (60 tủ ~30 giây); kho lớn nên lọc site hoặc dùng nút *Bản vẽ tủ này (PDF)* ở chi tiết tủ. BTU / kg ghi "(thiếu n)" khi còn thiết bị chưa rõ số; *Tìm chỗ đặt máy* ghi "Chưa kiểm tải sàn" khi tủ thiếu kg. Quyền xem như các trang Kiểm kê; sửa cần quản trị viên; `dc_site`, `dc_cage`, `dc_rack`, `dc_rack_item`, `dc_device_type`, `dc_rack_feed`, `dc_reservation` nằm trong sao lưu cấu hình (file sao lưu cũ chưa có site / khu vực: tủ khôi phục về *Chưa gán site*).

### Định danh phần cứng host (Service Tag) và khoá chuẩn — ICO v2 G1a

Nền cho sổ CI (`docs/design/ico-v2-plan.md`): mỗi lượt đồng bộ ghi thêm **số serial** và **UUID phần cứng** của host.

- **vCenter**: đọc từ `summary.hardware` (đã có trong lượt đọc host, không thêm lệnh gọi):
  - serial = giá trị `otherIdentifyingInfo` loại **ServiceTag** (Dell); không có thì **SerialNumberTag**, rồi
    **EnclosureSerialNumberTag** (HPE, Lenovo…);
  - UUID = `summary.hardware.uuid` (SMBIOS / BIOS UUID).
- **Nutanix**: serial của node (`serial` trong Prism v2.0 `/hosts`; trên Dell XC / HPE DX là service tag của hãng).
  Không dùng `block_serial` (một chassis nhiều node). UUID để trống (uuid của Nutanix không phải BIOS UUID).
- **Proxmox VE**: API không cung cấp serial → để trống.
- Lưu ở `host_snapshots.serial`, `host_snapshots.hw_uuid`; dữ liệu cũ (trước bản này) để trống, không lỗi.
  Thẻ Host (Ctrl + K → host) hiện dòng **Service Tag**.
- **Khoá chuẩn** dùng chung (`backend/app/shared/identity.py`), mọi module so khớp qua đây:

  | Khoá | Chuẩn hoá | Ví dụ |
  |---|---|---|
  | Serial | chữ hoa, chỉ chữ + số (giống ghép SN của Thiết bị Data Center ↔ Opex) | `71fhkz3 ` → `71FHKZ3` |
  | FQDN / tên ngắn | chữ thường, bỏ dấu chấm cuối; tên ngắn = nhãn đầu, IP giữ nguyên | `ESX01.Corp.Local.` → `esx01` |
  | MAC | `aa:bb:cc:dd:ee:ff`, nhận cả `AA-BB-…`, `aabb.ccdd.eeff` | |
  | NAA | chữ thường, bỏ tiền tố `naa.` | `naa.624A93…` → `624a93…` |
  | IP | dạng chuẩn của IPv4 / IPv6; giá trị sai → bỏ | `FE80:0:…:1` → `fe80::1` |
  | Client NetBackup | tên ngắn chữ thường, IPv4 giữ nguyên | `SQL01.corp.local` → `sql01` |
- **DEMO**: host demo có service tag 7 ký tự kiểu Dell (HPE: 10 ký tự `CZJ…`), cố định theo tên host
  (`vcenter/demo_generator.demo_service_tag`), Nutanix demo `NX…`, Proxmox demo để trống.

### Sổ CI — một định danh cho mỗi đối tượng hạ tầng (ICO v2 G1b)

Sau mỗi vòng đồng bộ, pod leader dựng lại **sổ CI** từ dữ liệu ICO đã lưu (không gọi thêm nguồn nào):

| Loại CI | Nhận diện | Khoá |
|---|---|---|
| VM | instanceUuid (thiếu → `<vCenter>:<tên>`) | instance_uuid, tên ngắn, FQDN (hostname trong guest), IP |
| Host ảo hoá | `<vCenter>:<host>` | FQDN, tên ngắn, serial, UUID phần cứng |
| Cluster | `<vCenter>:<cluster>` | — |
| Máy chủ vật lý | serial chuẩn hoá (từ host, Thiết bị DC loại máy chủ, Opex bảo hành phần cứng) | serial |
| Datastore | `<vCenter>:<moId>` | NAA |
| Mảng / volume lưu trữ | nguồn Pure / NetApp; `<mảng>:<SVM>:<volume>` | NAA |
| Client backup | `<NetBackup>:<client>` (job 35 ngày gần nhất + client của policy đang bật) | client NetBackup |
| Thiết bị DC | asset key | serial, asset tag |
| Khoản Opex | mã Opex | mã Opex |

- **Liên kết** và độ tin cậy: VM *chạy trên* host, host *thuộc* cluster, host *là* máy chủ vật lý (cùng serial),
  Thiết bị DC *ghi nhận* máy chủ vật lý, Opex *bảo hành* máy chủ vật lý (cùng serial) — **chắc chắn**; VM *lưu trên*
  datastore, datastore *nằm trên* volume (NAA, hoặc NFS có IP của mảng: chắc chắn; chỉ trùng đường dẫn NFS: **ghép theo tên**), volume *thuộc* mảng.
  Opex chỉ khai tên host → *bảo hành* host, **ghép theo tên**. VM *được backup bởi* client: luôn **ghép theo tên**
  (tên VM, hostname trong guest hoặc IP — ghi trong `matchedBy`). Liên kết ghép theo tên không dùng để gom sự cố.
- **Datastore phụ, volume phụ** (LK-4a): VM *lưu trên* mọi datastore có dữ liệu của nó, datastore *nằm trên* mọi volume / LUN phía sau, LUN
  ONTAP *nằm trên* cả FlexVol chứa nó và mảng. Datastore chính là datastore ghi ở kiểm kê; các liên kết thêm mang `attrs.secondary`.
  - Datastore phụ mới thấy là liên kết chưa chắc trong 24 giờ đầu (proxy backup gắn nóng đĩa của VM khác), sau đó mới chắc chắn; mất một
    vòng thì đếm lại từ đầu. Ngày đầu sau nâng cấp mọi datastore phụ đều chưa chắc.
  - *Dùng mọi liên kết*: tác động, thẻ đối tượng, Hồ sơ thiết bị, lớp phủ tủ. *Bỏ liên kết chưa đủ 24 giờ*: Trợ lý sự cố, bộ lọc Owner ở
    Sự cố, quy tắc X04.
  - *Chỉ datastore chính*: SLA, điểm sức khoẻ, Hồ sơ hệ thống, cửa sổ bảo trì trên datastore. Vì vậy sự cố ở datastore phụ
    chưa tính vào SLA và điểm của hệ thống. *Gom sự cố* bỏ liên kết chưa đủ 24 giờ, vẫn dùng datastore phụ.
- Dựng lại không tạo trùng (chạy hai lần liên tiếp không đổi dữ liệu). Liên kết phản ánh hiện trạng: VM chuyển host thì
  liên kết cũ bị bỏ. CI không còn thấy quá `CMDB_RETIRE_DAYS` (mặc định 7) ngày → **retired**, không xoá; nguồn mất kết
  nối lâu hơn số ngày này thì CI của nguồn đó cũng chuyển retired. Thấy lại → active, giữ nguyên id.
- API chỉ đọc (mọi người dùng đã đăng nhập): `GET /api/ci?type=&q=&status=active|retired|all&limit=` (tìm theo tên hoặc
  khoá: serial, IP, NAA…), `GET /api/ci/{id}` (khoá + liên kết hai chiều), `GET /api/ci/stats` (số CI theo loại, tỷ lệ
  host có serial, số liên kết ghép theo tên). Client backup ẩn khi tắt tính năng Backup; khoản Opex chỉ hiện với người
  có quyền xem Chi phí.
- Log mỗi vòng poll có `cmdb_ms`, `cmdb_cis`, `cmdb_links`, `cmdb_retired` (`cmdb=error` nếu dựng lỗi — vòng poll vẫn chạy).
  *Đồng bộ ngay* (mọi nguồn) và nút *Đồng bộ* của một nguồn ở Cài đặt → Kết nối nguồn dữ liệu dựng lại sổ chạy nền ngay sau khi đọc xong
  (kèm đối soát và gán owner; pod nào cũng chạy được, khoá chung với vòng poll nên không chạy chồng). Nút đồng bộ riêng của từng trang
  (vd Backup) không dựng lại — sổ cập nhật ở vòng poll kế tiếp.

### Thẻ đối tượng, liên kết và tác động (ICO v2 G1c)

Thẻ đối tượng (Ctrl + K → chọn một kết quả) đọc từ sổ CI:

- **Mọi thẻ** có thêm hai mục:
  - **Tác động** — "Nếu đối tượng này lỗi: N host, M VM, K client backup…": những gì phụ thuộc vào đối tượng, tối đa 4 tầng
    (máy chủ vật lý → host → VM → client backup; mảng lưu trữ → volume → datastore → VM; cluster → host → VM). Thiết bị DC và
    Opex là hồ sơ, không tính vào tác động. Số đối tượng nối qua liên kết chưa chắc (ghép theo tên / IP, datastore mới thấy) được nêu riêng.
    Nút **Đồ thị tác động** vẽ đối tượng gốc và các CI bị ảnh hưởng theo tầng (Cytoscape.js 3.30.4, nạp khi bấm), đọc từ trái
    sang phải: mỗi tầng một cột, gốc ở góc trên trái, mỗi đối tượng một hàng (client backup cùng hàng với VM của nó), nên nhãn
    không chồng nhau dù nhiều đối tượng; dòng chú giải trên đồ thị nêu thứ tự loại theo tầng. Hình nút theo loại, viền + ký hiệu
    (✖ ▲ ●) theo mức sự kiện đang mở, VM ghi tên và IP trên hai dòng, nét đứt = liên kết chưa chắc, nét mờ = liên kết phụ
    ngoài cây (vd VM trên datastore thứ hai). Rê chuột lên một nút để làm nổi nhánh của nó; bấm nút mở thẻ CI đó. Chữ giữ cỡ cố
    định: đồ thị lớn thì cuộn khung (chuột / bàn phím); trên màn cảm ứng kéo vùng trống để di chuyển đồ thị. **Xem bảng** cho cùng dữ liệu (loại, tên, IP, trạng thái, tầng) và là chế độ mặc định ở màn hình ≤ 480 px. Tối đa
    300 CI, quá thì ghi chú "Đã cắt". `GET /api/ci/{id}/impact` trả thêm `edges`, `ip` (VM), `state`.
  - **Liên kết** — nhóm theo quan hệ (chạy trên host, lưu trên datastore, client backup, máy chủ vật lý…), mỗi nhóm hiện 12 mục
    đầu; liên kết ghép theo tên / IP có nhãn **ghép theo tên**, datastore chưa đủ 24 giờ có nhãn **mới thấy**.
- **Host**: *Service Tag* mở thẻ máy chủ vật lý. Bảo hành / hợp đồng lấy qua máy chủ vật lý (cùng serial — chắc chắn); host
  không báo serial thì ghép theo tên host khai trong Opex và có nhãn *ghép theo tên*.
- **VM**: client backup lấy theo liên kết *được backup bởi* của sổ CI (trước lần dựng sổ đầu tiên: theo tên / IP như cũ).
- **Máy chủ vật lý** (`/api/entities/server/{serial}`, serial viết kiểu nào cũng được): hãng, model, nguồn ghi nhận, host ảo hoá
  chạy trên máy, dòng Thiết bị Data Center, Opex bảo hành (cần quyền xem Chi phí).
- **Datastore** (`/api/entities/datastore/{id}`): dung lượng, % đã dùng, cluster, mọi volume / LUN phía sau và mảng của chúng (mở được),
  VM trên datastore.
- **Đối tượng khác** (mảng, volume, cluster, client backup, thiết bị DC): thẻ chung `#/entity?type=ci&id=…` — thuộc tính,
  khoá, liên kết, tác động.
- **Ctrl + K** tìm thêm theo **serial / service tag**, **asset tag** (gõ 3 ký tự đầu trở lên, không phân biệt dấu gạch / hoa
  thường) và **tên datastore**.
- **Hỏi ICO** có hai công cụ chỉ đọc: `ci_lookup` (tìm trong sổ CI theo tên / khoá) và `ci_impact` (tác động down / up).
- API: `GET /api/ci/{id}/impact?direction=down|up&depth=1..4` (tối đa 5.000 đối tượng; mục `truncated` báo đã rút gọn).

### Hệ thống & Owner (ICO v2 G2a)

**Tài sản & Tuân thủ → Hệ thống & Owner**: mỗi VM thuộc tối đa một **hệ thống** nghiệp vụ; mỗi hệ thống có **owner** là Team Lead
đại diện nhóm dự án / phòng ban (email đăng nhập Microsoft Entra, UPN).

- **Hệ thống**: mã `SYS-0001` (tự cấp, không dùng lại), tên (không trùng, không phân biệt hoa thường / dấu cách), dự án, phòng ban,
  owner (email + tên), người thay thế, quản lý trực tiếp (để leo thang ở đợt rà soát G3), trung tâm chi phí, **mức độ quan trọng**
  1–4 (1 = quan trọng nhất), **môi trường** prod / uat / dev / dr / other. Email lưu chữ thường và kiểm định dạng. Lọc theo owner,
  phòng ban, mức quan trọng, môi trường; bấm một dòng để xem VM của hệ thống, sửa, bỏ gán VM.
- **Gán VM**: trên thẻ VM (*Gán hệ thống* / *Đổi hệ thống*) hoặc tab **VM chưa có owner** (chọn nhiều VM → *Gán vào hệ thống*).
  VM đã được gán tay vào hệ thống khác thì bị chặn, trừ khi chọn *Chuyển sang hệ thống này*. Gán tay luôn thắng gán tự động
  (thuộc tính vCenter, quy tắc — từ G2b); gán tay đè lên gán tự động không cần xác nhận.
- **Tab VM chưa có owner**: tỷ lệ VM có owner (VM đang hoạt động trong sổ CI thuộc hệ thống có email owner), số VM chưa thuộc hệ
  thống, số VM thuộc hệ thống chưa có owner, danh sách VM chưa thuộc hệ thống.
- **Nhập / xuất Excel** (cùng một mẫu — bấm *Xuất Excel* để lấy mẫu):
  - sheet **Hệ thống**: Mã · Tên hệ thống · Dự án · Phòng ban · Owner (email) · Tên owner · Người thay thế (email) · Quản lý trực tiếp
    (email) · Mức độ quan trọng · Môi trường · Ghi chú. Để trống mã → tạo mới (hoặc cập nhật hệ thống cùng tên); có mã → cập nhật.
  - sheet **VM**: VM · vCenter · Hệ thống (mã hoặc tên). Dòng VM là gán tay (chuyển VM nếu đang ở hệ thống khác).
  - *Kiểm tra* trước (không ghi) → *Nhập*: dòng lỗi (email sai, mã không tồn tại, VM không có trong dữ liệu mới nhất, VM có ở nhiều
    vCenter mà không ghi vCenter, hệ thống của dòng VM bị lỗi) được liệt kê và bỏ qua; các dòng còn lại ghi trong một giao dịch.
- **Quyền**: mọi người dùng xem được; tạo / sửa / xoá hệ thống, gán VM, nhập Excel cần quyền **Quản trị Hệ thống & Owner**
  (Cài đặt → Người dùng & quyền, mặc định chỉ admin). Mọi thay đổi ghi nhật ký (`owners.*`; đổi owner: `owners.system.owner_change`).

### Báo cáo VM theo hệ thống và email rà soát định kỳ (ISO 27001)

- **Báo cáo PDF / Excel** (menu *Xuất báo cáo* trên trang Hệ thống & Owner; mọi người dùng đã đăng nhập):
  - PDF:
    - tổng kết: số hệ thống, VM bật / tắt, vCPU, RAM, disk; hệ thống chưa có owner; VM chưa thuộc hệ thống; VM chưa backup;
    - 1 Tổng hợp theo hệ thống;
    - 2 Chi tiết từng hệ thống: owner, backup, support, quản lý, bảng VM gồm cluster / host, nguồn, cấu hình, HĐH, IP, backup;
    - 3 VM chưa thuộc hệ thống: tối đa 500 dòng trong PDF, đủ trong Excel.
  - Excel: sheet *Tổng hợp*, *VM theo hệ thống* (một dòng một VM), *VM chưa thuộc hệ thống*.
  - So với kỳ rà soát trước (chỉ Excel): sheet *VM theo hệ thống* có cột cuối *So với <kỳ>*. VM mới thêm nền xanh, chữ đậm
    (*Mới*, hoặc *Mới — chuyển đến* nếu trước đó thuộc hệ thống khác); VM đã bỏ chữ xám gạch ngang ở cuối nhóm hệ thống, kèm lý do
    *Đã bỏ — đã xoá* / *chuyển hệ thống khác* / *chưa gán* (cấu hình lấy từ ảnh chụp của kỳ, IP ghi “—” nếu không còn). Sheet *Tổng hợp*
    thêm cột *+ Mới*, *− Đã bỏ*; kỳ chia đợt chưa đóng mà hệ thống chưa có trong đợt nào thì ghi “Không có trong kỳ …”. Mốc so = kỳ rà soát gốc gần nhất mở trước chu kỳ hiện tại
    và có dữ liệu (kể cả bản chạy thử); kỳ hiện tại mở lâu vẫn so với kỳ trước; chưa có kỳ nào thì file như cũ, kèm ghi chú. API: `?compare=0` tắt, `?compare=<nhãn kỳ>` (vd `2026-H1`) chọn mốc,
    nhãn không tồn tại → 404. File Excel đính kèm email rà soát luôn so. PDF không đổi.
  - Theo bộ lọc owner của trang. Khi đang lọc, báo cáo chỉ gồm các hệ thống đó và không có phần VM chưa thuộc hệ thống.
  - Dùng làm sổ tài sản theo ISO/IEC 27001:2022 A.5.9.
  - Cùng một nguồn số với email: `owners/inventory.py`.
- **Email rà soát** (nút *Email rà soát*; admin hoặc người có quyền quản trị Hệ thống & Owner):
  - Mỗi owner một bản nháp gồm mọi hệ thống người đó làm owner. Backup của các hệ thống được CC; support không nhận.
  - Hệ thống chưa có owner được liệt kê riêng và không có email.
  - Nhập *Kỳ rà soát* (mặc định kỳ hiện tại, vd `2026-H2`) và *Hạn phản hồi* (mặc định sau 14 ngày).
  - **Xem** để xem trước email (đến, CC, tiêu đề, nội dung).
  - Chọn một owner thì hiện danh sách hệ thống của owner đó với ô tick (mặc định chọn hết). Mỗi lần xem / tải là một email chỉ gồm các hệ thống đang tick:
    số hệ thống, số VM, bảng VM, file Excel và CC (backup) đều tính trên tập đã chọn. Hệ thống đã tạo nháp trong kỳ này có nhãn *Đã tạo nháp dd/mm*;
    nút *Chọn hệ thống chưa tạo nháp* để làm đợt tiếp theo. Chọn một phần thì tên file có thêm mã hệ thống đầu tiên.
  - **.eml** tải bản nháp của một owner; **Tải tất cả (.zip)** tải bản nháp của mọi owner (luôn đủ hệ thống).
  - File .eml có `X-Unsent: 1`: Outlook mở thành thư mới để xem lại rồi bấm Gửi. **ICO không tự gửi.**
  - Tuỳ chọn đính kèm Excel danh sách VM của owner.
  - Mỗi lần tải được ghi nhật ký.
  - **Mẫu email** (mở mục *Mẫu email*) gồm tiêu đề và nội dung chứa trường tự điền:
    - Trường người: `{owner_name}`, `{owner_email}`, `{sender}`, `{backup_names}`, `{portal_link}`.
    - Trường thời gian: `{period}`, `{due_date}`, `{today}`.
    - Trường hệ thống: `{system_count}`, `{system_list}`.
    - Trường số liệu: `{vm_count}`, `{vm_on}`, `{vm_off}`, `{vcpu}`, `{ram_gb}`, `{disk_gb}`, `{unprotected}`.
    - `{vm_table}` (bảng VM) đặt riêng một dòng.
  - Bấm tên trường để chèn vào vị trí con trỏ.
  - Trường sai tên bị từ chối khi lưu.
  - *Xem trước mẫu đang sửa* xem thử mà chưa lưu.
  - *Khôi phục mặc định* trả về mẫu gốc.
  - Mẫu mặc định nêu căn cứ ISO/IEC 27001:2022:
    - A.5.9 kiểm kê tài sản;
    - A.5.11 thu hồi tài sản không dùng;
    - A.5.18 rà quyền (owner / backup / support còn đúng người);
    - A.8.6 dung lượng.

    Owner được đề nghị chọn một trong 4 quyết định cho từng VM: còn dùng / thu hồi / giảm cấu hình / chuyển owner.
  - Kỳ rà soát tự động (Cài đặt → Rà soát owner) vẫn gửi email riêng qua SMTP như trước. Bản nháp ở đây dùng khi muốn gửi tay
    hoặc gửi trước kỳ.

### Hệ thống & Owner — Backup, Support, nhân bản, lọc VM chưa có owner

- **Ba vai trò liên hệ** của một hệ thống (form *Thêm / Sửa hệ thống* chia 3 nhóm):
  - **Vận hành — Owner & Backup**:
    - Owner (Team Lead) và Backup (người thay thế, có tên) là đội vận hành;
    - nhận email rà soát định kỳ và cảnh báo, vào được cổng Owner;
    - Quản lý trực tiếp nhận leo thang.
  - **Hỗ trợ — đội dự án (Support)**: đội được gọi khi vận hành cần hỗ trợ.
    - Email support: tối đa 5, cách nhau dấu phẩy;
    - Nhóm / người support;
    - Liên hệ: điện thoại, kênh Teams, hàng đợi ticket.

    Chỉ để liên hệ: **không** nhận email rà soát, **không** có quyền cổng Owner.
- Support và Backup hiện ở:
  - danh sách hệ thống (cột *Owner · backup*, *Support*);
  - hộp chi tiết hệ thống;
  - thẻ VM.

  Ô lọc *Email / tên owner* tìm cả backup và support.
- **Nhân bản**: nút *Nhân bản* trên mỗi dòng hệ thống (và trong hộp chi tiết) mở form *Thêm* đã điền sẵn mọi thông tin của hệ
  thống đó (tên thêm "(bản sao)"). Sửa tên và trường cần đổi rồi bấm Thêm; VM không được chép.
- **Xoá hệ thống** (nút *Xoá* trên mỗi dòng, trong hộp chi tiết và form Sửa): chỉ xoá được hệ thống **không còn VM**.
  - Còn VM → ICO báo số VM và mở hệ thống. Ở đó có *Chuyển hết VM sang hệ thống khác* (chọn hệ thống đích, tự bật "chuyển")
    và *Bỏ gán hết VM* (VM thành chưa có owner). Xử lý xong thì xoá được.
  - Kiểm tra "không còn VM" và việc xoá chạy trong một câu lệnh: VM được gán đúng lúc đó làm yêu cầu xoá bị từ chối, không bao giờ
    bị bỏ gán ngầm.
  - Xoá được ghi nhật ký; mã `SYS-…` không dùng lại.
- **Excel**: sheet *Hệ thống* thêm cột *Backup (email)*, *Tên backup*, *Support (email)*, *Tên support*, *Liên hệ support*.
  File xuất nhập lại được; file mẫu cũ có cột *Người thay thế (email)* vẫn đọc được.
- **Tab VM chưa có owner** có bộ lọc:
  - **tên VM**: nhiều tên cách nhau dấu phẩy, `*` thay cho đoạn bất kỳ, vd `lot-core*, lot-gw`;
  - **vCenter** và **Cluster** chọn nhiều giá trị, có số VM mỗi lựa chọn;
  - **nguồn bật / tắt**;
  - **thư mục vCenter**;
  - *Xoá lọc*.

  Ô tiêu đề bảng chọn mọi VM đang hiện. **Chọn cả N VM khớp lọc** chọn toàn bộ kết quả lọc (tối đa 5.000 VM mỗi lần gán), rồi
  *Gán vào hệ thống*.

### Gán owner tự động — thuộc tính vCenter và quy tắc (ICO v2 G2b)

Sau mỗi vòng đồng bộ (pod leader, ngay sau bộ dựng sổ CI) ICO gán VM vào hệ thống theo thứ tự ưu tiên
**gán tay → thuộc tính vCenter → (vSphere tag, G2d) → quy tắc → ServiceDesk (G7)**. Gán tay không bao giờ bị đổi; ICO chỉ thêm /
đổi / bỏ các gán do chính nó tạo (nguồn *Thuộc tính vCenter*, *Quy tắc*).

- **Dữ liệu vCenter mới** (cùng phiên đọc, PropertyCollector theo lô — không có lệnh ghi nào): thư mục của VM (`folder_path`, vd
  `/Projects/CoreBanking/App`, bỏ thư mục ẩn `vm` của datacenter), resource pool (`Resources` gốc của cluster → trống), custom attribute
  (`custom_attrs`, tên lấy từ CustomFieldsManager). Proxmox / Nutanix: trống. Lưu ở `vm_snapshots`, đưa vào thuộc tính CI của VM.
- **Cài đặt → Gán owner tự động** (admin hoặc Quản trị Hệ thống & Owner):
  - *Thuộc tính vCenter dùng làm nguồn*: tên custom attribute chứa hệ thống (mặc định `System` — mã SYS-… hoặc tên) và chứa email
    owner (mặc định `Owner` — khớp khi đúng một hệ thống có owner đó). Để trống để không dùng.
  - *Quy tắc* áp dụng từ trên xuống, quy tắc đầu tiên khớp thắng: **Thư mục vCenter** (khớp cả thư mục con, không phân biệt hoa thường),
    **Resource pool**, **Cluster** (đúng tên), **Thuộc tính vCenter** (`Tên=giá trị`), **Tên VM (regex)** — tối đa 200 ký tự, không nhận
    lượng từ lồng nhau (`(a+)+`) hay tham chiếu ngược để tránh treo.
  - **Chạy thử**: tính với quy tắc đang sửa (chưa lưu) — số VM được gán mới, đổi hệ thống, bỏ gán, giữ gán tay, còn chưa có hệ thống, kèm
    danh sách. **Lưu & áp dụng** ghi đúng kết quả đó ngay.
  - **Đề xuất cần duyệt**: thuộc tính trỏ tới hệ thống / email owner chưa có trong ICO. ICO không tự tạo hệ thống; bấm *Tạo hệ thống*
    (sửa tên / owner / phòng ban) thì VM được gán ngay, hoặc *Bỏ qua*.
- Log vòng poll có `owners_add`, `owners_change`, `owners_remove`; mỗi lần đổi ghi nhật ký `owners.rules.apply`.

### Lọc theo owner và Cổng Owner (ICO v2 G2c)

**Lọc theo hệ thống / owner** (nút **Owner** trên thanh phạm vi): chọn Hệ thống, Owner / người thay thế, Phòng ban, Dự án, Mức
quan trọng (tìm được, chọn nhiều). Nhiều nhóm = VM phải khớp mọi nhóm; nhiều lựa chọn trong một nhóm = khớp bất kỳ. Lựa chọn
được nhớ theo người dùng. Khi bật, dòng **Đang lọc theo owner** hiện dưới tiêu đề trang (bấm *Bỏ lọc* để tắt).

- Lọc ở **server**, trên tập VM trước mọi phép tính: Capacity (cluster / host chỉ còn VM thuộc phạm vi; host của cluster đó giữ
  nguyên để đo trên toàn cluster, cluster không còn VM nào bị ẩn), Compliance, Host & VM, Điều hành (KPI theo vCenter, bản tóm
  tắt), Quy hoạch, Backup (độ phủ VM, danh sách client khớp VM; KPI job vẫn tính toàn server), Sức khoẻ (snapshot VM, alarm của
  VM — alarm host / cluster ẩn khi lọc), Máy chủ (máy chủ chạy VM thuộc phạm vi), VM theo hệ thống, bản nháp email rà
  soát, điểm khôi phục của một client, báo cáo PDF / Excel / CSV (dòng phạm vi ghi rõ bộ lọc, có mã SYS). Xu hướng theo thời gian
  (lịch sử snapshot) chưa lọc theo owner.
- Trang không tính theo VM giữ phần “dấu chân” của phạm vi (`scope.OwnerScope.footprint`: hệ thống, VM, host / cluster / vCenter
  mà VM đó chạy trên):
  - **Chi phí (showback)**: chỉ VM của phạm vi; gợi ý đơn giá vẫn chia trên toàn hạ tầng.
  - **Điểm sức khoẻ**: hệ thống đã chọn và cluster có VM của chúng (điểm cluster vẫn tính trên cả cluster).
  - **Hiệu suất VM**: VM của phạm vi, host chạy chúng, nhận định cluster của các cluster đó (vẫn đo trên mọi VM).
  - **Vòng đời & bản vá**: host ESXi chạy VM của phạm vi và vCenter của chúng; chứng chỉ của nguồn dùng chung
    (NetBackup, OME, storage…) ẩn khi lọc; bảng EoGS / VMSA giữ nguyên.
  - **Khôi phục & DR**: hệ thống đã chọn, sổ diễn tập của chúng, VCSA của vCenter có VM của phạm vi.
- API: tham số `systems` (id hoặc mã SYS), `owners`, `departments`, `projects`, `criticality` (phân tách bằng dấu phẩy) trên
  `/api/data/latest`, `/api/compliance/findings`, `/api/dashboard/executive`, `/api/reports/pdf|brief|planning`, `/api/export/csv`,
  `/api/backup/summary|report/pdf|report/xlsx`, `/api/infra/snapshots|alarms|report.pdf|report.xlsx`, `/api/incidents`, `/api/changes`,
  `/api/hardware`, `/api/hardware/report.pdf|xlsx`, `/api/systems/report.pdf|xlsx`, `/api/systems/mail-drafts*`, `/api/dr/clients/{client}`,
  `/api/showback|lifecycle|dr` (+ `/report.pdf|xlsx`), `/api/health-score`, `/api/contention`.
  Trình duyệt chỉ gửi bộ lọc cho các đường dẫn trong `frontend/js/owner_scope.js` (`OWNER_SCOPED_PATHS`);
  `tests/test_owner_scope_paths.py` chặn route backend nhận bộ lọc mà danh sách này thiếu.

**Phạm vi truy cập Owner** (`docs/design/ico-v2-plan.md` mục 7):

- Đăng nhập Microsoft Entra với app role **`ICO.Owner`** (`ENTRA_OWNER_ROLE`) và không có role nào mở app đầy đủ (admin, role trong
  `ENTRA_ALLOWED_ROLES`, role Chi phí, nhóm `ENTRA_ALLOWED_GROUPS`) → tài khoản thành **owner** (`users.access_scope = owner`).
  Role ICO.Owner luôn được phép đăng nhập kể cả khi `ENTRA_ALLOWED_ROLES` giới hạn. Xét lại mỗi lần đăng nhập; đổi phạm vi thì
  mọi phiên cũ của tài khoản bị huỷ ngay.
- **Mặc định chặn**: tài khoản owner gọi bất kỳ API nào của app (Capacity, Backup, Hệ thống, Chi phí, tìm kiếm…) nhận **403**. Chỉ
  vào được `/api/auth/me`, đăng xuất và **Cổng Owner** — giao diện riêng, không có menu: hệ thống mà email (UPN) của mình là owner
  hoặc người thay thế, và VM của các hệ thống đó. Hệ thống của người khác (kể cả đoán id) trả 404 như id không tồn tại.
  Chọn hệ thống ở đầu trang để xem kết luận riêng của hệ thống đó; “N sự cố đang mở” bấm được, mở danh sách sự cố của hệ thống.
  Owner chỉ thấy sự cố gắn trực tiếp với VM / host / máy chủ / datastore của hệ thống mình. Mở `#/owner-review` không kèm kỳ thì
  trang liệt kê các kỳ rà soát đang mở.
- Tài khoản đầy đủ không bị ảnh hưởng; vào `/api/owner/*` thấy mọi hệ thống.

### Rà soát owner — mở kỳ và email (ICO v2 G3a)

Mỗi kỳ (mặc định 6 tháng) ICO lập danh sách **mọi VM có owner** kèm tín hiệu dọn dẹp và gửi **mỗi owner một email** tổng hợp.

- **Mở kỳ**: pod leader tự mở vào tháng `REVIEW_START_MONTHS` (mặc định 1 và 7) — kỳ `2027-H1`, `2027-H2`…, **mỗi kỳ đúng một
  lần** (tên kỳ là duy nhất). Quản trị viên mở tay được ở **Cài đặt → Rà soát owner** (*Mở kỳ ngay*: tên kỳ, số ngày hạn, chạy thử).
  Hạn xác nhận = ngày mở + `REVIEW_DUE_DAYS` (21). Danh sách VM, owner và tín hiệu được chốt tại lúc mở.
- **Tín hiệu mỗi VM**: số ngày tắt, số ngày không hoạt động, % CPU / RAM, vCPU, RAM, disk, tình trạng backup, tuổi snapshot cũ nhất,
  quyết định ở kỳ trước. **Nên rà** khi: tắt hoặc không hoạt động ≥ ngưỡng VM idle của Tiêu chí (mặc định 30 ngày), chưa có backup /
  backup đang lỗi, snapshot ≥ `REVIEW_SNAPSHOT_DAYS` (14) ngày.
- **VM chưa có owner** (chưa thuộc hệ thống, hoặc hệ thống chưa có owner) vào danh sách riêng cho team hạ tầng — không gửi ai.
- **Email** (tiếng Việt): tiêu đề `[ICO] Rà soát hệ thống <kỳ> — <n> VM cần xác nhận trước <ngày>`; bảng VM (VM nên rà lên đầu,
  kèm lý do), tổng vCPU / RAM / disk, nút **Xác nhận trên ICO** → `PUBLIC_URL/#/owner/review/<kỳ>` (xác nhận ở G3b). Email
  **không chứa liên kết đăng nhập**; người nhận đăng nhập bằng tài khoản Microsoft. Mọi chuỗi lấy từ vCenter được escape.
- **Chạy thử**: kỳ đầu tiên luôn chạy thử (các kỳ sau theo `REVIEW_DRY_RUN`, mặc định tắt) — email được lập và lưu để **xem trước**
  ở Cài đặt → Rà soát owner, không gửi ai. Quản trị viên bấm **Gửi email** để gửi thật.
- **Gửi an toàn**: mỗi email là một dòng duy nhất (kỳ, người nhận, loại); dòng được "giành" trước khi gửi nên không bao giờ gửi
  trùng (kể cả bấm gửi cùng lúc với vòng đồng bộ). Lỗi SMTP được ghi lại và gửi lại ở vòng sau (tối đa 5 lần); chưa cấu hình SMTP
  thì email chờ, không mất lượt. Dùng máy chủ SMTP ở Cài đặt → Cảnh báo.
- Log vòng poll có `review_opened`, `review_sent`, `review_failed`, `review_waiting`.
- **Kỳ theo đợt**: thay vì một email gom mọi hệ thống của owner, người lập chọn hệ thống cho từng đợt. Bật ô *Gửi theo đợt* khi
  mở kỳ (mặc định theo `REVIEW_BATCHED`, tắt; kỳ tự mở cũng theo biến này). Kỳ theo đợt là **kỳ mẹ**: không có VM, không gửi
  email; tên kỳ tối đa 12 ký tự và không chứa “/”.
  - **Tạo đợt** (khung *Tạo đợt* của kỳ mẹ đang mở): lọc theo owner, tick hệ thống (hệ thống đã thuộc đợt khác bị mờ, ghi *Đợt n*),
    chọn hạn rồi bấm *Tạo đợt*. Hạn phải từ **8 đến 120 ngày** kể từ hôm nay (tránh email mở và nhắc đến cùng lúc). Mỗi đợt là một
    kỳ con `<kỳ>/<n>` với dữ liệu VM, owner, tín hiệu chốt **lúc tạo đợt**, email, nhắc −7 / −2, leo thang và cổng Owner như kỳ thường.
  - **Gửi**: đợt theo chế độ chạy thử của kỳ mẹ — hiện *Chưa gửi* và nút *Gửi* riêng từng đợt; *Xem email* mở đợt để xem trước.
  - **Đóng kỳ**: chỉ khi mọi đợt đã đóng; VM chưa vào đợt được ghi nhận vào mục *Chưa vào đợt: N hệ thống, M VM* (không gửi, không
    tính vào tỷ lệ phản hồi, không ai quyết định thay được) kèm *K VM mới của hệ thống đã có đợt* (VM thêm vào hệ thống sau khi
    đợt được tạo; sẽ nằm ở mục này khi đóng kỳ). Tỷ lệ phản hồi của kỳ mẹ chỉ tính các đợt **đã gửi** email; đợt còn chạy thử hiện
    *Chưa gửi*. Kết quả, PDF, Excel của kỳ mẹ gộp các đợt.
  - **Không rollback** về bản cũ khi còn kỳ theo đợt đang mở (bản cũ không hiểu kỳ mẹ / kỳ con).

### Rà soát owner — xác nhận, nhắc, leo thang, kết quả (ICO v2 G3b)

- **Owner xác nhận** trên Cổng Owner (`#/owner/review/<kỳ>` — liên kết trong email) hoặc ở app đầy đủ (`#/owner-review?c=<kỳ>`).
  Mỗi VM một thẻ, chọn một quyết định:
  - **Còn dùng**.
  - **Thu hồi** + ngày thu hồi dự kiến (từ hôm nay đến tối đa 1 năm).
  - **Giảm cấu hình** + vCPU / RAM mới (số nguyên dương, nhỏ hơn hiện tại).
  - **Chuyển owner** + email owner mới (khác owner hiện tại).
  - **Không phải của tôi**.
  Ghi chú tối đa 500 ký tự. Chọn nhiều VM để áp dụng một quyết định cho cả nhóm. Chỉ sửa được khi kỳ đang mở; owner chỉ thấy và
  sửa VM của mình (VM ngoài phạm vi → 404 cho cả yêu cầu). Mỗi lần lưu ghi một dòng `audit_log` (`owners.review.decide`).
- **Nhắc và leo thang** (pod leader, mỗi vòng poll; mỗi người nhận một email cho mỗi mốc, không gửi trùng):
  - hạn − 7 ngày: **nhắc lần 1** cho owner còn VM chưa xác nhận;
  - hạn − 2 ngày: **nhắc lần cuối**;
  - đến hạn: **leo thang** tới `manager_email` của hệ thống (gộp theo quản lý); hệ thống chưa có quản lý → gửi team hạ tầng
    (`REVIEW_INFRA_EMAIL`) kèm cảnh báo *thiếu quản lý trực tiếp*;
  - hạn + 7 ngày: **đóng kỳ** — VM chưa quyết định thành *Chờ team hạ tầng xác nhận*, gửi email tổng kết cho team hạ tầng.
  Kỳ chạy thử chỉ lập email để xem trước, như G3a.
- **Sau khi đóng kỳ**, team hạ tầng (admin hoặc owner admin) quyết định thay owner ở Cài đặt → Rà soát owner (*Còn dùng* /
  *Không xác định được owner*). VM **Chuyển owner** / **Không phải của tôi** vào hàng **Cần gán lại owner**: gán lại ở
  Tài sản & Tuân thủ → Hệ thống & Owner rồi bấm *Đã gán lại*.
- **Kết quả kỳ**: tỷ lệ phản hồi (VM có quyết định / VM có owner), số VM theo quyết định, tài nguyên thu hồi
  (Thu hồi = toàn bộ vCPU / RAM / disk của VM; Giảm cấu hình = phần giảm), quy ra tiền bằng đơn giá `REVIEW_UNIT_COST_VCPU`,
  `REVIEW_UNIT_COST_RAM_GB`, `REVIEW_UNIT_COST_DISK_GB` (VND / đơn vị / tháng; × 12 cho năm — để 0 thì không quy tiền).
  Xuất **PDF** (HSC, lưu vào Kho báo cáo) và **Excel** (Tổng kết, Theo owner, Chi tiết VM).
- **Đối chiếu kỳ sau**: VM *Thu hồi* mà CI đã chuyển `retired` (không còn thấy trong vCenter) được đánh dấu **đã xác minh**;
  quá ngày thu hồi mà VM vẫn còn → Inbox Trang chủ nguồn **Rà soát owner** (mức xấu). Inbox cũng nhắc VM chờ team hạ tầng
  xác nhận và hàng cần gán lại owner.

### Inventory — lọc VM theo cluster & xuất Excel

Trang **Host & VM** có bộ lọc **cluster riêng cho bảng VM** (độc lập với bộ lọc chung trên thanh
công cụ; danh sách cluster tự cập nhật theo scope vCenter đang chọn) và hai nút **Xuất Excel**
cho bảng Host và bảng VM. File `.xlsx` xuất **đúng những dòng đang hiển thị** (đã áp dụng scope
vCenter, bộ lọc cluster/host/power/tìm kiếm và thứ tự sắp xếp), kèm sheet *Phạm vi* ghi scope,
bộ lọc và thời điểm xuất. Backend tạo file bằng `openpyxl` tại `POST /api/export/xlsx`
(yêu cầu đăng nhập; header cố định, autofilter, tối đa 100 000 dòng).

> Cache trình duyệt: `index.html` được backend render với tham số phiên bản
> (`js/core.js?h=<mã>` tính từ nội dung từng file JS/CSS) và mọi file tĩnh trả `Cache-Control:
> no-cache`, nên sau mỗi lần deploy image mới trình duyệt tự tải JS/CSS mới — không còn tình
> trạng giao diện mới nhưng logic cũ (ví dụ dropdown cluster trống).

### Backup — giám sát & báo cáo Veritas NetBackup

Nhóm trang **Backup** theo dõi hiện trạng backup qua **NetBackup REST API bằng tài khoản chỉ đọc**,
lưu lịch sử vào cùng database và làm báo cáo thống kê theo cùng cách với phần tài nguyên ảo hoá
(đồng bộ theo lịch + thủ công, mỗi nguồn báo lỗi độc lập, PDF A4 và Excel).

| Trang | Nội dung |
|---|---|
| **Tổng quan backup** | Kết luận (Đạt / Cần theo dõi / Cần xử lý), *Job lỗi mỗi đêm backup* tách theo nguyên nhân (3 nhóm nhiều nhất + Khác, số trên cột là tổng lỗi; đêm = 12:00 đến trước 12:00 hôm sau), *Disk pool* (tối đa 4, xấu nhất trước, vạch đứng = ngưỡng dừng ghi), client cần xử lý, 5 KPI, nguyên nhân lỗi, khối gập *Mọi job và dung lượng theo đêm*, phát hiện & khuyến nghị; khối **Dung lượng backup theo máy chủ**: top 5 dung lượng lớn nhất và top 5 backup nhiều nhất, nút “Xem đủ top 50” sang trang Dung lượng. |
| **Client & RPO** | Mỗi client: job gần nhất, lần thành công gần nhất, số giờ đã qua, số lần lỗi liên tiếp, đánh giá RPO. |
| **Job backup** | Activity monitor đã lưu: lọc theo kết quả, loại job (backup / nhân bản DR / restore), client, policy, mã lỗi. |
| **Độ phủ VM** | **Phạm vi cần backup** (chọn nhiều vCenter / cluster / host, ví dụ chỉ production) và đối chiếu VM đang chạy trong phạm vi với client NetBackup (tên VM, hostname guest, IP): VM chưa có backup / có job nhưng lỗi, lọc theo vCenter / cluster. |
| **Dung lượng** | Top 10 / 20 / 50 máy chủ theo **dung lượng** (bản Full thành công gần nhất trong kỳ — ước tính dữ liệu cần backup; chưa có Full thì lấy job thành công lớn nhất, ghi “Job lớn nhất”) và theo **dữ liệu đã backup trong kỳ** (tổng các job thành công, kèm số job và job lớn nhất). Có cột đĩa VM đã dùng / cấp phát từ vCenter khi khớp tên / IP. Bấm tiêu đề cột để sắp xếp; cột # giữ thứ hạng gốc. Kỳ theo bộ chọn ngày ở đầu trang. Báo cáo PDF có mục 7 (top 10 mỗi bảng), file Excel có sheet “Dung lượng” (top 50, số liệu dạng số, biểu đồ top 10). |
| **Lưu trữ backup** | Disk pool: % dùng, xu hướng 30 ngày, số ngày tới ngưỡng dừng ghi (high-water); policy: bật/tắt, lần chạy gần nhất, tỷ lệ thành công, số job *Một phần* (tỷ lệ ở đây tính job một phần là thành công, khác cách chấm từng đêm ở *Tuân thủ lịch*). Giả định chuyển policy ra NAS nằm ở tab riêng **Giả định** (xem bên dưới); tab này chỉ để lối tắt. Tab **Giả định** (`#/backup/whatif`, không lưu kịch bản): form nhập **Policy** (chọn nhiều), **Disk pool chuyển đi** (mặc định tự động theo policy; chỉ trừ dữ liệu ở pool được chọn), **Dung lượng NAS dự kiến** (TB, tuỳ chọn → *Đủ / Thiếu x TB* và NAS đầy 100% sau bao lâu), **Tỷ lệ dedup NAS** (x:1, 1–20, mặc định 1; NAS cần = logic ÷ tỷ lệ), **Ngày bắt đầu chuyển** (hôm nay … +365 ngày; mốc 30 / 90 / 365 ngày và hết retention tính từ ngày này, bản ghi trước đó vẫn ở kho chính tới khi hết hạn), **Tăng trưởng %/năm** (trống = theo xu hướng; có giá trị thì tăng/ngày = logic × % ÷ 365 cho phần chuyển và phần còn lại của pool); bấm **Tính** (đổi ô nào sau đó thì kết quả mờ đi kèm *Giả định đã đổi, bấm Tính lại*), nút *Xuất PDF Kỹ thuật* / *Xuất Excel* mang toàn bộ tham số và in bảng *Giả định đầu vào* (trang không lặp lại bảng này). Kết quả: mỗi policy và tổng hiện dung lượng **trước dedup** (logic còn hạn), **sau dedup** (ước tính vật lý), % giảm và tỷ lệ dedup; mỗi disk pool hiện as-is → to-be (đang dùng trước / sau dedup, % dùng và mức theo ngưỡng storage, TB/ngày, ngày tới ngưỡng dừng ghi); dung lượng trả lại kho chính sau 30 / 90 / 365 ngày và khi hết retention; NAS cần bao nhiêu (kèm tăng trưởng 12 tháng, trước / sau dedup, % so với disk pool). API `GET /api/backup/offload?server=&policy=<key>|<tên>&policy=…&pool=<key>|<tên>&nasTB=&nasRatio=&start=yyyy-mm-dd&growthPct=` (tham số sai → 422 tiếng Việt; `pool`, `nasTB`, `nasRatio`, `start`, `growthPct` cũng nhận ở `/report/pdf|xlsx`). Báo cáo Backup nhận thêm `policy=` (lặp) ở `/api/backup/report/pdf` và `/report/xlsx`: PDF **Kỹ thuật** luôn có mục *Giả định chuyển policy ra NAS* (10 policy giữ nhiều dữ liệu còn hạn nhất, trước / sau dedup, % giảm), và khi có `policy=` thêm hình as-is → to-be, bảng từng disk pool, dung lượng trả lại theo mốc, NAS cần; PDF **Điều hành** chỉ thêm một thẻ "Chuyển N policy ra NAS…" khi có `policy=`; Excel thêm sheet *Giả định NAS*. Số liệu lấy từ cùng `service.offload` (tính một lần cho mỗi lần xuất). |
| **Nguồn & ngưỡng** | Trạng thái kết nối từng primary server, hướng dẫn tài khoản chỉ đọc, ngưỡng giám sát (lưu server, dùng chung). |

Thanh đầu nội dung chọn **NetBackup server** và **kỳ thống kê** (24 giờ … 90 ngày; chỉ hiện ở tab dùng tới), có nút
*Đồng bộ NetBackup* và menu *Xuất báo cáo* (Excel, PDF Điều hành, PDF Kỹ thuật). Server, kỳ và bộ lọc Job nằm trên URL nên tải lại trang vẫn giữ.
Đổi *Phạm vi cần backup* phải xác nhận (số VM được đếm trước → sau, số VM thiếu backup sẽ không còn đếm) và có *Hoàn tác*. Trung tâm báo cáo có hai thẻ tương ứng.

**Báo cáo PDF Backup có hai bản** (cùng một nguồn số, `backup/brief.py`; thuật ngữ RPO / RTO / WORM / Job giữ nguyên và có mục giải thích):

- **Điều hành** (3 trang A4): kết luận và mức chung, các đề xuất cần duyệt (mỗi đề xuất nêu tình hình, hành động, hạn),
  VM và hệ thống được bảo vệ, kho backup, khôi phục (RPO / RTO, bản WORM, diễn tập). Luôn tính toàn bộ máy chủ backup:
  chọn một server thì báo cáo ghi chú và vẫn dùng tất cả. Khi lọc theo Owner, chỉ số độ phủ và hệ thống là của phạm vi đã lọc.
- **Kỹ thuật**: kết quả theo đêm, tuân thủ lịch, nguyên nhân lỗi, RPO client, độ phủ VM, storage, policy, khôi phục & DR,
  phát hiện và phụ lục (tuỳ chọn *Kèm phụ lục*, chỉ áp bản này). Chứng cứ ISO 27001 dùng bản Kỹ thuật.

Tên file có hậu tố `_dieu_hanh` / `_ky_thuat`. `?ai=1` thêm hộp "Tổng kết (AI soạn)": bản Điều hành lấy số liệu từ chính
phần kết luận / đề xuất của báo cáo.

**Tiêu chí đánh giá (ngưỡng chỉnh được ở trang Nguồn & ngưỡng):**

1. **Tỷ lệ backup thành công** = (status 0 + status 1) / job đã kết thúc; mục tiêu 95 %, nghiêm trọng
   dưới 85 %. Chỉ đếm job ở cấp thực thi: job cha (discovery của VMware policy, multistream) không đếm
   trùng với job con; snapshot thành công đi kèm job backup con cũng không đếm hai lần.
2. **RPO theo client** — thời gian từ bản backup thành công gần nhất so với **RPO mục tiêu**: VM thuộc hệ thống dùng RPO
   theo mức quan trọng (Cài đặt → Ngưỡng backup); client khác dùng RPO theo lịch backup, chưa có lịch thì ngưỡng chung
   26 giờ. Quá RPO mục tiêu → cảnh báo; quá thêm 46 giờ (chênh lệch ngưỡng chung 72 − 26) hoặc lỗi liên tiếp ≥ 2 lần →
   nghiêm trọng; client có trong policy đang bật mà không có job → nghiêm trọng. Cột *Nguồn RPO* (Excel) và chi tiết client ghi
   RPO lấy theo mức / theo lịch / ngưỡng chung.
3. **Nguyên nhân lỗi** — mã lỗi NetBackup gom theo đầu mối xử lý: kết nối client / mạng, dữ liệu trên
   client, storage / media, snapshot / ảo hoá, cửa sổ backup / huỷ job, cấu hình policy (kèm hướng xử lý).
4. **Policy** — đang bật nhưng không chạy trong 48 giờ, tỷ lệ lỗi cao, policy đang tắt.
5. **Disk pool** — cảnh báo 80 %, nghiêm trọng 90 %, hoặc dự kiến chạm ngưỡng dừng ghi trong 30 ngày
   (hồi quy tuyến tính 30 ngày lịch sử); volume DOWN → nghiêm trọng.
6. **Job chạy / chờ quá lâu** (12 giờ / 4 giờ), **tràn cửa sổ backup** (job đêm kết thúc sau 7:00).
7. **Bản sao DR** — tỷ lệ thành công job duplication / replication (SLP).
8. **Độ phủ VM** — VM đang chạy có bản backup thành công trong 7 ngày; loại trừ theo từ khoá tên
   (mặc định `vCLS,template,tmpl`), VM tắt không tính.
   **Phạm vi cần backup** (trang Độ phủ VM → *Chỉnh phạm vi*): chọn các vCenter / cluster / host phải
   có backup (có thể chọn nhiều cluster trên nhiều vCenter, lọc nhanh theo tên như `prod`). Chỉ VM trong
   phạm vi được tính độ phủ, đưa vào phát hiện và báo cáo PDF / Excel; VM ngoài phạm vi chỉ được đếm.
   Phạm vi lưu trên server (bảng `backup_scope_rules`), dùng chung cho mọi người dùng; chọn nguyên
   cluster / vCenter sẽ tự bao gồm host thêm sau này. Nên chọn theo cluster — chọn theo host sẽ bỏ sót
   VM khi DRS / vMotion chuyển VM sang host khác. API: `GET|PUT /api/backup/scope`.

**Lịch backup & tuân thủ** (trang *Backup → Tuân thủ lịch*): mỗi đêm của mỗi policy được đối chiếu với lịch.
- **Đêm backup** tính từ 12:00 hôm đó đến trước 12:00 hôm sau (chỉnh được): job 20:00 → 04:00, job lỡ sang sau nửa đêm
  hay bản Full xong sáng thứ 7 đều thuộc đêm bắt đầu.
- **Nguồn lịch**, theo thứ tự ưu tiên:
  1. *Lịch thủ công / import Excel* (mẫu HSC-Backup-Management: tên hệ thống, Monday…Sunday, Full Backup, Start time,
     End Time, retention) — một hệ thống gom nhiều policy theo tên hoặc mẫu `*`.
  2. *Chế độ `netbackup` (mặc định)*: đọc từ schedule của policy qua API (`backupType`, Calendar / Frequency,
     `startWindow`, `includeDates`, retention): ngày Full, ngày Incremental, cửa sổ từng ngày; cửa sổ mở trước 12:00
     (vd 02:00) thuộc đêm hôm trước; Full “mỗi tuần, cửa sổ nhiều ngày” được kiểm tra là có Full trong 7 ngày.
     Policy không suy ra được lịch dùng khung cố định.
  3. *Khung cố định* (mặc định 20:00 → 04:00 hôm sau): mỗi đêm phải có backup thành công trong khung, không xét
     Full / Incremental. Chế độ `fixed` áp khung này cho mọi policy (policy chạy theo tuần sẽ bị báo thiếu các đêm khác).
- **Kết quả mỗi đêm:** Đạt · Một phần (status 1) · Trễ (xong sau giờ kết thúc + ân hạn 120 phút, chỉnh được) · Sai loại (đêm Full
  không chạy Full) · Lỗi (còn client lỗi cuối đêm) · Thiếu (không có job khi cửa sổ đã đóng) · Đang chạy · Chưa đến lịch.
- Bấm một ô đêm để xem chi tiết ngay dưới dòng policy (client lỗi / một phần, *Xem job đêm này*). Sửa lịch thủ công chưa lưu thì đóng hộp thoại sẽ hỏi lại.
- **RPO client theo lịch** (hằng đêm ≈ 24 h + độ dài cửa sổ + ân hạn ≈ 33 h; theo tuần ≈ 175 h), cảnh báo
  “Policy không chạy” và “tràn cửa sổ” chung không áp cho policy đã có lịch; retention bản Full trên NetBackup được
  đối chiếu với lịch thủ công.
- Ngưỡng ở trang Nguồn & ngưỡng: `schedule_mode`, `fixed_window_start` / `fixed_window_end`, `schedule_grace_minutes`,
  `backup_day_cutoff_hour`. API: `GET|PUT /api/backup/schedules`, `POST /api/backup/schedules/import`.

**Báo cáo PDF “Hiện trạng Backup”**: tóm tắt điều hành → 1 kết quả theo đêm → 2 tuân thủ lịch → 3 nguyên nhân lỗi →
4 client cần xử lý → 5 độ phủ VM → 6 dung lượng lưu trữ → 7 policy → 8 phát hiện & khuyến nghị →
9 tiêu chí & nguồn dữ liệu → Phụ lục A job lỗi, Phụ lục B VM chưa backup.
**Excel “Thống kê backup”**: Tổng quan · Theo ngày (biểu đồ) · Tuân thủ lịch · Nguyên nhân lỗi · Client & RPO · Policy ·
Storage · Độ phủ VM · Job (toàn bộ job trong kỳ) — mỗi bảng là Excel Table để lọc / pivot.

**Thu thập dữ liệu** (`backend/app/backup/`): mỗi lần đồng bộ đọc job từ lần trước trừ 48 giờ chồng
lấn (và từ job cũ nhất còn đang chạy) rồi **upsert theo (server, jobId)** — job thấy ACTIVE ở lần này sẽ
được cập nhật kết quả cuối ở lần sau; policy và disk pool lưu thành snapshot theo lần đồng bộ (đủ cho
xu hướng dung lượng). Lần đầu lấy `BACKUP_INITIAL_DAYS` ngày (mặc định 14); job cũ hơn
`BACKUP_RETENTION_DAYS` (183 ngày = 6 tháng; gồm job, lượt đồng bộ, snapshot storage; luôn giữ lượt thành công mới nhất) bị dọn. API được gọi (chỉ GET):
`/netbackup/admin/jobs`, `/netbackup/config/policies` (+ chi tiết từng policy),
`/netbackup/storage/disk-pools`. Thiếu quyền Policy/Storage chỉ làm mất phần tương ứng (ghi cảnh báo),
không làm hỏng cả lần đồng bộ.

API backend: `GET /api/backup/servers`, `POST /api/backup/servers/{key}/sync`, `POST /api/backup/sync-all`,
`GET /api/backup/summary?server=&days=`, `GET /api/backup/jobs`, `GET|PUT /api/backup/thresholds`,
`GET /api/backup/report/pdf`, `GET /api/backup/report/xlsx`, `GET|PUT /api/backup/schedules`,
`POST /api/backup/schedules/import`.

### Sức khoẻ hạ tầng — datastore, snapshot VM, alarm vCenter, sức khoẻ host

Tab Datastore có khối *Bản đồ dung lượng* (treemap, mặc định đóng): diện tích = dung lượng, màu nhạt theo mức, nhãn có ký hiệu mức; cùng danh sách đang lọc, ô < 1 % gộp thành “Khác”, bấm ô để chọn datastore. Có *Xem bảng*; màn ≤ 480 px chỉ hiện bảng.

Menu **Vận hành → Sức khoẻ hạ tầng**. Đọc trong cùng phiên vCenter của mỗi lượt poll (chỉ đọc, PropertyCollector):
`Datastore.summary` / `host`, `VirtualMachine.snapshot` (+ `layoutEx` chỉ cho VM đang có snapshot), `rootFolder.triggeredAlarmState`
(+ tên alarm), `HostSystem.runtime.healthSystemRuntime`. Role **Read-Only** mặc định của vCenter là đủ. Lưu *trạng thái hiện tại*
theo từng vCenter (thay mới mỗi lần đồng bộ; đọc lỗi thì giữ trạng thái cũ, không coi là "hết alarm"); dung lượng datastore còn
được ghi vào chuỗi thời gian (thô 7 ngày → theo giờ 45 ngày → theo ngày 3 năm) để vẽ xu hướng và dự báo; biểu đồ 46 – 90 ngày dùng trung bình ngày nên đỉnh bị làm phẳng.

| Tab | Nội dung | Mức (4 mức chuẩn) |
|---|---|---|
| **Datastore** | Dung lượng, đã dùng (bullet), trống, cấp phát thin, tăng GB / ngày, **đầy sau N ngày** (xu hướng tuyến tính 30 ngày, cần ≥ 3 ngày lịch sử); bấm dòng để xem biểu đồ 30 ngày | ≥ 80% THEO DÕI · ≥ 90% CẢNH BÁO · ≥ 95% VƯỢT NGƯỠNG · đầy ≤ 30 ngày CẢNH BÁO · ≤ 7 ngày VƯỢT NGƯỠNG · thin ≥ 150% THEO DÕI · không truy cập được VƯỢT NGƯỠNG |
| **Snapshot VM** | VM đang có snapshot: số lượng, tuổi snapshot cũ nhất, dung lượng ước tính (file delta / bộ nhớ), tên snapshot; snapshot của phần mềm backup được gắn nhãn | ≥ 24 giờ THEO DÕI · ≥ 3 ngày CẢNH BÁO · ≥ 7 ngày hoặc ≥ 200 GB VƯỢT NGƯỠNG · chuỗi ≥ 3 CẢNH BÁO |
| **Alarm vCenter** | Alarm đỏ / vàng đang kích hoạt (mọi đối tượng), thời điểm, đã xác nhận chưa | Đỏ VƯỢT NGƯỠNG · vàng CẢNH BÁO |
| **Cảm biến host** | Cảm biến phần cứng không xanh (nguồn, quạt, nhiệt độ, bộ nhớ, bộ điều khiển đĩa), trạng thái kết nối, chế độ bảo trì | Đỏ / mất kết nối VƯỢT NGƯỠNG · vàng CẢNH BÁO |

Ngưỡng đổi được bằng biến môi trường (`DS_WATCH_PCT`, `DS_WARN_PCT`, `DS_CRIT_PCT`, `DS_FULL_WARN_DAYS`, `DS_FULL_CRIT_DAYS`,
`DS_OVERPROV_PCT`, `SNAPSHOT_WATCH_HOURS`, `SNAPSHOT_WARN_DAYS`, `SNAPSHOT_CRIT_DAYS`, `SNAPSHOT_CRIT_GB`, `SNAPSHOT_CHAIN_WARN`).
Ngưỡng ghi ngay trên danh sách; dòng datastore khác AN TOÀN ghi lý do. Bảng Snapshot, Cảm biến host và Volume / LUN sắp được theo cột,
màn hẹp thành thẻ. Mỗi tab mở bằng câu kết luận **của riêng tab đó** (mức + tối đa 3 số; tab Storage nêu tên mảng và nguyên nhân); nút *Xử lý N việc* mở Inbox đã lọc theo đúng mục.
Bức tranh chung của cả 5 mục nằm ở **Trang chủ** (lọc theo miền + badge menu), không lặp lại trên từng tab.
Mục cần xử lý vào **Inbox Trang chủ** (alarm đã xác nhận, host đang bảo trì, snapshot mức THEO DÕI thì không). ICO không xoá
snapshot hay xác nhận alarm — thao tác trên vCenter.

### Storage — Pure FlashArray và NetApp ONTAP (tab Storage)

**Vận hành → Sức khoẻ hạ tầng → Storage** gom mảng lưu trữ về cùng chỗ với datastore / VM:

- **Thẻ mảng**: dung lượng vật lý đã dùng / tổng, tỉ lệ giảm dữ liệu, độ trễ đọc · ghi, IOPS, băng thông,
  trạng thái controller / node, linh kiện hỏng (quạt, nguồn, ổ đĩa, nhiệt độ), alert đang mở. Mức của mảng
  lấy mức xấu nhất trong các lý do:
  - dung lượng % theo cùng ngưỡng datastore (Cài đặt → Cảnh báo);
  - độ trễ ≥ 5 ms → CẢNH BÁO, ≥ 20 ms → VƯỢT NGƯỠNG (`STORAGE_LATENCY_WARN_MS` / `_CRIT_MS`);
  - controller không `ready` / `up`, linh kiện hỏng, alert critical → VƯỢT NGƯỠNG;
  - lỗi đồng bộ hoặc dữ liệu cũ hơn 60 phút (`STORAGE_STALE_MINUTES`) → CẢNH BÁO.
- **Bảng Volume / LUN ↔ datastore ↔ VM**: mỗi volume / LUN kèm datastore VMware đang dùng nó và số VM.
  Ghép theo:
  - VMFS: mã NAA của extent (`naa.624a9370` + serial volume Pure; `naa.600a0980` + serial LUN ONTAP dạng hex);
  - NFS: IP data LIF (theo SVM) + đường dẫn export của volume ONTAP; mount bằng tên host thì ghép theo đường
    dẫn khi chỉ có một volume khớp.
  Bảng có thêm độ trễ và IOPS của từng volume do mảng tự đo; LUN NetApp ghi kèm FlexVol chứa nó và mức đầy của FlexVol. *Không khớp datastore nào* nghĩa là ICO
  chưa nối được volume với vCenter nào đã khai, không có nghĩa là volume không ai dùng.
- Tab **Datastore** thêm cột **Storage** (mảng + LUN / volume phía sau từng datastore).
- Mảng ở mức CẢNH BÁO trở lên vào Inbox Trang chủ và cảnh báo Discord (nguồn "Storage" ở Cài đặt → Cảnh báo).
- Đồng bộ chạy cùng chu kỳ vCenter; admin bấm **Đồng bộ storage** để đọc ngay (kết quả ghi cạnh nút). Chuỗi dung lượng / độ trễ / IOPS
  lưu theo tầng thời gian như các chỉ số khác (`GET /api/infra/storage/{mã}/history`).
- Đã kiểm với FlashArray//X20R3, FlashArray//RC20 (dòng Refurbished, Purity REST 2.x giống //C) và NetApp
  AFF A300 (ONTAP 9.6+ REST). Model hiển thị lấy từ API của mảng.

### Đường đi storage: từ VM tới mảng và ngược lại

**Từ mảng xuống VM.** Ở tab **Mảng lưu trữ**, bấm **VM trên mảng này** trên thẻ mảng, hoặc bấm số VM của một volume. Danh sách gồm VM kèm IP, host, datastore, dung lượng
VM dùng ở đó, độ trễ disk và hệ thống; VM chậm mà nơi này có thể là nguyên nhân đứng đầu; VM chậm vì một mảng khác không được đếm vào đây. VM có dữ liệu trên nhiều datastore được tính ở mọi datastore của nó. Danh sách không theo bộ lọc Owner vì
volume dùng chung. Đĩa RDM, vVol và ổ mount thẳng trong hệ điều hành (iSCSI, NFS) không đi qua datastore nên không có ở đây.

**Từ VM lên mảng.** Mở thẻ VM → **Đường đi storage**: mỗi datastore là một đường Host ESXi → Datastore → Volume / LUN, có số đo của từng chặng và đoạn đang chậm.

| Kết luận | Dấu hiệu |
|---|---|
| Hàng đợi ESXi | Thiết bị trả lời dưới 20 ms nhưng lệnh chờ trong host ≥ 2 ms |
| Mảng giới hạn QoS | Thiết bị ≥ 20 ms, ít nhất một nửa do QoS của volume (Pure) |
| Tại mảng | Thiết bị ≥ 20 ms, mảng tự đo ít nhất một nửa số đó |
| Giữa host và mảng | Thiết bị ≥ 20 ms, mảng xử lý nhanh nhưng thời gian truyền chiếm ít nhất một nửa (Pure tự đo) |
| Chưa kết luận | Thiết bị ≥ 20 ms nhưng mảng không có số đo, hai lần đo cách nhau quá 15 phút, hoặc mảng không chậm lúc đọc |
| Datastore không chậm | Thiết bị dưới 20 ms, tính trung bình mọi VM trên host; với NFS là độ trễ của chính VM ở chiều chậm hơn (đọc hoặc ghi) |
| Chưa đủ số đo | Host không trả số đo theo LUN (LUN ít tải) hoặc vCenter không trả độ trễ theo VM trên datastore NFS, vVol |

Kết luận nói **đoạn nào chậm ở lần đo gần nhất**, chưa phải nguyên nhân gốc. Số của ESXi là trung bình 15 phút, số của mảng là lúc đọc. ICO không đọc SAN switch, nên
với NetApp đoạn giữa host và mảng chỉ dừng ở *Chưa kết luận*. Volume có dưới 1 IOPS không hiện độ trễ.

**VM nào tạo tải.** Hộp *VM trên volume* có IOPS, MB/s và phần trăm của từng VM (bấm tên cột để xếp), tổng của các VM đặt cạnh số mảng đếm, và lịch sử 24 giờ / 7 / 30 ngày của volume kèm bảng những lúc chậm nhất với VM đứng đầu lúc đó.

- Phần trăm IOPS và phần trăm MB/s là hai số riêng, tính trên tổng của các VM **đo được**, luôn kèm “đo được N / M VM đang bật”. Số đo cũ hơn 15 phút so với VM khác trên cùng volume được tính là chưa đo.
- ICO chỉ nêu tên VM đứng đầu khi đo được từ 80 % số VM đang bật, volume có từ 2 VM bật, tổng tải từ 500 IOPS hoặc 50 MB/s, VM đó chiếm từ 30 % và datastore nằm trên một extent. Việc nên làm (thẻ VM, sơ đồ, *Vì sao VM chậm*) chỉ nêu
  tên VM khi thêm hai điều kiện: đoạn chậm là mảng hoặc QoS, và các VM cộng lại từ 2/3 IOPS mảng đếm. Đây là VM nên xem trước, chưa phải kết luận nguyên nhân. Volume có bản ở hai mảng (ActiveCluster): so với tổng IOPS của cả hai bản.
- Lịch sử volume chỉ ghi cho volume có datastore (và FlexVol chứa LUN đó), bắt đầu từ lúc cài bản này; VM đứng đầu giữ theo thời hạn *Số đo gộp theo giờ* (mặc định 45 ngày), ghi nhiều nhất mỗi 15 phút và chỉ khi đọc được từ 80 % số VM đang bật của datastore. Khung 30 ngày dùng trung bình giờ. Đổi tên volume trên mảng không làm đứt lịch sử.
- Cần vCenter trả counter `datastore.*` theo VM (mức thống kê thời gian thực mặc định, quyền Read-Only). Proxmox và Nutanix chưa có số này nên cột để trống.

**Sơ đồ** (Sức khoẻ hạ tầng → **Đường đi storage**) đặt mọi VM có disk chậm (từ 20 ms) trên cùng một hình: Hệ thống → VM và host → Datastore → Volume / LUN → Mảng, giữa hai ô là số đo của đoạn đó.

- Đoạn đang chậm là nét đậm có dấu ▲ và tên đoạn; nét đứt là chưa đo hoặc chưa kết luận. Nhiều VM chung một datastore, volume hoặc mảng thì ô đó chỉ vẽ một lần, nơi có nhiều VM chậm nhất đứng đầu.
- Bộ lọc theo đoạn chậm và theo mảng. Bấm tên VM để xem **Căn cứ · Ảnh hưởng · Việc nên làm** (cùng nội dung với *Vì sao VM chậm* trên thẻ VM). Màn hình hẹp hiện từng đường đi theo chiều dọc.
- Lối vào khác: thẻ VM → *Đường đi storage* → **Xem sơ đồ**; *VM trên mảng này* → **Xem sơ đồ đường đi**; hộp chi tiết hệ thống → *Máy chủ, host, datastore*. Mở theo VM hoặc hệ thống thì hiện cả datastore không chậm.
- Trang theo bộ lọc vCenter và Owner; mở theo một mảng hoặc một VM thì không theo bộ lọc Owner vì mảng dùng chung. Vẽ tối đa 40 VM chậm nhất, số trên bộ lọc tính cả phần còn lại. Số đo cũ hơn 6 giờ có báo trên trang. Không có quyền Hệ thống & Owner thì không có cột Hệ thống.

### Đường từ host tới LUN

ICO đọc từ vCenter (chỉ thuộc tính `config.storageDevice.multipathInfo` và `scsiLun`, không cần thêm quyền) số đường của từng host ESXi tới từng LUN, và host nào dùng được từng datastore.

- **Nhịp đọc theo từng host:** 6 giờ một lần khi bình thường, 1 giờ một lần khi host có đường chết hoặc lần đọc trước không được trả lời. Vấn đề chỉ được tính khi hai lần đọc cách nhau từ 30 phút đều thấy. LUN xấu đi (ví dụ từ 2/4 xuống 1/4) được xác nhận lại từ đầu. Số đọc quá 24 giờ không còn được dùng.
- **LUN được tính:** đĩa đi qua FC, iSCSI hoặc NVMe qua mạng. Đĩa trong máy (kể cả sau card RAID) không tính.
- **Nơi hiện:** thẻ host (khối *Đường tới LUN*), thẻ VM và sơ đồ *Đường đi storage* (số đường của host tới LUN đang xét), mục Inbox của alarm vCenter về storage (thêm từng LUN lỗi của host). Đường còn lại không đổi kết luận đoạn nào chậm, chỉ là bằng chứng.
- **Hai quy tắc đối soát tắt sẵn:** **X09** (host không dùng được datastore của cluster) và **X10** (LUN mất đường hoặc còn một đường). Xem số thật rồi bật ở Cài đặt → Đối soát & mô phỏng → Quy tắc đối soát. Host mất kết nối, đang bảo trì hoặc chưa đọc được giữ nguyên phát hiện cũ.

| Loại (X10) | Nghĩa |
|---|---|
| Mất đường | LUN có datastore, có đường chết và còn tối đa một đường sống (mức CẢNH BÁO, vào Inbox theo từng host) |
| Mất một phần đường | Có đường chết nhưng còn từ hai đường sống, hoặc LUN không có datastore còn đường sống |
| Chỉ một đường | Datastore dùng chung mà host chỉ có một đường (không tính LUN boot riêng của host) |
| Không còn datastore | Mọi đường chết và không datastore nào trên LUN: đã gỡ khỏi mảng mà chưa detach, hoặc là RDM |

Giới hạn: host khởi động lại thì đường chết biến khỏi danh sách nên số đường mất không còn thấy (4 còn 2 không báo); chưa kiểm với NVMe-oF; cluster hai host thiếu mount không kết luận được.

### Cấu hình mạng host bị lệch

Ba quy tắc đối soát so mạng ảo của các host ESXi trong cùng một cluster, bằng dữ liệu ICO đã đọc sẵn từ vCenter (thêm MTU của vmkernel trong thuộc tính `config.network.vnic`; không thêm lời gọi hay quyền). Cả ba **tắt sẵn**: xem số thật rồi bật ở Cài đặt → Đối soát & mô phỏng → Quy tắc đối soát.

| Quy tắc | Báo khi | Mức |
|---|---|---|
| **X12** Host thiếu port group hoặc khác VLAN | VM đang bật của cluster dùng một port group mà host không có (hoặc host không nối vào dvSwitch đó); hoặc port group standard cùng tên mang VLAN khác phần lớn host | THEO DÕI |
| **X13** Host còn một uplink cho VM | Switch có VM đang bật của cluster dùng còn tối đa một card có link | CẢNH BÁO nếu ICO đã thấy card có link rồi mất ở hai lần đọc cách nhau từ 30 phút (vào Inbox theo từng host); THEO DÕI nếu switch chỉ gắn một card hoặc card kia chưa từng có link |
| **X14** MTU của vmkernel lệch trong cluster | Vmkernel cùng dịch vụ (Management, vMotion, vSAN, Provisioning, Fault Tolerance) có MTU khác phần lớn host | THEO DÕI |

- Bằng chứng ghi host, port group và VM đang bật dùng (kèm IP). Card đã rút và VM tắt không tính.
- Thiếu port group chỉ báo khi từ hai host có và không quá 1/3 số host thiếu: thiếu nhiều hơn thường là chủ ý. Vì vậy cluster hai host không báo thiếu port group.
- Host mất kết nối, đang bảo trì hoặc dữ liệu mạng quá 24 giờ giữ nguyên phát hiện cũ. Host bảo trì vẫn được tính khi so với phần lớn cluster.
- Hai bên bằng nhau: VLAN lấy theo bên nhiều VM đang bật dùng hơn, MTU lấy số lớn hơn làm chuẩn (VLAN bằng nhau cả số VM thì ICO chọn một bên). Kiểm bên nào đúng trước khi sửa.

- Mức CẢNH BÁO của X13 chỉ có với link mất sau khi nâng cấp lên bản này; link đã mất từ trước hiện ở mức THEO DÕI. Link chập chờn, mỗi lần mất dưới 30 phút, không được báo.
- Không host nào xét được (không đọc được mạng) thì quy tắc hiện là tạm dừng.
- Chỉ bật ba quy tắc khi mọi pod đã lên bản mới.

Giới hạn: không kết luận gì về switch vật lý; không thấy VLAN đặt riêng ở từng cổng dvSwitch và thứ tự uplink của port group distributed; vmkernel không gắn dịch vụ (iSCSI, NFS) không được so MTU.

### IPAM — nguồn GestióIP

ICO đọc danh sách IP khai báo từ **GestióIP 3.5** (module API thương mại của GestióIP) để đối chiếu với IP thực tế mà vCenter,
OME, storage và backup báo (Hồ sơ thiết bị / Đối soát — `docs/design/ico-correlation.md`).

- **Khai báo** ở Cài đặt → Nguồn dữ liệu → **+ GestióIP**:
  - địa chỉ, cổng, tài khoản GestióIP (chỉ cần quyền đọc client) và mật khẩu (lưu mã hoá);
  - giao thức: mặc định HTTPS; máy chủ GestióIP chưa bật TLS thì chọn HTTP (cổng 80) — chọn HTTPS trên cổng 80 báo `WRONG_VERSION_NUMBER`. Qua HTTP, tài khoản và mật khẩu đi dạng rõ trong mạng nội bộ;
  - **Client GestióIP** (mặc định `DEFAULT`);
  - **Đường dẫn API** (mặc định `/gestioip/api/api.cgi`);
  - tuỳ chọn tên **cột tuỳ chỉnh chứa serial** (vd `SN`) và **chứa MAC** — để so với service tag / MAC thực tế.
- **Kiểm tra kết nối** đọc phiên bản API và một trang host. Báo **404** nghĩa là máy chủ trả lời nhưng không có `api.cgi` ở đường dẫn đã khai: mở `<giao thức>://<máy>:<cổng><đường dẫn>?request_type=version` trên trình duyệt; GestióIP cài ở gốc web thì đường dẫn thường là `/api/api.cgi`; chưa có thư mục `api` thì cần cài / bật module API (GestióIP 3.5 trở lên).
- **Đọc gì** (mỗi vòng poll):
  - mọi network (CIDR, site, category, VLAN);
  - mọi IP (hostname, mô tả, site, category, trạng thái alive, cột tuỳ chỉnh);
  - danh sách VLAN.
- **Chỉ đọc**: GestióIP nhận cả lệnh ghi qua GET, nên ICO chặn theo loại yêu cầu. Chỉ các loại đọc (`version`, `listHosts`,
  `listNetworks`, `listVlans`, `readHost`, `readNetwork`, `usedNetworkAddresses`, `readVlan`, `listClients`) được gửi. Mọi loại
  tạo / sửa / xoá / cấp IP / discovery bị chặn trước khi gửi.
- Trạng thái kết nối nằm ở nhóm **IPAM** trên thanh trên.
- Xoá nguồn chỉ ngắt kết nối; dữ liệu còn lại ở *Dữ liệu mồ côi* (họ *IPAM (GestióIP)*).
- **DEMO** sinh IP khớp VM và iDRAC demo. Có vài chênh lệch cố ý (IP chưa khai, tên khác, SN sai, IP đã thanh lý) để thử đối soát.

### Trạng thái kết nối của mọi nguồn dữ liệu

Mỗi nguồn đang bật (vCenter / Proxmox VE / Nutanix, NetBackup, Pure / NetApp, Dell OME) có trạng thái theo **lần đồng bộ thật
gần nhất**, không chỉ theo nút *Kiểm tra kết nối*:

| Trạng thái | Nghĩa |
|---|---|
| Kết nối tốt | Lần đồng bộ gần nhất thành công, dữ liệu còn mới |
| Lỗi kết nối | Lần đồng bộ gần nhất lỗi — kèm thông báo lỗi (không chứa mật khẩu / token) |
| Dữ liệu cũ | Không đồng bộ được quá 3 lần chu kỳ poll (tối thiểu 3 giờ) |
| Chưa đồng bộ | Nguồn mới thêm, chưa đọc lần nào |

- **Thanh trên**: mỗi nhóm nguồn một chip (*Ảo hoá 4/4*, *Backup 1/1*, *Storage 2/3*, *Dell OME 1/1* — số nguồn kết nối tốt /
  tổng, chấm màu theo nguồn xấu nhất). Bấm chip để xem từng nguồn, thời điểm đồng bộ và lỗi. Trên điện thoại chỉ còn một chip tổng.
- **Đồng bộ ngay** (admin) đọc **mọi nguồn**, không chỉ vCenter, và báo nguồn nào lỗi. Đọc xong thì dựng lại sổ CI, đối soát và gán owner
  chạy nền (vd agent HSOC mới ghép với VM ngay, không chờ vòng poll); cảnh báo cập nhật ở vòng poll kế tiếp.
- **Cài đặt → Nguồn dữ liệu**:
  - cột *Trạng thái kết nối* hiện trạng thái trên, thời điểm đồng bộ, lỗi, và kết quả *Kiểm tra kết nối* bấm tay nếu có;
  - nút đồng bộ riêng từng nguồn;
  - nguồn vừa thêm được đọc ngay sau khi lưu, không phải chờ vòng poll.
- Trang **Phần cứng** nói rõ nguồn OME nào chưa đồng bộ hoặc đang lỗi (kèm thông báo lỗi), thay vì chỉ hiện 0 máy.

### Đối soát dữ liệu — serial, IP, tài sản (đợt E, Kiểm kê → Đối soát dữ liệu / Tra IP)

Thiết kế: `docs/design/ico-correlation.md` (nghiệp vụ) và `docs/design/ico-correlation-impl.md` (triển khai E1–E7).

- **Thu thêm khoá (chỉ đọc, cùng phiên đang có)**: mọi card mạng của VM (`guest.net`: MAC + mọi IP, bỏ link-local), vmkernel của host
  (`config.network.vnic` + vai trò management / vMotion / vSAN), mọi NIC VM Nutanix, serial controller Pure (`/hardware`) / node
  NetApp, ngày giao hàng Dell (`SystemShipDate`). Serial rác (`To Be Filled By O.E.M.`, `Default string`, toàn số 0…) không bao giờ
  dùng để ghép: trước đây nhiều máy whitebox báo cùng giá trị này bị gom thành một máy chủ vật lý.
- **Mỗi vòng poll, ở pod leader, ngay sau dựng sổ CI** (bước `xcheck` trong `job_runs`):
  - *chỉ mục serial*: serial này xuất hiện ở đâu (vCenter, OME, ổ đĩa / PSU / RAM, controller storage, sổ thiết bị DC, Opex, IPAM);
  - *lịch sử IP*: IP nào thuộc máy nào, từ khi nào đến khi nào (13 tháng). Nguồn đang lỗi không làm đứt lịch sử của nó; IP mất
    quá 2 chu kỳ poll mới coi là thôi giữ;
  - *bộ quy tắc*: sinh phát hiện có **mã đối soát** ổn định (vd `I01-3F2A1`), mở / hết / mở lại cùng mã.
- **Quy tắc** (bật / tắt, ngưỡng ngày ở Cài đặt → Đối soát & mô phỏng → *Quy tắc đối soát*):
  - theo serial — S01 thiết bị đang chạy chưa có trong sổ, S02 tài sản không thấy chạy > 30 ngày, S03 đã thanh lý nhưng vẫn chạy
    (VƯỢT NGƯỠNG), S04 lệch model, S05 một serial nhiều máy, S06 Opex trả bảo hành cho máy không tồn tại, S07 Opex ghi sai host,
    S08 serial rác, S09 ngày đưa vào dùng lệch ngày giao hàng > 90 ngày, S10–S13 bốn ca bảo hành Dell ↔ Opex (giữ mã `WNOP` /
    `WOPE` / `WDLE` / `WCRT`), S14 ổ dự báo hỏng còn bảo hành (mở case RMA), S15 linh kiện chuyển máy,
    S16 serial thiết bị mạng khác sổ (Zabbix);
  - theo IP — I01 xung đột IP, I02 IP quản lý trùng IP khách, I03 IP vừa đổi chủ, I04 client backup theo IP trỏ máy khác,
    I05 VM bật không báo IP, I07 client backup khớp nhiều VM, I08–I12 so với GestióIP (chưa khai, khai mà không ai dùng, sai tên,
    sai serial / MAC, ngoài mọi network);
  - theo chuỗi liên kết — X01 máy hỏng chạy hệ thống mức 1–2, X02 hệ thống quan trọng dồn từ 2 VM và ≥ 50 % vào một máy, X03 máy không thuộc
    owner nào; P01–P05 bảo vệ endpoint (mục Sophos dưới đây).
  - Quy tắc chỉ chạy khi nguồn nó cần đang *Kết nối tốt*; nguồn lỗi thì phát hiện cũ giữ nguyên, không tự “hết”.
- **Bỏ qua / Đã xử lý**: admin hoặc owner admin (quy tắc Opex S06, S07, S10–S13: thêm vai trò Chi phí từ editor). Bỏ qua cần lý do,
  mặc định 90 ngày rồi tự mở lại; *Đã xử lý* đóng tay, vòng sau vẫn thấy thì mở lại cùng mã. Có `audit_log`.
- **Hiển thị**:
  - Inbox nguồn *Đối soát dữ liệu* (gom theo quy tắc; S14 / X01 / P01 / P02 một mục mỗi máy, gắn CI nên vào kho sự kiện và
    được gom với cảnh báo phần cứng cùng máy); Discord mặc định tắt;
  - thẻ máy chủ vật lý: khối *Đối soát*, *Định danh & khoá* (nguồn nào báo, lần thấy cuối, khoá mạnh / yếu), *Mạng / IP* (hiện tại
    + 13 tháng), *Linh kiện*; Ctrl + K tìm theo IP và serial linh kiện;
  - Kiểm kê → **Đối soát dữ liệu**: ma trận thiết bị × nguồn (● có · — không · ≠ lệch model), KPI *đủ dữ liệu 3 nguồn* (đang chạy + sổ
    thiết bị + bảo hành), tab phát hiện; **Tra IP**: một IP (kèm *tại thời điểm*) hoặc một dải ≤ /22;
  - timeline thẻ đối tượng có thêm *Nhận IP / Thôi giữ IP*.
  - Câu kết luận nêu phát hiện nặng nhất và nguyên nhân. Mọi mã quy tắc / mã phát hiện đều bấm được. *Bỏ qua…* cần lý do ít
    nhất 5 ký tự; ghi xong có nút *Mở lại*. Tra IP: phần *Đã gán trước đây* chỉ gồm lần gán đã đóng; IP không ai giữ thì có nút
    tra cả dải /24.
- **Bí danh serial** (`/api/correlation/aliases`, admin): khi một thiết bị mang hai số ở hai nguồn (Nutanix block ↔ node, lỗi gõ
  Excel đã xác nhận). Áp dụng ở vòng đồng bộ tới.

### Tra IP — nhìn 360 độ quanh máy giữ IP (Kiểm kê → Tra IP, `#/assets/ip`)

- **Tra**: gõ một IP, chọn thêm *Tại thời điểm* nếu cần xem ai giữ lúc đó. Câu đầu trả lời máy nào đang giữ, nguồn nào báo, IP thuộc dải và
  VLAN nào theo IPAM, và các phát hiện đối soát đang mở của IP. Nhiều máy cùng giữ thì có nút chọn máy. Gõ một dải (≤ /22) ra bảng, bấm một
  IP để xem máy đó. Gõ `VLAN 120` ra mọi port group mang VLAN đó (kể cả trunk cho đi qua), VM / vmkernel bên trong và dải mạng IPAM khai.
- **Mạng ảo của vCenter** (đọc mỗi lần đồng bộ): port group, VLAN và switch ảo của từng card mạng, gồm VM tắt hoặc chưa có IP; switch ảo của host
  (standard / distributed, MTU), card vật lý, tốc độ, và cổng switch vật lý nếu switch bật CDP hoặc LLDP (không đọc lại được quá 24 giờ thì bỏ trống). VLAN trên vCenter khác VLAN IPAM ghi thì có nhãn
  *cần đối chiếu*. Cột *Cho phép* nêu port group đang mở nghe lén, giả MAC, đổi MAC.
  Chỉ cần quyền Read-Only; muốn thấy distributed switch thì quyền phải đặt ở gốc vCenter và có *Propagate*. Đọc phần này lỗi thì ICO giữ số lần trước.
- **Sơ đồ quan hệ**: máy đang xem ở gốc, mỗi nhánh một loại: *Trách nhiệm* (hệ thống → owner), *VM*, *Cluster*, *Phần cứng* (host → máy chủ
  vật lý → thiết bị DC), *Storage* (datastore → volume → mảng), *Backup*, *Mạng* (IP → port group · VLAN → dải mạng). Mức trên ô là sự kiện nặng nhất đang mở.
  Ô nét đứt = chưa có dữ liệu, chưa ghép được hoặc ghép theo tên (cần kiểm lại).
- **Đi sâu**: bấm một ô để xem 360 độ quanh đối tượng đó, từ VM sang host, máy chủ, datastore, volume, mảng rồi sang VM khác. Dòng đường dẫn
  phía trên và nút Back của trình duyệt đưa về bước trước; địa chỉ trang gửi được cho người khác.
- **Bên dưới**: việc cần xử lý, owner và hệ thống, thông tin máy, bảng card mạng / IP, ai đang giữ và đã giữ IP trong 13 tháng.
- **Sửa owner khi gán tay sai** (tài khoản có mức Thao tác ở Hệ thống & Owner, hoặc owner admin):
  - VM nằm nhầm hệ thống: *Đổi hệ thống*. Lần gán này là gán tay nên quy tắc tự động không đè lại;
  - đúng hệ thống nhưng sai người: *Sửa owner*, áp dụng cho **mọi VM của hệ thống** đó và quyền xem ở cổng Owner;
  - cả hai hoàn tác được ngay sau khi lưu; `audit_log` ghi người đổi, hệ thống / owner cũ và mới.
  Host, máy chủ, storage không gán owner trực tiếp: trang hiện owner của các VM chạy trên đó.
- **Giới hạn**: chỉ ghép dữ liệu các nguồn đã khai. IP do nguồn mà vai trò không được xem báo thì trang nói rõ có máy đang giữ. VLAN đặt riêng trên từng cổng distributed switch, mạng NSX và switch SAN chưa đọc. Mỗi
  nhánh hiện tối đa 200 mục nặng nhất, tổng vẫn đếm đủ.
- API: `GET /api/correlation/ip/{ip}`, `GET /api/correlation/vlan/{vlan}`, `GET /api/ci/{id}/around` (`cmdb/around.py`; loại đối tượng tài khoản không được xem thì không trả).

### Hồ sơ hệ thống, cửa sổ bảo trì, SLA, thu hồi tài nguyên, KPI 12 tháng

KPI 12 tháng: mỗi chỉ số một ô có số hiện tại, đường 12 tháng, thấp nhất và cao nhất (trục tự co theo ô); *Xem bảng* có số từng tháng. Mới có một tháng số ghi thì chỉ hiện bảng số hiện tại.

- **Hồ sơ hệ thống** (`owners/profile.py`, `GET /api/systems/{id}/profile`): một chỗ gom mọi thứ về một hệ thống — VM + IP, nơi chạy
  (host → máy chủ vật lý, datastore), trạng thái theo mảng từ các sự kiện đang mở trên VM và hạ tầng bên dưới (capacity, backup, phần
  cứng, lệch cấu hình, đối soát, Sophos…), VM đang bật chưa có backup, sự cố mở, phát hiện đối soát, SLA tháng này. Hiện trong hộp thoại
  hệ thống, ở cổng Owner khi chọn một hệ thống (`/api/owner/systems/{id}/profile`, chỉ hệ thống của mình) và trong công cụ `he_thong`
  của Hỏi ICO. Sự cố trên hạ tầng dùng chung hiện tên và mức theo sự kiện của chính hệ thống hoặc của phần dùng chung, không nêu tên VM
  của hệ thống khác.
  - **Điểm hỏng đơn** (`owners/spof.py`): gom kết quả các luật đã có về những chỗ chỉ cần hỏng một thứ là hệ thống dừng hoặc không tự phục hồi: chỉ có
    một VM (X05), mọi VM dồn một máy chủ (X02) hoặc một datastore (X04), datastore chỉ một host thấy, HA của cluster đang tắt (Lệch cấu hình), VM bị
    tắt HA (X11), luật tách VM đang bị vi phạm (X08, chỉ khi hai VM của chính hệ thống chung một host), host còn tối đa một đường tới LUN (X10), host
    không dùng được datastore (X09). Bấm mã để mở luật gốc; nơi này không tạo cảnh báo và không đổi mức của hệ thống.
  - *Chưa kiểm được* nêu rõ lý do: quy tắc đang tắt (X09, X10 tắt sẵn) hoặc vừa bật mà chưa chạy lượt nào, host mất kết
    nối hoặc đang bảo trì, chưa có dữ liệu trong 24 giờ, hoặc nền tảng không phải VMware. X02, X05, X11 chỉ xét hệ thống mức 1–2 nên ghi *Không áp dụng* ở mức 3–4. Mục nằm ở đây **không** có nghĩa là an toàn. Mục đã bỏ qua hoặc có ngoại lệ nằm riêng ở *Đã chấp nhận*, kèm lý do và hạn.
**Khai một cửa sổ bảo trì**: (1) đặt tên, chọn phạm vi và đối tượng; (2) chọn giờ bắt đầu, kết thúc (lặp lại nếu cần) rồi *Lưu* — cửa sổ lẻ có *Hoàn tác*;
(3) xem dòng đang chạy / sắp tới ở đầu bảng; việc tương tự lần sau bấm *Nhân bản*.
**Xem SLA tháng**: (1) chọn tháng (giữ trên địa chỉ trang); (2) đọc kết luận và các dòng đầu bảng (thấp nhất so mục tiêu đứng trước); (3) *Xuất danh sách* để gửi. Tháng trước lần đầu ICO ghi nhận sự kiện hiện “Chưa tính SLA”, không phải 100 %; tháng có dữ liệu một phần kèm ghi chú ngày bắt đầu (trang, PDF, Excel).

- **Cửa sổ bảo trì** (Sự cố & thay đổi → Cửa sổ bảo trì; khai / xoá: admin hoặc quản trị Hệ thống & Owner): phạm vi toàn bộ, một hệ
  thống (VM + hạ tầng bên dưới) hoặc một đối tượng (host / máy chủ / datastore và những gì chạy trên nó; mảng / volume thì phủ volume và
  datastore bên dưới, không phủ VM nên cảnh báo backup, CPU của VM vẫn gửi, và không trừ vào SLA của hệ thống), tối đa 14 ngày. Trong cửa sổ,
  cảnh báo của đối tượng trong phạm vi được giữ nguyên — không gửi cảnh báo mới, không báo “Đã hết” giả; sự cố vẫn ghi lại.
  - **Đối tượng** chọn bằng ô tìm: gõ tên hoặc IP rồi chọn một dòng gợi ý (IP chỉ có ở VM và máy chủ vật lý).
  - **Sửa / xoá**: cửa sổ lẻ, không thuộc kế hoạch nâng cấp và chưa kết thúc quá 31 ngày sửa được. Xoá luôn hỏi lại; cửa sổ chưa bắt đầu xoá xong có *Hoàn tác*.
    Khai cho *Toàn bộ hạ tầng* hoặc bắt đầu trong quá khứ thì hỏi lại, nêu các tháng SLA bị tính lại.
  - **Lặp lại** (ND): chọn *Hàng tuần* hoặc *Hàng tháng* và *Đến ngày* (gồm cả ngày đó); ICO tạo sẵn từng lần, mỗi lần tối đa 24 giờ, lần cuối
    trong 364 ngày tới, lần đầu không ở quá khứ. Hàng tháng giữ đúng ngày theo lịch Việt Nam; ngày 31 rơi vào tháng ngắn thì lấy ngày cuối tháng.
    Trước khi tạo có hộp xác nhận số lần, lần đầu và lần cuối. Lặp lại cho *Toàn bộ hạ tầng* chỉ admin được làm, vì mỗi lần tắt mọi cảnh báo.
  - Bảng gom cả chuỗi thành một dòng, mở ra xem và xoá từng lần. *Xoá các lần sắp tới* giữ lần đang diễn ra và đã qua, nên SLA đã tính không đổi.
    Chuỗi không sửa được: xoá các lần sắp tới rồi tạo lại.
- **SLA hệ thống** (Sự cố & thay đổi → SLA hệ thống, theo bộ lọc Owner): độ khả dụng mỗi tháng = 1 − thời gian gián đoạn / thời gian
  tháng. Gián đoạn = các sự cố VƯỢT NGƯỠNG trên VM của hệ thống hoặc host / máy chủ / datastore bên dưới (gộp chồng thời gian), trừ cửa
  sổ bảo trì. Cột *Gián đoạn / cho phép* vẽ phút gián đoạn so với phút cho phép = độ dài tháng (tháng này tính đến hiện tại) × (100 % − mục tiêu).
  Mục tiêu theo mức quan trọng: mức 1 99,9 %, mức 2 99,5 %, mức 3 99 %, mức 4 98 %.
- **Dọn rác hệ thống** (Hệ thống & Owner → Dọn rác hệ thống, trước 14/12/2026 tên *Thu hồi tài nguyên*; Excel ở Trung tâm báo cáo): VM tắt lâu và VM không dùng (toàn bộ chi phí
  VM), **vCPU thừa** (từ 24/12/2026, theo CPU đo 30 ngày: vCPU sau = max(⌈vCPU ÷ 2⌉, ⌈vCPU × mức bận ÷ 70 %⌉, ⌈vCPU × đỉnh⌉), làm
  tròn lên số chẵn; mức bận = p90 qua các ngày của khung 30 phút bận nhất mỗi ngày, đỉnh = khung bận nhất cả 30 ngày; chỉ khi VM bật, từ
  4 vCPU, giảm ≥ 2 vCPU và có ≥ 14 ngày đo đủ 40 / 48 khung 30 phút, nên chu kỳ đồng bộ vCenter phải ≤ 60 phút. Trong 14 ngày đầu sau khi
  nâng cấp chưa có đề xuất vCPU và KPI *Tiền có thể thu hồi* giảm tạm thời; trang ghi số VM đang tích luỹ và số VM chưa có số đo. Đổi vCPU
  thì đếm lại từ đầu. Khung VM tắt tính là đã đo và bằng 0 nên VM tắt mỗi đêm vẫn được xét; ngày VM không chạy lần nào thì bỏ qua. Proxmox, Nutanix và dữ liệu nhập file không có số đo này nên không có đề xuất vCPU. VM đang bị giữ lại thì chưa xét, xem
  *Chưa xét giảm vCPU* bên dưới), **RAM thừa** (từ 14/12/2026, theo Zabbix: RAM sau =
  max(4 GB, ⌈RAM × đỉnh 30 ngày ÷ 80 %⌉, RAM ÷ 2); chỉ khi VM bật, ghép Zabbix tin cậy cao với đúng một host, `vm.memory.size[total]` lệch
  RAM vCenter ≤ 10 %, trend phủ ≥ 28 ngày, giảm ≥ 2 GB; % RAM của Zabbix không tính cache nên ứng dụng sống nhờ cache (CSDL, Elasticsearch)
  cần owner xác nhận; giảm RAM phải tắt VM; số đo cũ hơn 24 giờ hoặc trend cũ hơn 2 chu kỳ thì không đề xuất; hai VM trùng tên trong
  cùng vCenter có thể ghép nhầm số đo (cổng lệch RAM ≤ 10 % chặn phần lớn); KPI *Tiết kiệm thu hồi* nhảy bậc từ ngày này), snapshot cũ hơn 7 ngày (dung lượng × đơn giá disk) — tiền tiết kiệm
  mỗi tháng theo đơn giá showback, gom theo hệ thống và owner để xác nhận ở kỳ rà soát. **Datastore không còn VM** (từ 14/12/2026): datastore
  VMware VMFS / NFS / NFS41 dùng chung (≥ 2 host), truy cập được, không bảo trì, 0 VM (template và vCLS tính là VM) trên **mọi** vCenter
  thấy cùng LUN (NAA) hoặc cùng export NFS (đường dẫn) — một dòng mỗi LUN; storage Proxmox / Nutanix, vSAN, vVol không xét. Chỉ là ứng viên:
  đích vSphere Replication, content library, kho ISO cũng không có VM đăng ký, nên kiểm trước khi gỡ. Không gắn tiền (chỉ trả LUN về mảng
  mới tiết kiệm), không vào KPI *Tiết kiệm thu hồi*, không vào bảng theo hệ thống, ẩn khi bật bộ lọc Owner. VM bị `orphaned` / `inaccessible`
  có thể không còn trong danh sách datastore của vCenter → datastore của nó hiện 0 VM (chưa kiểm trên vCenter thật).
  **License vSphere chưa dùng** (từ 14/12/2026, khi bật tính năng License): key đã đọc từ vCenter, đã dùng = 0, không host gán, không phải dùng thử (key đã hết hạn còn nằm trong vCenter cũng vào đây) —
  một dòng mỗi key (gộp Linked Mode), ghi đơn vị, tổng và hạn. Chỉ là ứng viên: key dự phòng hoặc mua trước cho đợt mở rộng cũng có thể chưa dùng.
  Không gắn tiền, không vào KPI và bảng theo hệ thống, ẩn khi bật bộ lọc Owner.
  Năm chưa có đơn giá showback: trang nêu số đề xuất theo loại, ô tiền ghi “—” (không ghi 0 đ), kèm đường dẫn tới chỗ nhập đơn giá.
- **File mồ côi trên datastore** (từ 14/12/2026, mặc định tắt, bật theo từng vCenter): ba loại ứng viên — *VMDK mồ côi* (đĩa không VM nào dùng),
  *Delta snapshot sót* (`-000001.vmdk` không còn trong chuỗi snapshot) và *Thư mục VM chưa đăng ký* (có `.vmx` không thuộc VM nào). Chỉ liệt kê,
  ICO không xoá / di chuyển / unregister; không gắn tiền, không vào KPI, không vào bảng theo hệ thống, ẩn khi bật bộ lọc Owner. Cỡ là **tối đa**
  (tổng dung lượng cấp phát của file, đĩa thin có thể dùng thật ít hơn). Một file chỉ hiện sau **2 lượt quét liên tiếp** và biến mất nếu datastore
  không được quét lại trong 1,5 chu kỳ hoặc ICO không kiểm lại được tập file đang dùng trong 24 giờ (VM mất kết nối, vCenter không đọc được). Khối *Quét datastore* trên trang cho biết mỗi vCenter đã quét / lỗi / bỏ qua / thiếu quyền bao nhiêu datastore.
  - Cấp quyền: trong vCenter, dùng role `ICO-ReadOnly` (nhân bản *Read-Only*, thêm `Datastore.Browse` và `StorageProfile.View` — xem *Tạo tài khoản read-only trên vCenter*), gán cho `infra.mon`
    thay Read-Only, **ở gốc vCenter, có lan xuống** — thiếu quyền đọc một thư mục VM thì datastore chứa VM đó bị bỏ lượt quét.
    `Datastore.Browse` cũng cho tải file qua HTTP; ICO không dùng đường này. Trang *Quyền quản trị vCenter* không báo V01 cho role này khi vCenter đã bật quét. Thiếu quyền thì datastore ghi trạng thái
    *thiếu quyền*, không ảnh hưởng phần còn lại. Cột *Ghi chú* nêu đúng quyền, đối tượng và datastore mà vCenter từ chối.
    Đã gán role mà vẫn bị từ chối: xem tab *Permissions* của chính datastore đó — quyền gán cho `infra.mon` ở cấp thấp hơn (vCenter, datacenter, folder, datastore)
    đè lên Global Permission; role *Read-only* cũ còn sót lại ở đó thì đổi sang `ICO-ReadOnly`.
  - Bật: ô chọn ở form nguồn vCenter (Cài đặt → Nguồn dữ liệu) hoặc `VCENTER_i_DATASTORE_SCAN=true`.
  - Lịch: job `dsscan` chạy ở pod leader, bước cuối mỗi vòng; mỗi vòng tối đa **1 datastore mỗi vCenter** (datastore quét lâu nhất trước), mỗi datastore
    tối đa một lần mỗi `DSSCAN_HOURS` (mặc định 168 giờ), cả vòng không quá `DSSCAN_BUDGET_SECONDS` (900 giây). Một Task quá `DSSCAN_TASK_TIMEOUT`
    (300 giây) thì bỏ, vCenter đó nghỉ 24 giờ; thiếu quyền cũng nghỉ 24 giờ; datastore lỗi được thử lại sau 24 giờ.
  - **Quét ngay** (admin, đầu khối *Quét datastore*): chạy một lượt như lịch — 1 datastore đến hạn mỗi vCenter — không chờ vòng đọc. Dùng sau khi cấp
    quyền `Datastore.Browse` cho tài khoản ICO: không phải chờ hết 24 giờ, datastore từng thiếu quyền được quét trước. Bấm tiếp để quét
    datastore kế tiếp. Các khoảng chờ khác giữ nguyên (đã quét: `DSSCAN_HOURS`; lỗi / quá giờ: 24 giờ), nên bấm nhiều lần không làm file hiện sớm hơn 2 lượt
    quét cách nhau một chu kỳ. Chạy nền ở pod nhận yêu cầu; pod dừng giữa chừng thì datastore đó được thử lại sau 24 giờ.
  - Thư mục bỏ qua: `.sdd.sf`, `.vSphere-HA`, `.dvsData`, `.naa.*`, `.locker`, `.iorm.sf`, `vmkdump`, `contentlib-*`, `fcd`, `catalog`, `kubevols`, `hbr*`,
    `vCLS*`, `scratch`, `.snapshot`; thư mục **không** thuộc VM đang bật mà có file sửa < 7 ngày, có `.vswp` hoặc khoá `.lck` coi là đang dùng (đếm ở cột *Thư mục bỏ qua*). Trong thư mục của VM
    đang bật thì xét từng đĩa: bỏ đĩa có file sửa < 7 ngày, đĩa có `.vmfd` (First Class Disk); có file đích vSphere Replication (`hbr*`) thì bỏ cả thư mục. NFS có thư mục `.snapshot` / `.zfs`
    của NAS cũng được bỏ.
  - Bỏ cả datastore (ghi lý do, không có ứng viên): datastore thấy ở hơn một vCenter (hoãn), không xác định được LUN / export NFS phía sau,
    hoặc có VM mất kết nối (`orphaned` / `inaccessible`) vì không biết VM đó đang dùng file nào.
    Datastore dùng chung với vCenter đã tắt nguồn cũng bị bỏ (ICO giữ dữ liệu datastore cũ của nó); có vCenter đã khai mà chưa đồng bộ lần nào thì
    chưa quét datastore nào. VM đăng ký ở vCenter / ESXi **không khai trong ICO** mà dùng chung datastore sẽ hiện thành ứng viên — luôn kiểm trước khi xoá.
  - File đang dùng = danh sách file của VM trên vCenter (`layoutEx`) **cộng** đĩa đang gắn trong cấu hình VM và chuỗi đĩa cha. Đường dẫn còn mang tên
    datastore cũ (đổi tên) được coi là nằm trên mọi datastore của VM đó. VM chạy trên snapshot mà `layoutEx` thiếu đĩa đang gắn → bỏ cả datastore lượt đó,
    lý do hiện ở cột *Ghi chú*.
  - Giả định chưa kiểm trên vCenter thật (A1–A7 trong kế hoạch R2): clone liên kết liệt kê đĩa cha, `-flat` trả kèm cỡ thật, datastore ≥ 10.000 file
    xong trong 300 giây, `-ctk` / `-digest` / `-rdm` có trong danh sách file của VM, Task bỏ sau timeout tự kết thúc, VMFS ẩn `.lck`. Chạy thử trên một
    vCenter nhỏ trước khi bật rộng.
- **Chưa xét giảm vCPU** (từ 24/12/2026, khối trên trang và sheet cùng tên trong Excel): VM đang bị giữ lại nên mức CPU đo được có thể thấp hơn nhu cầu thật.
  ICO không đề xuất giảm và nêu lý do; xử lý xong thì sau 7 ngày ICO xét lại. Chỉ kiểm VM mà nếu không bị giữ thì đã có đề xuất:
  - CPU limit giữ lại ≥ 1 % thời gian ở ≥ 2 trong 7 ngày gần nhất, hoặc VM có đặt CPU limit mà vCenter không trả số đo phần bị giữ;
  - balloon / swap ≥ 3 lần đồng bộ liên tiếp trong 7 ngày gần nhất, hoặc memory limit thấp hơn RAM cấp;
  - độ trễ disk ≥ 20 ms ở ít nhất 1/4 số lần đo trong 7 ngày (và ≥ 3 lần).
- **Giúp giảm nghẽn** (bộ lọc ở ô *Loại đề xuất*, cột trong Excel): việc vừa bớt tiền vừa bớt chờ, tức là VM đó đang chậm và việc này xử lý nguyên nhân,
  hoặc giảm vCPU trên host có VM khác đang chờ CPU, giảm RAM / thu hồi VM không dùng trên host có VM đang balloon / swap.
- VM đã đề xuất thu hồi cả VM thì snapshot của nó vẫn hiện nhưng tiền là 0 (đã tính trong thu hồi VM), nên tổng tiền không cộng trùng.
- **Dọn xong bớt thêm được host** (từ 26/12/2026, khối trên trang Dọn rác hệ thống, sheet *Bớt host* trong Excel): nếu làm hết đề xuất trên VM đang bật thì mỗi
  cluster VMware bớt được tối đa mấy host, tên host nào, giảm bao nhiêu core license VMware (chỉ giảm ở kỳ gia hạn). Tính cả đề xuất giảm vCPU / RAM chưa có đơn giá.
  - Host còn lại phải đủ chỗ sau 12 tháng theo mức tăng đo được trong 90 ngày: dùng ≤ 80 % lúc bình thường, ≤ 100 % khi mất host lớn nhất. Xét bốn phép: vCPU và
    RAM cấp phát (theo ngưỡng overcommit), CPU và RAM dùng thật cao nhất trong các lần đọc 30 ngày qua (14 ngày gần nhất đọc mỗi giờ, trước đó
    còn 4 lần một ngày, nên đỉnh ngắn có thể không thấy). VM tắt tạm trong 30 ngày qua vẫn được tính chỗ. Mức tăng âm coi như 0. Bỏ host nhỏ trước.
  - Không bỏ host có VM không chuyển đi được (passthrough, datastore một host, chưa đọc được ràng buộc), host có tên trong luật VM–host. Luật tách VM giữ lại đủ host + 1; luật cấm chạy trên một nhóm host
    giữ lại ít nhất 2 host ngoài nhóm đó.
  - Chỉ hiện cluster bớt được **nhiều hơn** hiện tại; dòng ghi rõ số host đã thừa sẵn khi chưa dọn.
  - *Chưa kết luận được* kèm lý do: cluster đang nghẽn hoặc chưa có số đo nghẽn trong 24 giờ, dùng vSAN, có host bảo trì / mất kết nối, chưa đủ 10 ngày đo tải đều đặn (≥ 8 lần đọc một ngày),
    chưa đủ 30 ngày lịch sử, chưa đọc được luật DRS.
  - *Mô phỏng* mở Mô phỏng capacity với đúng VM và host đó. Khi đang lọc theo owner thì khối này ẩn, vì host dùng chung cho mọi owner.
  - Trước khi gỡ host, kiểm lại phần HA admission control đang giữ: ICO chưa trừ phần này.
- **Đã dọn** (từ 23/12/2026, khối trên trang Dọn rác hệ thống, sheet *Đã dọn* trong Excel, mục 8 của Báo cáo vận hành tháng): ICO không dọn thay ai, chỉ
  so các đề xuất với hạ tầng mỗi ngày một lần (job `reclaim` ở pod leader) để biết việc nào đã làm thật và bớt được bao nhiêu.
  - **Hai con số luôn tách riêng.** *Đã xác nhận* là phần có căn cứ; *Chưa kiểm được* là phần ICO không chắc. Cả hai là **mức mỗi tháng** theo đơn giá
    showback lúc đo, không phải tiền mặt, không cộng dồn theo tháng. Số 12 tháng là tổng mức của các việc kết luận trong 12 tháng.
  - **Xoá VM**: vCenter ghi cùng một nhật ký khi xoá VM và khi chỉ *Remove from Inventory*. Vì vậy có nhật ký thì xác nhận CPU / RAM / license; tiền đĩa chờ
    tới lượt quét datastore (ít nhất 8 ngày sau khi gỡ) không còn file nào mang tên VM và không có file mồ côi mới. VM có đĩa trên nhiều datastore, hoặc datastore không quét (chưa bật, dùng chung nhiều
    vCenter) thì tiền đĩa ở mãi *Chưa kiểm được*. Nguồn không có nhật ký (Proxmox, Nutanix), hoặc lúc kết luận còn một nguồn ảo hoá không đọc được: toàn bộ là *Chưa kiểm được*. Tiền backup không tính vì image còn tới hết thời gian giữ.
  - **VM không dùng → đã tắt**: xác nhận CPU / RAM / license, chưa tính đĩa. **vCPU / RAM**: phần giảm thật × đơn giá. **Snapshot**: phần dung lượng giảm thật ×
    đơn giá đĩa. **File mồ côi, datastore trống**: chỉ ghi dung lượng, không gắn tiền.
  - **Chờ 3 ngày** trước khi kết luận để một lần đọc lỗi không thành tiền; có nguồn ảo hoá không đọc được trong 24 giờ thì chờ 7 ngày; vCenter của chính VM không đọc được thì
    chưa xét. VM còn thấy ở một vCenter khác là di chuyển, không phải xoá. Hai VM trùng tên trong một vCenter và dữ liệu nhập tay không được theo dõi.
  - **Trước / sau khi cắt** (việc giảm vCPU / RAM): ICO giữ số đo trước khi cắt rồi đo lại mỗi ngày từ ngày thứ 7 đến ngày thứ 30: CPU lúc bận, đỉnh RAM trong
    HĐH (Zabbix), CPU ready và co-stop p95 của 7 ngày. **VM xấu đi** khi CPU lúc bận ≥ 90 % (đã đo đủ ≥ 10 ngày) sau khi giảm vCPU, hoặc đỉnh RAM ≥ 90 % sau khi
    giảm RAM: có mục CẢNH BÁO ở Inbox (nguồn *Dọn rác hệ thống*, gửi ra kênh mặc định tắt) với việc nên làm là trả lại cấu hình cũ. CPU ready / co-stop tăng thì chỉ
    ghi *Host đang chật*, vì VM nhỏ đi không làm hai số này tăng. Việc cắt trước khi nâng cấp bản này không có số đo trước nên ghi *Chưa so được*.
  - **Quay lại**: VM xuất hiện lại, bật lại, hoặc vCPU / RAM về mức cũ trong vòng một năm thì việc chuyển sang *Đã quay lại* và thôi tính tiền; tăng lại một phần thì tiền giảm theo.
  - Giới hạn: VM đã đổi tên (thư mục còn tên cũ) rồi được gỡ và đăng ký chạy ở nơi ICO không quản lý thì lượt quét có thể tưởng đĩa đã xoá.
  - Đề xuất tự hết trong 7 ngày (VM được dùng lại…) không tính là đã dọn. Việc đã kết luận giữ 36 tháng. Báo cáo tháng xếp theo ngày kết luận; tiền đĩa được
    lượt quét xác nhận về sau tính vào tháng xác nhận, nên cộng các tháng ra đúng số 12 tháng. VM rời danh sách mà chưa có gì xác nhận đếm riêng, không gọi là đã dọn.
  - **Không cộng** số này với tiền trong kết quả rà soát owner: hai nơi có thể nói về cùng một VM.
- **Rủi ro đơn điểm** (quy tắc đối soát): X04 mọi VM đang bật của một hệ thống cùng có dữ liệu trên một datastore, kể cả datastore phụ từ 24 giờ (CẢNH BÁO nếu mức 1–2),
  X05 hệ thống mức 1–2 chỉ có một VM đang bật; cùng X02 (từ 2 VM và ≥ 50 % VM dồn một máy chủ).
- **Luật DRS và HA** (hai quy tắc đối soát, mức thông tin: chỉ hiện ở trang Đối soát, không vào Inbox, không gửi cảnh báo):
  - X08 luật affinity bắt buộc bị vi phạm từ 30 phút, kèm lý do DRS không tự sửa (đang tắt, không tự động, nhiều VM hơn host). Cluster có host bảo trì / mất kết nối thì giữ kết luận trước đó.
  - X11 VM đang bật của hệ thống mức 1–2 bị tắt HA restart trong khi cluster có HA.
  - Cấu hình cluster cũ hơn 24 giờ thì cả hai tạm dừng, giữ phát hiện đang có. Phát hiện X02 ghi thêm đã có luật tách VM chưa.
- **VM tạo / xoá không có phiếu ServiceDesk** (quy tắc đối soát X06, CẢNH BÁO, 30 ngày, dung sai 14 ngày): sự kiện tạo VM (gồm clone /
  deploy / register) cần liên kết chắc chắn tới yêu cầu *VM provisioning*; sự kiện xoá cần liên kết tới yêu cầu *Decommission* có
  khoảng thời gian chứa sự kiện. Bỏ qua sự kiện không có người thực hiện và VM `vCLS-*`. Quy tắc tạm dừng khi còn nguồn ServiceDesk
  đang nạp lùi. Giới hạn: phiếu lập bù sau thay đổi hơn 1 ngày không khớp (dùng *Bỏ qua* kèm lý do); phiếu đang chờ duyệt có bảng chưa
  ghép được thì VM vẫn báo; đổi cấu hình (resize) chưa được kiểm. Tối đa 90 ngày (lớn hơn được kẹp về 90). Tài khoản dịch vụ
  (backup instant recovery, SRM…) tạo / xoá VM vẫn thành phát hiện — dùng *Bỏ qua* kèm lý do. Phát hiện tự đóng sau số ngày đã cấu hình
  (chủ ý). Gỡ VM khỏi inventory rồi đăng ký lại sinh phát hiện xoá + tạo (sự kiện đăng ký lại không được tính là VM “xuất hiện” khi
  ghép phiếu). Ngày trong tiêu đề theo giờ VN, mã theo ngày UTC.
- **KPI 12 tháng** (Trang chủ → KPI 12 tháng): độ phủ backup / owner / Sophos, thiết bị đủ dữ liệu 3 nguồn, phát hiện đối soát, sự cố mở, tiền
  có thể thu hồi (ghi mỗi ngày một lần ở pod leader, job `kpi`), cùng số sự cố, MTTA / MTTR, % hệ thống đạt SLA theo tháng (tính từ kho
  sự cố).

### Kiểm tra trước thay đổi (Sự cố & thay đổi → Kiểm tra trước thay đổi, `#/incidents/prechange`)

Trước khi bảo trì một host, cluster hoặc datastore (chọn mục tiêu + khung giờ; mặc định 22:00 ngày mai đến 02:00, giờ Việt Nam, tối đa 14 ngày;
nút cùng tên trên thẻ host / cluster / datastore mở thẳng trang này). Chỉ đọc dữ liệu đã đồng bộ (`prechange/`, `GET /api/prechange*`), không tác động hạ tầng.

- **Kết luận**: Sẵn sàng / Cần xem lại / Không nên làm theo mức xấu nhất trong các lý do (sức chứa còn lại sau khi trừ mục tiêu — cluster trừ thêm host lớn nhất,
  backup trong RPO, sự cố đang mở, cửa sổ bảo trì trùng). Nguồn không kiểm được (dữ liệu vCenter cũ hơn 24 giờ, NetBackup lỗi) = “Không kiểm được”, kết luận tối đa là Cần xem lại.
- **Mục tiêu là datastore**: tính mọi VM có dữ liệu trên đó, kể cả khi đó là datastore phụ. VM chỉ gắn ISO được nêu số lượng, không liệt kê.
- **VM bị giữ lại** (mục tiêu là host / cluster của vCenter VMware): VM đang bật mà vMotion không tự chuyển đi được, tối đa 5 tên kèm IP cho mỗi lý do. Cluster được hiểu là bảo trì lần lượt từng host.
  - THEO DÕI: PCI passthrough, SR-IOV, SCSI bus sharing kiểu virtual (phải tắt VM); luật DRS bắt buộc không còn host nào được phép; luật tách VM có nhiều VM bật hơn số host còn lại.
  - Chỉ thông tin: vGPU, SCSI bus sharing kiểu physical, VM hoặc cluster không để DRS tự động (phải chuyển tay), luật khuyến nghị sẽ tạm bị trái.
  - *Chưa kiểm*: cấu hình cũ hơn 24 giờ, chưa đọc được, hoặc VM trùng tên trong một vCenter. Proxmox VE và Nutanix chưa đọc các ràng buộc này. Chưa xét reservation và luật thứ tự khởi động VM.
- **Giới hạn**: nguồn không báo datastore phụ (Proxmox VE, Nutanix) thì VM chỉ ghép theo datastore chính. Trang không áp bộ lọc owner: kết luận và người nhận luôn tính trên toàn bộ VM bị ảnh hưởng.
- **Người nhận / nháp email**: owner, Cc (phó owner + email hỗ trợ), hệ thống, số VM; VM / hệ thống không có người nhận được đếm riêng. Tải nháp .eml (một owner) hoặc .zip (mọi owner) — chỉ nháp, ICO không gửi; cần admin hoặc quản trị Hệ thống & Owner.
- **Mở cửa sổ bảo trì** (cùng quyền): tạo cửa sổ phạm vi một đối tượng cho mục tiêu. Cửa sổ trên cluster giờ phủ cả host và VM của cluster và giữ im cảnh báo của chúng;
  quy tắc này áp cả cửa sổ cluster tạo trước đây, nên SLA xem trực tiếp có thể khác PDF tháng đã lưu.
- **Biên bản cho CAB**: nút PDF / Excel trên dải kết luận và thẻ ở Trung tâm báo cáo (Sức khoẻ & cấu hình hạ tầng) tải cùng số liệu với trang: kết luận + lý do, sức chứa, bảng VM (kèm IP), sự cố, cửa sổ trùng, người nhận, ý kiến phê duyệt (đồng ý / có điều kiện / không) và ô ký *Người thực hiện · Người kiểm tra · Đại diện CAB*.

**Làm một đợt bảo trì** (thứ tự nên theo):

1. *Kiểm tra trước thay đổi*: gõ tên host / cluster / datastore, chọn trong danh sách gợi ý (gõ thêm tên vCenter khi trùng tên; các đối tượng này không có IP
   trong sổ CI), chọn khung giờ rồi bấm *Kiểm tra*. Kết luận hiện ở đầu trang; xử lý các lý do trước khi đi tiếp.
2. *Cửa sổ bảo trì*: nút *Mở cửa sổ bảo trì* trên dải kết luận, hoặc khai tay ở trang Cửa sổ bảo trì. Cửa sổ đã bắt đầu thì SLA của các tháng liên quan được tính lại.
3. *Kế hoạch nâng cấp*: khi phải làm nhiều host, lập kế hoạch theo đợt; mỗi đợt mở cửa sổ cho cả đợt và đánh dấu cả đợt một lần.

### Quyền quản trị vCenter (Bảo mật & tuân thủ → Quyền quản trị vCenter, admin)

Trang `#/security/access` (chỉ admin; API trả 403 cho người khác) cho thấy ai đang có quyền đặc quyền trên từng vCenter VMware. ICO chỉ đọc
(`AuthorizationManager.RetrieveAllPermissions`, danh sách role, và quyền hiệu dụng của chính tài khoản ICO), không sửa quyền hay role.

- **Phạm vi rà soát**: quyền gán cho user / group mà role có quyền ngoài `System.*`. **Bậc A** = quản trị nền tảng (sửa phân quyền, extension, chứng chỉ,
  cài đặt chung, role Administrator…), **bậc B** = tác động VM / dữ liệu. Role chỉ đọc (Read-Only, View, Anonymous), No Access và role chỉ gồm `System.*` + `StorageProfile.View` / `VcIntegrity.lifecycleSoftwareSpecification.Read` không xét.
  `StorageProfile.View` và `VcIntegrity.lifecycleSoftwareSpecification.Read` là quyền đọc được phép của ICO: không bao giờ tính vào V01 (`Datastore.Browse` chỉ được phép khi vCenter bật quét datastore).
- **Theo vCenter**: lần đọc (quá 26 giờ = *Dữ liệu cũ*, không xác nhận được dòng của vCenter đó), tài khoản ICO và kết quả kiểm: AN TOÀN, CẢNH BÁO
  kèm danh sách quyền thừa, hoặc *Chưa kiểm được* (không bao giờ hiện như đạt). Dòng dưới ghi phần dữ liệu mà lần đồng bộ gần nhất **chưa đọc được**
  (cấu hình, mạng ảo, số đo hiệu suất, license, sự kiện…) và lệnh bị **khoá chỉ đọc** của ICO chặn, nếu có.
- **Khoá chỉ đọc**: mọi lệnh ICO gửi tới vCenter đi qua một danh sách cho phép trong mã (`vcenter/readonly.py`: lệnh, thuộc tính đọc thẳng, đường
  thuộc tính theo từng loại đối tượng). Lệnh ngoài danh sách không rời khỏi ICO, kể cả khi tài khoản ICO lỡ có quyền ghi. Thấy dòng *đã chặn* nghĩa là bản
  ICO đó thiếu khai báo: phần dữ liệu liên quan giữ số cũ, hạ tầng không bị ảnh hưởng, báo người phát triển.
- **Phát hiện**: **V01** tài khoản ICO có quyền ngoài chỉ-đọc (tính cả Global Permission và group); **V02** role có quyền sửa phân quyền gán thẳng cho user
  cá nhân; **V03** quyền chưa xác nhận, xác nhận trước lần đầu thấy, hoặc quá 183 ngày; **V04** (chỉ liệt kê) tài khoản `vsphere.local` có quyền bậc A.
- **Xác nhận**: chọn dòng → *Xác nhận đã rà soát* (ghi chú ≤ 500 ký tự, chữ tự do, được escape). Hộp xác nhận nêu tài khoản; xác nhận **không rút lại được** và hết hạn sau 183 ngày. Lịch sử chỉ thêm. Xác nhận chỉ còn hiệu lực khi
  role, quyền của role và *lan xuống* không đổi; đổi tên role thì không mất. Sau khi khôi phục cấu hình sang bản cài mới, xác nhận cũ chỉ còn là
  lịch sử — cần xác nhận lại.
- **Tài khoản hệ thống** (solution user `vpxd-*`, `vsphere-webclient-*`, `machine-*`… và group mặc định) nhận diện theo domain SSO mặc định
  **`vsphere.local`**; vCenter đặt tên domain khác thì các tài khoản này hiện là quyền thường. Chúng ở khối gập riêng, không xét V02–V04, xác nhận
  một lần (có thể *Quá hạn* sau 183 ngày).
- **Giới hạn**: không gồm Global Permission (SSO) và thành viên group — xem ở vSphere Client. Chưa kiểm được trên vCenter thật: tên quyền vCenter 7 / 8,
  quyền Read-Only đủ để đọc toàn bộ danh sách (chạy đồng bộ rồi đối chiếu với vSphere Client).
- **Xuất**: PDF + Excel trên trang và ở Trung tâm báo cáo (Kho báo cáo phạm vi admin); gói bằng chứng ISO 27001 có control **A.8.2** (hiện trạng + số lượt
  xác nhận trong kỳ).

### Tổng hợp tài sản & license (Kiểm kê → Tổng hợp tài sản)

Đầu trang là câu kết luận (thiếu license, rồi VM thiếu agent, rồi sản phẩm chưa đủ dữ liệu); các bảng phụ gập sẵn. Một màn hình cho cả tổ chức (không lọc vCenter / Owner): máy chủ vật lý (chạy ảo hoá / bare-metal / bare-metal Windows), host theo nền tảng,
VM theo HĐH, độ phủ Sophos (VM máy chủ có / thiếu agent, có IP), phần mềm có license và bảng **Nhu cầu license** — VMware per-core,
Windows Server Standard / Datacenter, Sophos server / máy trạm, Windows client, SQL Server (chẵn lên(max(4, vCPU)) core / VM), Office / Visio / Project (chỉ đếm máy).
Mỗi dòng có độ tin cậy và ghi chú dữ liệu còn thiếu. Cột *Đang có* / *Thiếu* chỉ hiện khi module License bật và đã khai quyền sử dụng
(Đánh giá & quyền sử dụng → sản phẩm `Sophos`, `Windows client`, `SQL Server`; đơn vị tự lọc theo sản phẩm, sản phẩm theo thiết bị không đặt phạm vi cluster).
PDF / Excel ở trang và ở Trung tâm báo cáo → License & kiểm kê dùng chung số liệu.
Bấm vào một con số (máy chủ, host, VM theo HĐH, endpoint, phần mềm) để mở danh sách đúng các đối tượng được đếm, mỗi dòng dẫn tới thẻ đối tượng; số Dell OME và Sổ DC mở trang tương ứng.
Nút **Xuất Excel** trong hộp thoại tải đúng các dòng đang hiện (kể cả ô lọc chữ), cùng cột và cách hiển thị với bảng; sheet *Ghi chú* ghi bộ lọc đang áp,
giới hạn 5.000 dòng (nếu bị cắt) và giờ xuất. Lối vào ở Trung tâm báo cáo: thẻ *Tổng hợp tài sản & license* → *Mở trang*.

- **Phần mềm cài đặt** đọc qua **Sophos XDR Data Lake** (truy vấn `windows_programs`, mỗi ngày một lần, chỉ giữ SQL Server / Office / Visio / Project).
  Ngoại lệ chỉ đọc: `POST` chạy truy vấn Data Lake (không chạm máy) — ngoài `POST` lấy token.
- **Yêu cầu**: tenant có license XDR và credential Sophos Central đủ quyền chạy truy vấn Data Lake; thiếu thì trang ghi chú lý do
  (không làm hỏng đồng bộ endpoint) và dòng phần mềm hiện *chưa đủ dữ liệu*.
- **Chưa đối chiếu tài liệu API Sophos** (không truy cập được trong lúc phát triển): đường dẫn và tên cột gom ở hằng số, cần thử trên tenant thật.
- **Giới hạn**: SQL Server không rõ edition được tính Standard và so với tổng quyền SQL Standard + Enterprise; SQL Server trên Linux và máy
  vật lý chưa ghép VM (chưa có số core) chưa tính; edition Express / Developer bỏ qua.

### Bảo vệ endpoint — nguồn Sophos Central (đợt E7, Bảo mật & tuân thủ → Bảo vệ endpoint)

- **Kết nối**: Sophos Central Admin → *Global Settings → API Credentials Management* → tạo credential vai trò **Service Principal
  Read-Only**. Ở Cài đặt → Nguồn dữ liệu → *+ Sophos Central*: Client ID, Client Secret (lưu mã hoá, không bao giờ trả về). Địa chỉ cố
  định `api.central.sophos.com`; tài khoản tenant, organization hoặc partner (đọc mọi tenant).
- **Chỉ đọc**: lời gọi ghi duy nhất là `POST https://id.sophos.com/api/v2/oauth2/token` để lấy token; còn lại GET `/whoami/v1`,
  `/endpoint/v1/endpoints`, `/common/v1/alerts`. Token chỉ gửi tới `api.central.sophos.com` và vùng dữ liệu dạng
  `https://api-<vùng>.central.sophos.com` — Sophos trả vùng khác thì dừng. Không gọi cách ly máy, quét, sửa tamper hay xử lý alert.
  Pod cần ra được `id.sophos.com`, `api.central.sophos.com`, `api-<vùng>.central.sophos.com` cổng 443.
- **Ghép VM**: theo MAC (mạnh), rồi tên máy, rồi IP — chỉ khi đúng một VM khớp. Thẻ VM có khối *Bảo vệ endpoint (Sophos)*.
- **Quy tắc**: P01 VM Windows / Linux đang chạy > 7 ngày, không phải appliance, không có agent (VƯỢT NGƯỠNG nếu hệ thống mức 1–2);
  P02 agent không khoẻ; P03 tắt tamper protection; P04 VM bật nhưng agent mất liên lạc > 7 ngày; P05 endpoint không khớp VM nào
  > 30 ngày (kèm lý do ghép); P06 agent khớp nhiều VM (hiện các ứng viên và điểm, không đoán); P07 IP Sophos khác IP vCenter của VM
  đã ghép bằng MAC / tên / ghép tay (hai tập IP sau khi bỏ IP nhiễu tĩnh không giao nhau; agent mất liên lạc > 7 ngày không xét).
  Quy tắc I01 bỏ IP nhiễu tĩnh (dải `XCHECK_NOISE_CIDRS`, loopback, link-local) lúc đọc; P01 coi SLES là HĐH máy chủ.
- **Inbox nguồn *Bảo vệ endpoint***: mỗi máy có cảnh báo mức cao / trung bình trong 7 ngày (gắn CI của VM → sự kiện / sự cố);
  Discord mặc định bật từ VƯỢT NGƯỠNG.
  Mã độc đã chặn (loại cảnh báo `CleanedUp` / `Blocked` / `Quarantined` / `Prevented`, không kèm `Fail`) là THEO DÕI; cùng máy
  lặp ≥ 2 lần trong 7 ngày thì là VƯỢT NGƯỠNG. Kênh cảnh báo nguồn endpoint mặc định chỉ đẩy VƯỢT NGƯỠNG — muốn nhận cả đã chặn thì
  hạ mức ở Cài đặt → Cảnh báo. Chỉ loại cảnh báo được tin, không đọc mô tả.
- **Báo cáo** PDF / Excel (độ phủ, VM thiếu agent, agent cần xử lý, cảnh báo 30 ngày) và control **A.8.7 Chống mã độc** trong gói
  bằng chứng ISO 27001.
- DEMO: thêm nguồn Sophos Central với *Chế độ DEMO* — agent khớp VM demo, cố ý có VM thiếu agent, 2 agent xấu, 1 tắt tamper, 1 mất
  liên lạc, 1 endpoint mồ côi và 3 cảnh báo mức cao.

### Sẵn sàng ransomware (N3, Bảo mật & tuân thủ → Sẵn sàng ransomware, `#/security/ransomware`)

Mỗi hệ thống (Hồ sơ hệ thống) có điểm 0–100 và mức 4 bậc trả lời: nếu bị ransomware, hệ thống **khôi phục được không** và **có dễ bị lây không**.
Chỉ ghép dữ liệu ICO đã có (Khôi phục & DR, Bảo vệ endpoint, Agent tiêu chuẩn, Lệch cấu hình), không thu thập thêm; chỉ tính VM **đang bật**.

| Nhóm | Thành phần (trọng số) | Đạt khi |
|---|---|---|
| Khôi phục | Backup bất biến WORM (25) | VM có backup (Đạt / Trễ) và có ít nhất một bản WORM còn hạn trong catalog 8 ngày gần nhất; VM chưa có backup = không đạt |
| Khôi phục | Đạt RPO (20) | Backup của VM trong RPO theo mức quan trọng hệ thống |
| Khôi phục | Diễn tập khôi phục (15) | Có diễn tập trong hạn: Đạt 1 điểm, Một phần 0,5, Lỗi 0; mức 1–2 chưa diễn tập = 0; mức 3+ chưa diễn tập = không áp dụng |
| Chống lây | Sophos khoẻ (20) | Agent ghép được VM, sức khoẻ tốt, tamper protection bật, liên lạc trong hạn |
| Chống lây | Agent vá — PMP (10) | Agent Patch Manager Plus của VM ở trạng thái Đạt |
| Chống lây | SSH / Shell tắt trên host (10) | Host ESXi chạy VM của hệ thống tắt cả SSH và ESXi Shell (ngoại lệ đã duyệt tính là đạt, có hiện số) |

- **Ba trạng thái mỗi thành phần**: *Không áp dụng* (bỏ khỏi tính, trọng số chia lại trong nhóm: mọi VM miễn trừ, mức 3+ chưa diễn tập, không có host VMware);
  *Chưa đo được* (nguồn chưa khai, lỗi, dữ liệu cũ, ghép hụt — **không** chia lại, không bao giờ tính là đạt); *Đo được* với tỷ lệ đạt p.
- **Điểm nhóm** = Σ trọng số × p / Σ trọng số của phần đo được. Nhóm còn thành phần *Chưa đo được*, hoặc phần đo được < 60 % trọng số nhóm,
  thì **không có điểm** và hiện thẻ “Chưa đủ dữ liệu” (trạng thái bình thường, không phải lỗi). Luôn có độ phủ “Đo được N / M” và danh sách thành phần chưa đo được kèm lý do (vd. “Chưa khai báo nguồn Sophos Central”).
- **Bảng nhiệt hệ thống × thành phần** dưới danh sách: % đạt từng thành phần, ô càng nổi càng thiếu nhiều; *Chưa đo* viền đứt, không tô màu. Hệ thống
  dưới AN TOÀN đứng trước, rồi hệ thống chưa đo đủ; hệ thống không có VM đang bật không nằm trong bảng.
- **Mức chung = mức xấu hơn của hai nhóm** (≥ 85 AN TOÀN · ≥ 70 THEO DÕI · ≥ 50 CẢNH BÁO · thấp hơn VƯỢT NGƯỠNG), nên Sophos tốt không bù được cho thiếu backup.
  Hệ thống không có VM đang bật ghi “Không có VM đang bật”, không chấm.
- **Trang**: dải số liệu, dòng nguồn chưa đo được, bảng mỗi hệ thống (điểm hai nhóm, điểm chung, độ phủ, lý do chính; bấm tiêu đề để sắp xếp). Bấm tên hệ thống → chi tiết `?id=N`:
  từng thành phần (trọng số, trạng thái, điểm) và danh sách VM (kèm IP) / host (SSH, Shell) chưa đạt.
- **Khác trang Khôi phục & DR**: trang đó tính mọi VM theo RPO; ở đây chỉ VM đang bật, VM trùng tên ở nhiều vCenter không gán được backup nên không tính vào RPO và WORM,
  và diễn tập xét cả kết quả — số liệu hai nơi có thể lệch nhau, có chú thích trên trang.
- **Phạm vi**: theo bộ lọc Owner trên thanh trên; chỉ đọc DB.
- **Xuất**: PDF / Excel ở trang và ở Trung tâm báo cáo (nhóm Sức khoẻ & cấu hình hạ tầng, `GET /api/ransomware/report.pdf|xlsx`).
- **API** (đăng nhập, chỉ đọc): `GET /api/ransomware` (mọi hệ thống: `systems[]`, `summary`, `sources`, `notes`, `ownerScope`), `GET /api/ransomware/systems/{id}`.

### Tuân thủ agent tiêu chuẩn (Tài sản & Tuân thủ → Bảo mật & tuân thủ → Agent tiêu chuẩn, `#/security/agents`)

Trả lời một câu: VM nào chưa cài đủ agent tiêu chuẩn của tổ chức, thiếu agent nào, bao nhiêu phần trăm đạt.

- **Tập gốc**: VM đang bật của mọi nền tảng ảo hoá (vCenter, Proxmox VE, Nutanix), từ sổ CI; bỏ template và appliance
  (VCSA, NSX, vCLS, Photon… xem *Miễn trừ* bên dưới). Mỗi VM kèm IP, cluster, hệ thống.
- **Bốn cột agent**, mỗi cột một nguồn riêng; cột nào chưa khai nguồn thì ghi *Chưa có nguồn*, không tính %:

  | Cột | Nguồn | Đạt khi |
  |---|---|---|
  | HSOC | Elastic Fleet | Liên lạc ≤ 7 ngày; agent `orphaned` (đã rời máy, chỉ còn Defend) không Đạt; agent `uninstalled` coi như không có |
  | Sophos | Sophos Central (kết quả ghép VM của Bảo vệ endpoint) | Liên lạc ≤ 7 ngày |
  | Patch Mgmt | Patch Manager Plus | Máy đã cài agent (`installation_status` 22), liên lạc ≤ 7 ngày (`agent_last_contact_time`) |
  | SDP | Kho máy ServiceDesk Plus (`workstations`) | Có trong kho; có ngày quét thì quét ≤ 14 ngày (máy SDP thấy qua vCenter không có ngày quét vẫn Đạt) |

- **Trạng thái một ô** (xét theo thứ tự): *Miễn trừ* ⊘ > *Không áp dụng* – > *Chưa xác định* ? > *Đạt* ✓ > *Mất liên lạc* ◐
  (có agent nhưng liên lạc cuối quá hạn) > *Thiếu* ✕. Ô nào cũng có glyph + nhãn.
  - Chỉ **lần liên lạc cuối** quyết định Đạt / Mất liên lạc, so theo ngày giờ Việt Nam. Trạng thái tức thời của nguồn (Fleet
    `degraded` / `error` = Kibana *Unhealthy*, `offline` lúc đồng bộ; PMP offline) không đổi mức, chỉ thành ghi chú trên ô
    (vd *Đạt · Agent báo lỗi (degraded)*) ở trang, Excel ma trận và bảng *VM thiếu agent* (PDF / Excel); ma trận PDF không in ghi chú. Ô PMP cũng là thành phần *Agent vá* của Sẵn sàng ransomware.
  - *Không áp dụng* và *Miễn trừ* nằm ngoài mẫu số. VM mới tạo chưa quá số ngày `days` của quy tắc P01 (mặc định 7, Cài đặt →
    Đối soát & mô phỏng) cũng là *Không áp dụng*; sổ CI mới dựng thì chưa coi VM nào là mới.
  - *Chưa xác định*: nguồn lỗi / quá hạn đồng bộ, agent ghép nhiều VM, hoặc nguồn mới đồng bộ và đang chờ ghép (sổ CI dựng lại sau lần đồng bộ).
    Ô này ngoài mẫu số; nguồn lỗi thì cột **không công bố %** và kết luận nêu rõ cột chưa xác định.
- **% đạt** mỗi agent = Đạt / (Đạt + Mất liên lạc + Thiếu). Mức: ≥ 95 % AN TOÀN · ≥ 85 % THEO DÕI · ≥ 70 % CẢNH BÁO · thấp hơn VƯỢT NGƯỠNG.
  Dòng kết luận đầu trang = % VM đủ mọi agent đã có nguồn và agent thấp nhất. Cột *Đạt x/y* ở ma trận; VM thiếu nhiều xếp đầu.
- **Một con số VM thiếu Sophos**: ma trận, trang Bảo vệ endpoint, quy tắc đối soát P01 (Inbox, ISO A.8.7) và Tổng hợp tài sản dùng
  cùng một định nghĩa (ô Sophos = *Thiếu*). Số ở các nơi khác có thể trễ tới lượt đối soát kế tiếp (bước `xcheck` chạy sau mỗi
  lần dựng sổ CI). Bỏ qua finding P01 không đổi số — muốn loại VM thì dùng *Miễn trừ*.
- **Ghép agent ↔ VM**, từng nguồn riêng: MAC > tên đầy đủ (FQDN) > tên ngắn > IP; chỉ nhận khi đúng một VM khớp. Ghép chỉ theo tên ngắn
  là độ tin cậy vừa, ô ghi *ghép theo tên* (vẫn đếm là Đạt; số ô này có ở bảng nguồn). Kết quả lưu ở `std_agent_host.match_state`
  (builder sổ CI ghi), Sophos đọc kết quả ghép của endpoint.
- **Agent không khớp VM** (đối soát ngược): agent có trong nguồn nhưng không gắn được VM nào — *Trùng nhiều VM* hoặc *Không thấy VM theo
  tên / IP / MAC* — kèm máy, IP, HĐH, liên lạc cuối, nguồn. Máy trạm (`workstation`) chỉ đếm, không liệt kê. Mỗi agent có
  "tổng · đã ghép VM · không khớp"; *đã ghép* tính cả VM đang tắt nên có thể lớn hơn số VM đạt. Có ở Excel và PDF kỹ thuật;
  lọc theo owner thì không hiện (agent không thuộc hệ thống nào).
- **Miễn trừ** (admin ghi, người dùng chỉ xem): chọn VM ở ma trận → *Miễn trừ agent…* (một agent, lý do ≥ 3 ký tự, chọn ngày hết hạn hoặc tích *Không hạn*,
  tính hết ngày giờ VN) hoặc *Đánh dấu appliance* (mọi cột = *Không áp dụng*, lý do bắt buộc). Hết hạn thì VM tính lại như thường,
  dòng hết hạn còn hiện 90 ngày ở tab *Miễn trừ*.
- **Quy tắc appliance** (tab *Miễn trừ*, admin sửa): tên VM chứa / bắt đầu bằng, hoặc HĐH chứa một chuỗi, kèm lý do; lưu
  `app_settings` khoá `agents.appliance_rules.NNN`. Quy tắc mặc định (VCSA, NSX, vRO / vRLI, Aria, OME, NetBackup, ESXi, vCLS, Photon…)
  hiện chung danh sách và không xoá được. Mỗi quy tắc ghi số VM đang khớp; khớp hơn 20 % số VM tính mẫu số thì có ghi chú quy tắc quá rộng. Quy tắc có hiệu lực ở
  lần dựng sổ CI kế tiếp (sau lần đồng bộ), không tức thì; cùng lúc áp cho P01.
  Mỗi quy tắc có *Hành động*: *Loại trừ* (mặc định) hoặc *Bắt buộc cài* — đưa VM bị nhận nhầm là appliance (từ khoá mặc định, quy tắc
  loại trừ, HĐH ngoài danh sách) về lại phạm vi cần agent; thắng mọi cách loại trừ nhưng miễn trừ *Tất cả (appliance)*, VM tắt và template
  vẫn ngoài ma trận. Kiểu khớp *Tên đúng bằng* so cả tên VM, không chuỗi con. Số “đang khớp” của quy tắc bắt buộc cài = VM đang ngoài phạm vi sẽ được đưa vào.
- **Quyền**: mọi người dùng xem; ghi miễn trừ / quy tắc cần admin (có ghi nhật ký). Theo **bộ lọc Owner** (chỉ VM của hệ thống đã chọn).
- **Cột Owner** của ma trận lấy từ hệ thống của VM (Hệ thống & Owner): tên owner, email dòng phụ; hệ thống chưa có email owner = *Chưa có owner*. Ô lọc *Owner* chỉ khớp owner (không deputy) và lọc ngay trên trang, thẻ số không đổi; khác **bộ lọc Owner** toàn app (owner hoặc deputy, tính lại số). PDF không có cột này.
- **Báo cáo** (Trung tâm báo cáo → Sức khoẻ & cấu hình hạ tầng → *Tuân thủ agent tiêu chuẩn*; nút Excel nhanh ở trang, cùng số liệu):
  - **Excel**: sheet Tóm tắt (theo agent), Ma trận (VM · IP · cluster · hệ thống · owner · HĐH · 4 ô · Đạt), VM thiếu agent (có cột owner), Miễn trừ,
    Nguồn dữ liệu, Agent không khớp VM, VM không áp dụng;
  - **PDF điều hành** (một trang): kết luận, % đạt theo agent, hệ thống / cluster thiếu nhiều nhất, đề xuất hành động;
  - **PDF kỹ thuật**: thêm ma trận VM × agent, VM thiếu theo agent, ô ghép yếu, miễn trừ, trạng thái nguồn, agent không khớp VM,
    VM không áp dụng.
- API: `/api/agent-compliance` (+ `/report.xlsx`, `/report-technical.pdf`, `/report-executive.pdf`, `/exemptions`, `/appliances`, `/appliance-rules`).
- DEMO: nguồn Elastic Fleet / Patch Manager Plus / ServiceDesk Plus ở chế độ *DEMO* sinh agent khớp VM demo, có ca thiếu, offline, trùng tên.

#### Khai nguồn agent (Cài đặt → Nguồn dữ liệu)

Cả ba **chỉ đọc**: client chỉ gửi `GET` tới đúng một đường dẫn, từ chối mọi phương thức khác (quy tắc 1 của dự án); lời gọi cài / gỡ / nâng cấp
agent, vá, quét đều bị chặn.
- **+ Elastic Fleet (HSOC)**: địa chỉ Kibana (host, cổng, http / https) và *Đường dẫn gốc* nếu Kibana chạy sau basePath
  (vd `/kibana`); *API key Fleet* quyền đọc agent (lưu mã hoá, không trả về). Chỉ gọi `GET {basePath}/api/fleet/agents`, tối đa 10.000 agent.
- **+ Patch Manager Plus**: `host:8383`, *Authtoken* tạo sẵn trong Patch Manager Plus (dán vào, ICO không đăng nhập thay). Chỉ gọi
  `GET /api/1.4/som/computers`, chỉ nhận máy đã cài agent.
- **SDP kho máy**: không có nguồn riêng, dùng nguồn *ServiceDesk Plus* sẵn có; sau mỗi lần đồng bộ yêu cầu, đọc thêm
  `GET /api/v3/workstations`, tối đa mỗi 6 giờ. Nguồn quá 18 giờ không đọc được thì cột SDP là *Chưa xác định*.
- Trạng thái kết nối hiện ở chip nhóm *Agent tiêu chuẩn* trên thanh trên; mất nguồn thì cột tương ứng không công bố %.

### Giám sát — nguồn Zabbix (Cài đặt → Nguồn dữ liệu → + Zabbix)

ICO chỉ **đọc** Zabbix qua JSON-RPC để biết VM nào đang được giám sát và đọc % dùng phân vùng / RAM trong HĐH (hỗ trợ Zabbix 6.0,
6.4, 7.x). Chỉ gọi bốn phương thức `apiinfo.version`, `host.get`, `item.get`, `trend.get` (mọi lời gọi JSON-RPC đều là HTTP POST, nên
ICO tự giới hạn theo tên phương thức).

- **Tạo user riêng**: Zabbix → *Users → User roles* → tạo role (loại User) với *API access = Enabled* và **API methods = Allow list**
  chỉ gồm `apiinfo.version`, `host.get`, `item.get`, `trend.get`; tắt mọi quyền sửa. Tạo user dùng role đó, cấp quyền **đọc** (Read) trên các nhóm host cần theo dõi
  — host ngoài nhóm này ICO không thấy. Token không thấy host nào thì kiểm tra kết nối báo lỗi.
- **API token**: *Users → API tokens → Create API token* cho user trên, **đặt ngày hết hạn**. Dán vào ô API token (lưu mã hoá, không
  bao giờ trả về) và nhập cùng ngày vào *Hết hạn key / mật khẩu* để ICO nhắc trước 14 ngày.
- **Địa chỉ**: giao thức HTTPS (mặc định, cổng 443) hoặc HTTP (cổng 80), đường dẫn API mặc định `/api_jsonrpc.php`.
  **HTTP gửi API token dạng rõ trong mạng** — chỉ dùng khi Zabbix chưa có TLS và chủ sản phẩm chấp nhận rủi ro; form hiện cảnh báo.
- **Ghép với VM**: theo tên (host, tên hiển thị, DNS của interface) hoặc chỉ theo IP khi IP là interface chính (dùng IP) và duy nhất giữa
  các host Zabbix lẫn giữa VM bật (tin cậy vừa); IP trùng hai máy (VIP) không ghép. Host discovery từ vCenter ghép theo tên hiển thị.
  “Đang giám sát” = có ít nhất một host **bật** khớp (host bảo trì vẫn tính). Thẻ VM có khối *Giám sát (Zabbix)*: bật / tắt, bảo trì,
  discovery, trạng thái interface (*không rõ* khi chỉ có agent chủ động, không tô đỏ) và cách ghép.
- DEMO: thêm nguồn với *Chế độ DEMO* — mỗi VM demo một host, cố ý thiếu vài VM, 1 host tắt, 1 interface lỗi, 1 host discovery, 1 VIP;
  phân vùng đủ 4 mức, một phân vùng sắp đầy theo xu hướng, một số đo cũ, vài VM RAM thừa.
- **Ổ đĩa trong HĐH + RAM** (mỗi lượt đồng bộ: `item.get` của host bật; mỗi `ZABBIX_TREND_HOURS` giờ, mặc định 24: `trend.get` 30 ngày,
  lô 50 item, ngân sách `ZABBIX_TREND_BUDGET_SECONDS` = 120 giây, trần `ZABBIX_TREND_MAX_ITEMS` = 20.000 item — phần chưa đọc ghi “cắt”
  ở ghi chú nguồn và đọc tiếp lượt sau; ICO không lưu trend thô, chỉ lưu đỉnh 30 ngày, độ dốc %/ngày, số ngày có dữ liệu).
  - Khoá item theo **template chuẩn** Zabbix (giả định, chưa kiểm trên Zabbix HSC): phân vùng `vfs.fs.size[<fs>,pused|total]` và
    `vfs.fs.dependent.size[<fs>,pused|total]` (bỏ `/boot*`, `/snap/*`), RAM `vm.memory.utilization` (Linux) / `vm.memory.util`
    (Windows) + `vm.memory.size[total]`. Template tuỳ biến dùng khoá khác thì ghi chú nguồn báo “N host không có item … khớp khoá chuẩn”.
  - Mức phân vùng (ngưỡng của ICO, độc lập trigger Zabbix): ≥ 95 % VƯỢT NGƯỠNG, ≥ 90 % CẢNH BÁO, ≥ 85 % hoặc đầy trong ≤ 30 ngày theo
    xu hướng (cần ≥ 7 ngày trend) THEO DÕI; phân vùng còn trống ≥ 50 GB không lên mức trừ khi sắp đầy; số đo cũ hơn 24 giờ không lên
    mức (thẻ VM ghi *số đo cũ*).
  - Sức khoẻ hạ tầng → tab **Ổ đĩa trong HĐH**: mọi phân vùng từ THEO DÕI của mọi VM (kèm IP), dòng nào đã có việc ở Inbox thì ghi rõ.
  - Inbox nguồn **Ổ đĩa trong HĐH**: một mục / VM khi có phân vùng từ CẢNH BÁO hoặc sắp đầy (THEO DÕI tĩnh chỉ hiện ở thẻ VM); có sự kiện /
    sự cố như nguồn hạ tầng khác nhưng **tối đa CẢNH BÁO** (ổ đầy là tình trạng kéo dài, không tính là gián đoạn trong SLA; VƯỢT NGƯỠNG
    chỉ hiện ở thẻ VM); host Zabbix ghép chỉ theo IP thì mục ghi rõ để kiểm tra đúng máy; gửi cảnh báo ra kênh **mặc định tắt**
    (Cài đặt → Cảnh báo). Lỗi `trend.get` (thiếu quyền, timeout, 5xx) không chặn số đo hiện tại, chỉ ghi vào ghi chú nguồn. Thẻ VM, khối *Giám sát (Zabbix)*: bảng
    phân vùng (đã dùng, dung lượng, đầy sau, mức) và RAM (dùng hiện tại, đỉnh 30 ngày).
- **Thiết bị mạng (switch / firewall)** (ZX, 21/12/2026): khai ô *Nhóm host thiết bị mạng* ở form nguồn Zabbix (tên nhóm Zabbix, cách
  nhau dấu phẩy, ≤ 20 nhóm; HSC: `Network switchs`, `Firewall devices`); trống = không đọc. Mỗi lượt đồng bộ ICO đọc `item.get` của host
  bật trong các nhóm đó (lô 20 host, chỉ các khoá phần cứng, không đọc counter lưu lượng): model, firmware, serial **từng thành viên stack**,
  PSU / quạt / nhiệt độ / cluster HA (4 mức theo chữ của valuemap, so khớp đúng từ), số cổng vật lý up / tổng theo tốc độ (bỏ Port-channel /
  LAG, sub-interface có dấu chấm, cổng ảo). Item định danh (serial, model, firmware) thiếu ở một lượt (heartbeat của template) thì giữ giá trị
  lượt trước. Template tuỳ biến không có item serial (C9500 custom, WatchGuard, Sophos của HSC) thì chỉ ghép theo tên — gắn template chuẩn
  *Cisco IOS by SNMP* để có serial. Nhóm khai sai tên → ghi chú nguồn báo, giữ dữ liệu cũ.
  - **Ghép với sổ Thiết bị DC**: theo serial trước (mỗi thành viên stack một dòng sổ); thiết bị không khớp serial nào thì ghép theo tên ngắn
    của host Zabbix ↔ *Device ID* của dòng sổ loại *Mạng*, chỉ khi **duy nhất cả hai phía** (dòng thành phần không tính).
  - **Hồ sơ thiết bị → Thông số đo được (Zabbix)**: mức, host, cách ghép, model · firmware, serial theo thành viên, cổng up / tổng, linh kiện
    chưa ổn, giờ đọc. Số đo cũ hơn 24 giờ ghi *Số đo cũ*, không tô màu theo mức cũ.
  - **Sổ không bao giờ bị ghi đè tự động** (quyết định chủ sản phẩm). Admin bấm *Cập nhật từ số đo* → hộp thoại liệt kê từng trường
    cũ → mới (serial khi ghép theo tên hoặc sổ trống; model khi khác; hãng chỉ khi trống), chọn trường rồi *Áp dụng*. Server tính lại giá trị,
    số đo đổi giữa lúc xem và lúc áp → báo *Số đo đã đổi, tải lại*. Không đề xuất khi số đo cũ, dòng đã thanh lý, hai thiết bị cùng ghép một
    dòng, hoặc model cho dòng của một thành viên stack. Mã tài sản giữ nguyên; ghi nhật ký `dc_assets.apply_measured`. Đổi serial có thể làm
    đứt ghép bảo hành Opex theo serial cũ — xem Đối soát S10–S13 sau lượt kế tiếp.
  - **Đối soát**: serial Zabbix (đọc trong 24 giờ) tính là *đang chạy* cho S01 / S02 / S03; **S16 Serial thiết bị khác sổ** khi dòng sổ ghép
    theo tên có serial khác mọi serial Zabbix đo (khi đó S01 không báo lại các serial đó).

### Phần cứng — nguồn Dell OpenManage Enterprise (ICO v2 G4a)

Trang Máy chủ có biểu đồ cột *Hết bảo hành Dell theo quý*: đã hết, 8 quý tới, không rõ; cùng danh sách đang lọc, có *Xem bảng*.

ICO đọc máy chủ Dell và sức khoẻ linh kiện từ **một** OpenManage Enterprise 4.x (kind `ome`). OME là nguồn duy nhất cho
máy chủ Dell; máy HPE / hãng khác không có ở đây.

- **Khai báo** ở Cài đặt → Kết nối nguồn dữ liệu → **+ Dell OME**: địa chỉ, cổng (443), tài khoản OME role **Viewer**,
  mật khẩu (lưu mã hoá, không hiển thị lại), kiểm tra chứng chỉ + CA tuỳ chọn. **Kiểm tra kết nối** đăng nhập, đọc một trang
  thiết bị rồi đăng xuất.
- **Chỉ đọc**: ICO chỉ gửi GET. Ngoại lệ duy nhất là mở / đóng phiên API (`POST /api/SessionService/Sessions`,
  `DELETE /api/SessionService/Sessions('<id>')`). Client chặn mọi POST / PUT / PATCH / DELETE khác trước khi gửi, kể cả
  acknowledge alert, job, cập nhật firmware, bật / tắt nguồn.
- **Đọc gì**: danh sách máy chủ (`DeviceService/Devices`, phân trang OData; bỏ qua chassis / switch): service tag, model,
  tên, IP iDRAC, trạng thái nguồn, trạng thái, kết nối, lần kiểm kê cuối. Máy không ở trạng thái bình thường được đọc thêm
  sức khoẻ từng phân hệ (`SubSystemHealth`: nguồn, quạt, RAM, ổ đĩa…) kèm thông điệp lỗi.
- **Quy đổi trạng thái OME**: 1000 → AN TOÀN, 3000 → CẢNH BÁO, 4000 → VƯỢT NGƯỠNG; 2000 / 5000 / khác → THEO DÕI với lý do
  *không có dữ liệu*.
- Đồng bộ cùng vòng poll chung, chỉ ở pod leader, khoá theo nguồn. Lỗi kết nối được ghi lại, số liệu lần trước vẫn giữ.
- **Sổ CI**: mỗi máy chủ OME là một `physical_server` theo service tag. Host VMware có cùng serial nối vào đó (`runs_on`),
  thẻ máy chủ thêm model, IP iDRAC (khoá `idrac_ip`), trạng thái OME. Máy OME không khớp host nào vẫn vào sổ CI như máy
  **bare-metal** (CI vẫn mang service tag; tên thiết bị trong OME hiện trên thẻ và trang Phần cứng).
- Xoá nguồn OME chỉ ngắt kết nối; dữ liệu còn lại hiện ở *Dữ liệu mồ côi* (họ *Phần cứng (Dell OME)*).
- **DEMO**: mỗi host Dell của các vCenter demo có một PowerEdge cùng service tag, thêm 2 máy bare-metal, 1 máy hỏng bộ nguồn,
  1 máy cảnh báo quạt.

### Phần cứng — inventory sâu, firmware, bảo hành, alert (ICO v2 G4b)

Cùng phiên đăng nhập OME của vòng poll, ICO đọc thêm (vẫn chỉ GET):

- **Inventory sâu** mỗi `OME_INVENTORY_HOURS` (12 giờ), không phải mỗi vòng:
  - ổ đĩa: trạng thái, **dự báo hỏng** (SMART);
  - RAID controller, bộ nguồn, thanh RAM;
  - MAC của card mạng → khoá `mac` trên máy chủ trong sổ CI;
  - hostname HĐH → khoá tên (liên kết yếu tới host khi không khớp serial);
  - firmware đang cài.
- **Firmware so baseline**: so với các baseline trong OME (Cập nhật → Baseline), mỗi linh kiện là *đúng baseline*,
  *cũ hơn* hoặc *mới hơn*. OME chưa có baseline → *chưa cấu hình baseline*, không báo lỗi.
- **Bảo hành Dell** mỗi `OME_WARRANTY_HOURS` (24 giờ). OME cần ra Internet (qua proxy) để lấy bảo hành từ Dell.
- **Alert phần cứng** (nhóm System Health của máy chủ) mỗi vòng:
  - đọc tăng dần từ alert mới nhất đã lưu, lần đầu lùi `OME_ALERT_BACKFILL_DAYS` (7) ngày; không lưu trùng;
  - giữ `HW_ALERT_RETENTION_MONTHS` (13) tháng;
  - ICO không acknowledge / xoá alert trong OME.
- Một phần đọc lỗi (vd bảo hành khi OME không ra được Internet) được ghi chú lại và đọc lại vòng sau. Danh sách máy và
  sức khoẻ vẫn cập nhật bình thường.

**Inbox nguồn Máy chủ** (Cài đặt → Cảnh báo có nguồn *Máy chủ*, mặc định gửi từ CẢNH BÁO):
- máy có linh kiện hỏng → VƯỢT NGƯỠNG, linh kiện cảnh báo → CẢNH BÁO;
- **ổ đĩa dự báo hỏng → VƯỢT NGƯỠNG** (mỗi ổ một mục);
- máy có firmware lệch baseline → THEO DÕI (gộp một mục).

Mỗi mục mở thẻ Máy chủ vật lý. Nguồn OME ngừng đồng bộ thì lỗi cuối cùng của nó vẫn nằm lại ở đây (không gửi “Đã hết”,
sự cố vẫn mở), các nguồn OME khác vẫn báo lỗi mới; xem chip trạng thái nguồn trên thanh trên để biết nguồn nào đã ngừng.

**Đối chiếu bảo hành Dell ↔ Opex** (Trung tâm dữ liệu → Thiết bị, khối *Bảo hành Dell ↔ Opex*; Inbox nguồn *Thiết bị
Data Center*). Ghép service tag của máy trong OME với danh sách SN của Opex nhóm bảo hành phần cứng. Mỗi dòng có mã đối soát ổn định:

| Mã | Chênh lệch | Mức |
|---|---|---|
| `WNOP-…` | Có bảo hành Dell, không có Opex | THEO DÕI |
| `WOPE-…` | Opex hết hạn trước Dell | THEO DÕI |
| `WDLE-…` | Dell hết hạn nhưng Opex còn (bảo hành bên thứ ba? sai danh sách SN?) | THEO DÕI |
| `WCRT-…` | Hết bảo hành, không Opex nào còn hiệu lực, đang chạy VM bật của hệ thống mức 1–2 | VƯỢT NGƯỠNG |

Mã Opex chỉ hiện với người có quyền xem Chi phí. **Kế hoạch năm sau** có dòng *Bảo hành Dell* (Opex):
- dòng gồm các máy còn chạy, bảo hành Dell hết trước cuối năm kế hoạch, chưa có Opex bảo hành phủ hết năm;
- mức *Bắt buộc* khi có máy đã hết hạn hoặc đang chạy VM mức 1–2;
- nhập giá dự toán; khi kế hoạch được duyệt, dòng này tạo Opex Dự kiến kèm danh sách service tag.

### Phần cứng — trang máy chủ vật lý, thẻ đối tượng, báo cáo (ICO v2 G4c)

**Sức khoẻ hạ tầng → Máy chủ** liệt kê máy chủ Dell trong OME.

- **Trạng thái tổng** (pill *Phần cứng*) không gồm bảo hành: máy hết bảo hành Dell có thêm pill *Hết bảo hành · THEO DÕI* ở danh sách, đầu chi tiết và thẻ máy chủ.
- **Trạng thái tổng** của một máy = mức xấu nhất của:
  - trạng thái OME;
  - linh kiện lỗi (theo mức của linh kiện);
  - ổ đĩa dự báo hỏng (VƯỢT NGƯỠNG);
  - firmware lệch baseline (THEO DÕI).
- **Danh sách**: trạng thái và lý do, bảo hành Dell (ngày hết, còn / quá bao nhiêu ngày), Opex bảo hành, host ảo hoá, hệ thống,
  số VM. Máy không có host là *bare-metal*.
- **Lọc**: trạng thái, model, *hết bảo hành Dell trong 30 / 90 / 180 / 365 ngày* (gồm máy đã hết), ô tìm kiếm, và bộ lọc
  **Owner** chung của app. Lọc theo owner giữ lại máy đang chạy VM của hệ thống được chọn (qua sổ CI).
- **Chi tiết một máy** (bấm dòng: khung bên phải, trên điện thoại là trang toàn màn hình; địa chỉ `#/hardware?s=<nguồn>&d=<id>`, máy ngoài bộ lọc vẫn mở được kèm nút *Xoá lọc*):
  - sức khoẻ từng phân hệ;
  - ổ đĩa (đánh dấu dự báo hỏng);
  - bộ nguồn, RAID, RAM;
  - firmware so baseline;
  - các gói bảo hành Dell và chênh lệch với Opex (mã đối soát);
  - host, hệ thống, VM chạy trên máy;
  - 20 alert phần cứng gần nhất.

  Liên kết iDRAC chỉ hiện khi OME báo một địa chỉ IP hợp lệ (`https://<IP>`, mở tab mới).
- **Thẻ Máy chủ vật lý** (Ctrl + K gõ service tag) có khối **Dell OME**: trạng thái, iDRAC, ổ dự báo hỏng, firmware lệch,
  bảo hành Dell, chênh lệch với Opex, nút *Chi tiết phần cứng*. Máy bare-metal được tìm theo service tag; kết quả tìm
  kiếm hiện thêm tên thiết bị trong OME.
- **Báo cáo** (nút trên trang, theo bộ lọc đang chọn; PDF lưu được vào Kho báo cáo):
  - PDF *Sức khoẻ phần cứng*: tổng kết, máy cần xử lý, bảo hành Dell ↔ Opex, danh sách máy;
  - Excel 3 sheet: *Máy chủ*, *Bảo hành*, *Firmware*.

  Số trên PDF / Excel lấy cùng một hàm với trang nên luôn khớp.

### Sự cố — kho sự kiện và vòng đời sự cố (ICO v2 G5)

Menu **Vận hành → Sự cố** (`#/incidents`, chi tiết `#/incidents?id=<số>`). Mọi người dùng app đầy đủ đều xem và thao tác được.

- **Tìm** theo tiêu đề, đối tượng hoặc IP (lọc ngay trên danh sách, giữ trong URL). *Đã giao, chờ nhận* tách khỏi *chưa ai nhận* ở kết luận và bộ lọc.
  Tích nhiều sự cố để *Đóng* cùng một ghi chú (tối đa 200, có *Hoàn tác* = mở lại). Dòng thời gian 30 ngày gập sẵn.
- **Sự kiện** lấy từ đúng các mục của Inbox thuộc 8 nguồn hạ tầng: capacity, backup, datastore, snapshot VM, alarm vCenter,
  sức khoẻ host, storage, phần cứng Dell OME.
  - Inbox tính một lần mỗi vòng ở pod leader; cùng kết quả đó đi vào kho sự kiện và cảnh báo Discord, nên ba nơi luôn thấy cùng
    đối tượng, cùng khoá.
  - Mỗi lần một đối tượng đổi mức ghi một dòng vào `ops_event` (chỉ thêm, không sửa): *Mở*, *Nặng hơn*, *Nhẹ hơn*, *Hết*.
  - Nguồn đọc lỗi trong vòng đó: sự kiện của nguồn giữ nguyên, không bị coi là hết.
  - Chạy lại cùng dữ liệu không ghi thêm gì.
- **Sự cố** gom các sự kiện của cùng một đối tượng trong sổ CI (vd. alarm nguồn điện + cảm biến PSU của cùng host → một sự cố).
  - Mục không gắn được đối tượng (vd. “184 VM chưa có backup”) là một sự cố riêng.
  - Mọi sự kiện đã hết → sự cố tự đóng (*tự động*).
  - Người dùng có thể **Nhận xử lý**, **Giao cho…**, **Đóng sự cố** (kèm ghi chú); mỗi thao tác ghi `audit_log`.
  - **Đóng khi chưa xử lý xong**: sự cố từng ở mức VƯỢT NGƯỠNG mà lỗi ở nguồn vẫn còn thì phải ghi nguyên nhân / cách xử lý mới đóng được
    (cả khi đóng nhiều sự cố, cả từ Inbox). Ghi chú cũ được giữ nếu ô để trống ở các trường hợp khác.
  - **Ghi cách xử lý** dùng được cả khi sự cố đã đóng (đa số tự đóng). Ghi chú bị thay được giữ trong nhật ký thao tác.
  - Đóng tay khi còn sự kiện mở: sự kiện mới trên đối tượng đó mở sự cố mới.
  - **Hoàn tác**: sau khi nhận hoặc đóng có thông báo 8 giây kèm nút *Hoàn tác*. Muộn hơn: **Bỏ nhận** (người đã nhận hoặc admin),
    **Mở lại** (sự cố do người đóng, trong 7 ngày, còn sự kiện đang mở và đối tượng chưa có sự cố mở khác). Ghi chú nhập lúc đóng vẫn được giữ.
- **Chập chờn**: một sự kiện mở ≥ 4 lần trong 6 giờ → sự cố đánh dấu *chập chờn*, báo **một lần cho mỗi kênh** nhận cảnh báo
  vận hành, mọi loại kênh (kênh lỗi được gửi lại ở vòng sau, kênh đã nhận không bị gửi trùng). Tin này theo đúng *Cảnh báo từ mức*
  của kênh, quy tắc nguồn, giờ yên lặng (chỉ VƯỢT NGƯỠNG đi qua) và cửa sổ bảo trì; phần bị giữ gửi khi hết giờ yên lặng / hết bảo trì.
  Nguồn đã tắt cảnh báo thì không báo. Một đối tượng báo tối đa một lần mỗi 6 giờ. Sự cố đã đóng quá 6 giờ không được báo nữa, kể cả khi
  bị giữ qua giờ yên lặng (vẫn xem được ở trang Sự cố).
- **Inbox**: mục có sự kiện đang mở thêm nút *Sự cố #N* mở thẳng sự cố đó; nội dung và cách hiện của Inbox không đổi.
- **Thống kê 6 tháng** (theo tháng giờ Việt Nam, theo nguồn, theo hệ thống của VM): số sự cố, số vượt ngưỡng, chưa đóng,
  **MTTA** (mở → nhận) và **MTTR** (mở → đóng); 10 đối tượng nhiều sự cố nhất.
- **Gộp dòng cùng lỗi**: trong một mức, từ 3 sự cố cùng nguồn, cùng lỗi, cùng trạng thái và cùng người được giao thì danh sách hiện
  dòng đầu và nút *Xem thêm N đối tượng cùng lỗi*. **Nhận nhiều sự cố một lần**: ô chọn ở mỗi sự cố chưa đóng (phím `Space`), *Chọn tất cả N sự cố chưa ai nhận*, rồi *Nhận N sự cố đã chọn* (hỏi lại trước, có *Hoàn tác*). Trong danh sách, nhóm chưa ai nhận có *Nhận cả nhóm (N)* (tối đa 200 sự cố một lần). Sự cố chập chờn luôn đứng riêng; số đếm và file Excel vẫn tính từng sự cố.
- **Bộ lọc**: trạng thái, mức, nguồn, thời gian mở; bộ lọc Owner giữ sự cố của VM thuộc hệ thống đã chọn và của host / datastore /
  cluster mà các VM đó chạy trên.
- **Thẻ đối tượng** có mục *Timeline sự kiện* (`GET /api/ci/{id}/timeline`).
  - DX-13: thẻ thiết bị Data Center và thẻ máy chủ vật lý / mảng storage mà thiết bị đó ghi nhận có thêm điểm *Đặt vào tủ / Dời tủ / Gỡ khỏi tủ*
    (làn *Thay đổi*), đọc từ nhật ký thao tác (`audit_log` `racks.place`: mỗi lần đặt vị trí, nhập Excel vị trí, xoá tủ ghi một dòng cho từng thiết bị; nhập Excel / xoá tủ trước DX-13 không có dòng riêng nên không hiện). Chỉ lần đổi tủ / U mới thành điểm;
    sửa công suất / nhánh / mặt thì không. Lịch sử giữ theo thời hạn của nhật ký thao tác (mặc định 365 ngày, Cài đặt → Lưu trữ dữ liệu).
    Thiết bị đổi mã khi nhập lại Excel danh sách thiết bị là dòng mới: timeline của nó bắt đầu từ lần đặt / dời sau đó.
    Điểm cũ nhất còn trong nhật ký luôn đọc là *Đặt vào* (trước đó không rõ); thanh lý thiết bị không tạo điểm *Gỡ khỏi tủ*.
- Lưu `ops_event` 13 tháng; sự cố giữ lại để làm thống kê.
- API: `GET /api/incidents`, `/api/incidents/stats`, `/api/incidents/{id}`, `/api/incidents/{id}/assist`, `POST /api/incidents/{id}/ack|assign|ticket|note|resolve`.

#### Trợ lý sự cố: nguyên nhân khả dĩ và sự cố tương tự

Mở một sự cố là thấy hai khối, tính bằng luật từ dữ liệu ICO đã có (không gọi nguồn nào, không cần AI).

- **Mốc tính** là sự kiện nặng nhất còn mở của sự cố (đã hết thì lấy sự kiện mới nhất ở mức cao nhất), không phải lúc sự cố mở: một sự cố có thể sống nhiều tháng trên cùng đối tượng.
  ICO đọc nguồn theo chu kỳ, nên lỗi có thể bắt đầu ở bất kỳ lúc nào từ lần đọc thành công trước đó; trang ghi rõ khoảng này (dài hơn khi nguồn đọc lỗi nhiều lượt).
- **Nguyên nhân khả dĩ**, tối đa 5 dòng. Đây là việc trùng thời điểm và có liên kết, chưa phải kết luận.

| Dấu hiệu | Khả năng |
|---|---|
| Đang trong cửa sổ bảo trì của đối tượng | cao |
| Nơi nó phụ thuộc (host, datastore, mảng, máy chủ vật lý, cluster) hoặc chính nó có sự kiện CẢNH BÁO trở lên, mở từ 2 giờ trước khoảng bắt đầu lỗi | cao; trong 24 giờ: trung bình; mức THEO DÕI hoặc liên kết suy từ tên / IP: thấp |
| Có người thay đổi đối tượng, hoặc đưa host bên dưới nó vào / ra bảo trì, trong 24 giờ trước | cao nếu trong 2 giờ trước khoảng bắt đầu lỗi; còn lại trung bình; tự động (DRS, tài khoản backup / dịch vụ): thấp |
| Cluster (sự cố capacity, nghẽn) có host lỗi, mất kết nối hoặc vào bảo trì | cao |
| VM tạo mới, bật, đổi cấu hình bên dưới cluster / host / datastore | trung bình khi từ 3 % số VM, ít hơn: thấp |
| Datastore: VM tăng dung lượng nhiều nhất trong 7 ngày trước, tổng từ 10 GB | trung bình |
| Từ 3 đối tượng cùng loại lỗi trong cùng lượt đọc, chiếm từ 30 % số đối tượng dưới một nơi chung | trung bình |
| Sự cố nghẽn đang mở: VM của sự cố nằm trong nhóm bị một resource pool giữ lại, hoặc chờ disk trên host đang mất đường tới LUN (xem *Nguyên nhân chung của nhiều VM*); theo số đo mới nhất, có ghi giờ đo | trung bình |

  - Thay đổi nằm trong khoảng bắt đầu lỗi được ghi “cũng có thể là thao tác xử lý” và không xếp cao.
  - Sự kiện đã mở hơn 24 giờ trước đó (vd datastore đầy 90 % nhiều tuần) xuống mục *Đang có sẵn từ trước*, không tính là nguyên nhân.
  - VM đã chuyển host (HA, vMotion): host và datastore lấy theo lần đọc quanh lúc lỗi. Các liên kết khác theo sổ CI hiện tại.
  - Lệch cấu hình, vòng đời, đối soát, DR, endpoint là kết quả rà soát: chỉ xét bảo trì và thay đổi trên chính đối tượng.
  - Không thấy gì thì trang nói thẳng, kèm phần dữ liệu còn thiếu (chưa đọc event vCenter, sự cố không gắn đối tượng).
- **Sự cố tương tự** trong 400 ngày (theo thời gian giữ sự kiện): cùng lỗi trên cùng đối tượng, rồi cùng loại lỗi trên đối tượng khác nếu có ghi chú.
  Mỗi dòng cho biết lần đó xử lý thế nào: ghi chú, hoặc thao tác của người trên đối tượng trong lúc sự cố mở. Các lần không rõ chỉ được đếm.
  Khối này có ích dần khi mọi người ghi cách xử lý.
- **Tóm tắt bằng AI**: tác vụ `incident_assist`, **mặc định tắt** (bật ở Cài đặt → AI & MCP). Chỉ gửi kết quả luật với tên đã che;
  không gửi ghi chú, nội dung cửa sổ bảo trì và tên người thao tác.

### Nhật ký thay đổi và gom sự cố theo đồ thị CI (ICO v2 G6)

Menu **Vận hành → Sự cố & thay đổi → Nhật ký thay đổi** (`#/incidents/changes`).

**Tra một thay đổi**: (1) chọn khoảng thời gian, loại, người hoặc gõ tên đối tượng; (2) bấm một dòng, xem có sự cố trong 24 giờ sau không; (3) *Xuất danh sách* khi cần gửi.

- **Nguồn**: event vCenter đọc cùng lượt đồng bộ, **chỉ đọc** (`eventManager.QueryEvents`).
  - Mỗi vCenter giữ một con trỏ; lần đầu đọc lùi 24 giờ.
  - Một lần đọc trả đủ 1.000 event thì cửa sổ được chia đôi và đọc lại.
  - Đọc lỗi thì con trỏ không đổi, vòng sau đọc lại đúng cửa sổ đó.
  - 11 loại event: tạo (gồm clone / deploy / register) / xoá / đổi cấu hình / di chuyển VM (vMotion, DRS, relocate), bật / tắt VM, host mất kết nối, host vào /
    ra bảo trì, HA khởi động lại VM, HA phát hiện host lỗi. Alarm không vào đây vì đã có ở *Sức khoẻ hạ tầng*.
  - Host mất kết nối khi đang bảo trì (vá, khởi động lại) có trong nhật ký nhưng không mở sự cố.
  - Bản trước VC-1 không giữ được event nào của vCenter thật, nên nhật ký chỉ đầy đủ từ lần nâng cấp này. Từ đó sự cố HA / host mất kết nối, quy tắc X06
    và việc xác nhận *đã dọn* bắt đầu dựa trên event thật.
- **Đổi cấu hình VM** ghi rõ trước và sau, ví dụ *vCPU 8 → 4, RAM 16 → 8 GB, thêm đĩa 100 GB*.
  - ICO chỉ lưu một danh sách cố định: vCPU, core mỗi socket, RAM, limit / reservation, hot-add, thêm / bớt / sửa thiết bị và dung lượng đĩa.
    **Không lưu câu mô tả gốc của vCenter**, vì câu đó có thể chứa tham số nâng cao của VM (guestinfo, cloud-init, mật khẩu) và ghi chú.
  - Một giá trị chỉ được ghi khi hai phần của event khớp nhau. Không đọc chắc được thì ghi *Có đổi cấu hình, chưa rõ nội dung*.
  - Chỉ đổi tham số khác (ghi chú, tham số nâng cao) thì ghi *Tham số khác…*. Loại này không được coi là nguyên nhân làm chậm VM hoặc tăng tải.
- **Người thực hiện** là tài khoản vCenter ghi trong event; DRS / HA không có người nên ghi *hệ thống*. Lọc theo loại, người,
  thời gian, tên đối tượng và bộ lọc Owner. VM luôn kèm IP.
- **Chi tiết một thay đổi**: bấm một dòng mở khung bên phải (điện thoại: sheet; URL `?sel=`, phím mũi tên, nút quay lại).
  Khung nêu đối tượng, người thực hiện, trước / sau, các sự cố mở trên cùng đối tượng trong 24 giờ sau và sự cố đó được
  ghi cho thay đổi nào (mỗi sự cố chỉ ghi cho thao tác cuối của người trên đối tượng), cùng các thay đổi khác trên đối tượng
  trong ± 24 giờ. Thay đổi không được ghi sự cố thì nói rõ lý do: chưa đủ 24 giờ, không có người thực hiện, hoặc không phải
  thao tác. Sự kiện một lần (HA khởi động lại VM, host lỗi, mất kết nối) dẫn thẳng tới sự cố của chính nó.
- **Chỉ thấy qua so sánh snapshot**: VM thêm / bớt / đổi cấu hình giữa hai lần đồng bộ mà không có event tương ứng (event đã quá
  hạn lưu của vCenter hoặc chưa đọc). Phần này không có người thực hiện.
- **Thẻ đối tượng** có mục *Thay đổi gần đây*. **Trang sự cố** có *Thay đổi trong 24 giờ trước sự cố* trên các đối tượng của sự
  cố.
- **Gom sự cố** dựa trên sổ CI, chỉ qua liên kết **strong** (serial, quan hệ kiểm kê):
  - Một sự kiện mới gắn vào sự cố chưa đóng của đối tượng phụ thuộc / bị phụ thuộc, mở trong vòng `EVENT_CORRELATE_MINUTES`
    (mặc định 15 phút) quanh giờ của sự kiện.
  - Liên kết weak (ghép theo tên / IP) không gom.
  - Các sự cố đã tách rời trước đó được gộp vào sự cố cũ nhất.
  - *Gốc sự cố* là đối tượng cao nhất có sự kiện. Ví dụ PSU lỗi trên OME + alarm phần cứng host + HA khởi động lại 2 VM = 1 sự
    cố, gốc là máy chủ vật lý.
- **Volume chậm** (LK-4b): nhiều VM chờ cùng một volume là **một** sự cố, gốc là volume.
  - Inbox nguồn *Storage* có mục *Volume … trên … chậm* (mức CẢNH BÁO) khi ít nhất 2 VM đang bật chờ disk từ 20 ms, trong đó có VM từ
    50 ms, và đoạn chậm nằm ở mảng, giới hạn QoS hoặc đường truyền giữa host và mảng. Chậm ở hàng đợi trong ESXi không tính là volume chậm.
    Chi tiết ghi số đo hai phía, tối đa 5 VM (kèm IP) và VM nên xem trước nếu có một VM chiếm phần lớn tải.
  - Đã mở thì giữ tới khi độ trễ của mảng và của các VM đều dưới 20 ms. Không còn số đo thì giữ tối đa 6 giờ.
  - Mục *nghẽn tài nguyên* của VM đang chờ volume đó ghi thêm *cùng volume …* và vào cùng sự cố, kể cả khi VM báo trước volume nhiều giờ.
    VM không chờ disk (chỉ CPU ready, co-stop, balloon, swap), VM chờ lâu hơn ở volume khác, hoặc VM còn sự kiện khác đang mở thì giữ sự cố riêng.
  - Khi gộp, sự cố đã có người nhận / mã phiếu được giữ lại, giờ mở lấy theo sự cố sớm nhất. Hai sự cố đều đã có người xử lý thì không gộp. Sự cố của VM mở trước volume hơn 6 giờ và đã có người nhận thì để riêng.
  - Khi volume và các VM chờ disk đã hết, sự cố volume tự đóng dù trong đó còn VM thiếu CPU / RAM: phần còn lại chuyển sang sự cố riêng của
    VM, giờ mở là lúc tách, chưa ai nhận. Đợt chậm sau là sự cố mới. Vòng nào chưa đọc được storage hoặc số đo hiệu suất thì chưa tách.
  - Bộ lọc Owner thấy cả sự cố của volume / host dùng chung khi trong đó có sự kiện của VM thuộc owner, hoặc VM đó đang chờ disk từ 20 ms ở
    volume chậm (kể cả khi chưa tới ngưỡng có sự kiện riêng).
  - Sự kiện storage chỉ gom qua VM khi VM thật sự đang chờ disk; host và volume không gộp chỉ vì có chung VM.
  - Trang sự cố có *VM bị ảnh hưởng, hiện tại*: số VM, số hệ thống và nút mở danh sách đầy đủ.
  - *Trợ lý sự cố* nêu VM chiếm từ 30 % tải của volume quanh lúc sự cố mở (±15 phút) khi có lịch sử. Đây là chỗ xem trước, không phải kết luận.
  - Cửa sổ bảo trì trên mảng / volume cũng tắt cảnh báo của VM **chỉ** chờ disk nằm trên mảng / volume đó.
  - Vì nhiều sự cố VM thành một, số sự cố, MTTR và phần *sự cố* của điểm sức khoẻ có thể khác trước khi nâng cấp.
- **HA khởi động lại VM, HA phát hiện host lỗi, host mất kết nối** là sự kiện một lần (nguồn *Event vCenter*).
  - Chúng mở hoặc gộp vào sự cố, nhưng không có trạng thái *hết*.
  - Sự cố chỉ có loại sự kiện này đóng khi người dùng bấm *Đóng sự cố*.
- `change_log` giữ 13 tháng như `ops_event`.
- **Thay đổi dẫn tới sự cố** (khối đầu trang): một thao tác **có người thực hiện** (tạo / xoá / đổi cấu hình / di chuyển / bật / tắt VM,
  host vào / ra bảo trì; DRS / HA không có user nên không tính) được tính là *có sự cố sau* khi nó là thao tác **gần nhất** trên cùng đối tượng
  trước một sự cố mở trong vòng 24 giờ — một sự cố chỉ quy cho một thay đổi. Thao tác của 24 giờ gần nhất chưa tính (cửa sổ chưa đóng).
  - Chỉ khớp trực tiếp theo CI (đổi VM → sự cố trên chính VM đó), không lan sang host / cluster; sự kiện một lần (HA, host mất kết nối) và alarm không tính là thay đổi.
  - Thống kê 12 tháng theo tháng, loại thay đổi, cluster (10 cao nhất; VM → host → cluster theo vị trí hiện tại, VM đã xoá không thuộc cluster nào; tên trùng giữa hai vCenter ghi kèm vCenter) và giờ trong ngày (giờ Việt Nam); theo bộ lọc Owner.
  - Tỷ lệ theo tháng cũng nằm ở dòng *Thay đổi có sự cố sau (24 giờ)* của KPI 12 tháng.
- API: `GET /api/changes?kind=&user=&q=&days=`, `GET /api/changes/stats?months=` (1–13, mặc định 12), `GET /api/ci/{id}/changes`.

### Đồ thị timeline (dòng thời gian)

Những chỗ cần đọc "cái gì trước, cái gì sau, kéo dài bao lâu" có đồ thị timeline kèm tiêu đề, một câu cách đọc, chú giải glyph + nhãn,
vạch *Bây giờ* và một câu nhận định dạng đếm. Danh sách / bảng ngay bên dưới là bản đầy đủ của đồ thị.

| Nơi | Dạng | Ghi chú |
|---|---|---|
| Sự cố → Timeline 30 ngày; thẻ đối tượng → Timeline sự kiện | điểm theo làn | danh sách thay đổi bị cắt 1.000 mục thì trục bắt đầu từ thay đổi cũ nhất đã nhận và ghi rõ |
| Nhật ký thay đổi | điểm theo nhóm loại, số đếm gom ở server (không bị cắt) | ◆ = có thao tác có sự cố trên cùng đối tượng trong 24 giờ sau; câu tỷ lệ chỉ khi ≥ 5 thao tác, tính trên mọi thao tác trong phạm vi |
| Chi tiết sự cố | thay đổi 24 giờ trước + sự kiện, mốc Mở / Nhận / Đóng, dải *Chờ nhận* / *Xử lý* | câu tóm tắt luôn hiện |
| Kế hoạch nâng cấp | lưới cluster × đêm, ô = số host theo trạng thái | cột *Đêm nay* / *Đợt kế* |
| Cửa sổ bảo trì | lịch 30 ngày trước → 30 ngày tới | đếm cặp cửa sổ chồng giờ; không vẽ sự cố (phạm vi khác nhau) |
| Backup → Chẩn đoán lỗi (mở một cụm) | lỗi đầu / cuối + bằng chứng đo khớp | bằng chứng đo sau đó không vẽ |
| Backup → Flex Appliance (một lỗi) | sự kiện của cả node | 50 sự kiện mới nhất |
| Vòng đời & bản vá | hạn hỗ trợ chung ESXi / vCenter + hạn chứng chỉ, 24 tháng tới | vạch 180 / 365 ngày |

- Đồ thị điểm chỉ vẽ khi có ≥ 3 thời điểm khác nhau và hộp rộng ≥ 480 px; hẹp hơn (điện thoại, khung chi tiết hẹp) chỉ còn câu + danh sách.
- Kéo / cuộn chuột trên đồ thị hoặc kéo thanh dưới trục để phóng to; điểm dồn vào một khoảng nhỏ thì đồ thị mở sẵn ở khoảng đó.
- Giờ hiển thị theo giờ của trình duyệt. *Có sự cố sau* chỉ là quan hệ thời gian trên cùng đối tượng, không kết luận nguyên nhân.
- `GET /api/changes` trả thêm `followedByIncident` mỗi dòng (null = không phải thao tác của người hoặc 24 giờ gần nhất), `followed`, `timeline`.

### ServiceDesk Plus — nguồn yêu cầu VM (ICO v2 G7a)

**Cài đặt → Nguồn dữ liệu → + ServiceDesk Plus** (admin). ICO đọc yêu cầu tạo VM / tăng tài nguyên từ ServiceDesk Plus
On-Premises qua API v3, **chỉ đọc**: client chỉ gửi GET, không tạo hay sửa ticket.

- **Kết nối**:
  - *Máy chủ* + *Cổng* (HTTPS, mặc định 8443).
  - *Technician key*: của tài khoản chỉ có quyền xem yêu cầu; tạo ở Hồ sơ cá nhân → Tạo API key. Key được mã hoá và không trả
    về.
  - *Template yêu cầu*: tên đúng như trên SDP, nhiều tên cách nhau dấu phẩy.
  - *Nạp lùi từ ngày*: mặc định 01/10/2025.
  - *Lời gọi API / phút*: mặc định 60.
  - *Chu kỳ đọc*: mặc định 30 phút.
  - Nút *Kiểm tra kết nối* đọc trang yêu cầu đầu tiên.
- **Nạp lùi**:
  - Mỗi vòng đồng bộ đọc một lô nhỏ (tối đa 200 yêu cầu), sắp theo thời điểm cập nhật.
  - Tiến độ được lưu sau mỗi trang, nên bị dừng giữa chừng thì lần sau chạy tiếp.
  - Nạp lùi xong thì đọc tăng dần mỗi *Chu kỳ đọc*: chỉ các yêu cầu cập nhật sau lần đọc trước. Yêu cầu bị sửa sau đó được đọc lại.
  - Đổi *Nạp lùi từ ngày* thì nạp lại từ ngày mới.
- **Lưu**: mỗi yêu cầu một dòng (`itsm_request`), gồm template, tiêu đề, người yêu cầu, phòng ban, trạng thái, duyệt, các mốc
  thời gian, trường bổ sung, và *nội dung gốc* (HTML đã bỏ script, giữ bảng, tối đa 64 KB).
  - Nội dung gốc được giữ để bước đọc bảng (G7b) xử lý lại mà không phải gọi SDP lần nữa.
  - Loại yêu cầu (cấp mới / tăng tài nguyên / thu hồi / khác) tạm suy từ tên template và tiêu đề.
- Trạng thái kết nối hiện ở chip *ServiceDesk* trên thanh trên. Xoá nguồn thì dữ liệu của nguồn đó vào mục *Dữ liệu mồ côi*.
- Tên trường theo tài liệu API v3. Khi nối máy chủ SDP thật của HSC, kiểm lại tên trường trên một yêu cầu thật; parser chấp nhận
  cả dạng `{"name": …}` lẫn chữ thường.

### Nhu cầu hạ tầng — đọc yêu cầu ServiceDesk thành tài nguyên (ICO v2 G7b)

Thống kê có biểu đồ cột theo tháng (12 tháng) cùng số với bảng.

Menu **Quy hoạch → Nhu cầu hạ tầng** (`#/demand`).

**Ba loại yêu cầu** nhận theo tên template (rồi tới tiêu đề):

| Template | Loại | Thống kê tính |
|---|---|---|
| VM provisioning | Cấp phát mới | Tài nguyên tạo ra |
| VM reconfiguration | Nâng cấp / tinh chỉnh | **Phần thay đổi** = To-be − As-is (dấu − là giảm) |
| VM Decommision | Xoá VM | Tài nguyên thu hồi |

**Đọc bảng trong nội dung**
- Chỉ dùng thư viện chuẩn của Python, không tải gì từ ngoài.
- Nhận cả bảng ngang (nhiều VM, mỗi hàng một VM) và bảng dọc (*nhãn | giá trị*).
- Ô gộp (rowspan / colspan) được lặp cho mọi hàng nó phủ.
- Đơn vị đổi về GB: `8 GB`, `0,5 TB` → 512, `512 MB` → 0,5.
- Nhãn so khớp không dấu với nhãn có sẵn (*Tên VM / Hostname*, *vCPU / CPU / Số core*, *RAM / Bộ nhớ*, *Ổ cứng / Disk / Dung lượng*,
  *Số lượng / SL*, *Môi trường*, *HĐH / OS*, *Dự án*) cộng với nhãn do người duyệt thêm.
- **VM reconfiguration** có hai bảng *As-is* và *To-be*.
  - Vai trò của mỗi bảng lấy từ dòng chữ ngay trước bảng hoặc tiêu đề bảng (*As-is*, *hiện tại*, *To-be*, *đề xuất*…).
  - Hai bảng ghép theo tên VM; không có tên thì theo thứ tự hàng.
  - Cũng đọc được một bảng gộp *Thông số | As-is | To-be*.
  - Thiếu bảng As-is thì không biết phần thay đổi, nên yêu cầu vào hàng chờ duyệt.

**Độ tin cậy và hàng chờ duyệt**
- Độ tin cậy tính theo độ đầy đủ của vCPU, RAM và Disk / tên VM.
- Từ 0,7 trở lên là *Đọc tự động*. Thấp hơn, chữ tự do hoặc nhãn lạ thì vào hàng chờ duyệt.
- Nếu AI đã bật, ICO hỏi AI một lần (che tên, có hạn mức, ghi `ai_runs`). Kết quả AI **không được tin tự động**: luôn ở *Chờ duyệt*.
- Danh sách yêu cầu nằm bên trái, bấm một dòng thì khung bên phải (điện thoại: toàn màn hình) hiện nội dung gốc (hiển thị an toàn: không script,
  không tải ảnh / link) cùng các dòng đọc được; địa chỉ `#/demand?id=<số>` mở thẳng phiếu, kể cả phiếu ngoài bộ lọc (có nút *Xoá lọc*).
  Admin bấm *Duyệt…* để mở form sửa dòng, đổi loại rồi *Duyệt*, hoặc *Bỏ qua*.

**Duyệt một phiếu (quản trị viên)**

1. Lọc *Trạng thái = Chờ duyệt*, chọn phiếu (ô tìm lọc ngay khi gõ).
2. Bấm *Duyệt…*: nội dung phiếu ở một bên, mỗi VM một khối ở bên kia (màn hẹp: xếp dọc). Chọn đúng *Loại yêu cầu*.
3. Bắt buộc theo loại: cấp mới cần số lượng, vCPU, RAM của từng VM; nâng cấp cần ít nhất một giá trị To-be; xoá VM cần
   ít nhất một dòng. Ô sai được đánh dấu ngay dưới ô.
4. Bấm *Duyệt*: ICO báo đã duyệt và chuyển sang phiếu chờ kế tiếp.
5. Duyệt nhầm hoặc bỏ qua nhầm: lọc *Đã duyệt*, mở phiếu, bấm *Sửa lại duyệt* (form điền sẵn giá trị đang lưu).
- Nhãn chưa biết hiện ngay trên màn duyệt. Gán nhãn vào trường chuẩn thì mọi yêu cầu chưa ai duyệt được đọc lại.
- Quyết định của người là cuối: SDP sửa nội dung sau đó cũng không đọc lại.

**Bộ đọc tự học và chất lượng** (admin)
- Đầu tab *Yêu cầu ServiceDesk* có khung **Chất lượng đọc phiếu**: tỷ lệ tự đọc, phiếu đọc được nhưng còn nhãn lạ, tỷ lệ phải sửa tay,
  precision / recall theo trường trên các phiếu đã duyệt, số phiếu dùng đo và số phiếu bỏ qua.
- Nút **Đề xuất nhãn (N)** mở danh sách nhãn lạ ICO học được từ chỗ admin sửa tay (cần bằng chứng từ ≥ 3 phiếu), nhãn gần giống nhãn đã biết hoặc đoán theo kiểu giá trị.
- Không đề xuất nào tự áp dụng. Admin đổi trường / mẫu phiếu nếu cần, chọn Duyệt, Bỏ qua (nhãn này không phải tài nguyên) hoặc Từ chối, tick nhiều dòng rồi *Áp dụng* một lần.
- Sau khi áp dụng, các phiếu chưa ai duyệt có nhãn đó được đọc lại; nhiều phiếu (hơn 200) thì được đánh dấu để vòng đồng bộ kế tiếp đọc. Phiếu đã duyệt không bị đổi; dòng do AI gợi ý được giữ nếu bảng đọc kém hơn 0,7.
- Nâng cấp bộ đọc (`PARSER_VERSION` tăng) cũng đọc lại các phiếu chưa duyệt; quyết định của người vẫn là cuối.
- Không rollback về bản trước khi đã có nhãn theo mẫu phiếu; nếu buộc phải, xoá các dòng `itsm_label_map` có `template` khác rỗng trước.
- API: `GET /api/itsm/parser-stats`, `GET /api/itsm/label-proposals`, `POST /api/itsm/label-proposals/decide` (admin).

**Thống kê 12 tháng** (theo tháng giờ Việt Nam): số yêu cầu, số VM (× số lượng), vCPU, RAM, Disk cho từng loại.
- Chỉ tính yêu cầu *Đọc tự động* hoặc *Đã duyệt*.
- Số yêu cầu còn chờ duyệt ghi riêng, không cộng vào.

API: `GET /api/itsm/requests`, `/api/itsm/requests/{id}`, `POST /api/itsm/requests/{id}/review` (admin), `GET|POST|DELETE /api/itsm/labels`
(ghi: admin), `GET /api/itsm/stats?months=12`.

### Nối yêu cầu ↔ hệ thống ↔ VM (ICO v2 G7c)

Chạy ở pod leader mỗi vòng đồng bộ, sau khi dựng sổ CI và trước bước gán owner tự động. Chỉ dùng yêu cầu *Đọc tự động* hoặc *Đã duyệt*.

**Dự án → hệ thống**
- Dự án của yêu cầu: cột *Dự án* trong bảng, nếu không có thì dòng *Dự án: …* trong nội dung, cuối cùng là phòng ban.
- Ghép tự động khi trùng (không dấu, không phân biệt hoa thường) mã, tên hoặc dự án của **đúng một** hệ thống.
- Dự án khác hiện ở khối **Dự án → hệ thống** trên trang Nhu cầu hạ tầng, kèm tối đa 3 hệ thống gần đúng.
  Admin chọn hệ thống một lần; ánh xạ được lưu (`itsm_project_map`) và dùng lại cho mọi yêu cầu sau. Chọn *— chưa gán —* để bỏ.

**Dòng yêu cầu → VM** (`itsm_request_ci`, so với mọi VM trong sổ CI, cả VM đã gỡ):

| Mức | Điều kiện |
|---|---|
| Khớp chắc (strong) | Trùng tên VM đầy đủ hoặc FQDN. Với **cấp phát mới**, VM còn phải xuất hiện trong [ngày tạo yêu cầu, ngày hoàn tất + 14 ngày] — theo sự kiện *Tạo VM* của nhật ký thay đổi, nếu không có thì lần đầu thấy VM trong kiểm kê. Nâng cấp / xoá VM ghép VM có sẵn, không xét thời gian. |
| Khớp yếu (weak) | Chỉ trùng tên ngắn (phần trước dấu chấm), hoặc trùng tên nhưng VM xuất hiện ngoài khoảng trên (tên dùng lại). |

**Gán owner nguồn “itsm”**: VM khớp chắc với yêu cầu cấp phát mới đã ghép hệ thống được gán vào hệ thống đó, ưu tiên **thấp nhất**
(gán tay > thuộc tính vCenter > tag > quy tắc > itsm). Mất liên kết thì phần gán này cũng được gỡ; gán tay không bao giờ bị đè.

**Thẻ VM** có khối *Yêu cầu ServiceDesk*: “Tạo theo yêu cầu #…” (mở trên ServiceDesk), tài nguyên xin (As-is → To-be với nâng cấp)
cạnh tài nguyên hiện tại. Link dùng `ITSM_BASE_URL` (vd `https://sdp.congty.vn`); để trống thì là `https://<host>:<port>` của nguồn
(nguồn DEMO không có link). Trang chi tiết yêu cầu hiện dự án, hệ thống và các VM đã ghép (kèm IP).

API: `GET /api/itsm/projects`, `POST /api/itsm/projects` `{project, systemId}` (admin).

### Tổng kết năm + kế hoạch năm sau (ICO v2 G8)

Menu **Quy hoạch → Nhu cầu hạ tầng**, tab **Tổng kết năm** và **Kế hoạch năm sau** (chọn năm tổng kết; kế hoạch là năm kế tiếp).
Trang, PDF, Excel và dòng ngân sách dùng cùng một bộ số (`itsm/annual.build`, phép tính ở `planning.py`).

**Tổng kết năm** (năm dương lịch giờ Việt Nam, chỉ yêu cầu *Đọc tự động* / *Đã duyệt*)
- Số yêu cầu, VM mới, vCPU / RAM / Disk xin theo quý, dự án, phòng ban, môi trường. Nâng cấp tính phần thay đổi To-be − As-is.
- Thời gian xử lý trung vị = ngày hoàn tất − ngày tạo, trên các yêu cầu đã hoàn tất.
- **Xin → cấp → dùng thật**: VM tạo theo yêu cầu (khớp chắc, G7c). *Cấp* = cấu hình lúc VM xuất hiện; *dùng* = cấu hình × % sử dụng
  trung bình 7 ngày kể từ ngày 90 và ngày 180. Tỷ lệ dùng / xin theo phòng ban tính ở mốc dài nhất đã đo; **hệ số** = tỷ lệ, tối đa 100 %.

**Kế hoạch năm sau** — nhu cầu ròng theo cluster. Mỗi cluster một dòng: vòng rỗng = hiện tại, chấm đặc = sau 12 tháng, theo CPU hoặc RAM (chỉ số cao hơn
sau 12 tháng), vạch đứng = *mục tiêu %*; cluster cần thêm host đứng trước. *Xem bảng* có đủ số:

| Thành phần | Nguồn |
|---|---|
| Hiện tại | vCPU / RAM của VM đang bật (lần đồng bộ mới nhất) |
| + Tăng tự nhiên | Lịch sử 12 tháng (đầu → cuối), **trừ** phần VM tạo theo yêu cầu trong cùng khoảng (đã tính ở nhu cầu đã biết, tránh đếm đôi), quy ra 1 năm, không âm |
| + Nhu cầu đã biết | Yêu cầu VM mới 12 tháng qua chưa có VM khớp chắc (bỏ yêu cầu huỷ / từ chối) + dự án năm sau nhập tay; nhân hệ số dùng thật / xin của phòng ban (không có thì hệ số chung) nếu bật. Dòng không ghi cluster vào *Cluster mặc định* (mặc định: cluster lớn nhất) |
| − Thu hồi đã cam kết | Rà soát owner (G3): *Thu hồi* chưa xác minh trên VM còn chạy, *Giảm cấu hình* còn cao hơn đề xuất; chỉ VM đang bật |

Số host thêm theo **host chuẩn** (socket × core, RAM — như trang Sizing): nhỏ nhất sao cho CPU và RAM ≤ *mục tiêu %* ngưỡng overcommit
và vẫn ≤ 100 % khi mất host lớn nhất (N+1). Ngân sách = số host × đơn giá (chưa VAT). Giả định và danh sách dự án do admin lưu.

**Đưa vào Kế hoạch ngân sách** (vai trò Biên tập của Chi phí): lưu kết quả hiện tại và tạo / cập nhật **một** dòng Capex
“Mở rộng hạ tầng ảo hoá <năm>” (nguồn *Mở rộng ảo hoá*) trong kế hoạch nháp của năm đó, phần diễn giải ghi đủ nguồn số. Bấm lại thì
cập nhật đúng dòng đó. Năm chưa có kế hoạch nháp: kết quả được giữ và dòng xuất hiện khi tạo kế hoạch. Kế hoạch được duyệt và áp dụng
thì dòng thành dự án Capex nháp.

**License cho host mới**: từ số host cần thêm, trang tính số core phải license — VMware per-core (sàn 16 core / CPU) và, nếu bật
*Tính Windows Server Datacenter*, Windows (sàn 8 core / CPU và 16 core / máy). Nhập *Đơn giá VMware* / *Đơn giá Windows* (đ / core) để ra tiền;
nếu giá host đã gồm license OEM thì để trống đơn giá license. Khi đưa vào Kế hoạch ngân sách có thêm **một** dòng Capex “License cho host mới <năm>”
(nguồn *License host mới*, danh mục *License VMware*), cập nhật tại chỗ khi bấm lại; chưa nhập đơn giá nào thì không có dòng. Số này **chưa trừ
quyền sử dụng đang dư** (xem Kiểm kê → Tổng hợp tài sản) và thuê bao VMware các năm sau cần nhập Opex gia hạn.

API: `GET /api/itsm/annual?year=`, `PUT /api/itsm/annual/{năm kế hoạch}/inputs` (admin), `POST /api/itsm/annual/{năm kế hoạch}/budget`
(Chi phí — Biên tập), `GET /api/itsm/annual/report.pdf|xlsx?year=`.

### Đối soát VM cấp mới (ICO v2 G7d)

Menu **Quy hoạch → Nhu cầu hạ tầng → Đối soát cấp mới** (`#/demand`). So từng dòng phiếu *VM provisioning* đã đóng với VM thật trong vCenter
(chỉ đọc, dùng dữ liệu đã đồng bộ).

- **Điểm kiểm** (mỗi điểm: Đạt / Lệch / Chờ / Thiếu dữ liệu / Không áp dụng): vCPU, RAM, Disk, IP, subnet, HĐH, Backup, Giám sát, Hệ thống.
  Phiếu không nêu giá trị thì điểm là *Không áp dụng*; rê / bấm ⓘ để xem “phiếu → thực tế”.
- **Giám sát** đối chiếu với nguồn Zabbix (chưa có nguồn thì *Thiếu dữ liệu*).
- **Chấm lúc bàn giao**: dùng lần đồng bộ đầu tiên sau khi phiếu đóng (cơ sở *lúc bàn giao*); VM chưa có lần nào như vậy thì chấm theo lần mới nhất
  (cơ sở *mới nhất*). Nhờ đó sửa cấu hình sau bàn giao không làm phiếu cũ bị báo lệch.
- **Trạng thái phiếu** = trạng thái xấu nhất của các dòng: Lệch, Chưa thấy VM (CẢNH BÁO); Chờ, Đang xử lý, Chưa ghép được, Thiếu dữ liệu (THEO DÕI);
  Đạt (AN TOÀN); Đã thu hồi (nhãn trung tính). Bấm thẻ tổng số để lọc, chọn tháng đóng phiếu; mở phiếu để xem từng VM + IP.
- **Quy tắc X07** (Kiểm kê → Đối soát dữ liệu): phiếu đóng trong **60 ngày** gần nhất có dòng Lệch / Chưa thấy VM → cảnh báo, vào Inbox. Lệch có chủ ý
  thì *Bỏ qua* mã đối soát ở đó.
- Thẻ VM có khối *Phiếu cấp mới* (chỉ các điểm lệch). Owner chỉ thấy phiếu của VM thuộc hệ thống mình.

API: `GET /api/itsm/provision?status=&month=&since=`, `GET /api/itsm/provision/report.pdf|xlsx` (cùng bộ lọc).

### Baseline cấu hình ESXi / cluster / VM (ICO v2 G9a)

Menu **Tài sản & Tuân thủ → Bảo mật & tuân thủ → Lệch cấu hình** (`#/security`). Cấu hình đọc trong cùng phiên kiểm kê vCenter, **chỉ đọc**
(PropertyCollector; syslog qua `QueryOptions`, cũng là lời gọi đọc). Proxmox / Nutanix không có baseline nên không bao giờ báo lệch
kiểu VMware. Mục không đọc được (tài khoản thiếu quyền, host cũ) không tính là lệch.

| Quy tắc | Phạm vi | Mức mặc định | Đạt khi |
|---|---|---|---|
| SSH trên ESXi phải tắt | Host | CẢNH BÁO | Dịch vụ TSM-SSH không chạy và không tự khởi động |
| ESXi Shell phải tắt | Host | CẢNH BÁO | Dịch vụ TSM không chạy và không tự khởi động |
| Lockdown mode phải bật (tắt mặc định — tuỳ chọn, admin bật nếu cần) | Host | THEO DÕI | Normal hoặc strict |
| NTP phải có server và ntpd chạy | Host | CẢNH BÁO | Có ít nhất 1 server và ntpd đang chạy |
| Log phải gửi tới syslog tập trung | Host | THEO DÕI | `Syslog.global.logHost` có giá trị |
| HA và admission control phải bật | Cluster | CẢNH BÁO | Cả hai bật |
| HA phải giữ đủ chỗ cho host lớn nhất | Cluster | THEO DÕI | Phần trăm CPU và RAM đặt tay ở admission control không thấp hơn tỷ lệ của host lớn nhất (bỏ phần lẻ: ba host thì 33 % là đủ). Không xét khi vSphere tự tính, giữ chỗ theo slot / host dự phòng, hoặc cluster một host |
| DRS phải bật | Cluster | THEO DÕI | Bật (partially hay fully automated đều đạt) |
| Mọi host trong cluster phải cùng build ESXi | Cluster | THEO DÕI | Mọi host trong cluster (cùng vCenter) một build |
| VMware Tools phải cập nhật | VM đang chạy | THEO DÕI | Current / unmanaged (open-vm-tools) |
| Phần cứng VM phải đạt phiên bản tối thiểu | VM | THEO DÕI | ≥ vmx tối thiểu (mặc định 14, sửa được) |
| ISO đang gắn | VM đang chạy | THEO DÕI | Không có CD-ROM nối với file ISO |
| VM phải tuân thủ storage policy | VM | THEO DÕI | Kết quả tuân thủ vCenter đã lưu không phải nonCompliant / outOfDate |

- **Storage policy (SPBM)**: ICO chỉ đọc kết quả tuân thủ mà vCenter đã lưu (`/pbm/sdk`, cùng phiên kiểm kê), **không chạy kiểm** tuân thủ.
  Cần quyền *VM storage policies → View VM storage policies* (`StorageProfile.View`). Trang, PDF và Excel có ghi chú khi một vCenter thiếu quyền, đọc lỗi hoặc còn VM chưa đọc được tên policy;
  một lượt đọc lỗi thì giữ kết quả cũ tối đa 48 giờ. Chỉ VM lệch được lưu, nên cột *Đã kiểm* của quy tắc này = số VM lệch.
  Kết quả có thể cũ (policy gắn tag trên VMFS thường chỉ được kiểm lúc gán): chi tiết ghi *kiểm lúc dd/mm/yyyy*, muốn mới thì bấm *Check compliance* trên vSphere.
  Chưa thử trên vCenter thật: log `SPBM read failed: KeyError` nghĩa là dịch vụ PBM trả cookie phiên khác dự kiến — báo lại để sửa client.
- Mỗi lệch có **mã đối soát** `CFG-XXXXX` ổn định (FNV-1a của quy tắc + vCenter + cluster + đối tượng).
- **Luật DRS, HA của từng VM, limit của resource pool** được đọc cùng lượt kiểm kê (chỉ đọc, không cần thêm quyền) và dùng ở Kiểm tra trước thay đổi, Kế hoạch nâng cấp, Hiệu suất VM, Đối soát dữ liệu.
  Lượt nào không đọc được cấu hình của một cluster thì ICO giữ bản trước tối đa 48 giờ, không coi là HA / DRS đang tắt.
- **Admin** bật / tắt quy tắc, đổi mức và tham số ngay trên trang — áp dụng ngay vì quy tắc được đánh giá khi đọc.
- **Chấp nhận có hạn**: cho một đối tượng hoặc cả cluster, có lý do và ngày hết hạn (tối đa 1 năm). Hết hạn thì lệch hiện lại.
  Đánh dấu nhiều dòng **cùng một quy tắc** để chấp nhận một lần (ICO lưu lần lượt từng mục, báo số thành công / lỗi); thông báo có *Hoàn tác*.
  Mỗi quy tắc có mục *Cách sửa*: hướng dẫn thao tác trên vSphere, ICO không tự sửa gì.
- Inbox nguồn *Lệch cấu hình*: host / cluster mỗi lệch một mục; VM gom theo quy tắc + cluster. Sự kiện / sự cố G5 gắn CI.
  Gửi Discord: tắt mặc định, bật ở Cài đặt → Cảnh báo (nguồn *Lệch cấu hình*).
- Thẻ host / VM có khối *Cấu hình*. Báo cáo PDF + Excel ở trang và ở Trung tâm báo cáo (nhóm Sức khoẻ & cấu hình hạ tầng & phần cứng).

API: `GET /api/baseline`, `PUT /api/baseline/rules/{rule}`, `POST /api/baseline/exceptions`, `DELETE /api/baseline/exceptions/{id}`
(ghi: admin), `GET /api/baseline/report.pdf|xlsx`.

### Kế hoạch nâng cấp theo đợt (N2)

Menu **Vận hành → Sự cố & thay đổi → Kế hoạch nâng cấp** (`#/incidents/rollout`, chi tiết `?id=N`). **ICO không thực thi nâng cấp — chỉ lập lịch và theo dõi** (không chạy vLCM, không OME update job, không maintenance mode). Chỉ đọc dữ liệu đã đồng bộ; không áp bộ lọc owner.

**Làm một đợt**: (1) *Lập kế hoạch* → *Xem trước* (host trùng kế hoạch khác: *Bỏ các host trùng và tính lại*) → *Lưu*; (2) trước đêm của đợt bấm *Mở cửa sổ bảo trì*
(hỏi lại, có *Hoàn tác*); (3) làm xong đánh dấu host lỗi / bỏ qua; ICO tự xác nhận host đã đạt ở lần đồng bộ sau. Đợt đã qua giờ mà host chưa đạt hiện *Quá giờ, chưa xong*.

**Lập kế hoạch** (admin): chọn phạm vi *ESXi*, *Firmware Dell* hoặc cả hai, ngày bắt đầu, các thứ trong tuần (theo ngày bắt đầu đêm, giờ Việt Nam), giờ bắt đầu / kết thúc (kết thúc ≤ bắt đầu = sang ngày hôm sau), phút mỗi host (mặc định 90), tối đa host mỗi đêm (mặc định 4) và *Thí điểm*. Bấm *Xem trước* rồi *Lưu kế hoạch*.
- **Host cần nâng cấp**: host ESXi của vCenter VMware có VMSA chưa vá, dòng ESXi hết hỗ trợ (EoGS mức CẢNH BÁO / VƯỢT NGƯỠNG; chọn *Dòng ESXi đích*) hoặc linh kiện Dell cũ hơn baseline OME (ghép theo service tag), hoặc lệch image vLCM của cluster. Host không cần nâng cấp bị loại và được đếm.
- **vLCM (chỉ đọc)**: mỗi 6 giờ ICO đọc *kết quả Check compliance gần nhất* mà vCenter đã có cho từng cluster dùng image (GET `/api/esx/settings/clusters/{cluster}/software/compliance`); ICO **không bao giờ chạy** Check compliance. Host lệch base image / add-on / thành phần → lý do ở phạm vi ESXi; lệch gói hỗ trợ phần cứng (HSP) → lý do ở phạm vi Firmware; chữ lý do có “kiểm lúc dd/mm/yyyy”. Kết quả có build base hiện tại khác build ESXi của kiểm kê bị coi là lỗi thời và bỏ qua. Host *incompatible* (image không áp được, kể cả image thấp hơn bản đang chạy) không vào kế hoạch mà được đếm trong dòng ghi chú vLCM trên trang. Dòng ghi chú còn nêu vCenter chưa có quyền *Image Privileges → Read*, cluster chưa có kết quả (dùng baseline hoặc chưa chạy Check compliance), cluster đọc lỗi / bị cắt và host vLCM không khớp tên host kiểm kê. Dữ liệu quá 48 giờ không dùng.
- **Nhóm và song song**: nhóm theo cluster (host không cluster = nhóm riêng). *Gợi ý song song* = số host lớn nhất cùng vắng mà cluster vẫn không CẢNH BÁO / VƯỢT NGƯỠNG về sức chứa (cùng định nghĩa Kiểm tra trước thay đổi); ép về 1 khi cluster dùng vSAN, HA hoặc DRS tắt / không rõ, hoặc có VM bật chỉ nằm trên datastore local. Có thể chọn song song nhỏ hơn gợi ý.
- **Thứ tự và thí điểm**: trong nhóm, host của hệ thống ít quan trọng nhất trước, rồi ít VM bật trước. Thí điểm: đêm đầu chỉ 1 host ít ảnh hưởng nhất của toàn kế hoạch. Mỗi ô giờ hiện sức chứa còn lại khi các host của ô đó cùng vắng; đêm trùng cửa sổ bảo trì toàn bộ có ghi chú. Cùng dòng đó nêu VM bị giữ lại (định nghĩa ở *Kiểm tra trước thay đổi*, tính khi cả đợt cùng vắng); gợi ý song song không đổi theo các VM này.
- Host đã nằm trong kế hoạch đang chạy khác thì không lưu được (xem trước báo trùng).

**Trên trang**: kết luận chỉ đếm kế hoạch đang chạy. Nút *Lưu kế hoạch* khoá cho tới khi đã *Xem trước* đúng tham số hiện tại và không trùng host; lý do ghi cạnh nút.
Mỗi đợt gập lại, đợt kế mở sẵn; *Đánh dấu cả đợt* đánh dấu từng host và báo số thành công / lỗi. *Hoàn tác* chỉ có khi không host nào đã mở cửa sổ bảo trì.

**Theo dõi**: tiến độ tự cập nhật theo lần đồng bộ: *Đã xong* (build ESXi đạt đích / firmware mới hơn và OME đo sau giờ bắt đầu), *Đang chờ*, *Chưa xác nhận* (thiếu số đo, host không còn trong đồng bộ, nguồn OME lỗi; không đoán), *Bỏ qua*, *Lỗi* (admin đánh dấu tay kèm ghi chú). Firmware do OME đọc lại sau tối đa `OME_INVENTORY_HOURS` (12 giờ) nên xác nhận firmware có độ trễ; mỗi host hiện “firmware đo lúc”. Phần vLCM chỉ *Đã xong* / *Đang chờ* khi kết quả Check compliance mới hơn giờ bắt đầu của host; cũ hơn thì *Chưa xác nhận* — vào vCenter chạy Check compliance trên cluster (chưa kiểm trên vCenter thật: vCenter có tự kiểm lại sau remediate hay không; tên host trong kết quả vLCM có trùng tên kiểm kê không). Image của cluster đổi sau khi lập kế hoạch thì trạng thái ghi “image đã đổi sau khi lập kế hoạch”. Cột *Lý do mới ngoài kế hoạch* là VMSA / linh kiện cần nâng cấp phát sinh sau khi lập. Mỗi host có nút *Kiểm tra trước* mở Kiểm tra trước thay đổi đúng khung giờ. Kế hoạch đã đóng giữ trạng thái chốt của từng host.

**Cửa sổ bảo trì theo đợt** (admin, kế hoạch đang chạy): nút *Mở cửa sổ bảo trì* tạo một cửa sổ cho mỗi host chưa có (idempotent); bỏ qua host đã quá giờ bắt đầu, đã xong hoặc chưa có trong sổ CI. Đánh dấu Bỏ qua / Lỗi hoặc xoá kế hoạch xoá các cửa sổ chưa bắt đầu của host đó.

**Xuất báo cáo**: nút PDF / Excel ở trang chi tiết (`GET /api/rollout/{id}/report.pdf|xlsx`, cùng số với trang): đầu trang, tiến độ, runbook, host theo từng đợt; PDF vào Kho báo cáo. Có lối tắt ở Trung tâm báo cáo.

**Quyền**: xem = mọi người dùng bản đầy đủ; lập, đánh dấu, đóng, xoá, mở cửa sổ = admin (có audit).

API: `GET /api/rollout`, `POST /api/rollout/preview`, `POST /api/rollout`, `GET /api/rollout/{id}`, `POST /api/rollout/{id}/close`, `DELETE /api/rollout/{id}`, `POST /api/rollout/items/{id}/mark`, `POST /api/rollout/{id}/waves/{đợt}/maintenance`.

### Vòng đời & bản vá (ICO v2 G9b)

Menu **Tài sản & Tuân thủ → Bảo mật & tuân thủ → Vòng đời & bản vá** (`#/security/lifecycle`). ICO không tải gì từ Internet: hai bảng tham chiếu do admin nhập.

**Bảng EoGS** (hết hỗ trợ chung): mỗi dòng là sản phẩm (ESXi / vCenter) + dòng phiên bản (`8.0`, `7.0`, hoặc chi tiết hơn `8.0.3` — dòng
dài nhất khớp thắng) + ngày EoGS, EoTG. Thêm tay trên trang hoặc nhập .xlsx theo *File mẫu* (thay cả bảng).
- Mức: đã qua EoGS → VƯỢT NGƯỠNG; còn ≤ 180 ngày → CẢNH BÁO; ≤ 365 ngày → THEO DÕI.
- Phiên bản không có dòng nào trong bảng hiện *chưa có trong bảng* (không cảnh báo).
- Kế hoạch ngân sách: host / vCenter hết hỗ trợ trước cuối năm tài chính sinh một dòng Capex “Nâng cấp ESXi / vCenter hết hỗ trợ <năm>”
  (nguồn *Hết hỗ trợ ESXi / vCenter*, nhập giá trong kế hoạch).

**Bảng VMSA**: mã, CVSS, sản phẩm, dòng phiên bản, build đã vá. Đối tượng **chưa vá** khi cùng dòng phiên bản và build hiện tại < build đã vá
(bằng là đã vá). Mức theo CVSS: ≥ 9 VƯỢT NGƯỠNG, ≥ 7 CẢNH BÁO, còn lại THEO DÕI. Build ESXi lấy từ kiểm kê; build vCenter từ `about` của
vCenter (cùng phiên đồng bộ, chỉ đọc).

**Tuổi phơi nhiễm và hạn vá**: mỗi VMSA chưa vá có số ngày phơi nhiễm = hôm nay − ngày công bố (ICO không lưu ngày host bắt đầu thiếu
bản vá nên đây là mức tối đa; không có ngày công bố thì để trống) và hạn vá = ngày công bố + 14 ngày (CVSS ≥ 9) / 30 ngày (≥ 7) /
90 ngày (còn lại). Quá hạn hiện pill *Quá hạn* trên trang, chữ “Quá hạn” trên PDF; thẻ *Quá hạn vá* ghi VMSA cũ nhất. Mức cảnh báo ở
Inbox vẫn theo CVSS (không đổi sự kiện / Discord). KPI 12 tháng thêm *Host / vCenter đã vá hết VMSA* (% đối tượng có build đọc được, thuộc dòng phiên bản có ít nhất một VMSA
trong bảng, không còn VMSA chưa vá; dòng phiên bản bảng không phủ thì không tính; trống khi chưa có) và *Linh kiện Dell có firmware đạt baseline*
(% linh kiện của nguồn OME đang cấu hình ở trạng thái ok trên ok + cần nâng + cần hạ; không baseline / không rõ không tính) —
bằng chứng ISO A.8.8.

**Chứng chỉ TLS**: vCenter, từng host ESXi (443), NetBackup (1556), Dell OME, storage, GestióIP, ServiceDesk Plus và `PUBLIC_URL` của ICO.
- Đọc bằng TLS handshake, không gửi request nào; mỗi ngày một lần ở pod leader (admin bấm *Đọc lại chứng chỉ* để đọc ngay).
- Mức: hết hạn hoặc ≤ 30 ngày → VƯỢT NGƯỠNG, ≤ 60 → CẢNH BÁO, ≤ 90 → THEO DÕI. Không đọc được (chặn mạng, cổng đóng) chỉ hiện trên
  trang, không cảnh báo. Nguồn DEMO dùng chứng chỉ giả.

Inbox nguồn *Vòng đời & bản vá* (EoGS gom theo dòng phiên bản, VMSA theo mã, chứng chỉ theo máy chủ) → sự kiện / sự cố; Discord bật
mặc định từ mức VƯỢT NGƯỠNG (Cài đặt → Cảnh báo). Chế độ DEMO tự nạp bảng EoGS / VMSA mẫu (ghi “mẫu demo”) khi hai bảng còn trống.

API: `GET /api/lifecycle`, `POST /api/lifecycle/scan`, `POST /api/lifecycle/import/{eogs|vmsa}`, `POST /api/lifecycle/eogs`,
`DELETE /api/lifecycle/{eogs|vmsa}/{id}` (ghi: admin), `GET /api/lifecycle/template/{eogs|vmsa}.xlsx`, `GET /api/lifecycle/report.pdf|xlsx`.

### Hiệu suất VM (ICO v2 G9c, VP-2, VP-3)

Menu **Vận hành → Capacity → Hiệu suất VM** (`#/capacity/contention`). Khác % ngưỡng overcommit ở tab Capacity
(tài nguyên **cấp phát**): trang này đo VM / host có **thật sự phải chờ** tài nguyên không, nêu nguyên nhân và việc nên làm.
Trang lọc theo vCenter đang chọn; *Theo cluster* và *Bản đồ nhiệt* mặc định gập; nút *Xuất báo cáo* gom Excel danh sách và Kế hoạch PDF / Excel.

- Mỗi lần đồng bộ vCenter, ICO đọc `PerformanceManager.QueryPerf` (chỉ đọc) mức realtime 20 giây, lấy trung bình 15 phút gần nhất, theo lô
  50 đối tượng / lời gọi. VM đang bật, vCPU lớn trước, tối đa `PERF_MAX_VMS` (mặc định 2.000) và `PERF_BUDGET_SECONDS` (90 giây) mỗi vCenter;
  phần bị cắt được đếm, không âm thầm bỏ.
- Trong thời gian còn lại của `PERF_BUDGET_SECONDS`, ICO đọc thêm `cpu.usage.average` của 60 phút gần nhất (host chỉ giữ 1 giờ số realtime), lưu một dòng mỗi VM
  mỗi ngày (`vm_cpu_day`, giữ 30 ngày). Số này không đổi mức nghẽn, chỉ dùng cho đề xuất giảm vCPU ở Dọn rác hệ thống.
- Chỉ số VM: **CPU ready %** = ms ready trong mẫu 20 s / (20.000 × số vCPU) × 100 (vd 1.600 ms trên 4 vCPU = 2 %), **co-stop %** (cùng công
  thức), **balloon** và **swap** (MB), **độ trễ disk** (ms, `disk.maxTotalLatency`). Host: độ trễ disk, balloon, CPU host.
- Số đo thêm để tìm nguyên nhân, không đổi mức: **bị CPU limit giữ lại %** (`cpu.maxlimited`; CPU ready của vCenter đã gồm phần này nên ICO trừ ra),
  RAM đang hoạt động, **gói mạng rớt %** (chỉ tính khi có từ 10.000 gói trong 15 phút), và trên host là độ trễ từng LUN tách *thiết bị* (mảng, SAN) và
  *hàng đợi trong host*. vCenter không trả số nào thì ICO ghi *chưa đo được*, không coi là 0.

| Chỉ số | THEO DÕI | CẢNH BÁO |
|---|---|---|
| CPU ready | ≥ 5 % | ≥ 10 % |
| Co-stop | ≥ 3 % | ≥ 6 % |
| Độ trễ disk | ≥ 20 ms | ≥ 50 ms |
| Balloon | > 0 trong ≥ 3 lần đồng bộ liên tiếp | — |
| Swap | — | > 0 trong ≥ 3 lần đồng bộ liên tiếp |
| Cluster | — | ≥ 20 % số VM đã đo ở mức THEO DÕI trở lên |

- Lịch sử lưu trong `metrics` (CPU ready, co-stop, độ trễ mỗi VM; độ trễ, balloon mỗi host), tự gộp theo giờ / ngày: bấm một dòng để xem
  xu hướng 7 / 30 ngày.
- **Bản đồ nhiệt**: mỗi lần đồng bộ ICO ghi thêm 3 chỉ số theo cluster từ chính lượt đọc trên (không đọc vCenter thêm): CPU ready p95,
  co-stop p95 (hạng gần nhất trên các VM đang bật) và % VM có CPU ready ≥ ngưỡng theo dõi. Panel *Bản đồ nhiệt* vẽ cluster (hàng) × giờ
  (cột; khoảng dài thì gộp theo giờ / ngày), chọn chỉ số và 1 / 7 / 30 ngày; ô chạm ngưỡng theo dõi có ▲; bấm ô để lọc bảng VM theo cluster.
  *Xem bảng* cho trung bình / lớn nhất / số điểm vượt ngưỡng (mặc định mở ở màn hình ≤ 480 px). Chưa có điểm nào thì panel báo trống
  cho tới lần đồng bộ vCenter tới. API: `GET /api/contention/heatmap?metric=readyP95|costopP95|contendedPct&days=`.
- Inbox nguồn *Hiệu suất VM*: mỗi cluster cảnh báo một mục (VM nghẽn là sự kiện bên trong), cộng VM / host mức CẢNH BÁO ngoài các
  cluster đó. Gửi Discord tắt mặc định (Cài đặt → Cảnh báo). Thẻ VM / host có khối *Hiệu suất*.

**Bốn nhóm** (một VM có thể ở nhiều nhóm): *Đang chậm* (mức từ THEO DÕI, cả host) · *Thiếu tài nguyên* (ICO đề xuất tăng vCPU / RAM, hoặc VM bị limit thấp hơn
cấu hình) · *Thừa tài nguyên* (có đề xuất giảm vCPU / RAM, đúng danh sách của Dọn rác hệ thống) · *Tất cả*.

**Vì sao VM chậm?** Bấm một VM (hoặc mở thẻ VM) để xem nguyên nhân kèm số liệu và việc nên làm. *Số đo rõ* = số đo chỉ thẳng nguyên nhân; *có thể* = cần kiểm tra thêm.

| Nguyên nhân | Dấu hiệu |
|---|---|
| CPU limit giữ lại | Bị giữ lại ≥ 1 % thời gian (≥ 5 % là số đo rõ) |
| CPU limit của resource pool | Bị giữ lại ≥ 1 % thời gian và một pool chứa VM dùng từ 90 % CPU limit của nó; số đo rõ khi ≥ 5 % và VM không đặt limit riêng |
| Memory limit của resource pool | Balloon / swap ≥ 3 lần đồng bộ liên tiếp và một pool chứa VM dùng từ 90 % memory limit của nó; số đo rõ khi host không balloon |
| Quá nhiều vCPU | Co-stop ≥ 3 %, từ 4 vCPU, và CPU 30 ngày cho phép giảm |
| Chờ CPU của host | CPU ready còn ≥ 5 % sau khi trừ phần do limit; số đo rõ khi đo được phần limit và CPU host ≥ 80 % |
| Thiếu vCPU | ≥ 5 ngày trong 30 ngày có từ hai khung 30 phút CPU VM ≥ 80 %, không phải chờ host |
| Thiếu RAM | Balloon / swap ≥ 3 lần đồng bộ liên tiếp, memory limit thấp hơn RAM cấp, hoặc RAM trong HĐH đỉnh ≥ 90 % (Zabbix) |
| Storage chậm | Độ trễ disk ≥ 20 ms; đoạn chậm (mảng, QoS, giữa host và mảng, hàng đợi trong host ≥ 2 ms) lấy từ datastore chậm nhất của VM, xem *Đường đi storage* |
| IOPS limit trên đĩa | Đĩa có đặt IOPS limit, và VM chạy từ 90 % limit trên datastore đó, hoặc VM đang chậm mà chưa đo được IOPS. Đã đo và còn xa limit thì không nêu. Luôn là *có thể* |
| Snapshot | VM đang chậm và có snapshot cũ hơn 7 ngày, hoặc vCenter báo disk cần gộp |
| Mạng rớt gói | ≥ 0,1 % gói rớt trong ≥ 3 lần đồng bộ liên tiếp |
| Vượt một NUMA node | vCPU nhiều hơn số core của một NUMA node, và VM đang chậm hoặc CPU hot-add che NUMA |
| Vừa có thay đổi | VM đang chậm và có người sửa VM trong 24 giờ trước lúc bắt đầu chậm |

**Nguyên nhân chung của nhiều VM** (đầu trang, chỉ hiện khi có): xử lý một chỗ thay vì từng VM. Bấm *Xem … VM* để lọc danh sách đúng các VM đó.

| Nơi chung | Khi nào nêu |
|---|---|
| Resource pool | Từ 3 VM có nguyên nhân *CPU limit* / *Memory limit của resource pool* và chỉ vào cùng một pool, chiếm từ 20 % số VM đo được trong pool |
| Host mất đường tới LUN | Từ 3 VM trên một host chờ disk ≥ 20 ms ở datastore mà host đang mất từ nửa số đường, hai lần đọc cách nhau ≥ 30 phút đều thấy. Luôn là *có thể* |

- Không nêu host mất đường khi số đo cho thấy chậm ở mảng hoặc do QoS, hay khi VM ở host khác cũng chậm ở đúng datastore đó mà host ấy không mất đường (hoặc chưa đọc được đường).
- Volume chậm, host hết CPU và cluster nghẽn đã có mục riêng nên không lặp ở đây. Uplink vật lý chưa xét: ICO chưa đọc số gói rớt của từng card mạng.
- Khối này ẩn khi lọc theo owner: pool và host là chung, chỉ nhìn VM của vài owner thì không tính đúng tỷ lệ.

- IOPS limit: vCenter chỉ cho số IOPS theo VM và datastore, không theo đĩa, nên VM có nhiều đĩa chung datastore thì ICO không nói được đĩa nào chạm limit. ESXi tính một lệnh lớn hơn
  32 KB thành nhiều lệnh, nên ICO xét cả MB/s. ICO chỉ thấy limit đặt trên đĩa; limit đặt qua storage policy có thể không hiện.
- Ngưỡng 0,1 % gói rớt và 2 ms hàng đợi host do ICO chọn, không phải ngưỡng Broadcom công bố.
- Resource pool: xét mọi pool từ VM lên tới gốc, bỏ pool gốc ẩn của cluster (limit của nó chỉ là sức chứa cluster). vSphere chia limit của pool cho từng host nên pool chưa đầy vẫn có thể giữ VM:
  khi đó ICO nêu tên pool và mức dùng ở dòng *CPU limit giữ lại* để người vận hành tự xem.
- Đề xuất tăng luôn là *có thể*: owner xác nhận ứng dụng cần thêm thì mới tăng. Số vCPU đề xuất đưa lúc bận nhất về dưới 70 %, tối đa gấp đôi.
- VM đang bị limit, thiếu RAM hoặc storage chậm thì **chưa được đề xuất giảm vCPU** (điều kiện ở *Chưa xét giảm vCPU*, mục Dọn rác hệ thống).
- Không cần thêm quyền vCenter: vẫn là `QueryPerf` và đọc thuộc tính bằng tài khoản chỉ đọc hiện có.

**Kế hoạch tối ưu của từng VM** (khung chi tiết và thẻ VM) gộp nguyên nhân chậm với đề xuất dọn rác thành các bước theo thứ tự:

1. VM tắt lâu / không dùng: thu hồi cả VM, không có bước nào khác.
2. Xoá snapshot cũ, gộp disk. 3. Gỡ CPU limit / IOPS limit / memory limit, nâng limit của resource pool.
4. Các việc cần tắt VM (vCPU, RAM, CPU hot-add) làm trong một lần tắt.

- Tiền tiết kiệm lấy đúng từ Dọn rác hệ thống nên tổng hai trang bằng nhau với cùng một tập VM; chi phí thêm khi tăng vCPU / RAM để riêng, không trừ vào phần tiết kiệm.
- Xếp hạng: VM đang chậm hoặc có việc giúp giảm nghẽn đứng trước, sau đó theo số tiền. VM trùng tên trong một vCenter không có kế hoạch vì số đo không tách được.
- *Kế hoạch PDF* / *Kế hoạch Excel* ở đầu trang, cũng có ở Trung tâm báo cáo: kế hoạch từng VM, VM chưa xét giảm vCPU, trước / sau khi cắt. Theo bộ lọc Owner.
- ICO chỉ đề xuất, không tự thay đổi VM.

API: `GET /api/contention`, `GET /api/contention/plan.pdf|xlsx`, `GET /api/contention/summary`, `GET /api/contention/history?kind=vm|host&name=&vc=&days=`.

### Phát hiện bất thường (AD)

ICO học mức tăng dung lượng thường ngày của **từng** datastore, mảng storage và client backup, rồi báo khi có ngày tăng lệch hẳn, kể cả
khi còn xa ngưỡng %. Chỉ dùng số ICO đã lưu, không gọi thêm tới vCenter / NetBackup / mảng.

- **Bật**: Cài đặt → Cảnh báo → *Phát hiện bất thường* (admin), chọn độ nhạy rồi *Lưu và quét*. Mặc định **tắt**. Bảng thử cho biết 14 ngày qua
  mỗi độ nhạy sẽ báo bao nhiêu mục, kèm tối đa 10 ví dụ ở độ nhạy Vừa; số thử giữ 6 giờ. Nếu thời gian lưu số theo giờ chỉ còn 35 ngày
  thì các ngày đầu của bảng thử có nền ngắn hơn, số là gần đúng.
- **Một ngày** tính từ 12:00 trưa đến 12:00 trưa hôm sau (giờ Việt Nam), nên một đêm không bị cắt đôi. ICO xét 4 ngày gần nhất.
- **Datastore / mảng**: so với 28 ngày trước đó, cần ít nhất 14 ngày có số. Báo khi mức tăng vượt đồng thời: trung vị + k lần độ lệch, 1,2 lần
  ngày tăng lớn thứ hai (việc lặp lại hằng tuần không bị báo), và mức tối thiểu của độ nhạy. Ngày đổi dung lượng datastore thì bỏ qua.
  Tăng bất thường nhiều ngày liền là một mục, giữ tới 7 ngày; lâu hơn thì coi là nếp mới và dự báo đầy ở trang Datastore tiếp nhận.
- **Backup**: tổng dung lượng job thành công mỗi đêm, tách bản Full và bản Incremental. Cần 4 đêm Full hoặc 10 đêm Incremental. Bản Incremental
  sau vài đêm không chạy (lỗi hoặc cuối tuần) được chia đều cho số đêm nó gộp. Việc lớn hằng tháng đã thấy ít nhất hai lần trong 125 ngày thì không báo.

| Độ nhạy | Datastore tăng ít nhất | Mảng | Backup |
|---|---|---|---|
| Thấp | 200 GB và 10 % dung lượng | 200 GB và 5 % | gấp 5 lần và hơn 200 GB |
| Vừa | 100 GB và 5 % | 100 GB và 2,5 % | gấp 3 lần và hơn 100 GB |
| Cao | 50 GB và 3 % | 50 GB và 1,5 % | gấp 2 lần và hơn 50 GB |

- **Mức**: THEO DÕI; lên CẢNH BÁO khi ngày kế tiếp vẫn tăng ít nhất một nửa và cứ thế thì đầy trong 3 ngày, hoặc bản Incremental gấp từ 10 lần
  thường lệ (kiểm tra mã hoá hàng loạt trước). Không có mức VƯỢT NGƯỠNG: đây là dấu hiệu cần xem, không vào Sự cố, SLA hay Điểm sức khoẻ.
- **Bằng chứng**: mục datastore liệt kê tối đa 5 VM (kèm IP) tăng nhiều nhất, mới tạo hoặc vừa chuyển đến datastore đó.
- **Tự hết**: khi datastore / mảng trả lại ít nhất nửa phần đã tăng, hoặc khi ngày đó ra khỏi 4 ngày đang xét. Vì vậy tin “Đã hết” ở kênh không có
  nghĩa là đã có người xử lý. Tắt tính năng thì mọi mục đang mở đều hết.
- Gửi ra kênh: nguồn *Bất thường* ở Cài đặt → Cảnh báo, mặc định tắt. Leader quét mỗi giờ; quá 6 giờ không quét được thì Inbox báo nguồn lỗi.

API (admin): `GET /api/settings/anomaly`, `PUT /api/settings/anomaly` `{sensitivity: off|low|medium|high}`.

### Backup → Chẩn đoán lỗi

Các khối *Chẩn đoán* đứng trước, heatmap ở dưới. Trang có heatmap client × ngày (cùng số với cột 14 ngày, 30 client lỗi nhiều nhất; bấm ô để đổi ngày xem).

Menu **Vận hành → Backup → Chẩn đoán lỗi** (`#/backup/diagnose`, cần module Backup). Trả lời câu "hôm nay vì sao nhiều job backup lỗi". Chọn máy chủ NetBackup (ô ở đầu trang) và ngày (giờ VN, tối đa 30 ngày trước); *PDF* / *Excel* xuất đúng ngày đang xem, cũng có ở Trung tâm báo cáo (ngày = hôm nay).

- **Cách đọc**: dòng kết luận, ba số (job leaf, job lỗi, client lỗi), rồi mỗi *chẩn đoán* một dòng: mức (4 bậc), nguyên nhân, độ tin cậy, nhóm · phạm vi (media server hoặc storage unit), số job / client, giờ lỗi đầu – cuối. Bấm dòng để xem bằng chứng, dòng thời gian, mã lỗi, việc cần làm và job mẫu (có cột IP). Lỗi không thành cụm nằm ở mục *Lỗi rải rác*.
- **Chẩn đoán là gì**: cụm lỗi cùng nhóm nguyên nhân và cùng phạm vi, vượt **mức nền 14 ngày trước** (≥ 2 lần trung bình ngày và ≥ 5 job), hoặc ≥ 3 client cùng phạm vi lỗi trong 2 giờ. Job đếm ở cấp thực thi, retry thành công không tính là lỗi.
- **Ba bậc tin cậy**: *Khớp phạm vi + thời gian* (vd job lỗi 129 trên storage unit mà disk pool của nó đang ≥ ngưỡng dừng ghi ở snapshot gần giờ lỗi); *Chỉ khớp mã lỗi*; *Trạng thái hiện tại, không chắc lúc lỗi*. Mọi bằng chứng có giờ đo.
- **Try-log**: ICO đọc try-log của một job lỗi đại diện mỗi cụm. Tài khoản NetBackup chỉ đọc cần quyền RBAC **View** trên job; thiếu quyền thì bằng chứng try-log vắng và hệ thống ghi cảnh báo, đồng bộ vẫn chạy.
- **Phân tích sâu bằng AI**: nút trong từng chẩn đoán, tác vụ `backup_diagnose` **mặc định tắt** (bật ở Cài đặt → AI & MCP). Kết quả là đề xuất, kiểm chứng trước khi làm.
- **Phần cứng Flex**: khi nguồn Flex ghép được NetBackup và media server của cụm lỗi chạy trên một node Flex, chẩn đoán kèm bằng chứng *Phần cứng Flex* (tối đa 5): linh kiện đang lỗi hợp nhóm lỗi (ổ đĩa / RAID / enclosure cho Storage; card mạng / cổng cho Client / mạng; nguồn, quạt, nhiệt độ không gắn nhóm nào), node không phản hồi, hoặc không đọc được sức khoẻ phần cứng. Chỉ là bằng chứng: không đổi nguyên nhân hay độ tin cậy; lỗi có từ trước giờ lỗi ghi *không chắc liên quan*.
- Lọc theo Owner: chỉ hiện chẩn đoán có job của client thuộc VM đang chọn; số job / client toàn cục giữ nguyên.

### Backup → Flex Appliance

Menu **Vận hành → Kho backup & DR → Flex Appliance** (`#/backup/appliance`, cần module Backup). Đọc từ nguồn Veritas Flex Appliance (Cài đặt → Kết nối nguồn dữ liệu, chỉ đọc). Mỗi nguồn gồm:

- **Nhận định**: vài câu ngắn theo mức (4 bậc): không đọc được phần cứng (mã + từ ngày), số linh kiện lỗi theo loại, cấp phát vượt ngưỡng (kèm phần còn trống, có thể âm), dự báo đầy, dữ liệu phần cứng cũ > 2 giờ, token API sắp hết hạn (≤ 14 ngày), instance không ONLINE.
- **Sơ đồ phần cứng**: mỗi node một khung, mỗi enclosure một khối, mỗi linh kiện một ô tô theo mức (kèm ký hiệu + nhãn); linh kiện bình thường được gập lại (*N bình thường*). Trạng thái hãng ghi kèm nghĩa, vd *Failed (Lỗi)*. Thứ tự ô là thứ tự Flex trả về, **không** phải vị trí khe vật lý. Bấm ô để xem State / Status / từ khi nào / thuộc tính. Node Flex báo lỗi phần cứng (vd `V-476-0-30002`: appliance đang thu thập dữ liệu) hiện khung cảnh báo thay cho lưới, vì trong thời gian đó lỗi quạt / nguồn / ổ đĩa không được báo.
- **Dung lượng**: cấp phát so với dung lượng vật lý (thanh có thể vượt 100 %), xu hướng 30 ngày và dự báo đầy (hồi quy tuyến tính, cần ≥ 3 ngày lịch sử), volume theo instance, và disk pool NetBackup cùng domain. Ghép NetBackup: nguồn NetBackup có host cùng tên ngắn với hostname instance `NetBackupMaster`; không khớp thì trang ghi cần thêm nguồn nào.
- **Vấn đề**: mỗi lý do khiến mức khác AN TOÀN; *Chi tiết* mở dòng thời gian (từ kho sự kiện), số đo, **Job lỗi cùng thời gian** (job lỗi trên media server của node từ 1 giờ trước lúc bắt đầu, so mức nền 14 ngày trước; lọc theo Owner nếu đang chọn) và việc cần làm. Đây là tương quan thời gian, chưa chứng minh nguyên nhân; việc cần làm không gợi ý lệnh ghi trên appliance.
- **Phân tích & đề xuất** (chỉ hiện khi đã ghép NetBackup): mỗi node một khối. Đếm **job lỗi** (job lá, status lỗi) trên media server của node trong 14 ngày giờ VN, gom theo *nhóm lỗi × phạm vi* (storage unit nếu là lỗi lưu trữ, ngược lại media server) như trang Chẩn đoán lỗi: số job 7 ngày, 7 ngày trước, số client, mã chính, ngày đỉnh (bấm để mở Chẩn đoán lỗi đúng ngày đó, `#/backup/diagnose?day=`). **Xu hướng**: 7 ngày qua so với 7 ngày trước — *Tăng* khi ≥ max(1,5 lần, +5 job), *Giảm* khi ≤ một nửa và ít hơn ≥ 5 job, còn lại *Ổn định*; thiếu một ngày đồng bộ NetBackup nào trong 14 ngày thì ghi "Chưa đủ dữ liệu". **Việc nên làm** theo luật: pool đầy / DOWN, pool của node có mức khác AN TOÀN theo ngưỡng disk pool ở Cài đặt (đã chạm / sắp chạm ngưỡng dừng ghi), linh kiện lỗi, không đọc được phần cứng, số job lỗi tăng, instance không ONLINE, mã 196 tăng (gợi ý xem xét lịch). **Nguyên nhân khả dĩ** chỉ dựa trên trạng thái disk pool *hiện tại* hoặc mã lỗi, nên độ tin cậy là "Trạng thái hiện tại, không chắc lúc lỗi" hoặc "Chỉ khớp mã lỗi" (cùng nhãn trang Chẩn đoán lỗi); quạt / nguồn / ổ đĩa là bằng chứng đi kèm, **không** được gọi là nguyên nhân (NB-F1). Cột *Tới ngưỡng dừng ghi* nằm ở bảng disk pool của khối Dung lượng; chưa ghép được pool NetBackup thì mỗi node có bảng riêng. Giới hạn: job lỗi chưa trừ job chạy lại thành công (số có thể cao hơn trang Chẩn đoán lỗi), job lỗi trước khi ghép được media server không được đếm, instance HA có thể xuất hiện ở cả hai node.

Giới hạn: Flex chỉ cho biết dung lượng **cấp phát** của volume, không cho biết phần đã dùng (xem disk pool NetBackup). Lỗi linh kiện đã hết không còn dấu ở mức linh kiện; lịch sử mức của node nằm ở Vận hành → Sự cố. Media server ghép với job theo tên ngắn của hostname instance. Nút *PDF* / *Excel* trên trang (và thẻ Flex Appliance ở Trung tâm báo cáo) xuất cùng số liệu: nhận định, phân tích & đề xuất (Excel: sheet *Phân tích*, *Đề xuất*), dung lượng, vấn đề, linh kiện không bình thường, volume, instance kèm IP, disk pool.

Lỗi 401 / 403 khi đọc Flex: ICO ghi *Flex từ chối token* kèm lý do — token đã hết hạn (đọc từ hạn ghi trong token) hoặc là predefined token, bị thu hồi / sai / tài khoản tạo token không có quyền xem appliance — và thông điệp Flex trả về. ICO cần **personal API token** của một tài khoản chỉ xem; không dùng *Settings → Predefined API tokens*: Metrics token chỉ đọc được số đo hiệu năng (403 với `/v1/nodes`), Support token có quyền tạo / xoá gói log (quyền ghi, trái quy tắc chỉ đọc). Cách xử lý: tạo personal API token mới bằng tài khoản có quyền xem, dán lại ở Cài đặt → Kết nối nguồn dữ liệu.

API: `GET /api/flex?source=`, `GET /api/flex/issues/{id}?source=`.

### Khôi phục & DR (ICO v2 G9d)

Menu **Vận hành → Backup → Khôi phục & DR** (`#/backup/dr`, cần module Backup). Bằng chứng cho ISO 27001 A.5.30 / A.8.13.

- **RPO theo mức quan trọng**: Cài đặt → Ngưỡng backup, ô *RPO theo mức quan trọng* (mặc định `24,24,48,168` giờ cho mức 1–4). Client backup của
  VM thuộc một hệ thống lấy RPO nhỏ nhất trong: lịch backup của hệ thống (nếu có) và mức quan trọng. VM chưa thuộc hệ thống giữ *RPO mục tiêu*
  như cũ.
- **Bản backup khôi phục được**: sau mỗi lần đồng bộ NetBackup, ICO đọc catalog 8 ngày gần nhất (`GET /catalog/images`, chỉ đọc) — bản mới
  nhất còn hạn của từng client. **Immutable**: một bản còn hạn nằm trên storage unit bật WORM (`GET /storage/storage-units`).
  Hệ thống mức 1–2 có VM đã backup nhưng không có bản WORM → CẢNH BÁO.
- **Sổ diễn tập khôi phục**: người có mức Thao tác ở nhóm *Backup và DR* chọn hệ thống rồi bấm *Ghi lần diễn tập* (hộp thoại; xoá có xác nhận), ghi ngày, hệ thống, VM, người thực hiện, bản backup dùng, RTO đo được, kết quả, số biên bản. Hệ thống mức
  1–2 chưa diễn tập hoặc lần gần nhất quá 12 tháng → CẢNH BÁO. Lần gần nhất *Không đạt* → CẢNH BÁO và cần diễn tập lại ngay; *Đạt một phần* → THEO DÕI.
  Kết quả *Đạt* bắt buộc có RTO đo được (từ 1 phút) và biên bản; *Đạt một phần* và *Không đạt* thì không. Lần *Đạt* ghi trước quy định này
  mà còn thiếu thì giữ nguyên và vẫn được tính; sửa được mọi ô khác, chỉ khi đổi ngày hoặc hệ thống mới phải bổ sung đủ. Sửa hoặc xoá nhầm thì
  bấm *Hoàn tác* trên thông báo vừa hiện: bản ghi về đúng như trước.
- **VCSA**: mỗi 6 giờ đọc sức khoẻ và backup file-based của từng vCenter VMware qua vSphere Automation API (mở / đóng phiên `/api/session`,
  còn lại chỉ GET; cần vSphere 7.0 U2+). Sức khoẻ đỏ → VƯỢT NGƯỠNG, vàng / cam → THEO DÕI; chưa có lịch, lần gần nhất lỗi hoặc > 7 ngày không
  có bản thành công → CẢNH BÁO. Không đọc được (quyền) chỉ hiện trên trang.
- **Đĩa không nằm trong backup VMware**: đĩa *independent persistent* và *RDM physical* không có dữ liệu trong bản backup VMware của NetBackup, dù job
  báo thành công (theo tài liệu NetBackup for VMware). ICO đọc loại đĩa từ vCenter, xem job backup thành công 30 ngày dưới tên, hostname và IP của VM rồi kết luận:
  - *Chưa thấy cách backup khác*: chỉ có job policy VMware. Kiểm lại với owner; cần giữ dữ liệu thì cài NetBackup client trong VM hoặc bỏ chế độ independent.
  - *Có backup loại khác*: có thêm policy khác (SQL, Oracle, Windows…), kiểm lại có gồm đĩa này.
  - *Không kiểm được*: không có job VMware khớp riêng VM này.
  Danh sách chỉ để kiểm, không có mức cảnh báo và không đổi RPO, mức của hệ thống hay điểm ransomware. ICO không thấy: đĩa bị loại trong policy, ổ iSCSI gắn trong HĐH,
  backup chạy dưới tên cluster / listener của ứng dụng. Thẻ VM có cùng thông tin ở mục Backup; mục Đường đi storage liệt kê mọi đĩa ảo (GB, loại, datastore, IOPS limit).
- Inbox nguồn *Khôi phục & DR* (gửi Discord mặc định từ CẢNH BÁO); khung chi tiết hệ thống ở Hệ thống & Owner (`#/systems?id=`) có khối DR từng VM.
- DEMO: khi chưa có hệ thống nào, tạo 2 hệ thống mẫu (mức 1, 2) và một lần diễn tập cũ để trang có ví dụ.

Kế hoạch diễn tập: hạn của hệ thống mức 1–2 = lần diễn tập gần nhất + 365 ngày (chưa diễn tập = quá hạn ngay; `dr/rules.drill_due`). Trang có khối
*Sắp đến hạn diễn tập* (≤ 60 ngày hoặc quá hạn); Trang chủ → Lịch việc có mốc *Diễn tập khôi phục* (quá hạn đỏ, ≤ 30 ngày cam, ≤ 60 ngày vàng; khi module Backup bật).
Trong hộp thoại ghi diễn tập, VM và bản backup dùng được điền sẵn từ VM của hệ thống có bản khôi phục mới nhất (chữ đã gõ được giữ nguyên).

API: `GET /api/dr`, `POST /api/dr/drills`, `PUT` / `DELETE /api/dr/drills/{id}`, `POST /api/dr/drills/{id}/restore` (hoàn tác sửa / xoá, 24 giờ; ghi: mức Thao tác), `GET /api/dr/report.pdf|xlsx`.

**Lệch job và catalog** (UI13): VM có bản trong catalog nhưng không khớp job thành công gần nhất trong 30 ngày — bản catalog cũ hơn job quá
36 giờ hoặc mới hơn job quá 12 giờ — được ghi trên dòng hệ thống, dòng VM và ở kết luận. Kiểm tra trên NetBackup
trước khi dựa vào bản đó. Chỉ có ở trang, không ở PDF / Excel.

#### Điểm khôi phục của một VM và giả định policy mới

**Backup → Client & RPO** → chọn client → **Điểm khôi phục & giả định**, hoặc nút cùng tên ở khối Backup trên thẻ VM
(khi VM khớp một client backup).

- **Điểm khôi phục hiện có**: lần đầu ICO đọc catalog 400 ngày (`GET /catalog/images`, chỉ đọc) và lưu mọi image còn hạn (bảng
  `backup_image`). Các lần đồng bộ sau chỉ đọc từ một ngày trước image mới nhất đã lưu (ít nhất 8 ngày), thêm image mới và xoá image hết hạn. Lịch 6 tuần đánh dấu từng bản Full / Incr theo schedule. Bấm một ngày để xem bản khôi phục cần những image nào
  (Full gốc + các Incremental differential; Cumulative chỉ cần Full) và dung lượng phải đọc. Image trong chuỗi đã hết hạn → *Gãy chuỗi*.
  Các tháng trước lịch hiện ở *Điểm khôi phục dài hạn*. Đầu hộp thoại có dung lượng VM (vCenter), dung lượng backup còn hạn, số điểm
  khôi phục và dung lượng đọc khi restore xấu nhất. VM khớp client theo tên, hostname khách hoặc IP, như ở Độ phủ VM.
- **Baseline lấy từ backup thật**: dung lượng = bản Full mới nhất trong catalog; tỷ lệ thay đổi mỗi ngày = trung vị các Incremental
  so với Full trước nó (Cumulative chia số ngày từ Full). Catalog chưa có Full thì lấy job backup thành công 45 ngày gần nhất. Không có
  bản Full nào thì dùng dung lượng đã dùng của VM.
- **Giả định policy mới**: sửa schedule (tên, Full / Differential / Cumulative, lặp theo thứ / ngày trong tháng / thứ của tuần N,
  giờ, số ngày giữ), bấm *So sánh*. Policy hiện tại và policy giả định cùng chạy trên baseline đó. Bảng so sánh có cột *Thực tế (catalog)*
  để thấy mô hình của policy hiện tại có khớp catalog không. Các tiêu chí: điểm còn hạn, restore được, gãy chuỗi, điểm trong 31 ngày,
  điểm cũ nhất, RPO tối đa, dữ liệu đọc khi restore, dung lượng lưu, dữ liệu ghi mỗi năm, số Full / Incr mỗi năm. Mỗi policy có lịch
  6 tuần riêng.
- Quy tắc mô phỏng: giờ theo giờ Việt Nam. Mỗi ngày và mỗi giờ bắt đầu chỉ chạy một schedule: Full thắng Incr, sau đó schedule giữ lâu
  hơn thắng (Full tháng thay Full tuần trong cùng ngày). Dung lượng chưa tính dedup / nén. Không lưu gì và không gọi NetBackup.

API: `GET /api/dr/clients/{client}` (điểm khôi phục, VM, policy, baseline; theo bộ lọc Owner), `POST /api/dr/simulate`
(`{sizeGB, changePct, scenarios: [{name, schedules}]}`, tối đa 3 policy × 10 schedule).

### Chi phí hạ tầng theo hệ thống — showback (ICO v2 G9e)

Menu **Tài sản & Tuân thủ → Hệ thống & Owner → Chi phí (showback)** (`#/owners/showback`). Showback: cho owner / phòng ban thấy chi phí hạ tầng
mình dùng, **không** thu tiền.

- **Đơn giá nội bộ** theo năm tài chính, đồng / đơn vị / tháng: vCPU, GB RAM, GB disk (mặc định + riêng từng mảng storage đang theo dõi),
  GB backup (front-end), VM Windows (license). Quản trị Chi phí sửa trên trang; *Lưu* thay toàn bộ đơn giá của năm.
  Năm chưa có đơn giá: vCPU / RAM / disk lấy `REVIEW_UNIT_COST_*` như trước. Tiết kiệm của kỳ rà soát owner (G3b) dùng cùng bảng này.
  Ô chưa lưu để trống, placeholder ghi giá mặc định đang áp dụng (API trả `prices.saved` = khoá đã lưu của năm). *Lưu* hỏi xác nhận khi
  đổi / xoá giá đã lưu, chặn số âm / số lẻ / chữ, xong báo *Đã lưu đơn giá năm X*. Ô tiền ở Chi phí và đơn giá có dòng chữ ngay dưới
  ("= 1.250.000.000 đ · ≈ 1,25 tỷ đ") để không gõ thừa / thiếu số 0.
- **Gợi ý đơn giá** (chỉ để tham khảo): Opex hạ tầng của năm (nhóm bảo hành phần cứng, license, bảo trì DC) / 12 + Capex 5 năm gần nhất / 60,
  chia vCPU 50 % · RAM 35 % · disk 15 % theo tài nguyên đang cấp. Đơn giá dùng là số người duyệt nhập.
- **Chi phí một VM / tháng** = vCPU × giá + RAM × giá (chỉ VM đang bật) + disk cấp phát × giá tầng storage + disk đã dùng × giá backup (nếu VM
  có bản backup trong catalog) + license Windows (VM Windows đang bật). Mỗi phần làm tròn một lần (đồng).
- Gom theo **hệ thống**, **phòng ban** (của hệ thống) và **cluster**; VM chưa thuộc hệ thống nằm ở dòng *Chưa gán hệ thống* — tổng các nhóm luôn
  bằng tổng mọi VM.
- Khối **Dòng chi phí** (sankey): thành phần (CPU / RAM / Disk / Backup / License) → hệ thống → phòng ban, cộng từ chi phí từng VM của cùng báo cáo
  nên tổng bằng tổng showback. 8 hệ thống đắt nhất luôn có tên; từ hệ thống thứ 9 đến 15 chỉ có tên khi chiếm từ 3 %, phần còn lại gộp *Khác (n hệ thống)*; VM chưa có hệ thống ở nút *Chưa gán hệ thống*.
  Rê chuột xem số tiền và % tổng, bấm hệ thống để mở khung chi tiết hệ thống. *Xem bảng* hiện cùng số liệu dạng bảng; màn hình ≤ 480 px mặc định hiện bảng.
- Khung chi tiết hệ thống có khối chi phí; **cổng Owner** có cột *Chi phí hạ tầng / tháng* — owner chỉ thấy hệ thống của mình.

API: `GET /api/showback?year=`, `PUT /api/showback/prices/{năm}` (Chi phí admin), `GET /api/showback/report.pdf|xlsx?year=`,
`GET /api/owner/showback` (cổng Owner).

### Điểm sức khoẻ theo cluster / hệ thống (ICO v2 G10a)

**Trang chủ → Điều hành**, khối *Điểm sức khoẻ*; thẻ cluster (`#/entity?type=ci&id=`) và khung chi tiết hệ thống có phần phân rã.

- Trên trang Điều hành là **ma trận**: mỗi dòng một cluster (hoặc hệ thống, phần gập), mỗi cột một thành phần; số trong ô là điểm bị trừ, ô càng
  đậm càng mất nhiều so với trọng số của thành phần đó. Bấm một dòng để xem sự kiện gây trừ điểm và xu hướng 90 ngày. Đang chọn một vCenter thì
  chỉ hiện cluster của vCenter đó. Cột cuối là điểm và mức chung (điểm + overcommit + mất 1 host).
- Điểm 0–100 tính từ **sự kiện đang mở** của kho sự kiện (mọi nguồn Inbox đã gắn CI) và **sự cố đang mở**:

| Thành phần | Trọng số | Nguồn |
|---|---|---|
| Capacity & storage | 20 | capacity, datastore, snapshot, storage |
| Nghẽn tài nguyên | 15 | contention |
| Lệch cấu hình | 10 | config |
| Vòng đời & bản vá | 15 | lifecycle |
| Backup & DR | 20 | backup, dr |
| Phần cứng & alarm | 10 | sức khoẻ host, phần cứng Dell, alarm vCenter |
| Sự cố đang mở | 10 | sự cố G5 |

- Điểm trừ của một thành phần = trọng số × min(1, tổng hệ số), hệ số mỗi sự kiện: VƯỢT NGƯỠNG 0,6 · CẢNH BÁO 0,35 · THEO DÕI 0,1.
  Điểm = 100 − tổng điểm trừ. Mức: ≥ 85 AN TOÀN, ≥ 70 THEO DÕI, ≥ 50 CẢNH BÁO, còn lại VƯỢT NGƯỠNG.
- Thành phần không có nguồn (không có vCenter VMware cho nghẽn / cấu hình / vòng đời; module Backup tắt hoặc chưa có NetBackup) bị bỏ, trọng
  số chia lại cho phần còn lại — trang ghi rõ phần nào không tính.
- **Cluster** tính sự kiện của chính cluster, các host, VM trên các host đó và datastore các VM dùng. **Hệ thống** tính sự kiện của VM của
  nó, host đang chạy VM đó và cluster của host.
- *Vòng đời & bản vá*: phiên bản ESXi sắp / đã hết hỗ trợ và VMSA chưa vá tính cho cluster có host đó, mỗi mục một lần dù cluster có
  nhiều host. Trước 26/12/2026 các mục này không gắn được với cluster nào nên không trừ điểm: điểm có thể giảm từ ngày đó dù hạ tầng
  không đổi. Mục về vCenter vẫn nằm ở phần không thuộc cluster nào.
- Mỗi điểm trừ liệt kê sự kiện gây ra, bấm để mở trang nguồn. Mỗi ngày lưu một điểm (xu hướng 90 ngày).

API: `GET /api/health-score`, `GET /api/health-score/entity?ci=<id cluster>|system=<id>`.

### Cảnh báo vận hành (Cài đặt → Cảnh báo, admin)

**Cách dùng chung của các khung Cài đặt:** nút Lưu và thông báo nằm cuối khung (dính đáy khi có thay đổi chưa lưu); giá trị ngoài
khoảng bị từ chối ngay ở ô và không ghi gì. *Cảnh báo vận hành* và *Quy tắc đối soát* có ô lọc và nút *Bật cả nhóm* / *Tắt cả nhóm*.
*Ngưỡng backup* chia 4 nhóm, kiểm cả thứ tự mục tiêu ≤ nghiêm trọng; Lưu và *Về mặc định* đều hỏi lại, *Về mặc định* có *Hoàn tác*.
*Chi phí & nhắc hạn* gập thành 4 mục, có mục lục ở đầu trang.

Mỗi nguồn (Capacity, Backup, Datastore, Snapshot VM, Alarm vCenter, Cảm biến host) có: bật / tắt gửi Discord, **gửi từ mức**
(VƯỢT NGƯỠNG / CẢNH BÁO trở lên / THEO DÕI trở lên) và **kênh** (để trống = mọi kênh Discord bật "Nhận cảnh báo vận hành" ở
Cài đặt → Cảnh báo). Mặc định: Datastore và Cảm biến host từ CẢNH BÁO, còn lại VƯỢT NGƯỠNG; Capacity / Backup vẫn gửi
khi chạm mốc 90 % như trước. **Giờ im lặng** (giờ Việt Nam, vd 22:00 – 07:00): chỉ gửi VƯỢT NGƯỠNG, các tin khác và tin "Đã hết"
gửi khi hết giờ im lặng. Mỗi cảnh báo gửi một lần cho đến khi hết; thay đổi quy tắc được ghi nhật ký (`settings.alerts`).

**Kênh nhận cảnh báo** (G10b): mọi kênh ở Cài đặt → Cảnh báo có tick *Nhận cả cảnh báo vận hành* — **Discord** (giữ nguyên
như trước), **Microsoft Teams** (Incoming Webhook `…webhook.office.com` hoặc URL Workflows `…logic.azure.com` /
`…api.powerplatform.com`, tin dạng Adaptive Card), **Slack** (Incoming Webhook `https://hooks.slack.com/services/…`), **Telegram**
(bot token từ @BotFather + Chat ID của nhóm / kênh, gửi qua `api.telegram.org`) và **email** (người nhận cố định của kênh, SMTP
cùng trang; email người phụ trách chỉ dùng cho nhắc hạn). Mỗi kênh chọn thêm **Cảnh báo từ mức** (để trống = theo quy tắc nguồn). Danh sách kênh ghi số nguồn đang gửi tới kênh, form kênh liệt kê tên nguồn (chỉ xem; chọn nguồn ở Cài đặt → Cảnh báo). Sự cố chập chờn báo qua mọi loại kênh ở trên.
URL webhook / bot token lưu mã hoá, chỉ nhận đúng host của dịch vụ, không theo redirect; nội dung escape theo từng dịch vụ (Discord /
Teams markdown, Slack `& < >`, Telegram gửi chữ thường không định dạng), tắt mention / xem trước link. Pod cần ra được host tương ứng
(`discord.com`, `*.webhook.office.com` / `*.logic.azure.com`, `hooks.slack.com`, `api.telegram.org`) cổng 443.

### Mô phỏng sự cố (Quy hoạch → Mô phỏng sự cố, `#/simulate/outage`)

Trả lời câu hỏi “nếu cái này ngừng thì sao”: VM nào dừng, HA hay backup đưa VM chạy lại, mất bao lâu, hệ thống nào vượt RTO / RPO.
Chỉ đọc dữ liệu đã đồng bộ (vCenter, backup, showback), không tác động hạ tầng.

- **Chọn mục tiêu** ở ô *Mục tiêu* (tìm được): site, vCenter, cluster, host, datastore, mảng storage; chọn nhiều mục để mô phỏng sự cố đồng thời.
  Bấm *Chạy mô phỏng*. Địa chỉ trang giữ mục tiêu và giả định (`?t=host:vCenter:tên&t=…`) nên gửi link là người khác thấy cùng kịch bản.
  Lối tắt: *Xem chuỗi đổ đầy đủ* ở kịch bản “Mất 1 host” của Mô phỏng capacity, nút *Mô phỏng sự cố* ở khối Tác động của thẻ host / cluster / datastore.
- **Kết quả:** dải kết luận, thẻ số (VM ngừng, HA, khôi phục, chờ sửa, mất hẳn, chi phí, hệ thống vỡ SLA), biểu đồ bậc thang “% VM đã chạy lại theo giờ”
  (vạch RTO mức 1–2 và thời gian chờ sửa), sơ đồ chuỗi đổ (mục tiêu → hạ tầng ngừng theo → VM chia theo cách chạy lại), bảng theo hệ thống, kịch bản
  từng bước, bảng VM (kèm IP, lọc theo trạng thái) và danh sách *Dữ liệu tắt*. Nút PDF / Excel dùng đúng số liệu trên trang.
- **Giả định** (mở ô *Giả định*): thời gian HA khởi động lại, tốc độ khôi phục (để trống = suy từ các job FULL thành công, ghi rõ nguồn), số luồng song song,
  thời gian sửa phần cứng, RTO mức 1–4, cách coi cluster chưa rõ HA. Giá trị thực dùng hiện dưới ô sau mỗi lần chạy.
- **Cấu hình (admin)** ở Cài đặt → Đối soát & mô phỏng → *Mô phỏng sự cố: site & storage unit*: gom vCenter thành site, chọn site dự phòng; với mỗi storage unit
  NetBackup khai vị trí (tại site, trên mảng storage, ngoài site). Chưa khai thì kết quả ghi “vị trí giả định” trong phần lưu ý.
- **Giới hạn:** VM chỉ tính theo datastore chính; máy chủ NetBackup, VCSA và hạ tầng ngoài mục tiêu coi là không bị tắt; không mô phỏng DRS / affinity;
  chi phí là showback, không phải thiệt hại kinh doanh. Bộ lọc Owner trên thanh trên thu hẹp kết quả về VM trong phạm vi; cổng Owner không dùng trang này.

### ISO 27001 và gói bằng chứng (Tài sản & Tuân thủ → ISO 27001, `#/iso`)

ICO cho thấy bằng chứng và chỗ còn thiếu, **không kết luận “đạt chuẩn”**. Tên biện pháp được diễn đạt lại; cần đối chiếu với bản tiêu chuẩn có bản quyền của công ty.

- **Việc cần làm** (`#/iso`; nhóm quyền *ISO 27001: tài liệu, lịch, khắc phục*): trang của người vận hành, hiện trạng lúc mở.
  - Bảng trên gộp mọi điểm khắc phục chưa đóng, việc định kỳ và tài liệu quá hạn hoặc đến hạn trong 30 ngày, việc quá hạn lâu nhất lên đầu. Mỗi dòng có nút mở đúng chỗ làm.
  - Bảng dưới (cần thêm quyền *Kiểm toán*) là biện pháp còn thiếu bằng chứng của quý hiện tại, nút mở trang để làm phần thiếu. Biện pháp đã có điểm khắc phục đang mở thì hiện mã `KP-n` thay cho nút ghi mới. Một việc quá hạn có thể xuất hiện ở cả hai bảng.
  - Khối gập *Cho đánh giá viên và lãnh đạo*: tỷ lệ biện pháp có bằng chứng, vòng quản lý theo điều khoản.
- **Biện pháp** (`#/iso/controls`; nhóm quyền *Kiểm toán*): chọn kỳ (quý hoặc năm). 28 dòng của Phụ lục A liên quan tới hạ tầng. Mỗi dòng có số liệu đưa vào gói, còn thiếu gì, giới hạn, phần phải làm ngoài ICO và nút mở
  trang liên quan. Số liệu lấy từ cùng hàm với gói bằng chứng; ICO giữ kết quả tối đa 5 phút (giờ tính hiện ở đầu trang), còn gói luôn tính mới.
- **Trạng thái**: *Có bằng chứng* · *Còn thiếu* (kèm câu nói thiếu gì) · *Không đọc được* (lỗi, xem log máy chủ) · *Làm ngoài ICO*. *Còn thiếu* gồm cả khi có dữ liệu nhưng chưa đủ,
  ví dụ còn quyền vCenter chưa xác nhận, cluster không chịu được mất một host, nguồn ngừng đồng bộ, hoặc kỳ cũ hơn thời hạn lưu.
- **Gói bằng chứng**: nút *Xuất báo cáo*, hoặc Báo cáo → Trung tâm báo cáo (để trống kỳ = quý trước). `GET /api/evidence/iso27001.zip?period=` nhận `YYYY-Qn` hoặc `YYYY`, trả một file
  .zip mở được trên máy không có ICO:
  - `00_Tong_hop.pdf`: từng biện pháp với tình trạng, chỉ số chính và danh sách file kèm SHA-256;
  - mỗi biện pháp một thư mục, file lấy từ báo cáo sẵn có (không tính lại):

  | Biện pháp | Nội dung |
  |---|---|
  | A.5.9 | Tổng hợp tài sản |
  | A.5.15 | Ma trận quyền và tài khoản ICO (không email) |
  | A.5.18 | Các kỳ rà soát owner diễn ra trong kỳ |
  | A.5.22 | Nhà cung cấp: số mục dịch vụ còn hiệu lực, hạn gần nhất (không tiền, không mã hợp đồng) |
  | A.5.24 – A.5.27 | Sự cố hạ tầng mở trong kỳ, MTTA / MTTR, thay đổi vCenter; nguyên nhân gốc và bài học của sự cố đã đánh dấu là sự cố ATTT |
  | A.5.28 | Nhật ký thao tác ICO trong kỳ: thời điểm, tài khoản, tên thao tác (không nội dung trước / sau, không IP; tối đa 50.000 dòng mới nhất) |
  | A.5.30 | Khôi phục & DR |
  | A.5.33 | Thời hạn lưu từng loại dữ liệu |
  | A.5.36 | Tuân thủ agent tiêu chuẩn |
  | A.5.37 | Danh mục tài liệu: mã, phiên bản, người duyệt, ngày rà soát lại |
  | A.7.8, A.7.11 | Danh mục thiết bị và tủ; công suất, nhánh điện |
  | A.7.13, A.7.14 | Bảo hành và firmware máy Dell; thiết bị rời Data Center trong kỳ, cách xoá dữ liệu và số biên bản |
  | A.8.2 | Quyền quản trị vCenter, số lượt xác nhận trong kỳ |
  | A.8.6, A.8.14 | Capacity, nghẽn tài nguyên, nhu cầu năm; cluster có chịu được mất một host |
  | A.8.7, A.8.8, A.8.9 | Endpoint và ransomware; vòng đời, bản vá, chứng chỉ; lệch cấu hình |
  | A.8.13 | Backup 30 ngày, bản khôi phục được, bản immutable |
  | A.8.15, A.8.16, A.8.17 | Syslog trên ESXi; ngưỡng và kênh cảnh báo (không địa chỉ); NTP trên ESXi |
  | A.8.32 | Thay đổi vCenter và yêu cầu ServiceDesk trong kỳ |

  - biện pháp không có dữ liệu vẫn có thư mục với `KHONG_CO_DU_LIEU.txt`; phần lỗi ghi “Không lập được phần này”;
  - `manifest.json` (kỳ, người lập, chỉ số, SHA-256 + dung lượng mọi file) và `SHA256SUMS.txt`, kiểm bằng `sha256sum -c SHA256SUMS.txt`.
- **Ai xem được**: người có quyền *Kiểm toán* thấy đủ mọi biện pháp của gói, kể cả phần lấy từ Cài đặt; tiền, mã hợp đồng, email và bí mật đã bỏ khỏi các file mới.
- Phần ghi “lúc xuất” là hiện trạng tại thời điểm lập gói, không dựng lại quá khứ, nên xuất ngay sau cuối kỳ.
- Mỗi lần xuất ghi nhật ký (`evidence.iso27001`); PDF tổng hợp vào **Kho báo cáo** (chỉ admin đọc được bản lưu, kho giữ SHA-256
  của chính PDF).

**Tài liệu** (`#/iso/documents`; nhóm quyền *ISO 27001: tài liệu, lịch, khắc phục*, mặc định Vận hành, Kỹ thuật, Kiểm toán được xem, chỉ quản trị viên sửa; đổi ở ma trận)

- Danh mục quy trình, hướng dẫn, biểu mẫu, biên bản nằm **ngoài ICO**. Bản gốc ở SharePoint; ICO giữ mã, tên, loại, phiên bản, phụ trách, người duyệt, ngày duyệt,
  ngày rà soát lại, trạng thái, biện pháp áp dụng và link (chỉ `https://`). ICO không tải file lên, không mở thử link.
- Tài liệu *Đang áp dụng* phải có ngày duyệt và ngày rà soát lại. Mã không trùng với tài liệu khác và với mẫu báo cáo ICO (liệt kê ở cuối trang, mã sửa ở Cài đặt → Thương hiệu).
- **Nhập từ Excel**: dùng file của nút *Xuất Excel*, sửa hoặc thêm dòng rồi nhập lại, tối đa 1.000 dòng. Có xem trước; một dòng lỗi thì không ghi dòng nào. Tài liệu không có trong file giữ nguyên.
- **Nhắc hạn**: Inbox từ 30 ngày trước hạn rà soát (theo dõi), 7 ngày (cảnh báo), quá hạn (vượt ngưỡng); hạn cũng hiện ở lịch việc của Trang chủ.
- Trang *Biện pháp* hiện tài liệu đã gắn; A.5.37 *Còn thiếu* khi chưa có tài liệu đang áp dụng hoặc có tài liệu quá hạn.

**Lịch định kỳ** (`#/iso/schedule`; cùng nhóm quyền với *Tài liệu*)

- **ICO tự ghi**: bốn việc đã có số liệu trong ICO, không ai phải nhập ngày.

| Việc | Hạn lấy từ đâu |
|---|---|
| Diễn tập khôi phục hệ thống mức 1, 2 | Lần diễn tập gần nhất của từng hệ thống + 12 tháng (đạt hoặc đạt một phần; không đạt thì phải làm lại ngay), lấy hạn sớm nhất. Diễn tập một hệ thống không dời hạn cho hệ thống khác |
| Rà soát owner hệ thống và VM | Ngày mở kỳ rà soát gần nhất đã gửi email + chu kỳ (Cài đặt → Rà soát owner). Kỳ chạy thử không tính; kỳ gửi theo đợt tính từ đợt đầu |
| Xác nhận quyền quản trị vCenter | Xác nhận sắp hết hiệu lực nhất (183 ngày) |
| Rà soát lại tài liệu | Ngày rà soát lại sớm nhất ở tab *Tài liệu* |

- **Người làm ghi**: việc ICO không đo được (đánh giá nhà cung cấp, bảo trì UPS…). Bấm *Thêm việc*, chọn gợi ý hoặc tự nhập, đặt chu kỳ 1 đến 60 tháng và hạn đầu tiên. Khi làm xong bấm
  *Ghi hoàn thành*: ngày làm, người làm, số biên bản hoặc link. Hạn kế tiếp = ngày làm + chu kỳ.
- Ghi nhầm thì *Huỷ lần này* kèm lý do; dòng cũ vẫn giữ cho kiểm toán. Việc đã có lần hoàn thành không xoá được, bỏ chọn *Đang theo dõi* để ngừng nhắc.
- **Nhắc hạn**: Inbox từ 30 ngày trước hạn, và lịch việc ở Trang chủ. Diễn tập và tài liệu đã có mục nhắc riêng nên lịch định kỳ không nhắc lần nữa. Hai việc tự ghi về owner và quyền vCenter chỉ nhắc quản trị viên.
- Việc thuộc chức năng đang tắt hoặc nhóm bạn chưa có quyền xem thì không hiện, trang ghi rõ có bao nhiêu việc bị ẩn.

**Khắc phục** (`#/iso/actions`; cùng nhóm quyền với *Tài liệu*)

- Mỗi điểm không phù hợp có mã `KP-n`, nơi phát hiện, biện pháp liên quan, phụ trách, hạn, xử lý ngay, nguyên nhân gốc và cách ngăn lặp lại. Ghi từ nút *Ghi điểm mới*,
  nút *Ghi điểm khắc phục* ở biện pháp còn thiếu, hoặc menu *Khác* của một sự cố (tên và nguồn điền sẵn).
- Ba bước: *Đang mở* → *Chờ kiểm tra* (cần có nguyên nhân gốc, cách ngăn lặp lại và bằng chứng) → đóng. Mặc định chỉ quản trị viên ghi được, cấp thêm ở Cài đặt → Người dùng & quyền.
- **Một người làm hết được.** Người khắc phục bấm *Tự kiểm tra và đóng*: điểm thành *Đã đóng, tự kiểm tra*, và trang, Excel, báo cáo kỳ đều ghi chưa có người kiểm tra độc lập. ICO tự nhận ra, không tắt được.
  Người khác có thể bấm *Kiểm tra độc lập* sau đó: đạt thì thành *Đã đóng*, ngày tự kiểm tra vẫn giữ; không đạt thì mở lại. Lỗi quay lại thì chính người khắc phục cũng mở lại được, nhưng không tự xác nhận lần hai.
- ICO nhận ra cùng một người qua tài khoản hoặc cùng email. Hai tài khoản khác email của một người thì ICO không biết, nên đừng dùng tài khoản thứ hai để kiểm tra việc của mình.
- Kiểm tra không đạt thì điểm mở lại kèm lý do. Các bước và mỗi lần đổi hạn được giữ, không sửa được.
- Inbox nhắc từ 30 ngày trước hạn, quá hạn là vượt ngưỡng; điểm chờ kiểm tra quá 7 ngày cũng được nhắc. Hạn có trong lịch việc ở Trang chủ.

**Sự cố an toàn thông tin**: ICO không tự phân loại. Ở trang Sự cố, *Khác → Đánh dấu sự cố ATTT*, ghi nguyên nhân gốc và bài học (làm được cả khi sự cố đã đóng). Sự cố ATTT đã đóng mà thiếu một
trong hai ô thì A.5.24 – A.5.27 là *Còn thiếu*. Khi ICO gộp hai sự cố, phần này và điểm khắc phục đi theo sự cố còn lại.

**Xoá dữ liệu khi thanh lý** (A.7.14): hộp *Quyết định* của thiết bị Data Center có cách xoá, ngày xoá và số biên bản khi chọn *Thanh lý* hoặc *Luân chuyển*; bổ sung sau cũng được. Thiết bị thanh lý
chưa ghi thì biện pháp là *Còn thiếu*; thiết bị luân chuyển nội bộ không tính thiếu. Quyết định hàng loạt để *Chưa ghi* thì giữ phần đã ghi trước đó.

**Báo cáo kỳ** (*Xuất báo cáo → Báo cáo kỳ cho lãnh đạo*; `GET /api/evidence/period-report.pdf?period=`): việc cần quyết định, biện pháp còn thiếu, khắc phục, sự cố ATTT, tài liệu và việc định kỳ
quá hạn, ô ký. Sự cố và biện pháp dựa trên việc làm trong kỳ thì tính theo kỳ; biện pháp ghi “hiện trạng”, khắc phục, tài liệu, việc định kỳ là số ngày lập. Cần quyền *Kiểm toán*; báo cáo thấy đủ phần Khắc phục, Tài liệu, Lịch định kỳ.
Điểm đóng do người khắc phục tự kiểm tra được đếm và liệt kê riêng, tính theo ngày tự kiểm tra; nếu sau đó có người khác kiểm tra thì in thêm ngày đó. Phần *Việc cần quyết định* nêu số điểm đang đóng chỉ nhờ tự kiểm tra, của mọi kỳ.

### Sự cố & SLA tháng (Trung tâm báo cáo → Sức khoẻ & cấu hình hạ tầng; nút trên Vận hành → Sự cố)

- `GET /api/incidents/report.pdf|xlsx?month=YYYY-MM` (mặc định tháng trước; sai định dạng → 400), mọi người dùng app đầy đủ, theo bộ lọc Owner.
  Khác *Báo cáo vận hành tháng*: có **danh sách sự cố** mở trong tháng (kèm số phiếu SDP), **thay đổi vCenter** từng dòng và **SLA từng hệ thống**.
- PDF: thẻ số (sự cố, vượt ngưỡng, MTTA, MTTR, thay đổi, % hệ thống đạt SLA), bảng theo nguồn / hệ thống / đối tượng, tối đa 200 sự cố và 200
  thay đổi (phần còn lại ghi “xem Excel”). Excel: Tóm tắt, Sự cố, Thay đổi, SLA (trần 2.000 dòng mỗi sheet, có dòng báo khi cắt).
- Trạng thái sự cố là trạng thái **lúc xuất**, không phải cuối tháng. Một nguồn số `events/report.py` cho PDF, Excel và ISO A.5.24 – A.5.27
  (kỳ quý / năm: không có SLA). Nguồn bị tắt module không có trong báo cáo.

### Báo cáo vận hành tháng (Cài đặt → Cảnh báo → Báo cáo tháng, admin)

- Báo cáo mở đầu bằng **Việc cần quyết định**: mỗi nguồn đang có mục CẢNH BÁO / VƯỢT NGƯỠNG một dòng (nặng nhất trước, tối đa 6), gồm vấn đề nặng nhất, số mục còn lại, đề nghị và ô trống để
  ghi quyết định, hạn khi họp. Nguồn không đọc được được nêu tên. Mục chỉ dành cho một số vai trò (như khoá kết nối nguồn) không vào báo cáo.
- Mục Sự cố có biểu đồ 6 tháng gần nhất, bắt đầu từ tháng đầu tiên ICO ghi nhận sự cố. Danh sách chỉ giữ 5 cluster / hệ thống điểm thấp nhất và 2 mục nặng nhất mỗi nguồn.
- **Nội dung** (PDF A4, `GET /api/monthly-report/report.pdf?month=YYYY-MM`, mặc định tháng trước; có ở Trung tâm báo cáo nhóm
  *Sức khoẻ & cấu hình hạ tầng*): điểm sức khoẻ cluster / hệ thống thấp nhất, sự cố + MTTA / MTTR (so với tháng trước), thay đổi vCenter theo
  loại, việc đang mở theo nguồn (capacity, backup, DR, phần cứng, vòng đời, cấu hình, nghẽn, datastore, storage), tóm tắt DR và vòng
  đời, nhu cầu ServiceDesk của tháng, việc dọn rác đã kết luận trong tháng (đã xác nhận / chưa kiểm được). Số lấy từ hàm của từng module; phần nào lỗi ghi “Không đọc được”, các phần khác vẫn có.
- **Gửi tự động**: từ **ngày làm việc đầu tháng** (thứ 2 – thứ 6, giờ Việt Nam, bỏ qua **Ngày nghỉ lễ** khai ở cùng khung — mỗi dòng / dấu phẩy một ngày YYYY-MM-DD, tối đa 60, nhập lại mỗi năm; lưu mà không gửi khoá này thì giữ danh sách cũ) pod leader lập PDF tháng trước
  **một lần** (lưu vào Kho báo cáo với người lập “ICO (báo cáo tháng tự động)”) và gửi email kèm PDF cho danh sách người nhận.
- **Mỗi người nhận một email mỗi tháng**: hàng đợi UNIQUE (tháng, người nhận); dòng được giành (→ *Đang gửi*) trước khi gọi SMTP,
  nên hai pod / chạy lại không gửi trùng; dòng kẹt ở *Đang gửi* (pod chết giữa chừng) không gửi lại. Lỗi SMTP thử lại tối đa 3 lần.
- **Chạy thử** (mặc định bật): chỉ lập danh sách người nhận (trạng thái *Chạy thử*), không gửi. Tắt chạy thử trong tháng thì các
  dòng đó chuyển sang gửi thật ở vòng kế tiếp. Người nhận thêm giữa tháng nhận bản của tháng đó. Nút **Chạy ngay** chạy cho tháng trước
  mà không chờ ngày làm việc đầu tháng. Lần chạy ghi ở `job_runs` (job `monthly`).

#### Bản tin vận hành tuần (cùng khung, admin)

- Một email ngắn mỗi **tuần ISO** (thứ Hai 00:00 → thứ Hai 00:00 giờ Việt Nam, nhãn `YYYY-Www`, ví dụ `2026-W53`), gửi vào thứ Hai hoặc
  ngày làm việc đầu tuần nếu thứ Hai là ngày lễ (dùng cùng danh sách *Ngày nghỉ lễ*; cả 5 ngày là lễ thì bỏ tuần đó). Chỉ cần bật
  *Bật bản tin vận hành tuần* (không phụ thuộc công tắc báo cáo tháng); người nhận dùng chung danh sách của báo cáo tháng. Bật giữa tuần thì
  bản tin của tuần trước được gửi ngay ở lần kiểm tra kế tiếp. Chỉ người nhận **hiện tại** được chuyển từ chạy thử sang gửi thật; người đã gỡ khỏi danh sách không nhận gì (áp cho cả báo cáo tháng).
- **Chạy thử riêng** (`Bản tin tuần: chạy thử`, mặc định bật, độc lập với chạy thử của tháng): chỉ xếp danh sách người nhận
  (*Chạy thử*), không dựng nội dung, không gửi. Hàng đợi UNIQUE (tuần, người nhận), cùng quy tắc giành dòng như báo cáo tháng.
- **Nội dung chỉ là số**: sự cố mở / đóng trong tuần / còn mở, MTTA / MTTR của tuần (tính đến lúc gửi), số thay đổi vCenter theo loại, số mục
  CẢNH BÁO / VƯỢT NGƯỠNG theo nguồn (không in tiêu đề mục, không có mục Chi phí hay mục cần quyền riêng) và tên cluster sắp chạm
  ngưỡng. Số liệu Inbox là **tại thời điểm gửi**. Nút *Xem trước bản tin tuần* hiện email trong khung cách ly; *Chạy bản tin tuần*
  xếp / gửi ngay cho tuần trước. Job `weekly-digest` ở `job_runs`.

### Mã đối soát (ticket code) — dẫn chứng cho từng khuyến nghị

Mỗi compliance finding có một **mã đối soát ổn định** dạng `HRAM-C4C34`, `IDLE-F916A`… (tiền tố
theo loại: `HCPU`/`HRAM` host vượt ngưỡng, `CCPU`/`CRAM` overcommit cluster, `IDLE` VM idle,
`POFF` VM tắt lâu, `OVP` VM over-provision; 5 ký tự hex là FNV-1a của
`loại|vCenter|cluster|đối tượng`). Mã được tính giống nhau ở backend (`capacity.finding_code`) và
web (`core.js findingCode`), nên cùng một vấn đề mang **cùng mã** ở Báo cáo Vận hành, Báo cáo
Kỹ thuật, trang Compliance và file CSV export; mã không đổi giữa các kỳ nếu vấn đề vẫn còn.

- Mỗi khuyến nghị trong Báo cáo Vận hành có dòng **"Đối soát"** liệt kê mã + đối tượng + chỉ số
  đo được (ví dụ "4 điểm cần System Owner xử lý" liệt kê đủ 4 mã; các danh sách dài như VM
  over-provision hiển thị 6 mã đầu và "+n mã khác"). Danh mục quyết định cũng ghi mã tương ứng.
- Bảng "Điểm nghiêm trọng cần System Owner xử lý" của Báo cáo Vận hành có cột **Mã** và liệt kê các điểm
  severity critical (tối đa 8, phần còn lại ghi "+n"); bảng "Compliance Findings đầy đủ" của Báo
  cáo Kỹ thuật có cùng cột Mã và đủ mọi severity.
- Trên web, bấm vào mã trong trang Điều hành sẽ chuyển sang trang Compliance và lọc theo
  mã đó; ô tìm kiếm Compliance cũng nhận mã đối soát, tên, cluster, loại và **IP của VM**.
- **Mức của phát hiện trên web** theo 4 mức: nghiêm trọng = VƯỢT NGƯỠNG, cảnh báo = THEO DÕI, thông tin = nhãn trung tính (PDF giữ
  chữ Nghiêm trọng / Cảnh báo / Thông tin). Loại host đọc “Host CPU / RAM sát / vượt ngưỡng”. Bộ lọc **Host** của thanh Phạm vi áp cho
  Phát hiện: phát hiện host theo host, phát hiện VM theo host đang chạy VM, phát hiện cluster khi cluster chứa host đó.
- **Cluster theo (vCenter, cluster).** Hai cluster cùng tên ở hai vCenter (vd `DR-CLUSTER` ở vc1 và vc2) là hai dòng riêng ở mọi
  phép gom capacity (Tổng quan, Phát hiện, N+1, Inbox, PDF, bảng hấp thụ Sizing, Quy hoạch, Mô phỏng, Điều hành); tên trùng hiện
  dạng “DR-CLUSTER · vc1”. Bộ lọc Phạm vi vẫn chọn theo tên (lấy cả hai vCenter). Mã `CCPU` / `CRAM` của cluster đổi một lần
  (thêm vCenter vào chuỗi băm) từ bản này; khoá cảnh báo Inbox `cap|<tên>` giữ nguyên khi tên cluster duy nhất.
- API: `GET /api/reports/brief` trả `recommendations[].refs {total, items[{code, entity, cluster,
  vcenterKey, typeLabel, metric, severity}]}` và `refNote`; findings có trường `code`.

### Tiêu chí đánh giá — bật/tắt Storage (môi trường SAN)

Với SAN Storage dùng chung, nhiều VM cấp phát **thick provisioning** nên tỷ lệ "đã dùng / cấp
phát" của datastore luôn tiệm cận 100% dù dung lượng SAN thực còn trống — đưa vào báo cáo sẽ gây
cảm giác thiếu an toàn không đúng thực tế. Vì vậy Storage **mặc định không được đánh giá**; CPU
và RAM luôn bật. Nút **Tiêu chí đánh giá** ở header cho phép bật lại Storage khi cần:

- Khi tắt: KPI Storage hiển thị "Không đánh giá", cột %Storage trong bảng cluster, biểu đồ
  datastore, các finding datastore và khối Storage trong what-if simulation đều được ẩn; PDF ghi
  rõ "Storage: không đánh giá trong báo cáo này" kèm giải thích cho người đọc.
- Lựa chọn được lưu vào cài đặt ứng dụng (`include_storage`, chung cho mọi người dùng) và gửi
  theo mỗi lần xuất PDF (`&storage=1|0`); giá trị khởi tạo lấy từ biến môi trường
  `INCLUDE_STORAGE` (mặc định `false`).
- API `GET /api/reports/brief?vcenter=<key|all>&storage=1|0` trả về bản tóm tắt vận hành
  dạng JSON (cùng logic với PDF) để Executive View hiển thị.

### Đường dự phóng RAM (Điều hành)

Khối *RAM vật lý…* vẽ % RAM và CPU đã cấp so với **công suất vật lý** (khác KPI: KPI so với ngưỡng overcommit), 90 ngày, một điểm mỗi ngày.

- Nét đứt nối điểm cuối tới 100 % theo `daysTo100Pct` của `GET /api/dashboard/trend`; chỉ vẽ khi lịch sử trải từ 30 ngày và mốc trong 12 tháng.
  Ngoài ra tiêu đề nói rõ: chưa đủ lịch sử, đi ngang hoặc giảm, chưa chạm trong 12 tháng, hoặc đã vượt.
- Chỉ dự phóng RAM: CPU được cấp vượt nhiều lần số core nên 100 % core vật lý không phải mốc hết CPU. Đường CPU chỉ vẽ khi mọi điểm ≤ 150 %; cao hơn thì ghi số hiện tại bằng chữ.
- Tính trên toàn bộ vCenter. Đang lọc vCenter hoặc owner thì tiêu đề ghi “Toàn bộ vCenter” và khối không tự mở.
- Mốc có thể khác thẻ đề xuất (kịch bản tăng trưởng giả định) và phần lịch sử (so đầu kỳ với cuối kỳ).

### Biến động tài nguyên theo thời gian (snapshot history)

Mỗi lần đồng bộ vCenter được lưu thành snapshot, nên ứng dụng có thể vẽ **biến động CPU/RAM theo
thời gian** với khoảng nhìn lại **3 / 6 / 12 tháng**. Đơn vị theo dõi **mặc định là cluster** (mỗi
cluster = một nhóm dự án độc lập, là cấp đề xuất bổ sung tài nguyên); nhóm theo vCenter là góc nhìn
phụ:

- Panel "Biến động tài nguyên CPU/RAM theo thời gian" xuất hiện ở cả trang **Điều hành** và trang
  **Dashboard** (Technical View): 4 ô KPI đầu kỳ → nay (CPU %, RAM %, số VM, số host), hai biểu
  đồ đường CPU/RAM (% ngưỡng overcommit, có đường ngưỡng 100% và đường "Toàn bộ"), bảng delta
  từng nhóm và 2–3 câu nhận định ngắn. Technical View có thêm hai bảng **VM thêm mới / VM đã
  loại bỏ** trong kỳ. Lựa chọn khoảng thời gian và cách nhóm được lưu trên trình duyệt
  (`vco.historyMonths`, `vco.historyGroupV2`).
- Panel trên trang Xu hướng & biến động **đi theo bộ lọc Cluster** của trang: chọn một cluster thì biểu đồ,
  bảng delta, nhận định và danh sách VM thêm/bỏ chỉ tính cho cluster đó; Executive View luôn hiển
  thị mọi cluster trong phạm vi vCenter đang chọn.
- Cùng số liệu được đưa vào PDF, luôn theo cluster và **theo đúng phạm vi cluster đã chọn khi xuất
  báo cáo** (không lấy toàn bộ): Báo cáo Vận hành có mục *"Biến động tài nguyên N tháng gần
  nhất"*; Báo cáo Kỹ thuật có mục tương tự và **Phụ lục C — VM thêm mới / loại bỏ** (vCenter,
  cluster, host, trạng thái, vCPU, RAM, ngày xuất hiện/thấy lần cuối; mục C.3–C.5 cho VM di
  chuyển/đổi tên/đổi cấu hình). Tham số
  `&months=3|6|12`, `&clusters=A,B` và `&hosts=h1,h2` của `GET /api/reports/pdf` nhận từ lựa chọn
  trên giao diện. Biểu đồ CPU/RAM luôn ở cấp cluster (đơn vị snapshot được tổng hợp); Phụ lục C
  theo cả cluster và host.
- **Phụ lục C đối chiếu theo định danh VM, loại false positive**: mỗi VM được nhận diện bằng
  `instanceUuid` của vCenter (cột `vm_snapshots.instance_uuid`, tự thêm khi khởi động qua
  `ensure_schema()`; import CSV nhận cột `InstanceUuid`/`VM UUID`/`UUID`); snapshot cũ chưa có UUID
  thì đối chiếu theo tên. *Thêm mới* = định danh chưa có ở **bất kỳ cluster/host nào của vCenter**
  tại đầu kỳ; *loại bỏ* = định danh không còn ở bất kỳ đâu trong vCenter hiện nay. Nhờ vậy các
  trường hợp không phát sinh/giảm tài nguyên **không** bị tính là thêm mới/loại bỏ mà được liệt kê
  riêng để đối soát:
  - **C.3 VM di chuyển**: vMotion giữa host (chỉ liệt kê khi lọc theo host) và migrate giữa cluster
    (từ → đến), kèm vCPU/RAM; bảng tổng hợp có cột "Chuyển vào / ra".
  - **Đổi tên cluster/host**: khi một cluster/host biến mất và cluster/host mới xuất hiện với ≥ 50 %
    host (hoặc VM) trùng nhau (Jaccard, `RENAME_MATCH_MIN`), tên cũ được gộp về tên hiện tại — biểu
    đồ lịch sử liên tục dưới tên mới, bảng tổng hợp ghi "trước: TÊN-CŨ", không tính thêm/bỏ.
  - **C.4 VM đổi tên**: cùng `instanceUuid` nhưng tên khác; khi thiếu UUID dùng heuristic cùng
    cluster + IP + vCPU + RAM (cột "Căn cứ" ghi rõ).
  - **C.5 VM đổi cấu hình vCPU/RAM** được tách riêng vì có làm thay đổi tài nguyên đã cấp
    (trước → nay, delta, tổng tăng/giảm).
  Dòng tóm tắt trong cả hai báo cáo và panel web nêu số trường hợp đã loại
  (`excludedFalsePositives`). Bảng "Tổng hợp theo cluster" có VM đầu kỳ → nay, thêm/bỏ kèm
  vCPU/RAM, chuyển vào/ra, đổi tên VM, đổi cấu hình; khi thu hẹp theo host có thêm bảng theo host.
  Dữ liệu demo (`seed_history`) dựng sẵn các kịch bản: 3 VM chuyển cluster A → B, 4 VM vMotion,
  2 VM đổi tên, 3 VM tăng cấu hình, cụm DR đổi tên từ `DR-CLUSTER-OLD`.
- API: `GET /api/dashboard/history?vcenter=<key|all>&months=3|6|12&group=cluster|vcenter[&clusters=A,B]`
  và `GET /api/dashboard/vm-changes?vcenter=<key|all>&months=3|6|12[&clusters=A,B][&hosts=h1,h2]`. Khi chỉ có 1
  vCenter trong phạm vi, nhãn cluster không kèm tên vCenter. % được tính theo ngưỡng
  overcommit **đang áp dụng** (một snapshot/ngày, lấy lần đồng bộ cuối trong ngày theo giờ VN);
  "thêm mới/loại bỏ" so sánh theo định danh VM (instanceUuid, dự phòng theo tên) giữa snapshot đầu
  kỳ và mới nhất của từng vCenter; phản hồi gồm `added`, `removed`, `moved`, `renamedVms`, `resized`,
  `renamedClusters`, `renamedHosts` và các tổng `*Totals`.
- Cần tối thiểu 2 ngày có snapshot trong khoảng đã chọn; khi chưa đủ, giao diện và PDF hiển thị
  trạng thái "chưa đủ dữ liệu" thay vì biểu đồ. Với môi trường demo có thể tạo lịch sử giả lập
  để xem trước: `cd backend && python -m app.seed_history --months 12 --step-days 7` (chỉ áp
  dụng cho vCenter có `VCENTER_n_DEMO=true`; vCenter thật tích lũy dần qua polling).

Render bằng [WeasyPrint](https://weasyprint.org/) (thuần Python/HTML/CSS, không cần Chromium) —
đã có sẵn system dependencies trong `backend/Dockerfile`. Font Việt dùng bộ Noto Sans để hiển
thị đầy đủ dấu tiếng Việt trong PDF.

## Chi phí & Hợp đồng IT (module `spend`)

Quản lý chi phí hạ tầng IT, nhắc hạn gia hạn, và (các giai đoạn sau) Capex, báo cáo ngân sách, hợp đồng
có version, tờ trình soạn bằng AI. Thiết kế đầy đủ: [`docs/design/spend-module.md`](design/spend-module.md).
Bật / tắt ở **Cài đặt → Tính năng** (khi tắt, API trả 404).

**Giai đoạn 1 — Opex và nhắc hạn (đã có)**

- **Khoản Opex**: mã tự sinh `OPX-<năm tài chính>-<số>` (không đổi về sau), loại chi phí (cấu hình được),
  nội dung dịch vụ, nhà cung cấp (gõ tên mới sẽ tự thêm, tên trùng khi bỏ dấu / khoảng trắng được gộp; khoản *Dự kiến*
  — kế hoạch ngân sách — để trống được, bắt buộc khi *Đang hiệu lực* và khi tạo hợp đồng; bấm *Xác nhận* khoản chưa có
  nhà cung cấp thì lấy nhà cung cấp của hợp đồng gắn khoản nếu chỉ có một; *Kích hoạt lại* khoản chưa có nhà cung cấp
  đưa khoản về Dự kiến),
- **Kỳ VAT** (khi thuế suất đổi giữa kỳ dịch vụ, vd 8 % tới 31/12/2026 rồi 10 % từ 01/01/2027, hoặc khoản vắt qua hai năm
  tài chính): trên form bấm *Tách theo năm tài chính / thuế suất* — ICO cắt kỳ ở ranh giới năm tài chính và ngày đổi thuế
  suất, chia tiền trước VAT theo số ngày. Đây chỉ là gợi ý: sửa từng kỳ theo đúng số trên báo giá (tiền trước VAT, thuế suất,
  tiền VAT — số nhà cung cấp in thắng). Có kỳ thì tổng khoản = tổng các kỳ (ô tiền tổng chỉ đọc); một kỳ không được vắt qua
  hai năm tài chính, các kỳ phải nối liền và phủ đúng ngày của khoản. *Bỏ tách kỳ* trở về một thuế suất. Khoản cũ không có
  kỳ giữ nguyên như trước (sửa tay khi gặp). Gia hạn khoản có kỳ: khoản mới tự tách theo lịch thuế suất của kỳ mới.
  **Lịch thuế suất VAT** ở *Cài đặt → Chi phí* (admin Chi phí khai: áp dụng từ ngày, thuế suất, căn cứ) chỉ dùng để gợi ý.
  Đổi tháng bắt đầu năm tài chính sau khi đã có kỳ: kỳ cũ giữ năm cũ, lần sửa sau phải tách lại nếu kỳ vắt năm mới.
  Dữ liệu gửi soạn tờ trình mang các thuế suất của kỳ (vd “8 % · 10 %”, trường `vat_text`); khoản có nhiều thuế suất thì `vat_pct` để trống thay vì VAT bình quân.
  mã hợp đồng / PO, ngày bắt đầu – kết thúc, chu kỳ, số tiền trước / sau VAT (VND, tự tính sau VAT, sửa tay
  được khi hoá đơn làm tròn khác), năm tài chính (tự tính từ ngày bắt đầu, sửa được), cost center, người phụ
  trách + email, thiết bị liên quan (serial, liên kết host vCenter đang có), file đính kèm (PDF / .docx /
  .xlsx, tối đa `SPEND_MAX_UPLOAD_MB`, kiểm tra nội dung — từ chối macro, file giả đuôi).
- **Phân bổ theo năm tài chính**: ngân sách năm tính theo kỳ dịch vụ, không theo năm của ngày bắt đầu. Khoản có kỳ = tổng
  các kỳ rơi vào năm; khoản chưa tách kỳ chia theo số ngày; khoản có năm tài chính nhập tay khác năm của ngày bắt đầu thì
  cả khoản vào năm đó (đổi ngày bắt đầu mà năm gửi lên bằng năm suy ra từ ngày cũ thì máy chủ tính lại năm — form, API, nhập Excel như nhau). Đổi tháng bắt đầu năm
  tài chính làm đổi phân bổ. Kế hoạch năm sau: dòng *Đã ghi nhận* = phần năm của khoản hiện có, dòng *Gia hạn* = phần năm
  của kỳ dự kiến tiếp theo, thuế suất theo lịch. Lịch thanh toán / đã trả trên báo cáo ngân sách phân theo tỷ lệ phần năm
  của khoản. Kế hoạch so với thực tế cũng tính theo phần năm; kế hoạch đã duyệt trước 17/12/2026 tính cả kỳ gia hạn.
- **Nhân bản** (ND, quyền Biên tập; menu ⋯ của khoản Opex / dự án Capex, nút trên gói báo giá): mở form tạo mới đã điền sẵn, chưa ghi gì tới
  khi *Lưu*; bản gốc không đổi.
  - *Opex*: chép loại, nội dung, mô tả, nhà cung cấp, chu kỳ, tiền trước VAT, VAT, cost center, người phụ trách; trạng thái mặc định *Dự kiến*.
    Không chép ngày, năm tài chính, kỳ VAT, số hợp đồng, PO, serial, file. Kỳ tiếp theo của cùng hợp đồng thì dùng *Gia hạn*.
  - *Capex*: chép tên, mô tả, cost center, người phụ trách và mọi hạng mục. Không chép ngày go-live, năm tài chính, ngày bắt đầu của hạng mục,
    thiết bị; phải nhập ngày go-live hoặc năm tài chính. Hạng mục có ô *Số lượng*; *Thành tiền* là tổng của hạng mục, không nhân với số lượng.
  - *Gói báo giá*: chép tên, khối, mô tả, dự toán, số báo giá tối thiểu. Không chép ngân sách gắn kèm, nhà cung cấp, báo giá, điểm.
- **Trạng thái**: Dự kiến → Đang hiệu lực → Đã gia hạn | Ngừng. “Sắp hết hạn” / “Quá hạn” tự tính theo
  ngày hết hạn và mốc nhắc, màu theo 4 mức AN TOÀN / THEO DÕI (≤ mốc lớn nhất) / CẢNH BÁO (≤ mốc nhỏ nhất) /
  VƯỢT NGƯỠNG (quá hạn). Đổi trạng thái chỉ qua nút: **Gia hạn** (tạo khoản kế nhiệm cho kỳ sau, khoản cũ
  dừng nhắc; mỗi khoản chỉ gia hạn được một lần), **Ngừng** (cần lý do), **Xác nhận** / **Kích hoạt lại**
  (quyền Duyệt). Mọi thay đổi số tiền / ngày / trạng thái / file được ghi `audit_log` (xem “Lịch sử thay đổi”).
- **Năm tài chính**: tháng bắt đầu cấu hình trong Cài đặt; đặt tên theo năm bắt đầu
  (tháng 4: 01/04/2026 – 31/03/2027 = FY 2026).
- **Nhắc hạn**: chạy hằng ngày sau giờ cấu hình (mặc định 08:00 giờ VN) trong tiến trình app, mốc mặc định
  90 / 60 / 30 ngày. Mỗi mốc của mỗi khoản gửi **một lần** cho mỗi kênh (bảng `spend_reminder_log`, khoá
  UNIQUE). App tắt qua nhiều mốc thì chỉ gửi mốc nhỏ nhất đã tới; gửi lỗi tự thử lại tối đa 5 lần; tiến trình
  dừng giữa lúc gửi thì đánh dấu “Không rõ” và **không** gửi lại (admin bấm “Gửi lại” nếu cần). Mỗi kênh nhận
  một tin tổng hợp: mã, dịch vụ, nhà cung cấp, ngày hết hạn, số tiền, người phụ trách, link về app.
- **Được nhắc tự động**: Opex *Đang hiệu lực*, quyền sử dụng license đã khai, bảo hành Dell đọc từ OME, key vSphere đang
  dùng. **M365, WatchGuard, Pure, server không phải Dell** chỉ được nhắc khi có khoản Opex *Đang hiệu lực*. Máy Dell đã có
  Opex bảo hành kết thúc cùng ngày hoặc muộn hơn thì nhắc theo Opex, không nhắc theo Dell.
  - Quá hạn: một tin, chỉ khi quá không quá 30 ngày (trừ bảo hành Dell).
  - Module Chi phí tắt thì không nhắc gì.
  - Thêm kênh mới: kênh đó nhận một tin gộp mọi khoản đang trong cửa sổ nhắc.
  - Lần chạy đầu sau khi nâng cấp cũng vậy: một tin gộp cho mọi license, key vSphere, bảo hành Dell đang trong cửa sổ và
    Opex quá hạn không quá 30 ngày. Nên bấm **Bỏ qua nhắc** cho các máy không gia hạn trước giờ gửi.
  - Tin dài được chia nhiều phần. Phần nào lỗi thì chỉ các dòng chưa ai nhận được gửi lại.
- **Không cần nhắc nữa** thì chọn theo ý định:
  - **Ngừng** (khoản Opex): không dùng dịch vụ này nữa.
  - **Dùng tiếp, không mua bảo hành** (Thiết bị Data Center): máy vẫn chạy, không mua bảo hành. Khi còn trong thời hạn đã
    quyết, máy tự im và hiện lại khi qua hạn quyết định. Máy đã rời DC cũng tự im. Opex bảo hành phần cứng chỉ im khi mọi
    thiết bị của khoản đều như vậy.
  - **Bỏ qua nhắc** (Lịch hạn hoặc menu ⋯ của khoản Opex): giữ nguyên khoản, chỉ tắt nhắc. **Vĩnh viễn**, kể cả khi ngày
    hết hạn đổi, cho tới khi bấm **Nhắc lại**. Tắt tin gửi kênh và mục Inbox hết hạn; ca đối soát bảo hành và ngày trên
    trang chi tiết giữ nguyên.
  - Quyền: Opex cần Biên tập Chi phí; license / vSphere cần Thao tác ở License; bảo hành Dell cần Thao tác ở Data Center.
- **Kênh nhắc** (Cài đặt → Cảnh báo, chỉ admin): máy chủ SMTP (STARTTLS / SSL / relay), kênh email
  (danh sách người nhận, tuỳ chọn gửi thêm cho người phụ trách — chỉ các khoản của họ), kênh Discord / Teams / Slack (webhook), Telegram (bot token + Chat ID);
  bật / tắt từng kênh, nút **Gửi thử**, nhật ký gửi, **Chạy nhắc hạn ngay**. Mật khẩu SMTP và webhook lưu mã hoá
  (`SECRETS_KEY`), không bao giờ trả về API. Webhook chỉ nhận `https://discord.com/api/webhooks/…`;
  nội dung tin nhắn được escape, tắt mention.
- **Mạng**: pod cần ra được máy chủ SMTP nội bộ và host của kênh webhook đang dùng, cổng 443 (`discord.com`, `*.webhook.office.com`, `hooks.slack.com`, `api.telegram.org`).

**Vai trò** (cột `users.spend_role`; admin hiện có = toàn quyền):

| Vai trò | Quyền |
|---|---|
| Xem | Xem Opex, tải file đính kèm |
| Biên tập | + tạo / sửa / gia hạn / ngừng, thêm file, thêm nhà cung cấp & cost center |
| Duyệt | + xác nhận khoản dự kiến, kích hoạt lại khoản đã ngừng |
| Admin | + cài đặt module, loại chi phí, SMTP / kênh nhắc, gán vai trò, xoá khoản |

Tài khoản Entra lấy vai trò từ app role `ICO.Spend.Viewer` / `ICO.Spend.Editor` / `ICO.Spend.Approver`
(đổi tên bằng `ENTRA_SPEND_*_ROLES`, cập nhật mỗi lần đăng nhập; bỏ role trong Entra thì mất quyền ở lần đăng
nhập sau). Tài khoản cục bộ do admin gán ở Cài đặt → Chi phí & nhắc hạn → Vai trò người dùng. Nếu
`ENTRA_ALLOWED_ROLES` đang giới hạn người vào app, thêm các role trên vào đó.

**Lưu file**: volume `/data/files` — PVC `ico-files-rwx` (`k8s/05-files-pvc.yaml`, Longhorn RWX 10Gi, nhớ đưa vào kế
hoạch backup) hoặc volume `ico_files` trong docker-compose. File lưu dưới tên ngẫu nhiên; tên gốc chỉ là metadata.

**Giai đoạn 2 — Capex và tự sinh Opex dự kiến (đã có)**

- **Dự án Capex** mã `CPX-<năm tài chính>-<số>`, gồm nhiều hạng mục (phần cứng, license, dịch vụ triển khai…).
  Mỗi hạng mục có số tiền, số năm bảo hành / license / support đi kèm, ngày bắt đầu (trống = ngày go-live
  của dự án), % gia hạn (trống = % của loại chi phí, cấu hình ở Cài đặt) hoặc số tiền gia hạn nhập tay.
- **Trạng thái**: Nháp → Đã duyệt → Đang triển khai → Đã đóng. Duyệt / trả về nháp / mở lại cần quyền Duyệt.
- **Trang Capex** là danh sách → chi tiết như Opex: mỗi dòng có nhãn trạng thái, tổng tiền và số khoản Opex phát sinh; chọn một dự
  án mở chi tiết bên phải (màn hẹp: hộp thoại). Phím J / K chuyển dòng; tìm và lọc năm tài chính / trạng thái ở thanh trên.
  Dự án **nháp chỉ xem trước** Opex, không đưa vào ngân sách; Opex dự kiến được sinh khi dự án được duyệt.
- **Quy tắc sinh Opex**: thời hạn đi kèm N năm hết vào ngày cuối kỳ, kỳ gia hạn (1 năm) **bắt đầu ngày hôm
  sau** và thuộc năm tài chính của ngày đó. Ví dụ go-live 15/06/2026: bảo hành 1 năm → gia hạn 15/06/2027
  (FY 2027); 3 năm → 15/06/2029 (FY 2029, năm thứ 4). Mua ngày 29/02/2028, 1 năm → hết 28/02/2029,
  gia hạn từ 01/03/2029. Số tiền = % gia hạn × giá trị trước VAT, làm tròn đến đồng (ví dụ 15% của
  1.234.567.891 đ = 185.185.184 đ).
- Opex sinh ra có trạng thái **Dự kiến**, liên kết ngược về dự án. Sửa Capex chỉ cập nhật các khoản còn
  “Theo Capex” (chưa xác nhận, chưa sửa tay); khoản đã xác nhận hoặc sửa tay **không bị ghi đè** và hiện
  “Lệch kế hoạch” khi kế hoạch đổi. Xoá hạng mục thì xoá khoản còn “Theo Capex”, giữ khoản đã xác nhận.
  Người có quyền Duyệt xác nhận hàng loạt ở chi tiết dự án. Nút **Xem trước Opex** trong form không lưu gì.

**Giai đoạn 3 — Báo cáo kế hoạch ngân sách (đã có)**

- Trang **Tổng quan chi phí** và báo cáo **Kế hoạch ngân sách IT** (PDF / Excel, cũng có ở Trung tâm báo cáo →
  nhóm *Tài chính*) dùng **cùng một hàm tính** (`backend/app/spend/report.py`), nên số trên web,
  PDF và Excel luôn khớp.
- **Bộ lọc**: năm tài chính (mặc định năm nay + năm sau), Opex / Capex, loại chi phí, nhà cung cấp, cost center,
  trạng thái Opex (mặc định bỏ “Ngừng”), trạng thái Capex (mặc định bỏ “Nháp” — đề xuất chưa duyệt), khoảng ngày
  hết hạn (chỉ áp cho Opex; khi có khoảng ngày thì không tính Capex), khoảng số tiền sau VAT. Lưu bộ lọc hay dùng
  (riêng tư hoặc dùng chung).
- **Nội dung**: tổng theo năm tài chính và theo loại, so sánh năm nay / năm sau, Opex hết hạn theo **quý tài chính**
  (từ 90 ngày trước đến 12 tháng tới), Opex phát sinh từ Capex, 10 nhà cung cấp lớn nhất, danh sách **quyết định
  cần duyệt** (khoản quá hạn, khoản hết hạn trong mốc nhắc lớn nhất, Opex dự kiến của năm sau).
- **Kế hoạch so với thực hiện** (chỉ trên web, chưa có trong PDF / Excel): thẻ *Lịch thanh toán hợp đồng* và
  *Đã thanh toán*, dòng “Đã trả · lịch” dưới mỗi năm tài chính. Tính trên hợp đồng của các khoản Opex / dự án Capex có
  trong bộ lọc, so với **ngân sách đầy đủ** của các khoản đó (hợp đồng gắn cả dự án Capex, nên lọc theo loại / nhà cung
  cấp không cắt nhỏ số đã trả). Tiền gán theo năm tài chính của khoản, không theo ngày trả. Mức của thẻ là mức xấu nhất
  trong các khoản (một khoản trả vượt không bị khoản khác còn dư che đi).

**Ngân sách ↔ Hợp đồng & thanh toán.** Ngân sách là kế hoạch; hợp đồng là thực hiện. Mỗi hợp đồng bắt buộc gắn đúng một
khoản Opex hoặc một dự án Capex; các đợt thanh toán thuộc hợp đồng. Không nhập trùng dữ liệu ở hai nơi.
- Chi tiết khoản Opex và dự án Capex có khối **Hợp đồng & thanh toán**: *Đã trả / ngân sách* (thanh tiến độ), *Lịch
  thanh toán* (tổng các đợt đã khai), danh sách hợp đồng kèm trạng thái và số đã trả của từng hợp đồng, nút **Tạo hợp
  đồng** (điền sẵn mã khoản). Luồng thường dùng: mở khoản → *Tạo hợp đồng* → thêm đợt thanh toán ở hợp đồng.
- Mức: **CẢNH BÁO** khi đã trả vượt ngân sách; **THEO DÕI** khi lịch thanh toán (gồm cả đợt của hợp đồng chưa ký) vượt
  ngân sách; nhãn trung tính
  “Chưa có hợp đồng”, “Chưa khai đợt thanh toán”, “Chưa có ngân sách” khi chưa đủ dữ liệu để đánh giá.
- Danh sách **Hợp đồng** ghi khoản ngân sách gắn với hợp đồng và “đã trả / ngân sách”.
- Đã trả = số tiền thực trả (nếu nhập), không thì số tiền của đợt đã ghi nhận thanh toán. Ngân sách: Opex = giá trị sau
  VAT; Capex = tổng hạng mục sau VAT.
- Giới hạn: tiền được tính vào khoản mà hợp đồng gắn. Hợp đồng nhiều năm gắn một khoản Opex một năm sẽ dồn cả lịch
  thanh toán vào khoản đó (có thể báo THEO DÕI); khoản gia hạn năm sau chưa hiện hợp đồng của khoản gốc.
- **PDF** theo khung báo cáo Vận hành (3 trang, mở bằng hộp “Tổng kết — vấn đề & quyết định đề nghị”).
  **Excel** đủ từng dòng: Tổng quan, Chi tiết, Hết hạn theo quý, Từ Capex, Nhà cung cấp, Bộ lọc. Ô chữ do người
  dùng nhập luôn ghi dạng văn bản (không thành công thức Excel).

**Nhập Opex / Capex từ Excel (đã có)** — nút **Nhập Excel** ở trang Opex và Capex (quyền Biên tập). Thiết kế:
[`docs/design/spend-import.md`](design/spend-import.md).

- Dùng **file mẫu**, hoặc chính file đang theo dõi. Chỉ cần một dòng tiêu đề có các cột cần thiết (tên cột tiếng Việt
  hoặc tiếng Anh); phía trên có thể có dòng tên bảng.
- **Kiểm tra trước khi nhập:** từng dòng hiện *Tạo mới / Bỏ qua (trùng) / Lỗi* kèm lý do. Có thể chọn chỉ nhập các dòng
  hợp lệ.
- **Sửa nhiều khoản Opex** (X-9): khoản sinh từ dự án Capex còn do Capex quản lý chỉ đổi được email người phụ trách; loại, trung tâm chi phí, người phụ trách sửa ở dự án Capex (409 nêu mã). Hoàn tác nhập Capex giữ dự án nếu Opex sinh ra đã bị sửa.
- **Hoàn tác lần nhập** (Opex / Capex, chính người nhập, trong 24 giờ): nút *Hoàn tác lần nhập* ở kết quả nhập, hoặc mục
  *Lần nhập gần đây của tôi* trong hộp thoại Nhập Excel. Chỉ xoá mục chưa ai đụng; mục đã sửa, đã có hồ sơ / tờ trình /
  hợp đồng / gói báo giá / liên kết hồ sơ chứng từ, file đính kèm hoặc đã gửi / đang gửi nhắc hạn được giữ lại kèm lý do. Người nhập (Biên tập) hoàn tác được
  cả dự án Capex Đã duyệt kèm Opex sinh ra nếu chưa ai đụng; Opex sinh ra có file đính kèm thì giữ dự án lại. Khoản cũ bị chuyển *Đã gia
  hạn* bởi lần nhập trở về trạng thái trước. Mã đã cấp không dùng lại, nhà cung cấp tạo mới giữ lại. Nhập hợp đồng & đợt
  không hoàn tác được (đợt có thể đã ghi nhận thanh toán).
- **Chọn nhiều (trang Opex, quyền Biên tập):** bấm *Chọn nhiều*, rồi bấm dòng (hoặc phím `x` trên dòng đang chọn; Shift + bấm chọn cả đoạn,
  Esc thoát) để chọn tối đa 100 khoản; lựa chọn giữ khi đổi trang hoặc bộ lọc. Thanh ở đầu danh sách (cố định ở đáy màn hình hẹp)
  cho *Đổi người phụ trách* (tên + email) hoặc *Đổi trung tâm chi phí* một lần. Chỉ đổi hai thông tin này; số tiền, ngày, trạng
  thái giữ nguyên. Khoản *Đã gia hạn* / *Đã ngừng* không chọn được; tất cả hoặc không khoản nào được đổi, và nếu có khoản bị người
  khác sửa trước thì thông báo nêu mã, danh sách nạp lại để chọn tiếp.
- **Không tạo trùng:** khoản đã có (cùng nội dung + nhà cung cấp + ngày bắt đầu, hoặc trùng mã) và dự án đã có (cùng
  tên + năm tài chính) được bỏ qua. Nhập lại cùng một file là an toàn.
- **Opex nhiều năm:** các kỳ nối tiếp của cùng dịch vụ được tự liên kết *Đã gia hạn*, nên lịch sử gia hạn và kế hoạch
  năm sau dùng được ngay. Kỳ đầu của file nối tiếp một khoản đã có trong hệ thống (cùng nội dung + nhà cung cấp) cũng được
  liên kết, và khoản cũ chuyển *Đã gia hạn*.
- **Số tiền:** nhập số đầy đủ (vd `1.500.000.000`, có thể kèm `đ` / `VND` / `USD`). Ô viết `1,5 tỷ` hoặc `12 triệu` bị báo lỗi
  dòng, không tự đổi.
- **Capex:** mỗi dòng là một hạng mục; các dòng cùng tên dự án gộp thành một dự án. Dự án *Đã duyệt* tự sinh Opex gia
  hạn. Nếu đã nhập các Opex đó từ file Opex, để *Số năm bảo hành* = 0 để tránh trùng.

**Kế hoạch ngân sách năm sau (đã có)** — Ngân sách & chi phí → *Kế hoạch năm sau*. Thiết kế:
[`docs/design/spend-budget-plan.md`](design/spend-budget-plan.md).

- **Lập kế hoạch FY sau** (Biên tập). Hệ thống tự gợi ý các dòng:
  - *Gia hạn*: Opex có kỳ kế tiếp bắt đầu trong năm, tính theo số kỳ × (1 + % tăng giá mặc định, vd 5%);
  - *Đã ghi nhận*: Opex đã thuộc năm sau, gồm cả Opex sinh từ Capex;
  - *Dự án Capex*: dự án của năm sau;
  - *Thay thế thiết bị* (Capex): thiết bị Data Center dùng từ 5 năm tính đến cuối năm kế hoạch, mỗi dòng một nhóm chức
    năng (vd *Layer 2*, *ONE CLUSTER*), ghi model và danh sách thiết bị (tên, SN, tuổi). Chưa có giá: nhập *Giá dự
    toán*. Ưu tiên *Bắt buộc* khi có thiết bị đã quá 5 năm mà không còn bảo hành phần cứng, còn lại *Nên có*.

  Thêm **đề xuất mới** cho dịch vụ / dự án chưa có.
- **Mỗi dòng** sửa được: % tăng giá riêng, số tiền nhập tay, ưu tiên (Bắt buộc / Nên có / Tuỳ chọn), nhà cung cấp, ngày
  bắt đầu. Bỏ tick *Đưa vào* để bỏ một dòng khỏi kế hoạch (không cần lý do; muốn ghi chú thì sửa dòng).
- **Thanh nút**: một nút chính theo trạng thái (Thêm đề xuất khi rỗng · Gửi duyệt · Duyệt kế hoạch · Tạo Opex / Capex · Sửa đổi);
  thao tác còn lại trong menu *Khác* (Escape hoặc bấm ra ngoài để đóng); *Xoá bản nháp* tách riêng, có xác nhận.
- **Trần ngân sách**: dòng làm tổng vượt trần (xếp theo ưu tiên) được đánh dấu *Vượt trần*.
- **Phân tích**: so với thực tế năm nay, theo loại chi phí, theo quý (dòng tiền).
- **Làm mới gợi ý**: cập nhật theo dữ liệu mới nhất, không mất phần đã sửa. Nguồn đã đổi thì dòng được đánh dấu để
  xem lại.
- **Duyệt và áp dụng:**
  - Gửi duyệt → Duyệt (quyền Duyệt). Người duyệt thấy việc này trong Inbox.
  - Bấm **Gửi duyệt** hiện trước: tổng sau VAT, số dòng, số dòng bị loại, các dòng thiết bị chưa có giá (vẫn gửi được). Bỏ tích
    một dòng không cần lý do; dòng giữ nguyên chỗ tới khi mở lại trang, thông báo nêu tổng mới và có **Hoàn tác**.
  - Sau khi duyệt, có thể *Tạo Opex / Capex từ đề xuất mới*: tạo Opex *Dự kiến* / Capex *Nháp* (dòng *Thay thế thiết
    bị* thành dự án Capex nháp, mô tả gồm danh sách thiết bị). Dòng chưa có nhà cung cấp vẫn được tạo (Opex Dự kiến chưa cần
    nhà cung cấp).
  - Muốn đổi kế hoạch đã duyệt thì dùng *Sửa đổi* để tạo bản v2. Duyệt v2 thì v1 thành "Đã thay thế".
- **Theo dõi thực hiện**: kế hoạch đã duyệt hiện số *Thực hiện / Chênh lệch* từng dòng, theo chuỗi gia hạn và mã đã
  tạo, cùng danh sách **phát sinh ngoài kế hoạch**. Xuất Excel gồm 4 sheet.

**Nhập file AOP của FAD** — Ngân sách → *Ngân sách năm sau*, kế hoạch nháp, menu *Khác* → **Nhập file FAD** (Biên tập).

- **File nhận**: .xlsx, sheet *Ngân sách*; dòng tiêu đề có *L8 Code* và *Categories*; mỗi nhóm là dòng có số La Mã ở cột A; cột số tiền có
  tiêu đề đúng *Y<năm kế hoạch>* (cột *Y… (F)* của khối thực hiện bị bỏ); dòng *Đvt* cho đơn vị (đồng / triệu đồng / tỷ đồng).
  Dòng không có mã L8 và dòng TOTAL bị bỏ. Ô công thức phải có giá trị đã tính: nếu báo thiếu số thì mở file bằng Excel, lưu lại rồi chọn lại.
- **Xem trước** (chưa ghi gì): đơn vị (không thấy thì chọn tay), tổng FAD sau quy đổi cạnh kế hoạch ICO hiện tại; tổng lệch quá xa thì phải
  tick xác nhận mới nhập. Mỗi nhóm chọn một *Loại chi phí*. Nhóm *Depreciation* mặc định bỏ qua (khấu hao tài sản đã mua, không phải khoản chi).
- **Ba lựa chọn cho mỗi dòng**: *Ghi vào dòng ICO* (số FAD thành số kế hoạch của dòng ICO được chọn, kèm mã L8; hệ thống gợi ý theo mã L8,
  kế hoạch năm trước, rồi tên gần giống; mã L8 lặp ở nhiều dòng file thì không dùng để gợi ý — nếu mã đó đang nằm trên dòng ICO thì dòng FAD mặc định *Ghi vào dòng ICO* với đích trống để bạn tự chọn) · *Thêm dòng FAD* (dòng mới nguồn *FAD*;
  không cho khi gợi ý theo mã L8 / năm trước, vì đã có dòng ICO tương ứng — gợi ý theo tên thì vẫn chọn được) · *Bỏ qua*.
- **Dòng FAD** sửa / xoá được như đề xuất mới nhưng **không sinh Opex / Capex** khi *Áp dụng* kế hoạch và không có số thực tế đối chiếu.
- **Nhập lại** file thay toàn bộ dòng FAD cũ (sửa tay trên đó mất; preview báo số dòng sẽ thay). Dòng ICO được ghi lại bằng tổng các dòng FAD chọn ghi vào nó lần này (dòng bỏ qua không cộng); dòng ICO không là đích lần này giữ số cũ,
  riêng dòng ICO mà mã L8 của nó lần này đi đích khác (dòng ICO khác hoặc dòng FAD) thì trả về số tự tính và bỏ mã, để số không nằm hai chỗ.
- **Nhóm theo đề mục FAD**: sau khi nhập, *Các dòng kế hoạch* xếp dòng dưới các đề mục của file (Information Service, HW - Maintenance…) theo thứ tự trong file; mỗi đề mục ghi tổng sau VAT của các dòng *Đưa vào* đang hiện và số dòng cần xem (vượt trần, nguồn đã thay đổi…). Dòng ICO nhận số FAD nằm dưới đề mục của dòng file mà nó nhận; nhận từ nhiều đề mục thì nằm dưới đề mục cho nó nhiều tiền nhất (tổng đề mục khi đó không khớp từng đề mục của FAD). Dòng ICO giữ số của lần nhập trước: đề mục còn trong file mới thì theo thứ tự mới, không còn thì về nhóm *Chưa thuộc đề mục FAD*. Kế hoạch nhập FAD trước bản này chưa có đề mục: nhập lại file trên bản nháp. Excel kế hoạch và *Xuất Excel* của danh sách có cột *Đề mục FAD*.
  *Làm mới gợi ý* giữ nguyên số đã nhập.

**Hồ sơ mua sắm năm sau** — Ngân sách → *Ngân sách năm sau*, nút **Hồ sơ mua sắm** cạnh *Dòng kế hoạch*. Một nguồn số cho trang,
tờ trình PDF, Excel BOM và Word.

- **Cách dùng:**
  1. Ở *Nhu cầu hạ tầng → Nhu cầu năm sau*, áp **cấu hình chuẩn** (từ báo giá đã xác minh) rồi đẩy sang kế hoạch ngân sách.
  2. Ở kế hoạch nháp, bấm *Làm mới gợi ý*, mở **Hồ sơ mua sắm**.
  3. Đầu trang: mã `KH-<năm>-v<n>`, trạng thái, tổng dự toán sau VAT, *Cần báo giá: N dòng* và các cảnh báo. Mỗi hạng mục có lý do
     (vd CPU / RAM từng cụm trước → sau khi thêm host), bảng dòng kèm gợi ý giá và nguồn; hạng mục mở rộng host có BOM tóm tắt.
  4. Dòng có giá dùng được và khác số tiền kế hoạch: bấm **Dùng giá này** (nháp, quyền Biên tập) để chép giá vào dòng, nguồn giá
     ghi vào ghi chú. Giá vừa đổi sau khi bạn xem thì hệ thống báo *Giá vừa đổi — tải lại*, không ghi.
  5. Xuất **Tờ trình PDF**, **Excel BOM**, **Word** (mẫu A / B).
- **Quy tắc giá:**
  - chỉ dùng báo giá đã xác minh, không quá 18 tháng, cùng model và cùng đơn vị, trước VAT, chưa trừ chiết khấu cấp báo giá;
  - bảo hành quy về 12 tháng theo Opex bảo hành đã trả cho cùng thiết bị;
  - thay thiết bị *máy chủ* tính theo cấu hình chuẩn; thiết bị loại khác chỉ *Tham khảo — giá model cũ*, vẫn ghi *Cần báo giá*;
  - nhóm chưa đủ giá cho mọi thiết bị thì cả nhóm là *Cần báo giá*, không có nút *Dùng giá này*.
- **Cảnh báo lệch:** số host / BOM / giá lệch dòng kế hoạch, cấu hình chuẩn bị sửa tay hoặc đã đổi báo giá, dòng chưa có dự toán. Nếu
  đẩy lại một cấu hình khác sau khi kế hoạch đã duyệt thì hồ sơ vẫn theo số của dòng đã duyệt và chỉ cảnh báo.

**Giai đoạn 4 — Hợp đồng và version (đã có)**

- Hợp đồng mã `HD-<năm tài chính>-<số>` **bắt buộc gắn đúng một** khoản Opex hoặc một dự án Capex (ràng buộc trong DB);
  tạo nhanh từ chi tiết khoản Opex. Không xoá được Opex / dự án Capex đã có hợp đồng.
- **Version**: mỗi lần upload file .docx tạo version mới không sửa được (v1, v2…), ghi rõ bên chỉnh sửa — Legal (nội bộ),
  Finance (nội bộ), Đối tác — người upload, thời gian, ghi chú. **Chỉ một nhánh**: form upload gửi kèm version đang
  dựa trên; nếu đã có version mới hơn, hệ thống từ chối (409) và yêu cầu tải bản mới nhất về sửa tiếp.
- **So sánh** hai version bất kỳ theo đoạn và theo từ; mỗi thay đổi được tô màu theo **bên đã tạo ra nó** (kể cả qua
  các version trung gian: so v1 → v4 vẫn biết dòng nào Đối tác sửa ở v2, dòng nào Finance thêm ở v3). Lịch sử dạng
  dòng thời gian.
- **Trạng thái**: Nháp → Đang đàm phán (tự chuyển khi có v2) → Đã chốt (Final, quyền Duyệt, chọn version chốt) →
  Đã ký (tải bản scan PDF).
- **Hợp đồng cũ đã ký**: hợp đồng chưa có version .docx nào có khối *Lưu trữ hợp đồng đã ký*. Người có quyền Duyệt tải thẳng
  bản ký PDF lên, hợp đồng chuyển sang Đã ký mà không qua đàm phán / Final, nên không có lịch xoá version. Khi đã có
  version .docx thì vẫn phải chốt Final trước.
- **Tự xoá version cũ**: khi chốt Final, file và nội dung văn bản của các version không phải Final bị xoá sau thời gian
  chờ (Cài đặt → mặc định 30 ngày; job chạy hằng ngày cùng job nhắc hạn). Admin **huỷ** hoặc bật lại lịch xoá trên
  chi tiết hợp đồng. Giữ lại bản Final, bản ký, thông tin version (người upload, thời gian, hash) và nhật ký xoá
  (`spend.contract.purge`); tải file đã xoá trả 410.
- File chỉ nhận .docx (version) và PDF (bản ký), kiểm tra nội dung, từ chối macro và DOCTYPE / ENTITY trong XML.
- **Thanh toán hợp đồng** (mục *Thanh toán* trong chi tiết hợp đồng):
  - Các **đợt thanh toán**: số đợt, nội dung, % giá trị hợp đồng (tự tính số tiền từ giá trị khoản Opex / tổng hạng mục
    Capex) hoặc số tiền, hạn thanh toán hoặc điều kiện (“sau nghiệm thu”…), ghi chú. Tổng hợp: giá trị tham chiếu, tổng
    các đợt (cảnh báo khi lệch giá trị), đã thanh toán, còn lại; đợt quá hạn tô đỏ, còn ≤ 30 ngày tô vàng.
  - **Checklist hồ sơ** từng đợt, tạo sẵn từ danh sách mặc định (Cài đặt → Chi phí & nhắc hạn, mặc định: Đề nghị thanh
    toán, Hóa đơn GTGT, Biên bản nghiệm thu / bàn giao — bắt buộc; Bảo lãnh, Phiếu xuất kho / CO-CQ — không bắt buộc);
    thêm / bớt hồ sơ, đánh dấu bắt buộc, **tick** khi đã có (ghi người tick, thời điểm), đính kèm bản scan.
  - Trạng thái: **Chờ hồ sơ** → **Đã nộp hồ sơ** (chỉ khi đủ hồ sơ bắt buộc; checklist khoá lại) → **Đã thanh toán**
    (quyền Duyệt; ngày thanh toán từ năm 2000 đến hôm nay, số tiền thực trả, số chứng từ / UNC). Duyệt mở lại được đợt đã nộp; Admin huỷ được ghi nhận
    thanh toán. Mọi thao tác ghi nhật ký kiểm toán. Không xoá được hợp đồng đã có đợt nộp hồ sơ / đã thanh toán.

**Giai đoạn 5 — Tờ trình từ mẫu của công ty, AI soạn nội dung (đã có)**

- **Mẫu**: admin tải file .docx tờ trình đang dùng (Cài đặt → Chi phí & nhắc hạn → Tờ trình & AI), chọn loại
  **Mẫu A — trình Tổng Giám Đốc** (thân ngắn, chi tiết vào phụ lục) hoặc **Mẫu B — trình Ban Mua sắm / COO** (chi tiết,
  so sánh phương án, nhà cung cấp, chi phí). Không cần chèn placeholder: hệ thống đọc cấu trúc của chính file —
  bảng *Về việc / Đề xuất bởi / Trình đến / Thời gian*, dòng *Kính gửi*, các **mục đánh số**, **Phụ lục …**, bảng ký —
  và hiển thị mục nào sẽ được soạn, mục nào **giữ nguyên** (khai báo xung đột lợi ích), mục **để trống** (Ý kiến FAD…).
- **Người ký / người nhận** cấu hình theo từng loại mẫu (vai trò Đề xuất / Kiểm soát / Tham vấn / Phê duyệt, xưng hô,
  họ tên, chức vụ); người Phê duyệt đầu tiên điền vào *Trình đến* và *Kính gửi*. Không cấu hình thì giữ tên trong mẫu.
- **Soạn**: chọn một dự án Capex hoặc một / nhiều khoản Opex + loại mẫu, ghi bối cảnh (lý do, phương án đã cân nhắc).
  File .docx được tạo từ **bản sao của chính mẫu** (giữ font, đánh số, header / footer, logo; bảng và gạch đầu dòng mới
  sao chép định dạng của mẫu) để tải về chỉnh tiếp. Lưu tờ trình mã `TT-<năm tài chính>-<số>`, trạng thái Nháp →
  Đã trình → Đã duyệt / Không duyệt (quyền Duyệt), gắn được với hợp đồng.
- **AI** (Anthropic Claude, mặc định `claude-opus-5-5`): chỉ chạy khi admin chọn *Anthropic*, nhập API key **và** tick
  *Cho phép gửi dữ liệu ra ngoài*. Gửi đi: nội dung yêu cầu, các khoản Opex / hạng mục Capex (mã, nội dung, nhà cung cấp,
  thời hạn, số tiền), bối cảnh người soạn nhập; **không** gửi serial thiết bị, email, mật khẩu. Kết quả dạng JSON theo
  cấu trúc mẫu, chỉ ghi vào các mục được phép soạn; AI lỗi / từ chối thì vẫn tạo file chỉ điền dữ liệu kèm cảnh báo.
  **Không dùng AI**: điền các trường đầu tờ trình, bảng ký và bảng chi phí; các mục còn lại ghi “[Cần soạn: …]”.
  API key lưu mã hoá (`SECRETS_KEY`), không trả về API. Pod cần ra được `api.anthropic.com:443`.

**V1 — Nhà cung cấp và so sánh báo giá (đã có)** — thiết kế [`docs/design/spend-vendor-quotes.md`](design/spend-vendor-quotes.md)

- **Nhà cung cấp** (menu *Nhà cung cấp*): **tên viết tắt** (duy nhất, không phân biệt hoa thường) dùng thống nhất trong
  bảng so sánh, phiếu đánh giá, kết luận và tờ trình; **tên gọi khác** (vd *Thakral One* = *THRAKONE*) để nhận đúng NCC
  khi tên trên báo giá viết khác; MST, địa chỉ, liên hệ, lĩnh vực, trạng thái (Tạm ngừng / Không hợp tác phải ghi lý do);
  lịch sử báo giá (điểm, được chọn), hợp đồng, Opex, hạng mục Capex.
- **Gói báo giá** `BG-<năm tài chính>-<số>` (menu *So sánh báo giá*): khối Cabling (gồm Hub) / Network /
  Video Conference / Khác, dự toán trước VAT, dự án Capex hoặc khoản Opex (một ô, chỉ gắn một), số báo giá tối thiểu
  (mặc định 3). Danh sách gói hiện *x/tối thiểu đã kiểm tra · nhận y*: chỉ báo giá đã kiểm tra mới tính là đủ.
  - **Upload** báo giá từng NCC: Excel / Word và **PDF xuất từ Excel / Word** (có lớp chữ) được đọc ngay bằng code
    (tìm dòng tiêu đề *STT / Hạng mục / SL / Đơn giá / Thành tiền*, dòng Cộng / VAT / Tổng); **PDF scan** đọc bằng AI
    (cùng cấu hình AI của tờ trình, chỉ khi admin đã bật và cho phép gửi ra ngoài). AI chỉ *chép* mọi dòng kèm STT như
    in, không tính lại và không tự quyết dòng nào được cộng. Sửa dòng cho khớp file gốc, rồi bấm **Xác nhận đã kiểm tra**.
  - **Kiểm tra công thức** (bằng code): SL × Đơn giá ≠ Thành tiền, cộng dòng ≠ Cộng NCC ghi, VAT sai tỷ lệ, Tổng sai,
    thiếu số, thành tiền 0, dòng trùng, ngoại tệ thiếu tỷ giá. Cảnh báo khi giá trị báo giá được chọn lệch dự toán > 1%.
  - **Cách hiểu bảng** (`spend/quote_layout.py`): mỗi NCC trình bày bảng một kiểu. Sau khi chép, hệ thống thử mọi tổ hợp
    cách hiểu và giữ cách cộng ra đúng *Trước VAT / VAT / Tổng* NCC in:
    - *Giá trên dòng nhóm* — “II. Catalyst 9300 — SL 2 — đơn giá — thành tiền”, bên dưới là mã linh kiện chỉ có SL: dòng
      nhóm được cộng, mã linh kiện thành loại *Chi tiết* (không tính tiền) (nhận theo STT: nhóm I, II… hoặc nhóm có STT còn linh kiện
      không có);
    - *Gói × N, chi tiết cho 1 bộ* — dòng gói “Phòng họp — SL 2 — đơn giá X” và chi tiết cộng đúng X: chi tiết được nhân
      N (cột **Số bộ**, trống = 1). Báo giá đã nhân sẵn SL ở từng dòng giữ nguyên;
    - *Bỏ dòng cộng nhóm / cộng trang* — “Cộng mục A”, “Cộng trang / Chuyển sang trang sau” chép như dòng hàng;
    - *Bỏ hạng mục tuỳ chọn* — “Tuỳ chọn / Option” in trong bảng nhưng không cộng vào tổng.
    NCC in tổng mà không cách nào khớp: giữ dòng như bản chép để cảnh báo chỉ đúng chỗ lệch. Thẻ NCC ghi “Cách hiểu bảng: …”;
    trong **Xem / sửa báo giá**, ô **Cách hiểu bảng** liệt kê các cách khác (cộng ra bao nhiêu, khớp mấy số NCC ghi) để đổi
    mà không gọi lại AI; dòng *Cộng dòng hàng · NCC ghi · lệch* tính lại ngay khi sửa. Dòng đã sửa tay thì không đổi cách
    hiểu được nữa (đọc lại file để chọn lại). Báo giá đọc trước bản này: bấm *Đọc PDF bằng AI* / *Đọc lại file* lại.
  - **Ghi nhớ theo NCC**: khi bấm **Xác nhận đã kiểm tra** và dòng khớp *Trước VAT*, cách hiểu được lưu cho NCC + dạng bảng
    (cách đọc, STT La Mã, dòng chỉ có SL, VAT từng dòng, dòng tổng — bảng `spend_quote_layouts`). Lần sau cùng NCC, cùng
    dạng bảng: cách đó được ưu tiên, kể cả khi báo giá không in tổng. Xem / quên mẫu đã học ở **Mua sắm →
    Mẫu báo giá đã học** (`#/procure/layouts`, kèm tỷ lệ báo giá đã kiểm tra tự khớp không sửa tay, theo cách đọc).
  - **Đo tỷ lệ tự khớp**: `python -m app.spend.quote_eval tests/fixtures/quotes` (bộ mẫu chuẩn: báo giá thật CMC / SVT /
    HPT + mẫu tổng hợp) hoặc `python -m app.spend.quote_eval --db` trong pod (báo giá đã kiểm tra: tỷ lệ không phải sửa
    tay, theo cách đọc). Gặp kiểu bảng mới: thêm mẫu vào bộ chuẩn, rồi thêm một cách hiểu ở `quote_layout.LAYOUTS`.
  - **VAT theo từng dòng**: báo giá in thuế từng dòng (phần cứng 8 %, phần mềm / license *KCT* hoặc “-”) thì VAT được
    tính dòng theo dòng (cột **VAT %** / **Thuế GTGT**; KCT = 0), thẻ NCC hiện “VAT KCT / 8%”. Khi cộng dòng hoặc VAT
    vẫn lệch, cảnh báo gợi ý nguyên nhân: báo giá gấp N lần (thiếu Số bộ), một dòng là dòng gói / dòng cộng nhóm bị tính
    trùng, hoặc các dòng phần mềm có thể không chịu VAT.
  - Ô tiền trong *Dòng báo giá* hiện kiểu `1.631.800.000` (phần lẻ sau dấu phẩy); gõ `1631800000` hay `1,631,800,000`
    đều được, rời ô sẽ tự định dạng lại.
  - **So sánh**: ghép hạng mục giữa các NCC theo model → mô tả gần giống (ghép tay được), ô thấp nhất tô xanh, chênh %
    từng hàng, tổng trước VAT / hạng mục chung / tổng NCC ghi, xếp hạng, điều kiện thương mại. Xuất Excel có công thức.
  - **Phiếu đánh giá NCC** theo mẫu EVALUATION FORM: khung tiêu chuẩn 70% (6 tiêu chí cố định tỷ trọng), khung mở rộng
    30% (2–4 tiêu chí, mặc định theo khối), điểm 1–10, Total và xếp loại ≥ 8 A / ≥ 7 B / ≥ 6 C / Không đạt; gợi ý điểm
    *Giá thành* từ báo giá. Xuất Excel cùng bố cục, Total và Loại đánh giá là công thức.
  - **Gợi ý điểm theo giá**: chỉ hàng *Giá thành* được điền sẵn (in nghiêng, theo Tổng NCC ghi: rẻ nhất 10, mỗi 5% cao
    hơn trừ 1). Tiêu chí khác để trống cho người chấm; chấm đủ mọi ô của một NCC mới có Tổng điểm / Loại đánh giá. *Kết
    luận* để trống; **Gợi ý lại theo giá** điền lại hàng Giá thành và câu “Đề xuất chọn …” theo giá hiện tại. Mọi ô sửa
    được; chỉ lưu khi bấm **Lưu đánh giá**.
  - **Chọn NCC** (quyền Duyệt): chỉ báo giá đã kiểm tra; ít hơn số báo giá tối thiểu thì phải ghi lý do; kết luận mặc
    định “Đề xuất chọn <tên viết tắt>”. Mở lại được để sửa. Mọi thao tác ghi nhật ký kiểm toán.
  - Số đếm tách *mời* và *nhận*: "Nhận 1 / mời 3 NCC". NCC mới thêm tên mà chưa có file hay dòng giá không tính là một báo giá, kể cả ở
    hồ sơ nhà cung cấp.

**V2 — Cải tạo văn phòng, phần IT (đã có)** (menu *Quản lý dự án*; dự án IT: quy mô tự đặt, tiền từ Capex hoặc nhập tay, so sánh theo chỉ số với dự án IT tương đồng)

- **Dự án** `CTVP-<năm>-<số>`, một tầng một năm (FL6 2026…).
- **Trang dự án**: dòng tóm tắt dưới tiêu đề (giai đoạn · dự toán · thực chi); dự án IT xếp khối So sánh ngay sau Tiền. *Soạn tờ
  trình* mở form tờ trình điền sẵn Capex + tên dự án (dự án chưa gắn Capex: nút khoá, ghi “Gắn Capex để soạn tờ trình”). Đổi giai
  đoạn phải xác nhận; *Chốt thực chi* là nút chính ở Nghiệm thu / Bàn giao; *Xoá dự án* ở cuối thanh nút, có xác nhận.
  - Quy mô: số node mạng, nhân sự (NS), phòng hub, phòng họp, phòng họp có VC, access point, m².
  - Nhãn cấu hình: 10G, Wifi7…
  - Liên kết Capex. Gói báo giá (V1) gắn được với dự án theo khối.
  - So sánh dự án IT: bật *Chỉ dự án quy mô tương đồng (±50 %)* để chỉ giữ dự án có giá trị chỉ số trong 0,5–1,5 lần dự án này (tính theo từng chỉ số, kết hợp được với lọc cùng thẻ); trang ghi số dự án bị loại. Biểu đồ cột ngang cho chỉ số đang chọn (mặc định chỉ số lệch nhiều nhất) hiện đơn giá của dự án này và tối đa 12 dự án gần trung vị nhất, kèm đường trung vị.
- **Danh mục dự án (Excel)**: nút *Excel danh mục* ở trang danh sách (theo loại đang chọn) và thẻ *Danh mục dự án* ở Trung tâm báo cáo
  (lọc loại / trạng thái). Một dòng mỗi dự án, cùng số với danh sách: giá trị chính và nguồn số, mốc kế tiếp, số mốc quá hạn, tài liệu còn
  thiếu tới giai đoạn hiện tại. Dự án lịch sử ghi “—” ở mốc và tài liệu; không có dòng tổng; tối đa 500 dự án.
  Cải tạo đã chốt chỉ có dự toán không có giá trị chính trong danh mục (so sánh lịch sử theo thực chi / báo giá trúng).
  Dự án đánh dấu lịch sử không hiện tiến độ / tài liệu trên trang và hồ sơ xuất.
- **Tiến độ** (mọi dự án chưa chốt, cả IT và cải tạo):
  - **Giai đoạn**: Khởi tạo → Khảo sát → Chào giá → Phê duyệt → Triển khai → Nghiệm thu → Bàn giao, rồi *Đóng*. Đổi giai đoạn
    bằng dải giai đoạn trên trang dự án (quyền Sửa). Từ *Triển khai* trở đi trạng thái dự án là “Đang thi công”, trước đó là
    “Lập kế hoạch”. *Đóng* chỉ có qua nút *Chốt thực chi*; *Mở lại* giữ nguyên giai đoạn cũ. Dự án lịch sử nhập từ file không có khối Tiến độ.
  - **Hồ sơ dự án xuất PDF / Excel** (IT và cải tạo) có thêm phần *Tiến độ* (giai đoạn, mốc quá hạn / sắp đến / xong, checklist có / thiếu) và *Tài liệu* (loại, số, ngày, NCC, tiền, serial — PDF hiện tối đa 5 serial rồi “… +k”, Excel đủ), cùng số với trang; dự án lịch sử không có hai phần này.
  - **Mốc**: tên, giai đoạn, hạn (bắt buộc), ghi chú; đánh dấu *Xong* / *Bỏ xong*, sửa, xoá. Dự án đã chốt thì không sửa được mốc.
  - **Quyền**: quyền Sửa làm được mọi việc trên, trừ việc có chạm giai đoạn *Nghiệm thu* hoặc *Bàn giao* (đổi giai đoạn dự án vào / ra
    hai giai đoạn này, đánh dấu xong, bỏ xong, xoá, đổi giai đoạn của mốc) — các việc đó cần quyền Duyệt. Mọi thao tác ghi nhật ký kiểm toán.
  - **Tài liệu theo giai đoạn**: Chào giá → báo giá; Phê duyệt → hợp đồng; Nghiệm thu → biên bản nghiệm thu; Bàn giao → biên bản bàn giao,
    CO, CQ. Một dòng là “Có” khi có tài liệu loại đó trong *Tài liệu* của dự án, trong *Hồ sơ chứng từ* liên kết với dự án (tài liệu
    còn hiệu lực, do người nhập hoặc hồ sơ đã được tách và lưu), hoặc: báo giá — gói báo giá của dự án (gắn dự án, hoặc cùng Capex với
    dự án IT) có báo giá đã có file; hợp đồng — dự án IT có Capex và hợp đồng của Capex đó đã ký. Chưa thì “Chưa có”. Chỉ để nhắc
    việc, không chặn đổi giai đoạn; tải biên bản lên chỉ cần quyền Sửa, cổng duyệt nằm ở mốc.
- **Tài liệu dự án** (khối *Tài liệu* trên trang dự án, dự án IT và cải tạo):
  - *Thêm tài liệu* (quyền Sửa): chọn file PDF / .docx / .xlsx (kiểm theo nội dung, không theo đuôi; **CO / CQ dạng ảnh hãy scan thành PDF**),
    loại (12 loại của Hồ sơ chứng từ: báo giá, hợp đồng, biên bản nghiệm thu / bàn giao, CO, CQ…), tiêu đề, số, ngày, nhà cung cấp, số tiền
    và serial (mỗi dòng một serial hoặc cách nhau dấu phẩy, tối đa 200; CO / CQ hiện serial ngay trong danh sách).
  - Sửa trường, xoá (xoá luôn file), tải về. Dự án đã chốt: chỉ quyền Duyệt tải lên / sửa / xoá. Xem và tải về cần quyền Xem.
  - Danh sách gồm cả tài liệu hiện hành của *Hồ sơ chứng từ* liên kết với dự án (hiện mã HSCT, bấm để mở hồ sơ; sửa ở đó). Từ hơn 10 tài
    liệu có ô lọc (ngay trên trình duyệt) theo tên, số, nhà cung cấp hoặc serial (so serial không phân biệt hoa thường, bỏ dấu cách / gạch).
  - **Tìm kiếm**: ô *Tìm dự án và nội dung tài liệu* trên danh sách dự án (từ 2 ký tự, không phân biệt hoa thường / dấu) tìm theo mã, tên, tầng
    và theo nội dung tài liệu của dự án (tải lên, hồ sơ chứng từ liên kết đã tin cậy, file báo giá của gói chào giá), hiện đoạn trích có đánh dấu.
    Chỉ tìm được file đã đọc chữ: PDF scan ảnh không có nội dung để tìm; .docx chỉ đọc đoạn văn và bảng (không đọc header / footer);
    PDF chỉ 100 trang đầu (file bị cắt có ghi chú “Chỉ tìm trong phần đầu file”). File hợp đồng / thanh toán không gắn dự án không nằm trong kết quả.
    File mới tải lên tìm được sau khi tác vụ nền đọc xong file (vài phút).
  - Dự án còn tài liệu tải lên thì không xoá được — xoá tài liệu trước. Tài liệu từ hồ sơ nối hợp đồng / thanh toán / Capex không hiện ở đây.
  - **Nhắc hạn**: mốc chưa xong của dự án chưa chốt, hạn trong 14 ngày hoặc đã quá hạn, hiện ở Inbox (nguồn Chi phí; ≤ 14 ngày cần chú ý,
    ≤ 3 ngày cảnh báo, quá hạn vượt ngưỡng) và Lịch hạn (loại *Mốc dự án*; mốc quá hạn trên 90 ngày không còn hiện — xoá mốc hoặc chốt dự án). Không gửi email.
- **3 khối, mỗi khối có nhóm chi phí chuẩn** (khởi tạo theo file so sánh đang dùng; admin sửa ở nút *Nhóm chi phí*):
  - Cabling gồm Hub: vật tư cáp, cáp quang, ống PVC, rack, access control, camera, sàn nâng, UPS, điều hoà, nhân công,
    điện cho VC, di dời máy tính, quản lý dự án, phát sinh.
  - Network: AP, Switch (gồm L3 / L2 / license), SFP, triển khai.
  - Video Conference: phòng họp có VC, phòng chỉ trình chiếu, thiết bị chung.
  - Tên gọi khác của từng nhóm dùng để ghép dòng báo giá vào nhóm.
- **Số liệu theo nhóm**: *Dự toán*, *Báo giá trúng*, *Thực chi* (thực chi cần quyền Duyệt).
  - *Lấy báo giá trúng từ NCC được chọn*: cộng các dòng của báo giá được chọn theo nhóm. Dòng chưa ghép được phải
    chọn nhóm (hệ thống nhớ lựa chọn).
  - **Chốt thực chi** (Duyệt): nhóm chưa có thực chi lấy theo báo giá trúng. Dự án đã chốt trở thành lịch sử cho
    các tầng sau.
- **So sánh lịch sử**:
  - Nguồn số liệu: lịch sử dùng **thực chi** (không có thì dùng báo giá trúng, không bao giờ dùng dự toán).
  - Chỉ số chuẩn hoá giống file đang dùng: `ROUNDUP(tổng / số node, 0)` cho Facility và Network,
    `ROUNDUP(tổng / số phòng họp VC, 0)` cho VC.
  - Cảnh báo khi lệch quá **±15%** so với trung vị các tầng **cùng cấu hình**. Khác cấu hình thì ghi rõ “khác cấu hình
    — không kết luận đắt / rẻ”.
  - Thiếu số liệu thì ghi “không có số liệu”, không ghi 0 và không chia.
  - Chọn được tầng nào đưa vào so sánh.
- **Nhập lịch sử** (admin) từ file so sánh bố cục *Summarize*:
  - Đọc các bảng “SO SÁNH CHI PHÍ …”, các cột tầng, quy mô trong tiêu đề cột (“(62 nodes) - 24 NS”, “(10G & Wifi7)”),
    số phòng VC.
  - Phát hiện lệch dự toán so với bảng so sánh (vd ô dự toán trống ở RACK CABINET / PHÁT SINH), tiêu đề khối chép
    nhầm, khối không có số liệu.
  - Xem trước, nhập năm và loại số liệu cho từng tầng, rồi mới lưu. Nhập lại cùng tầng / năm thì cập nhật.
- **Xuất**:
  - Excel theo bố cục Summarize, có công thức `SUM` / `ROUNDUP` và vendor theo tên viết tắt; kèm sheet Chỉ số và
    sheet Cảnh báo.
  - PDF tóm tắt: tổng kết chênh lệch, báo giá theo khối, so sánh chỉ số, chi tiết theo nhóm.

**V3 — AI và liên kết sau khi chọn NCC (đã có)**

- **AI tóm tắt khác biệt nội dung** (tab *So sánh*): AI đọc dòng hàng, model, số lượng và điều khoản của từng NCC, chỉ
  ra khác biệt về phạm vi / cấu hình, rủi ro nếu chọn giá thấp nhất mà chưa làm rõ, và câu hỏi cần gửi NCC.
  - Giá vẫn do hệ thống tính, AI không tính giá.
  - Gửi đi: tên viết tắt NCC, dòng hàng, tổng tiền, điều khoản. Không gửi liên hệ, file hay người dùng.
  - Chỉ chạy khi admin đã bật AI. Mỗi lần gửi đều ghi nhật ký.
- **Tra cứu đơn giá** (trang *So sánh báo giá*): tìm theo model hoặc tên hàng trong các báo giá đã kiểm tra.
  - Đơn giá quy đổi VND, theo NCC và gói.
  - Thống kê thấp nhất / trung vị / cao nhất theo model và năm.
- **Sau khi chọn NCC** (tab *Kết luận*):
  - *Tạo dự án Capex*: một hạng mục tổng, hoặc mỗi dòng báo giá một hạng mục. NCC và VAT theo báo giá. Có số năm
    bảo hành thì tự sinh Opex gia hạn.
  - *Tạo hợp đồng* gắn với dự án Capex đó.
  - *Soạn tờ trình Mẫu B*. Dữ liệu cho AI và bảng trong tờ trình gồm:
    - bảng so sánh NCC (trước / sau VAT, chênh giá, điểm, xếp loại), tiêu chí đánh giá, lý do lựa chọn;
    - tóm tắt khác biệt (nếu đã chạy);
    - so sánh lịch sử cải tạo (nếu gói gắn dự án cải tạo).

**Thao tác chung các trang Tài chính**: trạng thái dùng từ tài chính (Quá hạn, Sắp đến hạn…), không dùng 4 mức hạ tầng; ô tìm
kiếm không được nhớ giữa các phiên (các bộ lọc khác vẫn nhớ); lưu khoản mới mà bộ lọc đang ẩn thì có thông báo kèm **Xoá lọc**;
chọn khoản Opex cho tờ trình bằng danh sách tích có ô tìm và tổng đang chọn. Trang Đợt thanh toán: ghi nhận xong vẫn đứng ở đợt
vừa ghi; từ hai đợt đã nộp chứng từ, quyền Duyệt có **Ghi nhận nhiều đợt** (một ngày chung, mỗi đợt vẫn kiểm chứng từ riêng).
Tổng quan nêu số khoản cần quyết định (hết hạn trong 90 ngày, gồm Dự kiến) và số tiền.

### Wizard theo dòng ngân sách và nhập dữ liệu cũ (Ngân sách → Opex / Capex)

Mỗi dòng Opex / Capex là một hồ sơ làm việc theo bước. Mở chi tiết dòng: thanh bước ở đầu cho biết hồ sơ đang ở đâu, nút
chính duy nhất **Bước tiếp: …** dẫn thẳng tới việc cần làm (tạo hợp đồng, chốt Final, tải bản ký, khai đợt, nộp hồ sơ
đợt, ghi nhận thanh toán, duyệt dự án, gia hạn). Lần sau vào chỉ cần bấm lại nút này.

- **Các bước**
  - Opex: Thông tin → Tờ trình (tuỳ chọn) → Hợp đồng → Đợt thanh toán → Thanh toán → Hồ sơ → Hoàn tất.
  - Capex: Thông tin → Báo giá (tuỳ chọn) → Tờ trình (tuỳ chọn) → Duyệt → Hợp đồng → Đợt thanh toán → Thanh toán → Hồ sơ →
    Hoàn tất.
  - Không bước nào bị khoá: tờ trình và báo giá là tuỳ chọn, có thể làm hợp đồng trước.
  - Đợt đã trả nhưng thiếu chứng từ vẫn tính *Hoàn tất*; bước Hồ sơ hiện cảnh báo “Thiếu chứng từ ở N đợt”.
  - Lịch thanh toán chưa phủ hết ngân sách thì có ghi chú “Lịch thanh toán mới phủ N% ngân sách”.
- **Khoản gia hạn**: khoản không có hợp đồng riêng dùng hợp đồng của khoản gần nhất trên chuỗi gia hạn (tối đa 5 đời),
  ghi “Hợp đồng ở OPX-…”. Hợp đồng nhiều năm gắn ở năm đầu vẫn nhắc các đợt của các năm sau.
- **Liên quan**: tờ trình, gói báo giá, dự án cải tạo, dòng Ngân sách năm sau trỏ tới dòng này. Mã bấm được.
  Hồ sơ chứng từ gắn với dòng hiện ngay trong chi tiết; nút *Tải hồ sơ cho mục này* tạo hồ sơ đã gắn sẵn liên kết.
- **Danh sách**: mỗi hàng ghi “Bước n/N · tên bước”. Tổng quan ngân sách có khối **Theo bước**: số dòng đang dừng ở mỗi
  bước; bấm vào để mở danh sách đã lọc theo bước đó.
- **Biểu đồ của Tổng quan ngân sách** (số lấy từ cùng báo cáo với PDF / Excel):
  - *Luỹ kế đã trả và còn lịch*: nét liền = tiền đã trả cộng dồn; nét đứt = cộng thêm đợt chưa trả theo hạn (đợt quá hạn dồn vào kỳ kế
    tiếp); đường ngang = ngân sách của các khoản đang lọc. Chỉ vẽ khi lịch phủ từ 20 % ngân sách.
  - *Trừ dần từ ngân sách*: đã trả, còn lịch của hợp đồng đã ký, còn lịch của hợp đồng chưa ký, phần *Chưa có lịch* (hoặc *Vượt ngân sách*).
    *Chưa có lịch* không phải tiền dư: khoản chưa khai đợt thanh toán vẫn nằm ở đây.
  - *Theo năm tài chính*: thanh nền = ngân sách (Opex + Capex), vạch dọc = lịch thanh toán, phần tô đậm = đã trả. Đã trả / lịch tính
    theo năm của khoản, không theo ngày trả.
  - *Dòng tiền theo tháng*: cột chồng đã trả · còn lịch của hợp đồng đã ký · còn lịch của hợp đồng chưa ký, theo ngày trả / ngày hạn của
    từng đợt (quá 24 tháng thì gộp theo quý; “Trước”, “Sau”, “Chưa có hạn” ở hai đầu). Tháng đã qua có dải nền nhạt: phần còn lịch ở đó
    là đợt quá hạn chưa trả. Dòng phụ ghi độ phủ (số khoản / dự án có lịch, % ngân sách); dưới 20 % thì không vẽ và nêu bước kế:
    khai đợt thanh toán trong hợp đồng.
  - *Opex hết hạn theo tháng*: hàng = loại chi phí, cột = “Quá hạn” rồi các tháng (gộp quý khi cửa sổ dài hơn 18 tháng). Ô đậm hơn = nhiều
    tiền hơn (5 nấc theo phân vị của các ô có tiền), ô trống = không có khoản. Trên điện thoại bảng xoay: hàng là tháng.
  - Bảng *Nhà cung cấp lớn nhất* có thêm dòng “Khác (n NCC)”, “Chưa gán NCC” và câu “3 nhà cung cấp lớn nhất chiếm x % tổng”.

**Nhập dữ liệu cũ** (quyền Duyệt). Dùng khi việc đã xảy ra trước khi dùng ICO:

- Khối *Nhập dữ liệu cũ* trên chi tiết Opex: tên hợp đồng, PDF đã ký + ngày ký, các đợt đã trả (số tiền, ngày trả, số
  UNC). Hệ thống tạo hợp đồng, lưu bản ký, tạo đợt và ghi nhận đã trả. Lỗi giữa chừng thì dừng và mở hợp đồng để làm tiếp.
- Nút *Đã trả trước đây* trên đợt đang chờ hồ sơ: ghi nhận đã trả không qua checklist. Ngày trả phải **trước ngày tạo
  đợt** trong ICO và từ năm 2000; đợt mới trả thì nộp hồ sơ rồi ghi nhận như thường. Đợt nhập kiểu này mang nhãn
  *Nhập dữ liệu cũ*; chứng từ bổ sung qua Hồ sơ chứng từ. Bỏ ghi nhận đưa đợt về *Chờ hồ sơ*.
- Hợp đồng chưa có version .docx: khi tải bản ký nhập thêm **ngày ký** thật.
- *Nhập tờ trình đã duyệt (PDF)*: lưu tờ trình ở trạng thái Đã duyệt với ngày duyệt thật, gắn Opex / Capex. Mã tờ trình theo
  năm tài chính của ngày duyệt (hoặc của dự án Capex). Nhập nhầm thì admin xoá được (chỉ tờ trình *Nhập từ PDF*).
- Gói báo giá gắn được vào một khoản Opex (hoặc một dự án Capex, không cả hai) và chuyển thẳng thành hợp đồng của khoản đó.
- **Nhập Excel hợp đồng & đợt** (mẫu `template.xlsx?kind=contract`): mỗi dòng một đợt; dòng cùng mã Opex / Capex và cùng tên
  hợp đồng gộp thành một hợp đồng (trạng thái Nháp, tải bản ký sau). Có ngày trả thì đợt được ghi đã trả như trên (ngày phải
  trước hôm nay); có số tiền đã trả / số UNC mà thiếu ngày trả là lỗi dòng. Cột tiền và ngày trả phải đúng tên trong mẫu
  (cột “Ngày thanh toán dự kiến” không được hiểu là ngày trả); màn xem trước hiện cột trong file được hiểu là gì. Nhập lại
  cùng file bỏ qua hợp đồng đã có.

### Luồng hợp đồng: giá trị, bước tiếp, lịch thanh toán, gắn chứng từ hàng loạt

Trang **Hợp đồng & thanh toán** dùng cùng bảng quy tắc bước với wizard Opex / Capex, nên danh sách, chi tiết hợp đồng và
nút *Bước tiếp* của dòng ngân sách luôn nói cùng một việc.

- **Tình hình chung**: đầu trang đếm hợp đồng theo bước trên toàn bộ hợp đồng (không theo trang đang xem). Mỗi hàng
  ghi “Bước kế: …”.
- **Chi tiết hợp đồng**:
  - thanh bước của dòng Opex / Capex cha và một nút chính cho bước tiếp theo: tải bản v1, chốt Final, tải bản ký,
    khai đợt, nộp hồ sơ, ghi nhận thanh toán;
  - khi còn đợt đã trả mà thiếu chứng từ (kể cả đợt nhập dữ liệu cũ), bước chính là “Liên kết hồ sơ chứng từ đợt N”,
    đứng trước gia hạn;
  - khối **Liên quan** liệt kê tờ trình, Opex / Capex và hồ sơ chứng từ; mã bấm được.
- **Giá trị hợp đồng** là cơ sở để tính các đợt theo %.
  - Chưa nhập thì lấy ngân sách hiện tại của dòng Opex / Capex. Ngân sách đổi thì giá trị đổi theo.
  - Tạo hợp đồng từ tờ trình đã duyệt có gói báo giá ghi rõ VAT: điền sẵn giá trị sau VAT và nhà cung cấp của phương án
    đã chọn. Báo giá không ghi VAT thì chỉ điền nhà cung cấp.
  - Sửa giá trị: chỉ quyền Duyệt, kể cả sau khi ký. Giá trị phải lớn hơn 0; để trống thì quay về theo ngân sách.
- **Lịch thanh toán theo mẫu** (nút *Lập lịch thanh toán*, khi hợp đồng chưa có đợt):
  - *Một lần*: một đợt.
  - *Chia đợt*: N đợt chia đều. Làm tròn nửa lên; đợt cuối nhận phần lẻ, nên tổng luôn đúng bằng giá trị hợp đồng.
  - *Theo kỳ*: tháng / quý / năm. Các kỳ nối liền nhau, tối đa theo giới hạn số đợt.
  - Hợp đồng chưa có giá trị riêng: số tiền nhập ở hộp thoại được lưu thành giá trị hợp đồng. Đã có giá trị khác thì
    hệ thống báo xung đột, không ghi đè.
- **Gắn chứng từ hàng loạt**:
  - Mở một đợt đang chờ hồ sơ. Nếu hồ sơ chứng từ đã tách có tài liệu khớp các dòng checklist còn trống, nút
    *Gắn N tài liệu đã tách* hiện ra. Hộp thoại ghép mỗi tài liệu với một dòng, tích chọn rồi gắn một lần.
  - Có lỗi thì không gắn tài liệu nào.
  - Tài liệu đã nằm trong checklist của hợp đồng (cùng nội dung file) được liệt kê riêng là “Đã gắn trước đó”,
    không gợi ý lại.
  - Mỗi lần gắn tối đa 50 tài liệu / 100 MB.
  - Hệ thống không tự đánh dấu “đã có”: người dùng kiểm từng chứng từ rồi đánh dấu.
  - Ở **Hồ sơ chứng từ**, hồ sơ đã tách và gắn với hợp đồng / đợt / Opex / Capex có khối **Đợt đang chờ chứng từ**.
    Nút *Gắn vào đợt N* mở cùng hộp thoại.
- **Tờ trình → hợp đồng**: tờ trình đã duyệt, gắn một dòng Opex hoặc một dự án Capex và chưa có hợp đồng có nút
  *Tạo hợp đồng*. Hợp đồng mới tự gắn với tờ trình; chỉ gắn được tờ trình đã duyệt của cùng dòng.
- **Từ chối tờ trình** phải ghi lý do (≤ 500 ký tự). Lý do hiện trên tờ trình cho người soạn và mất khi trình lại.

### Hồ sơ chứng từ (miền Tài chính)

Một file PDF scan tổng (đề nghị thanh toán, hợp đồng, hoá đơn, CO, CQ, biên bản…) được chia thành từng tài liệu riêng,
mỗi tài liệu một file PDF nhỏ, rồi liên kết vào dự án, hợp đồng, đợt thanh toán, dự án Capex hoặc khoản Opex. Vào **Tài chính → Hợp đồng & thanh toán → Hồ sơ chứng từ** (`#/contracts/docs`; đường cũ `#/docbundles` vẫn mở được).

**Luồng**

Đầu khung chi tiết có thanh 5 bước *Tải lên → Chia trang & chọn loại → Chờ duyệt → Đã tách → Liên kết*, bước hiện tại tô đậm. Nút
chính (màu xanh) luôn là việc của bước kế tiếp và có tiền tố **Bước tiếp:** — *Bước tiếp: Lưu → Chờ duyệt* (hồ sơ mới tải lên),
*Bước tiếp: Duyệt & tách* (hồ sơ chờ duyệt), *Bước tiếp: Liên kết hồ sơ* (đã tách mà chưa liên kết — đưa con trỏ tới ô *Liên kết với*),
*Bước tiếp: Phân tích lại bằng AI* (hồ sơ phân tích lỗi, khi AI đang bật). Người không có quyền làm bước đó thấy thẻ **Chờ <vai trò>: <bước>**
thay cho nút (vai trò không có tên riêng ghi *người có quyền*); hồ sơ đã tách và liên kết ghi *Đã xong — Đã tách và liên kết*. Cùng cách này áp dụng cho mọi khung
chi tiết của miền Tài chính. Ở Opex / Capex / hợp đồng, khoản đã đóng chỉ ghi trạng thái, còn ghi chú hoặc bước cần kiểm thì thẻ
ghi việc còn lại, không ghi *Đã xong*. Hồ sơ sang *Chờ duyệt* khi bấm *Lưu* cách chia hoặc khi AI phân tích xong.

**Tiêu đề hồ sơ** sửa được ở ô *Tiêu đề hồ sơ* đầu khung chi tiết rồi bấm *Lưu* (quyền Chi phí editor, ở mọi trạng thái;
đổi tên không làm hồ sơ đã tách quay về *Chờ duyệt*, có ghi nhật ký). Gợi ý chuẩn hoá: `Nhà cung cấp - Opex / Capex / Dự án - Nội dung`.

**Liên kết** (khung chi tiết và hộp thoại Tải lên): chọn Loại → (Hợp đồng) → Đối tượng rồi bấm *Thêm*; Loại / Hợp đồng giữ
nguyên để thêm tiếp. Liên kết chưa lưu ghi “Chưa lưu”; một nút *Lưu* lưu cả liên kết lẫn tài liệu (chỉ gửi phần đã đổi — thêm liên
kết không làm hồ sơ đã tách quay về *Chờ duyệt*).

1. *Tải lên* file PDF (kèm tiêu đề, có thể chọn liên kết ngay). Hệ thống kiểm file, vẽ ảnh thu nhỏ từng trang một lần,
   cấp mã `HSCT-<năm tài chính>-<số>`; hồ sơ ở trạng thái *Đã tải lên*.
2. *Phân tích bằng AI* (tuỳ chọn, xem dưới): chạy nền, trang tự cập nhật khi xong. Hồ sơ sang trạng thái *Chờ duyệt* với các đoạn
   đề xuất. Đang chạy thì có nút *Huỷ phân tích* (hồ sơ về *Chờ duyệt*, giữ các đoạn hiện có). Không dùng AI thì bấm vạch giữa hai trang và tự chia.
3. *Sửa đoạn*: xem ảnh thu nhỏ theo lưới, đổi ranh giới trang, loại tài liệu, số, ngày, nhà cung cấp, số tiền, serial.
   Các đoạn phải phủ kín từ trang 1 tới trang cuối, không chồng, không hở; sai thì báo rõ khoảng trang lỗi và không lưu.
4. *Tách* (hoặc *Tách lại*): mỗi đoạn thành một file PDF `<mã>-<số thứ tự>-<loại>.pdf`; hồ sơ sang *Đã tách*. Đoạn giữ nguyên khoảng trang và loại thì giữ file cũ; thông báo ghi "Đã tạo N file mới" hoặc "Không có thay đổi". File bị thay nằm ở mục thu gọn *Các lần tách trước* (loại, trang, tiêu đề, thời điểm thay, tải về được). Mỗi file tải về riêng được. Ô *Số tiền* nhận kiểu Việt Nam, ví dụ `412.000.000`.
5. *Liên kết* (chọn được nhiều): dự án (DAIT / CTVP), hợp đồng, đợt thanh toán, dự án Capex, khoản Opex (BAU / chi phí hằng năm
   như gia hạn bảo hành, license — danh sách gồm khoản dự kiến và đang hiệu lực). Liên kết ở mức cả hồ sơ.
6. *Gắn vào checklist đợt thanh toán*: xem ở mục dưới.

**12 loại tài liệu** (danh sách cố định): Đề nghị thanh toán · Hợp đồng · Phụ lục hợp đồng · Hoá đơn · Phiếu bảo hành ·
Warranty (hãng) · CO · CQ · Biên bản bàn giao · Chứng nhận dịch vụ / nghiệm thu · Báo giá · Khác.

**AI mặc định tắt**

- Tác vụ *Chia trang hồ sơ chứng từ* (`doc_split`) **tắt mặc định**. Admin bật ở **Cài đặt → AI & MCP** (cùng chính sách, hạn mức
  và nhật ký `ai_runs` như các tác vụ AI khác). Tắt hoặc hết hạn mức: hồ sơ vẫn vào *Chờ duyệt* với một đoạn "Khác" phủ cả file,
  kèm ghi chú để chia tay.
- **Gửi ra ngoài** khi bật: nội dung PDF của hồ sơ đang phân tích, theo từng lô tối đa 30 trang và 15 MB (lô chồng 1 trang để
  nối tài liệu nằm vắt qua biên lô), gửi tuần tự tới nhà cung cấp AI đã cấu hình. Không gửi tên người dùng. Kết quả AI chỉ là
  đề xuất: người duyệt có quyền cuối; số tiền AI đọc ghi "AI đọc, chưa đối chiếu" và không cộng vào tổng nào.
- Phân tích lại khi đang *Chờ duyệt*: chỉ thay các đoạn do AI tạo, đoạn bạn đã sửa tay được giữ. Hồ sơ đã tách thì không phân
  tích lại (tách lại thì sửa đoạn rồi tách).
- Lần phân tích treo quá 15 phút (pod khởi động lại) tự coi là lỗi và bấm phân tích lại được; kết quả từng lô được cache nên chạy lại rẻ.

**Giới hạn và an toàn file**

- Tối đa **20 MB** và **100 trang** mỗi file; khổ trang bất thường bị từ chối.
- PDF hỏng hoặc đòi mật khẩu mở: báo lỗi 422, không nhận. Đếm trang, vẽ ảnh, tách trang chạy trong tiến trình con có giới hạn
  thời gian và bộ nhớ (`shared/pdf_sandbox.py`), nên file lỗi không làm sập ứng dụng.
- Tách trang làm mất chữ ký số trong file (nếu có): bản gốc luôn được giữ và tải về được.

**Checklist đợt thanh toán: bản sao + xác nhận**

- Trong hồ sơ đã tách, chọn đợt thanh toán: giao diện *gợi ý* tài liệu nào hợp với dòng checklist nào (so theo tên loại và tên dòng).
- Gợi ý **không tự điền**. Người dùng xác nhận từng dòng; hệ thống chép nội dung file con thành **bản sao riêng** trong dòng
  checklist (cùng quy tắc như tải file lên dòng đó: chỉ đợt còn *chờ nộp hồ sơ*, thay file cũ nếu dòng đã có, ghi nhật ký).
- Bản sao độc lập với hồ sơ: tách lại hoặc xoá hồ sơ không ảnh hưởng file đã gắn vào checklist.

**Tách lại và xoá**

- Hồ sơ đã tách vẫn sửa đoạn và *tách lại* được. Các file con cũ không bị xoá (giữ lịch sử); tài liệu trỏ sang file mới.
- Xoá hồ sơ chỉ dành admin: xoá cả tài liệu, liên kết, ảnh thu nhỏ và file con; bản sao trong checklist ở lại.

**Quyền**: Chi phí viewer xem và tải file; editor tải lên, phân tích, sửa đoạn, tách, liên kết, gắn vào checklist; admin xoá.
Mọi thay đổi ghi nhật ký (`spend.docs.*`). Sửa đồng thời được chặn bằng phiên bản dòng (`rowVersion`).
Hồ sơ không có file xuất báo cáo riêng nên không có thẻ ở Trung tâm báo cáo. Nội dung file không đưa vào Hỏi ICO hay MCP.

API (module Chi phí `spend`): `/api/doc-bundles` — `POST` tải lên, `GET` danh sách / chi tiết, `GET …/pages/{n}.png?size=s|l` ảnh,
`POST …/analyze`, `PUT …/items`, `POST …/split`, `PUT …/links`, `GET …/items/{id}/file`, `GET …/payment-suggest`,
`POST …/attach-to-payment`, `DELETE`.

### Tài chính: quy tắc bước, ngưỡng bắt buộc, Hồ sơ khoản chi và thao tác chung

**"Đã đến bước thanh toán"** (`spend/payments.py::reached`): hợp đồng đã ký, hoặc có ít nhất một đợt *đã nộp hồ sơ* / *đã trả*.
Chỉ hợp đồng đã đến bước này mới bị tính "thiếu hồ sơ chứng từ". Đợt của hợp đồng chưa đến bước vẫn hiện trong danh sách nhưng
không cảnh báo thiếu hồ sơ. Bản SQL `reached_sql` giữ cùng quy tắc.

**Ngưỡng bắt buộc tờ trình / báo giá** (Cài đặt → Chi phí; `proposalRequiredFrom` / `quoteRequiredFrom`)
- Khoản có ngân sách **sau VAT** từ ngưỡng trở lên thì bước tương ứng (tờ trình được duyệt / báo giá được chọn) thành bắt buộc. `0` = tắt. Số nguyên VND, tối đa 1.000 tỷ.
- Chặn **mềm**: khoản đã có hợp đồng riêng, hoặc dự án Capex đã duyệt / đang thực hiện, chỉ hiện cảnh báo, không bị kéo lùi bước.
- Dòng Opex **sinh từ Capex** không áp ngưỡng (tờ trình của dự án đã bao phủ). Dòng **gia hạn** có áp.
- Ngưỡng đang tắt thì bước không hiện trong bộ đếm bước, trừ khi còn khoản nằm ở bước đó.

**Tự gắn hồ sơ chứng từ vào hợp đồng**: khi đưa tài liệu đã tách vào checklist một đợt (gắn lẻ hoặc hàng loạt), hồ sơ chứa tài liệu
được thêm liên kết tới hợp đồng của đợt, nếu chưa có (`doc_bundles.autolink_contract`; chỉ thêm, không thay liên kết cũ; cùng giao dịch với việc gắn).

**Hồ sơ khoản chi** (`#/budget/item`, route `spend-item`; `GET /api/spend/workspace/{kind}/{code}`, quyền Chi phí viewer): một
trang cho cả chuỗi của một khoản Opex / Capex gồm các khối Khoản · Tờ trình · Báo giá · Hợp đồng · Đợt · Hồ sơ chứng từ, có
breadcrumb, mỗi khối một nút làm bước kế tiếp (kèm vai cần có) và mã bấm được. Khối chưa có dữ liệu ghi một dòng và nút làm ngay.
Mở từ nút *Mở hồ sơ khoản chi* trên chi tiết Opex / Capex. Số truy vấn cố định, không theo số hợp đồng.

**Bước và đợt thanh toán**
- Thanh bước chỉ đi một chiều: không có bước "xong" nằm sau bước hiện tại. Hợp đồng đã chạy đợt nộp / trả coi như đã qua bước hợp đồng.
- Khoản đã kết thúc (gia hạn, ngừng, dự án Capex đóng) hiện **một dòng đóng** thay cho các bước.
- Dưới 640 px thanh bước thu thành bước hiện tại + `n/N`. Bước ký hợp đồng gọi là *Chốt bản*.
- Một đợt mở khung riêng (liên kết hợp đồng, checklist, nút chính theo trạng thái); tên đợt không lặp "Đợt N".

**Thao tác chung trên các trang Tài chính**
- **Thanh hành động**: [nút chính = bước kế][nút phụ][⋯]. Lệnh hiếm hoặc phá huỷ (Xoá, Ngừng, Huỷ…) nằm trong menu ⋯.
- **Đóng form đang nhập dở** hỏi "Bỏ thay đổi?"; form đã lưu hoặc chỉ xem thì không hỏi. *(Dev: ô chỉ để tra cứu trong hộp thoại gắn `data-nodirty` để không tính là sửa.)*
- **Kiểm form tại chỗ**: thông báo tiếng Việt ngay dưới ô sai, con trỏ nhảy ô sai đầu tiên, không gửi request; ngày kết thúc trước ngày bắt đầu bị chặn ở ô; số tiền sau VAT tự xoá khi số trước VAT sai.
- **Lỗi 409** (người khác vừa sửa): giữ nguyên dữ liệu đang nhập và có nút *Mở bản mới nhất*.
- **Dòng "Đã …" + Hoàn tác**: sau khi làm xong hiện xác nhận; các lệnh sau có nút *Hoàn tác* gọi lệnh ngược sẵn có (chỉ hiện cho người có vai đủ): ngừng Opex → kích hoạt lại; duyệt / đóng Capex → trả về trạng thái trước; nộp hồ sơ đợt / ghi nhận thanh toán → lệnh huỷ tương ứng.
- **Hoàn tác lưu và xoá**: lưu Sửa Opex (trừ khoản đang Theo Capex) / Capex có *Hoàn tác* ghi lại giá trị trước khi sửa (người khác đã sửa tiếp → 409 + *Mở bản mới nhất*; Capex đã thêm / bỏ hạng mục thì không khôi phục hạng mục). Xoá Opex vẫn hỏi xác nhận và xoá ngay; dòng “Đã xoá … · Hoàn tác” hiện trên danh sách. *Hoàn tác* chỉ có cho khoản nhập tay đang Dự kiến / Đang hiệu lực (khoản sinh từ Capex, đã ngừng hoặc đã gia hạn thì không), tạo lại khoản từ dữ liệu trước khi xoá — nhắc hạn có thể được gửi lại; **mã mới, file đính kèm và liên kết hợp đồng / tờ trình / gia hạn không khôi phục** (quyết định chủ sản phẩm).
- **Bộ lọc** các danh sách nằm trên URL (gửi link được) và được nhớ theo từng trang trên máy chủ (`uiPref listFilter`). Danh sách trống do lọc hiện *Xoá lọc*.
- **Thuật ngữ** (Bản chốt, UNC, bước…) có nút ⓘ giải thích; nút bị khoá ghi lý do bằng chữ.

**Dữ liệu demo Tài chính**: sau khi chạy demo, `ICO_PASS='<mật khẩu admin>' python3 .claude/skills/web-layout/scripts/seed_spend.py --url http://localhost:8765` tạo Opex / Capex / hợp đồng / đợt qua API công khai (chạy lại an toàn).

## Kiến trúc

Xem [README → Kiến trúc](../README.md#kiến-trúc) và bản đồ code trong `CLAUDE.md`.

## Bắt đầu nhanh (Docker Compose)

```bash
cp .env.example .env
# Sửa .env: đặt mật khẩu Postgres, JWT_SECRET, ADMIN_PASSWORD, và 4 khối VCENTER_i_*
docker compose up -d --build
```

Mở `http://<server-ip>:8000` (hoặc cổng bạn đặt ở `APP_PORT`), đăng nhập bằng
`ADMIN_USERNAME` / `ADMIN_PASSWORD` đã đặt trong `.env`.

Muốn thử trước khi có vCenter thật: đặt `VCENTER_i_DEMO=true` cho các khối vCenter (bỏ trống
`HOST`/`PASSWORD`) — hệ thống sẽ tự sinh dữ liệu giả lập hợp lý để bạn xem qua giao diện.

### Đổi mật khẩu / tạo thêm user đăng nhập

```bash
docker compose exec app python -m app.seed --username <user> --password '<pass>' --display-name "Tên hiển thị"
```

### Vai trò và ma trận phân quyền (Cài đặt → Người dùng & quyền, admin)

Mỗi tài khoản có một vai trò. Vai trò cho biết với từng nhóm tính năng thì người đó **Không** thấy, chỉ **Xem**, hay được **Thao tác**.
Không có quyền thì menu, tab, khối trên thẻ, nút và báo cáo của nhóm đó không hiện, và máy chủ từ chối nếu mở thẳng đường dẫn.

| Nhóm tính năng | Vận hành | Kỹ thuật (mặc định) | Kiểm toán | Tài chính |
|---|---|---|---|---|
| Trang chủ, Inbox, KPI | Thao tác | Thao tác | Xem | Xem |
| Capacity và sức khoẻ hạ tầng | Thao tác | Xem | Xem | Không |
| Backup và DR | Thao tác | Xem | Xem | Không |
| Sự cố | Thao tác | Thao tác | Xem | Không |
| Thay đổi, bảo trì, kế hoạch nâng cấp | Thao tác | Xem | Xem | Không |
| Mô phỏng, sizing, BOM | Thao tác | Thao tác | Xem | Không |
| Nhu cầu hạ tầng (ServiceDesk) | Thao tác | Xem | Xem | Xem |
| License | Thao tác | Xem | Xem | Xem |
| Kiểm kê và đối soát | Thao tác | Xem | Xem | Không |
| Trung tâm dữ liệu | Thao tác | Xem | Xem | Xem |
| Hệ thống và Owner | Thao tác | Xem | Xem | Xem |
| Bảo mật và tuân thủ | Thao tác | Xem | Xem | Không |
| Quyền quản trị vCenter, bằng chứng ISO | Không | Không | Xem | Không |
| ISO 27001: tài liệu, lịch, khắc phục | Xem | Xem | Xem | Không |
| Cài đặt | Không | Không | Không | Không |

- **Quản trị viên** luôn có toàn quyền, cột này không chỉnh được. Mục Cài đặt chỉ dành cho quản trị viên.
- **Chỉnh ma trận**: đổi mức ở từng ô rồi *Lưu*; có hiệu lực ngay ở lần tải tiếp theo của người dùng, kể cả phiên đang mở. *Về mặc định* trả về
  bảng trên. Hai quản trị viên sửa cùng lúc thì người lưu sau phải tải lại. Mỗi lần đổi đều có trong nhật ký thao tác.
- **Quyền Chi phí** (Xem, Biên tập, Duyệt, Quản trị) và cờ **Quản trị Hệ thống & Owner** đặt riêng cho từng người, không nằm trong ma trận. Người
  làm Tài chính cần thêm quyền Chi phí để thấy tiền: tổng Opex / Capex ở trang Chi phí hệ thống và đơn giá license chỉ hiện với
  người có quyền Chi phí (đơn giá license còn hiện với người được Thao tác ở License, vì họ là người nhập).
- **Chỉ quản trị viên làm được, dù vai trò nào**: đồng bộ ngay, dò NetBackup, quét file datastore ngay, quét chứng chỉ, khai nguồn, tài khoản, AI, MCP, lưu giữ dữ liệu,
  sao lưu cấu hình, ngưỡng, cảnh báo, quy tắc license / đối soát / baseline, báo cáo tháng, mở và đóng kỳ rà soát owner.
- **Dữ liệu gộp**: thẻ VM, host, hệ thống, kết quả tìm kiếm, Inbox, dòng thời gian và Hỏi ICO bỏ phần thuộc nhóm không được xem. Tên và IP của VM là
  định danh nên có thể xuất hiện ở mọi trang. Điểm sức khoẻ, Sẵn sàng ransomware, Kiểm tra trước thay đổi, báo cáo tháng và trang Sự cố tổng hợp từ nhiều nhóm; ai mở được trang thì thấy đủ.
  Bốn báo cáo ghép theo đúng nhóm của trang chứa nó, kể cả khi có số liệu của nhóm khác: Dọn rác hệ thống (Hệ thống & Owner), đối soát phiếu cấp VM
  (Nhu cầu hạ tầng), tổng hợp tài sản & license (Kiểm kê hoặc License) và gói bằng chứng ISO 27001 (Kiểm toán).
- **Email và kênh cảnh báo** do quản trị viên chọn người nhận, không theo ma trận.
- **Khi nâng cấp**: tài khoản đang có nhận vai trò Kỹ thuật, bằng quyền trước đây, trừ hai số tiền nêu trên. Đợi mọi pod chạy bản mới rồi mới
  giao vai trò hẹp hơn; nếu lùi về bản cũ, mọi tài khoản trở lại quyền cũ vì bản cũ không đọc ma trận.
- **Giao vai trò từ Entra ID** (tuỳ chọn): tạo app role `ICO.Operator`, `ICO.Engineer`, `ICO.Auditor`, `ICO.Finance` rồi gán cho nhóm (đổi tên bằng
  `ENTRA_OPERATOR_ROLES`, `ENTRA_ENGINEER_ROLES`, `ENTRA_AUDITOR_ROLES`, `ENTRA_FINANCE_ROLES`). ICO đọc lại ở mỗi lần đăng nhập, vai trò từ Entra không sửa được trong ICO. Có nhiều role
  thì lấy theo thứ tự trên. Bị thu role thì tài khoản về Tài chính (hẹp nhất) cho đến khi quản trị viên đặt lại.

## Kết nối nguồn dữ liệu trên giao diện (vCenter, NetBackup, storage)

**Cài đặt → Kết nối nguồn dữ liệu** (chỉ admin) cho phép thêm / sửa / tắt / xoá vCenter và máy chủ
backup NetBackup ngay trên giao diện — mỗi môi trường triển khai tự khai báo nguồn của mình, không cần
sửa ConfigMap / Secret hay redeploy:

- Thông tin: tên, mã nguồn (cố định — lịch sử lưu theo mã này), máy chủ, cổng, tài khoản chỉ đọc, mật
  khẩu hoặc API key (NetBackup), API version, domain type / name, kiểm tra chứng chỉ TLS kèm CA dạng
  PEM (dán trực tiếp, thay cho việc mount file CA), chế độ DEMO.
- **Hết hạn key / mật khẩu** (tuỳ chọn, mọi loại nguồn): nhập ngày hết hạn của API key / mật khẩu; còn ≤ 14 ngày thì Trang chủ
  (Inbox nguồn Vòng đời & bảo mật, và Lịch việc, chỉ admin thấy) nhắc gia hạn, quá hạn thì mức VƯỢT NGƯỠNG. Chỉ nhập được cho
  nguồn khai trên giao diện, nguồn khai bằng biến môi trường thì chuyển vào giao diện trước. Kênh Discord / email theo rule
  *Vòng đời & bảo mật* ở Cài đặt → Cảnh báo.
- **Kiểm tra kết nối** trước khi lưu: đăng nhập, đọc một thông tin (phiên bản vCenter / 1 job NetBackup),
  đăng xuất — chỉ đọc.
- Mật khẩu / API key **chỉ ghi**: lưu mã hoá (Fernet) bằng `SECRETS_KEY`, không bao giờ trả về trình
  duyệt; để trống khi sửa = giữ nguyên. Mọi thay đổi được ghi nhật ký (không kèm mật khẩu).
  **Kiểm tra kết nối** chỉ dùng lại mật khẩu đã lưu khi host / port / domain giữ nguyên; đổi một trong
  các trường này thì phải nhập lại mật khẩu / API key.
- Thay đổi có hiệu lực ở lần đồng bộ kế tiếp (lịch đồng bộ đọc lại danh sách nguồn mỗi chu kỳ). Tắt hoặc
  xoá một nguồn chỉ dừng đồng bộ; dữ liệu lịch sử vẫn giữ.

**`SECRETS_KEY`**: thêm vào Secret `ico-secrets` (`openssl rand -hex 32`). Khi chưa đặt, app dùng khoá suy ra từ
`JWT_SECRET` và hiện cảnh báo.
- **Đặt `SECRETS_KEY` lần đầu không cần nhập lại mật khẩu**: app vẫn đọc được mật khẩu lưu bằng khoá cũ và, mỗi lần
  khởi động, mã hoá lại mọi bí mật đã lưu (mật khẩu / API key nguồn, mật khẩu SMTP, webhook Discord, API key AI) bằng
  `SECRETS_KEY`. Trang Nguồn dữ liệu hiện số bí mật còn ở khoá cũ và nút **Mã hoá lại ngay**. Sau đó đổi `JWT_SECRET`
  không còn ảnh hưởng.
- **Đổi `SECRETS_KEY`**: đặt giá trị mới, đưa giá trị cũ vào `SECRETS_KEY_PREVIOUS` (nhiều giá trị cách bằng dấu phẩy),
  khởi động lại; khi trang Nguồn dữ liệu không còn báo "khoá cũ", xoá `SECRETS_KEY_PREVIOUS`.
- Trong lúc rollout, pod bản cũ chưa có khoá mới có thể không đọc được bí mật vừa mã hoá lại cho tới khi được thay.
- Bí mật lưu bằng khoá không còn trong cấu hình được báo "không giải mã được" và phải nhập lại.

**Dữ liệu mồ côi** (cuối trang Nguồn dữ liệu, admin): mã nguồn còn lịch sử nhưng không còn được cấu hình (đã xoá, đổi
mã, dữ liệu DEMO cũ), kèm số dòng từng loại và lần đồng bộ cuối. **Xoá dữ liệu** (gõ lại mã nguồn để xác nhận) xoá theo
lô: lịch sử vCenter (VM / host / cluster / phát hiện / lần đồng bộ, datastore, snapshot, alarm, sức khoẻ host, phân loại
HĐH sửa tay, phạm vi backup), job / policy / disk pool NetBackup, mảng / volume / alert storage và chuỗi số liệu. Không
xoá được mã của nguồn đang cấu hình (kể cả nguồn đang tắt); dữ liệu import không thuộc nguồn nào nên không nằm ở đây.
Mọi lần xoá ghi nhật ký.

**`JWT_SECRET`** bắt buộc là chuỗi ngẫu nhiên dài (`openssl rand -hex 32`): app từ chối khởi động khi giá
trị trống, ngắn hơn 16 ký tự hoặc trùng giá trị mẫu trong `.env.example` / `02-secret.example.yaml`.
**`CORS_ORIGINS`** mặc định để trống (frontend cùng origin); nếu đặt `*` thì cookie phiên không bao giờ
được gửi kèm request khác origin.

**Cấu hình bằng biến môi trường** (`VCENTER_i_*`, `NETBACKUP_i_*`) vẫn hoạt động như cũ và hiện trong
bảng với nhãn "Biến môi trường". Nút **Chuyển cấu hình biến môi trường vào giao diện** sao chép chúng (kèm
mật khẩu, API key, file CA) vào giao diện; nguồn trên giao diện cùng mã sẽ thay thế nguồn từ biến, sau đó có
thể xoá các biến khỏi ConfigMap / Secret.

## Kết nối Proxmox VE và Nutanix AHV (chỉ đọc)

Thêm ở **Cài đặt → Kết nối nguồn dữ liệu → + Proxmox VE / + Nutanix**, hộp thoại giống vCenter (tên hiển thị, mã nguồn,
máy chủ, cổng, tài khoản, kiểm tra TLS + CA, chế độ DEMO, **Kiểm tra kết nối**). Dữ liệu được chuẩn hoá thành host / VM /
datastore / sức khoẻ host như vCenter và lưu theo mã nguồn, nên Capacity, Compliance, Xu hướng, Host & VM, What-if, Quy
hoạch, Sức khoẻ hạ tầng (Datastore, Cảm biến host) và bộ lọc vCenter dùng chung cho mọi nền tảng. ICO chỉ gọi GET.

- **Mã nguồn** dùng chung một không gian với vCenter (lịch sử lưu theo mã): không đặt trùng mã vCenter.
- **License**: host Proxmox / Nutanix không tính vào license VMware (cột *VMware core* = 0, cờ `not_vmware`); license
  Windows Server vẫn tính theo core vật lý như mọi host.

**Proxmox VE** (6.2 trở lên, cổng 8006, một nguồn cho mỗi cụm — trỏ vào một node bất kỳ):

1. Datacenter → Permissions → Users: tạo user, ví dụ `ico@pve` (realm Proxmox VE).
2. Datacenter → Permissions → API Tokens → Add: user `ico@pve`, Token ID `monitor`; giữ *Privilege Separation*.
3. Datacenter → Permissions → Add → API Token Permission: path `/`, token `ico@pve!monitor`, role **PVEAuditor**
   (chỉ đọc), *Propagate* bật.
   Dòng lệnh tương đương: `pveum user add ico@pve`, `pveum user token add ico@pve monitor --privsep 1`,
   `pveum acl modify / --tokens 'ico@pve!monitor' --roles PVEAuditor`.
4. Trên ICO: *Token ID* = `ico@pve!monitor`, *Secret* = chuỗi UUID hiện một lần khi tạo token.

Đọc: `/cluster/status`, `/nodes`, `/nodes/{node}/status`, `/cluster/resources?type=vm` và `?type=storage` (một lần cho
mọi VM, không gọi từng VM). Container LXC đang chạy được đọc thêm IP bằng `GET /nodes/{node}/lxc/{vmid}/interfaces`
(chỉ cần `VM.Audit`, đã có trong PVEAuditor). Số VM trên mỗi storage đếm từ cấu hình từng VM
(`GET /nodes/{node}/{qemu|lxc}/{vmid}/config`, cũng chỉ cần `VM.Audit`): mỗi VM đọc lại tối đa 6 giờ một lần, mỗi lượt
đồng bộ tối đa 300 VM trong 30 giây, VM chưa tới lượt giữ kết quả lần trước (VM đọc lỗi thử lại sau 15 phút); ISO /
cloud-init gắn vào VM có tính (như vCenter), bind mount và thiết bị pass-through không tính; template không tính; cấu hình
đọc là bản đã gộp thay đổi đang chờ (pending). Kết quả giữ trong bộ nhớ của pod: sau khi khởi động lại / đổi leader, vài
lượt đầu có thể đếm thiếu với cụm trên 300 VM. Datastore của từng VM vẫn để `UNKNOWN` (chủ SP 15/12: chỉ đếm VM trên storage);
dung lượng đã dùng của VM QEMU lấy bằng dung lượng cấp phát.

**Đọc guest agent (IP / HĐH của VM QEMU)** — tuỳ chọn theo nguồn, **mặc định tắt**; bật bằng ô *Đọc guest agent* trong form
nguồn. Khi bật, với mỗi VM QEMU đang chạy ICO chỉ gửi ba lệnh `GET …/qemu/{vmid}/agent/network-get-interfaces`,
`get-osinfo`, `get-host-name` (mọi lệnh agent khác bị chặn trong code). Kết quả điền IP, NIC, hệ điều hành và hostname
(phân loại HĐH / license Windows dùng như thông tin của VMware Tools). Token cần thêm quyền trên path `/vms`:

- **PVE 9 trở lên**: `VM.GuestAgent.Audit` (chỉ các lệnh đọc của agent). Thêm vào role của token cùng PVEAuditor.
- **PVE 8 trở xuống**: chỉ có `VM.Monitor`. **Cảnh báo:** quyền này cũng cho phép chạy lệnh trong guest (`guest-exec`);
  ICO không bao giờ gọi lệnh đó, nhưng token có quyền này về mặt kỹ thuật làm được. Chỉ bật khi chấp nhận rủi ro đó.

Giới hạn mỗi lần đồng bộ: `PROXMOX_AGENT_MAX_VMS` (mặc định 500 VM) và `PROXMOX_AGENT_BUDGET_SECONDS` (mặc định 60 giây);
thứ tự đọc xoay vòng nên phần bị cắt không cố định. VM chưa chạy agent được bỏ qua lặng lẽ; VM bị cắt / quá thời gian / đọc dở thì các trường còn trống được điền từ lần đọc
tốt gần nhất, tối đa `PROXMOX_AGENT_KEEP_HOURS` (mặc định 24 giờ), lưu trong bộ nhớ tiến trình (đổi pod leader hoặc khởi
động lại thì một lượt mất giá trị giữ). VM không có agent hoặc bị 403 không lấy giá trị cũ. Thiếu quyền (403) thì dừng đọc
agent cả lượt; nút *Kiểm tra kết nối* báo “thiếu quyền đọc guest agent”. Agent đang bận trả 500 kèm “timeout” / “guest-ping”: ICO đọc 300 ký tự đầu
nội dung lỗi và coi là lượt này không đọc được (giữ giá trị cũ ≤ 24 giờ); 500 khác (“not running”, chưa cấu hình agent) tính là VM không có agent. Kết quả đếm lưu trong `extras["agent"]` (`read` / `missing` / `cut` / `denied`).

**Nutanix AHV qua Prism Element** (API v2.0, AOS 5.x – 6.x, cổng 9440, một nguồn cho mỗi cụm — trỏ vào IP ảo của cụm):

1. Prism Element → Settings → Local User Management (hoặc Role Mapping cho user AD): tạo user `ico_ro`, role **Viewer**.
2. Trên ICO: tài khoản `ico_ro` + mật khẩu.

Đọc: `/cluster/`, `/hosts/`, `/vms/` (phân trang 500 VM / lần, kèm disk và NIC), `/storage_containers/` → datastore là
storage container. Prism Central (API v3 liệt kê VM bằng POST) không dùng. Giới hạn: v2.0 không trả % CPU / RAM của
từng VM (để trống); dung lượng đã dùng của VM lấy bằng dung lượng cấp phát.

## Kết nối Pure FlashArray và NetApp ONTAP (chỉ đọc)

Thêm ở **Cài đặt → Kết nối nguồn dữ liệu → + Pure FlashArray / + NetApp ONTAP**. Ứng dụng chỉ gọi GET;
ngoại lệ duy nhất là `POST /api/2.x/login` và `/logout` của Pure để mở / đóng phiên (giống NetBackup).

**Pure FlashArray** (//X, //C, //RC — Purity 6.x, REST 2.x):

1. Tạo user cục bộ role **readonly** (Settings → Access → Users, hoặc `pureadmin create --role readonly ico_ro`).
2. Đăng nhập bằng user đó, tạo API token (`pureadmin create --api-token`; đặt thời hạn theo chính sách).
3. Trên ICO: máy chủ = IP / FQDN quản trị của mảng, cổng 443, dán **API token**. Token lưu mã hoá; chỉ hiện "đã có".
4. Số đo từng volume đọc bằng `GET /api/2.x/volumes/performance`, cùng quyền readonly.

**NetApp ONTAP** (AFF A300 và cụm ONTAP 9.6+):

1. Tạo user cấp cụm role **readonly**, ứng dụng **http**:
   `security login create -user-or-group-name ico_ro -application http -authentication-method password -role readonly`.
2. Trên ICO: máy chủ = LIF quản trị cụm, cổng 443, tài khoản `ico_ro` + mật khẩu.
3. Đọc: cluster, node, aggregate, volume (rw), LUN, data LIF NFS, ổ hỏng, sự kiện EMS mức error trở lên trong 24 giờ.
   Số đo từng volume / LUN lấy từ field `metric` của chính hai lời gọi đó; bản ONTAP không có field này thì cột độ trễ để trống.

Cả hai: bật kiểm tra chứng chỉ và dán CA PEM khi mảng dùng chứng chỉ nội bộ; bấm **Kiểm tra kết nối** trước khi lưu.
Nguồn storage chỉ khai báo trên giao diện (không có biến môi trường `PURE_i_*` / `NETAPP_i_*`). Chế độ DEMO
sinh mảng giả lập ghép đúng với datastore của vCenter demo.

## Tạo tài khoản read-only trên vCenter (bắt buộc trước khi trỏ vào vCenter thật)

Ứng dụng chỉ **đọc** dữ liệu (host, cluster, VM, datastore) — không tạo, sửa, xoá gì trên vSphere.
Mã nguồn có khoá chỉ đọc chặn mọi lệnh khác (xem *Quyền quản trị vCenter*); quyền tối thiểu của tài khoản là lớp bảo vệ thứ hai.
Tạo một tài khoản dùng chung cho cả 4 vCenter, ví dụ `infra.mon@vsphere.local`, và gán quyền theo
các bước sau trên **từng vCenter** (thực hiện trên vSphere Client, vCenter 8.x):

1. **Administration → Single Sign On → Users and Groups** — tạo user `infra.mon` trong domain
   `vsphere.local` (hoặc dùng tài khoản AD/LDAP đã có nếu vCenter đã join domain).
2. Tạo role `ICO-ReadOnly` bằng cách **nhân bản role Read-Only** rồi thêm đúng hai quyền: *Datastore → Browse datastore* (chỉ khi bật quét file
   datastore, R2), *VM storage policies → View VM storage policies* (đọc tuân thủ storage policy, R4) và *VMware vSphere Lifecycle Manager → Lifecycle Manager: Image Privileges → Read*
   (`VcIntegrity.lifecycleSoftwareSpecification.Read`, đọc kết quả tuân thủ image vLCM cho Kế hoạch nâng cấp, R5). **Không** cấp `Global.Licenses`, `Global.Health`,
   `Host.Inventory.*`, `Global.Settings` hay quyền ghi nào: ICO kiểm quyền hiệu dụng của chính tài khoản này và báo **V01** (mức CẢNH BÁO)
   khi phiên đọc có quyền ngoài `System.*` và các quyền đọc được phép trên (xem *Quyền quản trị vCenter* bên dưới).
3. **Administration → Access Control → Global Permissions** (khuyến nghị) hoặc gán ở cấp **vCenter Server** trong **Hosts and Clusters**
   (root, có Propagate để phủ cả cluster / datacenter tạo sau này):
   - Add Permission → chọn user `infra.mon@vsphere.local` → Role = `ICO-ReadOnly` → tick **Propagate to children**.
   Thêm user vào nhóm SSO `SystemConfiguration.ReadOnly` để đọc sức khoẻ / backup VCSA.
4. Lặp lại bước 1–3 trên **cả 4 vCenter** với cùng username/password (đơn giản hoá vận hành) hoặc
   đặt mật khẩu khác nhau — cấu hình từng vCenter độc lập trong `.env` (`VCENTER_i_PASSWORD`).
5. Nếu vCenter dùng chứng chỉ tự ký (self-signed), để `VCENTER_i_VERIFY_SSL=false` (mặc định) —
   kết nối vẫn mã hoá TLS, chỉ bỏ qua việc xác thực chuỗi chứng chỉ. Đặt `true` nếu vCenter dùng
   chứng chỉ hợp lệ từ CA nội bộ/công cộng.

Sau khi cấu hình xong, kiểm tra nhanh bằng nút **"Đồng bộ ngay"** trên giao diện (góc trên bên
phải danh sách vCenter) — nếu có lỗi kết nối/permission, thông báo lỗi cụ thể sẽ hiện ngay tại chip
vCenter tương ứng.

## Tài khoản read-only cho NetBackup (module Backup)

App chỉ **đọc** (GET) — không khởi chạy, huỷ hay sửa job/policy. Các bước trên NetBackup 9.x / 10.x
(Web UI, tên menu có thể khác đôi chút theo phiên bản):

1. Tạo user dịch vụ (local hoặc AD/LDAP), ví dụ `svc_nbu_ro`.
2. **Security → RBAC → Add role**: tạo role tuỳ chỉnh (ví dụ `Infra-ReadOnly`) chỉ gồm quyền **View**
   cho: *Jobs*, *NetBackup policies* (Protection → Policies), *Storage* (disk pools, storage units).
   Không cấp quyền Create / Update / Delete / Manage / Restore. Gán role cho user ở bước 1.
3. **Security → API keys**: tạo API key cho user này (đặt hạn dùng theo chính sách) → điền vào
   `NETBACKUP_i_API_KEY` (Secret). Không dùng API key thì khai báo `NETBACKUP_i_USERNAME` /
   `NETBACKUP_i_PASSWORD` (`DOMAIN_TYPE`: `unixpwd`, `vx`, `NT`…; `DOMAIN_NAME` theo domain của user) —
   app đăng nhập `/netbackup/login`, lấy token, đọc dữ liệu rồi `/logout`.
4. Mở firewall từ app (pod / host chạy Docker) tới primary server cổng **1556/TCP** (HTTPS).
5. **TLS.** `NETBACKUP_i_VERIFY_SSL=false`: kết nối vẫn mã hoá nhưng không xác thực chứng chỉ.
   Nên bật `true` và khai báo CA của NetBackup ở `NETBACKUP_i_CA_CERT` (file PEM; hoặc
   `NETBACKUP_CA_CERT` dùng chung cho mọi server):
   - Lấy CA: chạy `./k8s/nbu-ca.sh <nbu-host> <namespace>` — script lấy CA gốc `nbatd` qua
     `/netbackup/security/cacert` (không cần đăng nhập) và CA trung gian `broker` từ chuỗi chứng chỉ,
     kiểm tra cả hostname, rồi tạo/cập nhật ConfigMap `ico-nbu-ca`. Đối chiếu fingerprint CA gốc in ra với
     `/usr/openv/netbackup/bin/nbcertcmd -displayCACertDetail` trên primary.
   - `NETBACKUP_i_HOST` phải trùng tên trong chứng chỉ của primary server (thường là FQDN), không dùng IP.
   - Docker Compose: mount file vào container (ví dụ `./certs/nbu-ca.pem:/etc/netbackup-ca/ca.pem:ro`)
     rồi đặt `NETBACKUP_1_CA_CERT=/etc/netbackup-ca/ca.pem`. Kubernetes: `k8s/04-app.yaml` đã mount
     ConfigMap `ico-nbu-ca` tại `/etc/netbackup-ca` (xem mục Triển khai trên Kubernetes).
   - CA nội bộ của NetBackup không có extension *keyUsage*; Python 3.13 mặc định bật chế độ X.509
     strict và từ chối CA này (`CA cert does not include key usage extension`). App dùng một SSL
     context riêng cho NetBackup (`nbu_ssl_context`) bỏ cờ strict nhưng vẫn kiểm tra chuỗi chứng chỉ
     và hostname; kết nối vCenter không bị ảnh hưởng.
6. `NETBACKUP_i_API_VERSION`: phiên bản API (media type `application/vnd.netbackup+json;version=…`).
   Mặc định `8.0` (NetBackup 10.0); NetBackup mới hơn vẫn nhận phiên bản cũ. Lỗi **406** → chỉnh giá trị
   này theo bảng phiên bản API của hãng.

Sau khi cấu hình: vào **Backup → Nguồn & ngưỡng**, bấm **Đồng bộ** — lỗi xác thực (401), thiếu quyền
(403), sai phiên bản API (406) hay không kết nối được sẽ hiện ngay ở cột Trạng thái. Chạy thử không cần
NetBackup thật: `NETBACKUP_1_DEMO=true` (dữ liệu giả lập; độ phủ VM đối chiếu với inventory vCenter
đã đồng bộ).

## Triển khai trên Kubernetes (Rancher / RKE)

Hệ thống đang chạy trên cụm **Rancher (RKE)**, namespace **`cattle-monitoring-system`** (namespace có
sẵn của cụm — manifest không tạo namespace). Thư mục `k8s/` khớp với triển khai này:

| File | Nội dung |
|---|---|
| `01-configmap.yaml` | `ico-config` — biến không nhạy cảm: polling, vCenter, NetBackup (`NETBACKUP_1_*` đã cấu hình). |
| `02-secret.example.yaml` | Mẫu `ico-secrets` — Postgres, JWT, admin, mật khẩu vCenter, user/mật khẩu NetBackup. Bản thật `02-secret.yaml` nằm trong `.gitignore`. |
| `03-postgres.yaml` | StatefulSet + Service headless `ico-postgres` (PVC 20Gi, StorageClass `longhorn` — cụm không có StorageClass mặc định). |
| `04-app.yaml` | Deployment `ico-app` — pod **web** (`ENABLE_SCHEDULER=false`: chỉ phục vụ giao diện / API), init `wait-postgres`, mount CA NetBackup từ ConfigMap `ico-nbu-ca` + Service NodePort `30080`. |
| `05-files-pvc.yaml` | PVC `ico-files-rwx` (Longhorn **ReadWriteMany**) cho file của module Chi phí & Hợp đồng IT, gắn vào mọi pod web và worker. |
| `migrate-files-rwx.yaml` | Job chạy một lần: chép file từ PVC cũ `ico-files` (RWO) sang `ico-files-rwx`. Không nằm trong kustomization. |
| `06-worker.yaml` | Deployment `ico-worker` — 1 pod **worker** (`ENABLE_SCHEDULER=true`): lịch poll, dựng sổ CI, gán owner, cảnh báo, nhắc hạn, retention. Chỉ pod này tranh quyền leader. |
| `nbu-ca.sh` | Lấy CA của NetBackup (gốc `nbatd` + trung gian `broker`), kiểm tra, tạo/cập nhật ConfigMap `ico-nbu-ca`. |
| `07-hpa.yaml` | HPA `ico-app`: tự thêm / bớt pod web 2–6 theo CPU (70 % của request 500m). Cần metrics-server. |
| `kustomization.yaml` | Áp dụng 01–07 vào `cattle-monitoring-system`. |

### Chịu tải và chịu lỗi

Thiết kế và số đo: `docs/design/architecture-review-2026-11.md`.

- **Web / worker tách riêng.** Pod web không chạy job nền nên PDF lớn hay một lần poll chậm không làm chậm giao diện.
  Pod worker hỏng thì giao diện vẫn chạy (dữ liệu dừng ở lần đồng bộ cuối); readiness của worker báo đỏ khi vòng poll
  đứng quá lâu, liveness khởi động lại pod. Leader có vòng poll đứng tự nhả quyền để pod khác nhận.
  Mỗi bước job nền còn giữ khoá riêng trong PostgreSQL: hai pod không cùng chạy một bước.
- **Tự scale pod web (HPA).** `07-hpa.yaml` giữ 2–6 pod web theo CPU: thêm tối đa 2 pod mỗi phút, bớt sau 5 phút tải
  thấp. Pod web không giữ trạng thái riêng nên thêm / bớt pod không gây sai lệch:
  - phiên đăng nhập là JWT cookie;
  - cache trong pod khoá theo id lần đồng bộ;
  - Inbox dùng chung qua bảng `cache_entry`;
  - đếm đăng nhập sai qua bảng `login_failure`, nên N pod không nới giới hạn dò mật khẩu ra N lần.

  Deployment `ico-app` không khai `replicas` (HPA quyết định). PVC file là RWX và pod web ưu tiên mỗi pod một node
  (`podAntiAffinity` preferred), nên hỏng một node vẫn còn pod phục vụ. Có nhiều pod hơn số node thì pod được xếp
  chung, không bị treo ở Pending.
- **Ngân sách kết nối DB**:
  - Pod web: `DB_POOL_SIZE` 6 + `DB_MAX_OVERFLOW` 6.
  - Worker: 10 + 10 (ghi đè trong `06-worker.yaml`).
  - Lúc cao nhất có 7 pod web (6 + 1 khi rollout) và 2 worker: 7 × 12 + 2 × 20 = 124. Con số này dưới `max_connections`
    150 trừ 13 chỗ dự phòng (superuser, psql, backup).
  - Tăng `maxReplicas` hay pool thì tính lại; `backend/tests/test_k8s_budget.py` báo lỗi khi vượt.

  Chờ kết nối rảnh tối đa `DB_POOL_TIMEOUT` (10 s). Câu lệnh bị cắt sau `DB_STATEMENT_TIMEOUT_S` (300 s), transaction bỏ
  dở sau `DB_IDLE_IN_TRANSACTION_TIMEOUT_S` (900 s). Có keepalive TCP để node chết không giữ khoá.
- **Hết kết nối** → API trả `503` kèm `Retry-After: 2` thay vì lỗi 500. Giao diện tự gọi lại một lần cho request GET
  khi gặp 502 / 503 / 504 hoặc lỗi mạng.
- **Bộ gom rác Python** chạy thưa hơn mặc định (`GC_GEN0_THRESHOLD`, mặc định 50.000; `0` = theo Python). API nặng
  và PDF nhanh hơn khoảng 10–25 %, mỗi tiến trình thêm vài chục MB. Pod thiếu bộ nhớ thì đặt lại `0`.
- **PDF và Excel backup** dựng trong tiến trình con (`PDF_WORKERS`, mặc định 2; `0` = dựng ngay trong request). Quá
  `PDF_WORKERS × 2` báo cáo cùng lúc thì báo cáo sau chờ tối đa `PDF_QUEUE_SECONDS` (60 s), hết thời gian thì
  nhận `503` “Đang tạo nhiều báo cáo cùng lúc”.
- **Cache**:
  - Dòng host / VM của mỗi lần đồng bộ được dựng một lần rồi dùng chung trong pod; khoá là id lần đồng bộ, nên có lần
    đồng bộ mới là đổi ngay.
  - `/api/data/latest` có `ETag`: trình duyệt nhận `304` khi chưa có lần đồng bộ mới. Không áp dụng khi bật bộ lọc
    Owner.
  - Job backup dùng cho báo cáo được giữ 5 phút hoặc tới lần đồng bộ NetBackup sau.
  - Inbox ghi vào bảng `cache_entry`, dùng chung mọi pod trong 5 phút. Worker ghi lại sau mỗi vòng poll; thao tác
    làm đổi Inbox thì xoá dòng.
  - Mỗi file JS / CSS mang mã theo nội dung của chính nó (`?h=`) và được cache một năm (`immutable`), nên sau một bản
    phát hành trình duyệt chỉ tải lại file đã đổi. File trong `vendor/` cũng cache một năm. Mã không khớp file đang
    phục vụ (hai pod khác bản lúc rollout) thì trả `no-cache`.
- **Nguồn dữ liệu**: lời gọi GET tới NetBackup, Pure, NetApp, OME, GestióIP, Proxmox, Nutanix được thử lại một lần
  sau 2 giây khi kết nối bị ngắt hoặc nhận 502 / 503 / 504. Không thử lại khi hết thời gian chờ hay lỗi 401 / 403 / 404.
- **PostgreSQL**: PDB `maxUnavailable: 0`, nên `kubectl drain` không tự đẩy pod DB đi; dời nó theo kế hoạch.
  Các bảng “trạng thái mới nhất” được đặt autovacuum 2 %. Xoá theo hạn giữ chia lô 5.000 dòng mỗi lần commit.

Image được GitHub Action `.github/workflows/build-push.yml` build và đẩy lên GHCR mỗi khi push lên
`main`: `ghcr.io/luongminhphu/infra-capacity-ops-management-app:latest` (package **Public**, không cần
Image Pull Secret). Deployment dùng `imagePullPolicy: Always`, nên `rollout restart` là kéo bản mới nhất.
Workflow chạy toàn bộ test trước (khoảng 6–8 phút), test đạt mới build. Test lỗi thì image cũ giữ nguyên. Cần bản vá khẩn khi
test lỗi vì lý do không liên quan: tab Actions, *Run workflow*, chọn *Build khẩn, không chạy test*.
Đừng merge gì vào `main` khi bản khẩn đang build, lượt mới sẽ huỷ nó.

Các lệnh dưới đây chạy trên máy có `kubectl` trỏ vào cụm (ví dụ `infra-rke-cp01`) hoặc **Kubectl Shell**
trong Rancher UI.

```bash
NS=cattle-monitoring-system
```

### Cập nhật phiên bản mới (thao tác thường dùng)

1. Merge vào `main`, đợi workflow **Build and push image to GHCR** (test rồi build) chạy xong (tab Actions).
2. Lưu digest image đang chạy để rollback và backup DB:
   ```bash
   kubectl -n $NS get pod -l app=ico-app -o jsonpath='{.items[0].status.containerStatuses[0].imageID}{"\n"}' > ~/ico-app-old-digest.txt
   ```
   ```bash
   kubectl -n $NS exec sts/ico-postgres -- sh -c 'pg_dumpall -U "$POSTGRES_USER"' > ~/ico-db-backup-$(date +%F).sql
   ```
3. Kéo image mới và đợi pod sẵn sàng:
   ```bash
   kubectl -n $NS rollout restart deploy/ico-app deploy/ico-worker && kubectl -n $NS rollout status deploy/ico-app && kubectl -n $NS rollout status deploy/ico-worker
   ```
4. Rollback nếu cần:
   ```bash
   kubectl -n $NS set image deploy/ico-app app=$(cat ~/ico-app-old-digest.txt)
   ```

Bảng mới / cột mới trong DB được tạo tự động khi app khởi động (`ensure_schema`) — không có bước migrate riêng.

### Chuyển hệ cũ (`vco-*`, repo `vmware-capacity-ops-management`) sang `ico-*`

Thực hiện một lần khi đổi tên repo thành `infra-capacity-ops-management`. Hệ mới chạy song song trong cùng
namespace, dữ liệu được chuyển nguyên vẹn; hệ cũ chỉ bị xoá ở bước cuối, sau khi hệ mới đã chạy ổn.

| Hệ cũ | Hệ mới |
|---|---|
| `vco-app`, `vco-postgres`, `vco-config`, `vco-secrets`, `nbu-ca` | `ico-app`, `ico-postgres`, `ico-config`, `ico-secrets`, `ico-nbu-ca` |
| DB `vmware_capacity_ops`, user `vmware_app` | DB `infra_capacity_ops`, user `ico_app` (mật khẩu mới) |
| Image `…/vmware-capacity-ops-management-app` | Image `…/infra-capacity-ops-management-app` |

**0. Chuẩn bị**
- Đổi tên repo trên GitHub: **Settings → General → Repository name** → `infra-capacity-ops-management`.
- Chạy workflow **Build and push image to GHCR** (tab Actions → *Run workflow*, hoặc merge vào `main`) để có
  image tên mới. Package mới trên GHCR mặc định **Private**: vào package → **Package settings → Change
  visibility → Public** (tắt "Inherit access from source repository" nếu có).
- Tất cả lệnh dưới đây chạy trên máy có `kubectl` trỏ vào cụm:
  ```bash
  NS=cattle-monitoring-system
  ```

**1. Lưu cấu hình cũ (để rollback)**
```bash
mkdir -p ~/vco-backup && chmod 700 ~/vco-backup && for r in deploy/vco-app sts/vco-postgres svc/vco-app svc/vco-postgres cm/vco-config secret/vco-secrets cm/nbu-ca; do kubectl -n $NS get $r -o yaml > ~/vco-backup/$(echo $r | tr / _).yaml; done; ls ~/vco-backup
```

**2. Tạo `ico-config`, `ico-nbu-ca`, `ico-secrets` từ cấu hình đang chạy** (không in giá trị; Postgres
được đặt user / DB mới và mật khẩu ngẫu nhiên, các giá trị khác — JWT, admin, vCenter, NetBackup — giữ nguyên):
```bash
kubectl -n $NS get cm vco-config -o json | python3 -c "import json,sys; d=json.load(sys.stdin); print(json.dumps({'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'ico-config','namespace':d['metadata']['namespace']},'data':d.get('data',{})}))" | kubectl apply -f -
```
```bash
kubectl -n $NS get cm nbu-ca -o json | python3 -c "import json,sys; d=json.load(sys.stdin); print(json.dumps({'apiVersion':'v1','kind':'ConfigMap','metadata':{'name':'ico-nbu-ca','namespace':d['metadata']['namespace']},'data':d.get('data',{})}))" | kubectl apply -f -
```
```bash
kubectl -n $NS get secret vco-secrets -o json | python3 -c "
import base64, json, secrets, sys
d = json.load(sys.stdin)
data = {k: base64.b64decode(v).decode() for k, v in d.get('data', {}).items()}
pw = secrets.token_urlsafe(24)
data.update({'POSTGRES_USER': 'ico_app', 'POSTGRES_DB': 'infra_capacity_ops', 'POSTGRES_PASSWORD': pw,
             'DATABASE_URL': 'postgresql+psycopg2://ico_app:%s@ico-postgres:5432/infra_capacity_ops' % pw})
print(json.dumps({'apiVersion': 'v1', 'kind': 'Secret', 'type': 'Opaque',
                  'metadata': {'name': 'ico-secrets', 'namespace': d['metadata']['namespace']}, 'stringData': data}))
" | kubectl apply -f -
```

**3. Dừng app cũ và backup dữ liệu cuối cùng** (dừng trước để không còn dữ liệu ghi thêm)
```bash
kubectl -n $NS scale deploy/vco-app --replicas=0
```
```bash
kubectl -n $NS exec sts/vco-postgres -- sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc --no-owner --no-privileges' > ~/vco-backup/vco-db.dump && ls -lh ~/vco-backup/vco-db.dump
```
```bash
kubectl -n $NS exec sts/vco-postgres -- sh -c 'pg_dumpall -U "$POSTGRES_USER"' > ~/vco-backup/vco-db-all.sql
```

**4. Tạo Postgres mới và khôi phục dữ liệu** — áp dụng `k8s/03-postgres.yaml` (Rancher: **Import YAML**
ở góc trên bên phải, dán nội dung file, chọn namespace `cattle-monitoring-system`; hoặc `kubectl apply -f`), rồi:
```bash
kubectl -n $NS rollout status sts/ico-postgres --timeout=300s
```
```bash
kubectl -n $NS exec -i sts/ico-postgres -- sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --no-privileges' < ~/vco-backup/vco-db.dump
```
Đối chiếu số dòng một vài bảng giữa DB cũ và mới (hai kết quả phải giống nhau):
```bash
Q="select 'snapshot_runs',count(*) from snapshot_runs union all select 'vm_snapshots',count(*) from vm_snapshots union all select 'backup_jobs',count(*) from backup_jobs union all select 'license_entitlements',count(*) from license_entitlements"
```
```bash
for s in vco-postgres ico-postgres; do echo "== $s"; kubectl -n $NS exec sts/$s -- sh -c "psql -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\" -tAc \"$Q\""; done
```

**5. Chạy app mới** — xoá Service cũ để giải phóng NodePort `30080`, rồi áp dụng `k8s/04-app.yaml`
(Import YAML hoặc `kubectl apply -f`):
```bash
kubectl -n $NS delete svc vco-app
```
```bash
kubectl -n $NS rollout status deploy/ico-app --timeout=300s && kubectl -n $NS logs deploy/ico-app -c app --tail=20
```
Mở `http://<IP-node>:30080` — đăng nhập bằng tài khoản cũ, kiểm tra lịch sử xu hướng, license, trang Backup
(phạm vi, ngưỡng), bấm **Đồng bộ ngay** và **Backup → Nguồn & ngưỡng → Đồng bộ**.

**Rollback** (trước bước 6): `kubectl -n $NS scale deploy/ico-app --replicas=0`,
`kubectl -n $NS delete svc ico-app`, `kubectl apply -f ~/vco-backup/svc_vco-app.yaml` (xoá trường
`resourceVersion`, `uid`, `clusterIP`, `clusterIPs` trong file trước khi apply), rồi
`kubectl -n $NS scale deploy/vco-app --replicas=1`.

**6. Xoá hệ cũ** — sau vài ngày hệ mới chạy ổn; giữ thư mục `~/vco-backup` ở nơi an toàn:
```bash
kubectl -n $NS delete deploy/vco-app sts/vco-postgres svc/vco-postgres cm/vco-config cm/nbu-ca secret/vco-secrets
```
```bash
kubectl -n $NS delete pvc pgdata-vco-postgres-0
```
Package GHCR cũ `vmware-capacity-ops-management-app` có thể xoá trong GitHub → Packages.

### Triển khai lại từ đầu (cụm mới hoặc khôi phục)

1. **Secret** — tạo từ mẫu rồi điền giá trị thật (mật khẩu Postgres, `JWT_SECRET`, `ADMIN_PASSWORD`,
   mật khẩu vCenter, mật khẩu `ita_collector_user` NetBackup):
   ```bash
   cp k8s/02-secret.example.yaml k8s/02-secret.yaml
   ```
   `DATABASE_URL` phải khớp đúng `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB`.
2. **ConfigMap** — `k8s/01-configmap.yaml` đã có giá trị NetBackup đang dùng; kiểm tra lại khối vCenter
   (`VCENTER_i_KEY` / `NAME` / `HOST`) cho đúng môi trường.
3. **CA của NetBackup** (cần `openssl`, `curl`, `python3`; chạy từ máy kết nối được `nbu-primary.hsc.com.vn:1556`):
   ```bash
   ./k8s/nbu-ca.sh nbu-primary.hsc.com.vn cattle-monitoring-system
   ```
4. **Áp dụng** và theo dõi:
   ```bash
   kubectl apply -k k8s/
   ```
   ```bash
   kubectl -n $NS get pods -l 'app in (ico-app,ico-postgres)' -w
   ```
5. Truy cập `http://<IP-node>:30080`, đăng nhập `admin`, bấm **Đồng bộ ngay** (vCenter) và
   **Backup → Nguồn & ngưỡng → Đồng bộ** (NetBackup). Khôi phục dữ liệu cũ nếu cần:
   ```bash
   kubectl -n $NS exec -i sts/ico-postgres -- sh -c 'psql -U "$POSTGRES_USER" -d postgres' < ~/ico-db-backup-<ngày>.sql
   ```

Trước khi `kubectl apply -k` lên cụm đang chạy, xem trước khác biệt so với cấu hình thật để không ghi
đè giá trị đã chỉnh tay:
```bash
kubectl diff -k k8s/
```

### NetBackup trên cụm này

- Biến đang dùng: `NETBACKUP_1_HOST=nbu-primary.hsc.com.vn`, `PORT=1556`, `VERIFY_SSL=true`,
  `CA_CERT=/etc/netbackup-ca/ca.pem`, `API_VERSION=8.0`, đăng nhập bằng user `ita_collector_user`
  (`DOMAIN_TYPE` / `DOMAIN_NAME` trong ConfigMap, mật khẩu trong Secret). Chỉ dùng tên biến **có số**
  (`NETBACKUP_1_*`) — biến không số bị bỏ qua.
- Chứng chỉ NetBackup: leaf `nbu-primary.hsc.com.vn` ← trung gian `broker` ← gốc `nbatd` (hết hạn 2045).
  Khi NetBackup cấp lại CA, chạy lại `./k8s/nbu-ca.sh` rồi `rollout restart`.
- Đổi mật khẩu NetBackup (không lưu vào lịch sử shell):
  ```bash
  read -s -p "Mat khau ita_collector_user: " P; echo
  ```
  ```bash
  kubectl -n $NS patch secret ico-secrets --type merge -p "{\"stringData\":{\"NETBACKUP_1_PASSWORD\":\"$P\"}}" && unset P && kubectl -n $NS rollout restart deploy/ico-app
  ```
- Kiểm tra mạng tới NetBackup từ từng node (firewall nhìn IP node, không phải IP pod) — kết quả `401` là đạt:
  ```bash
  kubectl -n $NS run nbu-test --rm -i --restart=Never --image=curlimages/curl --overrides='{"spec":{"nodeName":"<node>"}}' -- curl -sk -o /dev/null -w "%{http_code}\n" --max-time 10 https://nbu-primary.hsc.com.vn:1556/netbackup/
  ```
- Không truyền mật khẩu qua `kubectl run` (lệnh và output được ghi vào log container).

### Chuyển `ico-files` sang RWX (một lần)

Bản trước dùng PVC `ico-files` (ReadWriteOnce): mọi pod phải nằm chung một node. PVC đã có thì không đổi
`accessModes` được, nên phải tạo PVC mới `ico-files-rwx` và chép dữ liệu sang. Ứng dụng ngừng phục vụ trong lúc chép,
thường vài phút với 10Gi.

1. Kiểm tra mọi node có NFS client (Longhorn RWX cần), ví dụ trên Ubuntu `dpkg -l nfs-common`. Thiếu thì cài
   `nfs-common` (hoặc `nfs-utils` trên RHEL) trước.
2. Backup DB (mục *Backup database*) và tạo snapshot Longhorn cho volume của `ico-files` trên Longhorn UI.
3. Tạo PVC mới:
   ```bash
   kubectl -n $NS apply -f k8s/05-files-pvc.yaml && kubectl -n $NS get pvc ico-files-rwx
   ```
4. Dừng mọi pod đang ghi file. Khi `replicas` bằng 0 thì HPA không tự bật lại pod.
   ```bash
   kubectl -n $NS scale deploy/ico-app deploy/ico-worker --replicas=0
   ```
5. Chép và kiểm tra. Job so md5 từng file hai bên, lệch thì báo lỗi. Job từ chối chạy nếu PVC mới đã có dữ liệu.
   ```bash
   kubectl -n $NS apply -f k8s/migrate-files-rwx.yaml && kubectl -n $NS wait --for=condition=complete job/ico-migrate-files-rwx --timeout=1800s; kubectl -n $NS logs job/ico-migrate-files-rwx
   ```
6. Áp dụng manifest mới (pod gắn `ico-files-rwx`, đổi sang anti-affinity) rồi bật lại pod:
   ```bash
   kubectl -n $NS apply -k k8s/ && kubectl -n $NS scale deploy/ico-app --replicas=2 && kubectl -n $NS scale deploy/ico-worker --replicas=1
   ```
7. Mở vài hợp đồng / file đính kèm trên trang Chi phí để kiểm tra. Kiểm `kubectl -n $NS get pods -o wide`: các pod
   web nằm ở node khác nhau.
8. Sau vài ngày chạy ổn định, xoá Job và PVC cũ:
   ```bash
   kubectl -n $NS delete job/ico-migrate-files-rwx pvc/ico-files
   ```

Quay lại bản cũ (trước bước 8): scale về 0, áp dụng lại manifest của bản trước (PVC `ico-files` còn nguyên dữ liệu
cũ). File tải lên sau bước 6 chỉ nằm ở `ico-files-rwx`.

### Lưu ý

- **`ico-app` chạy 2–6 pod web (HPA), `RollingUpdate`** (deploy không gián đoạn). Job nền chạy ở `ico-worker`:
  poll vCenter / NetBackup, cảnh báo Discord, dọn dữ liệu, nhắc hạn Chi phí. Chỉ **pod leader** chạy job nền — pod giữ
  advisory lock trên PostgreSQL (`app/leader.py`). `/api/health/ready` trả `checks.scheduler.leader` cho biết pod nào
  đang là leader.
  - PVC `ico-files-rwx` là Longhorn **RWX** (phục vụ qua NFS), nên pod web và worker chạy được ở node bất kỳ. Pod web
    ưu tiên mỗi pod một node. Mọi node phải có `nfs-common` / `nfs-utils`, không thì pod mới kẹt ở `ContainerCreating`
    với lỗi mount.
  - Giới hạn đăng nhập sai dùng chung mọi pod (bảng `login_failure`). Giới hạn yêu cầu MCP vẫn tính riêng theo pod.
  - PostgreSQL vẫn 1 instance — là điểm đơn còn lại; backup DB theo mục *Backup database*.
- Sửa ConfigMap / Secret xong phải `kubectl -n $NS rollout restart deploy/ico-app deploy/ico-worker` (env không tự nạp lại).
- `cattle-monitoring-system` là namespace của Rancher Monitoring: **không gỡ / cài lại Rancher Monitoring**
  khi chưa backup DB, vì thao tác đó có thể xoá cả namespace. Khi chuyển app sang namespace riêng, đổi
  `namespace:` trong `kustomization.yaml` và các file 01–04, tạo lại Secret / `ico-nbu-ca` ở namespace mới,
  khôi phục DB từ bản `pg_dumpall`.
- PVC Postgres `Pending`: cụm không có StorageClass mặc định — `03-postgres.yaml` chỉ định `longhorn`.
  Nếu đổi sang StorageClass khác: `kubectl get storageclass`, sửa `storageClassName`, xoá StatefulSet và PVC
  đang Pending rồi áp dụng lại (trường này không sửa được trên PVC đã tạo).
- **Repo và package GHCR private:** cụm kéo image bằng Secret `ghcr-pull-secret` (đã khai báo trong
  `04-app.yaml`). Tạo PAT **classic** chỉ có quyền `read:packages` (GitHub → Settings → Developer settings →
  Personal access tokens → Tokens (classic)), rồi:
  ```bash
  read -s -p "GHCR token: " T; echo
  ```
  ```bash
  kubectl -n $NS create secret docker-registry ghcr-pull-secret --docker-server=ghcr.io --docker-username=luongminhphu --docker-password="$T" --dry-run=client -o yaml | kubectl apply -f - && unset T
  ```
  Token hết hạn → pod mới báo `ImagePullBackOff`: tạo token mới và chạy lại hai lệnh trên.

## Kho file (RustFS / S3)

**Kiến trúc.** Database giữ metadata (tên, kích thước, sha256, khoá object); kho giữ byte. Trình duyệt không bao giờ nói chuyện với kho:
mọi lượt tải lên / xuống đi qua app (kiểm quyền, kiểm sha256). Hai bucket: `ico-files` (đính kèm Opex, hợp đồng, tờ trình) và
`ico-reports` (báo cáo tháng). App là nơi duy nhất quyết định xoá object — không bật versioning, Object Lock hay lifecycle trên bucket.
`BLOB_BACKEND=fs` (mặc định) vẫn dùng PVC `ico-files-rwx`; `s3` dùng kho bên dưới.

**Kho mặc định: RustFS** (Apache-2.0), standalone 1 pod, dữ liệu trên PVC Longhorn RWO 50Gi (`k8s/08-rustfs.yaml`; nới dung lượng bằng cách sửa
`storage:` rồi apply). Image ghim `rustfs/rustfs:1.0.6`; nguồn tag, biến môi trường, đường dẫn health và cú pháp `rc` ghi ở comment đầu file.

**Bật s3 trên Kubernetes**
1. Tạo Secret khoá root (không qua file, xem `k8s/02-secret.example.yaml`): `ico-rustfs-root`. Thêm `S3_ACCESS_KEY` / `S3_SECRET_KEY` (khoá user ICO) vào `ico-secrets`.
2. Bỏ comment `08-rustfs.yaml` trong `k8s/kustomization.yaml`, rồi `kubectl apply -k k8s`; chờ `ico-rustfs-0` Ready.
3. Job `rustfs-init` tự tạo hai bucket, policy `ico-app` (chỉ hai bucket) và user ICO gắn policy đó; chạy lại được. Xem `kubectl logs job/rustfs-init`.
   Job tự xoá sau 1 giờ; chạy lại: `kubectl delete job rustfs-init` rồi apply lại.
4. Đặt `BLOB_BACKEND: "s3"` trong `01-configmap.yaml` (`S3_ENDPOINT` mặc định `http://ico-rustfs:9000`), apply, rollout `ico-app` và `ico-worker`.
5. Kiểm: tải một file đính kèm lên rồi tải xuống ở Chi phí; xem mục Kho file ở trang Cài đặt nếu đã có.
   PVC `ico-files-rwx` giữ nguyên tới pha 4 của kế hoạch (chuyển dữ liệu cũ), không xoá sớm.

Docker Compose: đặt `RUSTFS_ROOT_*`, `S3_*`, `BLOB_BACKEND=s3` trong `.env`, chạy `docker compose --profile s3 up -d` (service `rustfs` + `rustfs-init`).
Khoá (root và `S3_*`) chỉ dùng chữ + số `[A-Za-z0-9]` vì `rc` nhận khoá qua URL; `rustfs-init` dừng nếu thiếu khoá. `BLOB_BACKEND=s3` mà thiếu `S3_ENDPOINT` / `S3_ACCESS_KEY` /
`S3_SECRET_KEY` thì app từ chối khởi động. Job init luôn ghi đè policy và đặt lại secret của user, nên đổi khoá rồi chạy lại init là khoá mới có hiệu lực.
Policy của user ICO chỉ gồm `GetObject`, `PutObject`, `DeleteObject`, `ListBucket`, `GetBucketLocation` trên hai bucket.

**Chạy thử trước khi bật `08-rustfs.yaml`.** Chạy thử compose profile s3: init → tải lên → tải về → xoá → chạy lại init sau khi đổi khoá
(rồi tải lên lại bằng khoá mới, khoá cũ phải bị từ chối). Cú pháp `rc` chưa kiểm trên RustFS thật; chỉ apply manifest k8s khi chuỗi này chạy sạch.
Khi kho lỗi, tải / đọc file trả 503 "Kho file đang lỗi, thử lại sau"; 404 chỉ khi object thật sự không có; sha256 lệch cũng báo 503 (log `blob sha256 mismatch`).

**Chép dữ liệu cũ và kiểm tra (pha 3).** Ở pod leader, bước `blob` của mỗi vòng poll tự chép dần PDF cũ của Kho báo cáo và báo cáo tháng vào bucket
`ico-reports`, và (khi `BLOB_BACKEND=s3`) file Chi phí còn trên PVC sang bucket `ico-files`: mỗi lượt tối đa 200 dòng / 200 MB, mỗi dòng đọc lại kiểm sha256 rồi mới ghi
khoá vào database; bản trên PVC và cột cũ giữ nguyên. Tiến độ xem ở nhật ký job `blob` (`copied`, `failed`, `remaining`; `remaining` về 0 là xong). Kho lỗi thì lượt
đó dừng và thử lại vòng sau. Mỗi ngày một lần bước này kiểm: dòng có khoá mà kho thiếu object (`missing`) và object không có dòng (`orphans`). Kết quả hiện ở Inbox
nguồn **Kho file** (chỉ admin): thiếu object và lỗi kho là CẢNH BÁO, object mồ côi là THEO DÕI — **chỉ báo cáo, không tự xoá**. Kiểm tra lỗi kho thì thử lại sau 1 giờ (giữ số lần trước). Ghi kép và chép dữ liệu cũ của Kho báo cáo / báo cáo tháng / file Chi phí chỉ chạy khi `BLOB_BACKEND=s3`
(kho `fs` giữ PDF trong database như trước, không nhân đôi lên PVC). Sau rollout có thể có vài object mồ côi (pod cũ xoá dòng hoặc xoá trùng lúc chép): chỉ báo, không ảnh hưởng dữ liệu.

### Pha 4 — bỏ byte trong DB và gỡ PVC

Cờ `BLOB_DB_RELEASE` (mặc định `false`, chỉ có tác dụng khi `BLOB_BACKEND=s3`): bật thì job `blob` làm rỗng cột `report_archive.content` và
`monthly_report_run.pdf` sau khi đã đọc lại object và thấy sha256 khớp (mỗi lượt có giới hạn số dòng / MB). `blob.check` và Inbox nguồn Kho file thêm
`toCopy` (còn phải chép) và `inDb` (dòng còn byte trong DB). Chỉ bật khi **mọi pod đã chạy bản có cờ này**. Làm tuần tự:

1. Chờ `toCopy` = 0 và `missing` = 0 ở Inbox / `blob.check`.
2. Diễn tập khôi phục PVC RustFS (snapshot / backup Longhorn) ra cụm thử, tải vài file và đối chiếu sha256.
3. Snapshot PVC RustFS phải dày ít nhất bằng lịch backup database.
4. Lấy một bản `pg_dump` cuối còn đủ byte, giữ theo chính sách lưu trữ.
5. Đặt `BLOB_DB_RELEASE: "true"` trong `01-configmap.yaml`, apply, rollout. Theo dõi `inDb` giảm về 0; `failed` > 0 là object lệch / thiếu, dòng đó được giữ nguyên byte.
6. Lấy lại dung lượng PostgreSQL: `VACUUM FULL report_archive, monthly_report_run` (khoá bảng, làm trong cửa sổ bảo trì) hoặc `pg_repack`.
7. File Chi phí: dòng lỗi còn trên PVC (fs) phải xử lý xong, Inbox sạch, trước khi gỡ PVC; giữ lại snapshot cuối của PVC `ico-files-rwx`.
8. Chuyển sang overlay: `kubectl apply -k k8s/overlays/s3-only` (base đã bật `08-rustfs.yaml` từ bước 2 ở trên; overlay đặt `BLOB_BACKEND: "s3"`, bỏ volume / mount `/data/files` khỏi `ico-app` và `ico-worker`).
   Overlay không xoá PVC khỏi cụm: sau khi rollout xong và Inbox vẫn sạch mới xoá thủ công `kubectl delete pvc ico-files-rwx`. Với `s3`, app không ghi vào
   `/data/files` (không có thư mục tạm ở đó); thiếu thư mục chỉ có nghĩa là bản fs cũ không còn.
9. Về sau muốn đổi endpoint / kho S3: chép cả hai bucket sang kho mới và chờ `missing` = 0 rồi mới đổi `S3_ENDPOINT` (xem “Đổi sang kho S3 khác”). Sau khi đã làm rỗng: không đổi `S3_BUCKET_REPORTS`, không quay về `BLOB_BACKEND=fs`, không rollback
   về image trước pha 4 — báo cáo đã làm rỗng chỉ còn trong kho S3, đọc bằng đúng bucket / endpoint đang cấu hình.
10. Cột nhị phân trong DB (nullable, đã rỗng) được xoá ở bản phát hành sau — dự án không xoá cột cùng bản với thay đổi ngừng dùng (quy tắc 4).

**Mạng và TLS.** Service `ico-rustfs` là ClusterIP, không có NodePort / Ingress, console (9001) tắt. NetworkPolicy chỉ cho pod `ico-app`,
`ico-worker` và Job init vào cổng 9000; chỉ có tác dụng khi CNI thực thi NetworkPolicy (Canal / Calico). Mặc định dùng HTTP trong cụm. Muốn TLS:
đặt `RUSTFS_TLS_PATH` + gắn chứng chỉ (README RustFS), cấp chứng chỉ bằng cert-manager nếu cụm có, đổi `S3_ENDPOINT` sang `https://…` và
trỏ `S3_CA_FILE` tới CA (mount ConfigMap như `ico-nbu-ca`); đừng dùng `S3_VERIFY=false` ngoài thử nghiệm.

**Backup và khôi phục**
- Snapshot / backup Longhorn của PVC RustFS, cùng lịch với PVC Postgres.
- Chép bucket sang đích DR bằng client S3 (`rc mirror` hoặc công cụ S3 bất kỳ) theo lịch riêng; đích DR nên là kho khác cụm.
- Khôi phục: database trước, kho sau. Object có trong kho mà DB không biết là mồ côi (chỉ báo cáo, không tự xoá); metadata có mà thiếu object
  sẽ báo lỗi khi tải.
- Diễn tập mỗi quý: khôi phục DB + bucket vào cụm thử, tải ngẫu nhiên vài file và đối chiếu sha256.

**Đổi sang kho S3 khác.** Chép toàn bộ hai bucket sang kho mới (giữ nguyên tên khoá), tạo user chỉ có quyền hai bucket, đổi `S3_ENDPOINT`,
`S3_ACCESS_KEY`, `S3_SECRET_KEY` (và `S3_CA_FILE` nếu cần), rollout. Không đổi gì ở database.

**Rủi ro cần biết.** RustFS mới GA (1.0 từ 9/2026), tag nhỏ ra dày — nâng tag có chủ đích sau khi diễn tập, không dùng `latest`. Kho
không bất biến (quyết định hiện tại: chưa cần): người có khoá root hoặc quyền ghi đĩa có thể sửa / xoá object; bảo vệ khoá root như khoá
quản trị. Cú pháp `rc admin …` trong Job init chưa kiểm trên máy chủ RustFS thật khi soạn tài liệu này — kiểm log Job ở lần bật đầu.

## Lưu ý về dữ liệu lịch sử & polling

**Hiệu năng đồng bộ**: mỗi chu kỳ, các vCenter và máy chủ backup được đồng bộ **song song**
(`SYNC_CONCURRENCY`, mặc định 4). Inventory vCenter được đọc theo lô bằng PropertyCollector (vài lời gọi
cho mỗi loại đối tượng thay vì một lời gọi cho từng thuộc tính của từng VM; tự quay về cách đọc cũ nếu
vCenter từ chối); thời gian idle / tắt máy của VM tính từ snapshot trước trong một truy vấn; snapshot ghi
bằng bulk insert. NetBackup: chi tiết policy đọc song song 8 luồng, job không đổi không bị ghi lại.

**Độ tin cậy đồng bộ**:
- Mỗi lời gọi tới vCenter (kể cả bước dò phiên bản API trước khi đăng nhập) chờ tối đa
  `VCENTER_TIMEOUT_SECONDS` giây (mặc định 120; riêng từng nguồn: `VCENTER_i_TIMEOUT`). Quá hạn →
  lỗi "vCenter '…' không phản hồi trong N giây". Lỗi mạng / timeout không còn chuyển sang cách đọc
  từng object (chỉ chuyển khi vCenter từ chối yêu cầu đọc theo lô).
- Mỗi nguồn có hạn tổng `SYNC_SOURCE_DEADLINE_SECONDS` (mặc định 1800) trong một lượt poll / "Sync all":
  quá hạn thì nguồn đó báo lỗi, các nguồn khác và cảnh báo Discord 90 % vẫn chạy.
- Một nguồn chỉ được đồng bộ một luồng tại một thời điểm (dùng chung giữa lịch poll và nút "Đồng bộ
  ngay"). Bấm khi nguồn đang đồng bộ → HTTP 409 "Đang đồng bộ nguồn này, thử lại sau."; lịch poll bỏ
  qua nguồn đó ở lượt này. Khoá có hai lớp: trong tiến trình và advisory lock trên PostgreSQL theo nguồn, nên
  nút "Đồng bộ ngay" bấm trên pod B cũng thấy "đang đồng bộ" khi leader pod A đang poll nguồn đó.
- Lần đồng bộ NetBackup chạm giới hạn 300 trang job (30 000 job) ghi cảnh báo vào lượt đồng bộ
  (hiện ở cột cảnh báo của máy chủ backup) và log WARNING.
- Cảnh báo Discord: nếu module capacity / backup lỗi khi tính, cảnh báo của module đó giữ nguyên (không
  gửi "Đã hết" sai). Trạng thái gửi theo từng kênh: kênh lỗi sẽ nhận lại ở chu kỳ sau.
- Kiểm tra sức khoẻ: `/api/health` (liveness, không I/O) và `/api/health/ready` (readiness: DB trả lời
  `SELECT 1` và vòng poll còn nhịp — trễ quá 3 × chu kỳ + 2 × hạn tổng một nguồn + 2 phút thì 503). k8s dùng
  `/api/health/ready` cho readinessProbe.
  Nhiều replica: pod standby vẫn đánh nhịp khi chờ làm leader nên readiness của nó vẫn xanh — giữ
  `READINESS_REQUIRE_SCHEDULER=true` (mặc định).
- **Xoá cột tiền Float cũ (DAT-10, bước cuối).** Tiền license và chi phí AI chỉ còn lưu bằng số nguyên
  (`license_entitlements.unit_price_minor` theo đơn vị nhỏ nhất của tiền tệ, `ai_runs.cost_usd_micros` theo micro-USD).
  Bản này không đọc / ghi hai cột cũ `unit_price`, `cost_usd`; khi khởi động vẫn chép dữ liệu pod bản cũ vừa ghi sang cột
  số nguyên. Sau khi rollout xong (không còn pod bản cũ), đặt `DROP_LEGACY_MONEY_COLUMNS=true` ở lần deploy kế tiếp:
  pod khởi động sẽ xoá hai cột (log `DAT-10: dropped legacy Float column …`). Không bật ngay trong lần rollout này —
  pod cũ còn đọc cột đó.

- Mỗi lần đồng bộ (thủ công qua "Đồng bộ ngay"/"Sync all", hoặc tự động theo
  `POLL_INTERVAL_MINUTES`, mặc định 60 phút) tạo một `SnapshotRun` mới trong Postgres — đây là
  nguồn dữ liệu cho biểu đồ xu hướng (Executive View), panel "Biến động tài nguyên theo thời
  gian" (3/6/12 tháng) và dự báo "còn bao lâu thì hết công suất".
- Import CSV/JSON thủ công cũng được lưu thành `SnapshotRun` riêng (nguồn `import`) nên vẫn góp
  phần vào lịch sử xu hướng.
- Mỗi snapshot (poll live, import, `seed_history`) tính tổng hợp cluster và finding bằng **cùng bộ ngưỡng
  với dashboard**: biến môi trường cộng giá trị admin đã lưu ở Cài đặt (`ht_factor`, overcommit tối đa,
  số ngày idle, tính storage). Đổi ngưỡng chỉ ảnh hưởng snapshot **từ lần poll sau**, lịch sử cũ giữ
  nguyên số đã chốt. Bản trước 15/11/2026 bỏ qua giá trị đã lưu khi poll, nên nếu đã đổi `ht_factor`
  thì có thể thấy bước nhảy trên biểu đồ Xu hướng tại mốc nâng cấp.
- Biểu đồ xu hướng và dự báo "còn bao lâu thì hết công suất" (`/api/dashboard/trend`) lấy **một snapshot mỗi
  ngày cho mỗi cluster** (lần poll thành công cuối ngày), giống trang Xu hướng & biến động. Bản trước 16/11/2026
  cộng mọi lần poll trong ngày (cả đồng bộ tay, import, run lỗi), nên tổng bị phóng to theo số lần poll và dự báo lệch.
- **Giữ lịch sử 6 tháng** (`SNAPSHOT_RETENTION_MONTHS`, mặc định 6 từ 18/11/2026, trước đó 36; `0` = giữ hết):
  mỗi ngày một lần, sau lượt poll, app xoá các `SnapshotRun` (kèm host, VM, tổng hợp cluster, finding) bắt đầu
  trước mốc 6 tháng. Lượt thành công mới nhất của mỗi vCenter (và của import) luôn được giữ, kể cả khi đã cũ.
  Xoá theo lô 20 run, mỗi lô một transaction, tối đa 60 giây mỗi lượt; phần còn lại xoá ở chu kỳ poll sau cho tới khi
  xong, nên lần dọn đầu sau khi giảm từ 36 xuống 6 tháng không khoá bảng lâu. Số dòng đã xoá ghi trong log
  `vco.retention`. Xu hướng, dự phóng quy hoạch và biến động VM chỉ còn tối đa 6 tháng dữ liệu snapshot; chuỗi số
  liệu datastore / storage theo ngày vẫn giữ 3 năm (`METRICS_DAILY_DAYS`). PostgreSQL dùng lại chỗ trống sau khi
  xoá (autovacuum); muốn trả dung lượng đĩa thì chạy `VACUUM (FULL)` các bảng `vm_snapshots`, `host_snapshots`
  trong giờ bảo trì (khoá bảng trong lúc chạy).
- `lastActivityDays`/`powerOffDays` của VM được tính dựa trên **lịch sử polling của chính ứng
  dụng** (vCenter API không trả trực tiếp "đã tắt bao lâu") — nghĩa là ngay sau khi triển khai lần
  đầu, các chỉ số này sẽ cần vài chu kỳ polling để chính xác dần theo thời gian thực tế.
- Dữ liệu import (CSV/JSON) và dữ liệu live từ vCenter là **hai tập dữ liệu làm việc loại trừ lẫn
  nhau tại một thời điểm** trên giao diện: chọn một vCenter (hoặc "Tất cả") sẽ tải dữ liệu live;
  tải file CSV/JSON sẽ chuyển sang chế độ xem dữ liệu import. Đây là hành vi có chủ đích (giữ
  nguyên từ bản single-file gốc), không phải lỗi.

## Đăng nhập Microsoft Entra ID (SSO + MFA, qua Microsoft Entra application proxy)

Mô hình: người dùng truy cập URL ngoài của **App Proxy** → Entra ID pre-authentication (Conditional
Access ép **MFA**) → connector trong mạng nội bộ → `ico-app`. Ứng dụng tự đăng nhập người dùng bằng
**cùng app registration** đó (OpenID Connect, authorization code + PKCE), nên người dùng chỉ thấy một
lần đăng nhập Microsoft (SSO).

```
browser ─▶ https://ico.<domain> (App Proxy, pre-auth + CA: MFA) ─▶ connector ─▶ http://<node>:30080
        └─ /api/auth/oidc/login ─▶ login.microsoftonline.com ─▶ /api/auth/oidc/callback ─▶ phiên ICO
```

ID token được kiểm tra tại app: chữ ký RS256 theo JWKS của tenant, issuer, audience, hạn, nonce, state,
tenant ID (`tid`), claim `amr` (MFA) và tuỳ chọn app role / nhóm. App không gọi Microsoft Graph và
không lưu token của Microsoft — chỉ lưu user (UPN, object ID, tên hiển thị) và cấp cookie phiên như cũ.

### 1. Publish app qua App Proxy (Entra admin center)

1. **Global Secure Access → Connectors**: cài **Private Network connector** trên một máy Windows
   Server trong mạng nội bộ, có đường tới node Rancher (cổng NodePort `30080`). Nên cài 2 connector
   trong cùng một connector group để dự phòng.
2. **Enterprise applications → New application → Add an on-premises application**:
   - *Internal URL*: `http://<node-ip-hoặc-tên>:30080/` (hoặc URL Ingress nội bộ).
   - *External URL*: vd `https://ico-<tenant>.msappproxy.net/` hoặc custom domain `https://ico.<domain>/`
     (custom domain cần chứng chỉ TLS upload vào App Proxy).
   - *Pre Authentication*: **Microsoft Entra ID**.
   - *Translate URLs in headers*: **Yes**; *Translate URLs in application body*: No.
   - *Backend application timeout*: **Long** (xuất PDF/Excel lớn có thể mất >85 giây).
3. **Properties** của enterprise app: *Assignment required* = **Yes** → **Users and groups**: gán nhóm
   được dùng ICO (vd `SG-ICO-Users`).

### 2. Cho app tự đăng nhập bằng cùng app registration

Mở **App registrations → (app vừa tạo) →**

1. **Authentication → Add a platform → Web** → Redirect URI: `https://<external URL>/api/auth/oidc/callback`.
   *Front-channel logout URL* để trống. Không bật implicit grant.
2. **Certificates & secrets → New client secret** (vd 12 tháng) → ghi lại *Value*, đặt lịch xoay vòng.
3. **Token configuration** (tuỳ chọn): *Add optional claim → ID → `email`*.
4. **App roles** (tuỳ chọn, khuyến nghị thay cho nhóm): tạo role `ICO.User` (*Allowed member types*:
   Users/Groups), gán role cho nhóm ở enterprise app, rồi đặt `ENTRA_ALLOWED_ROLES=ICO.User`.
   Nếu dùng `ENTRA_ALLOWED_GROUPS` (object ID nhóm) thì bật *groups claim → Security groups*;
   người thuộc >200 nhóm sẽ bị từ chối (groups overage) — đây là lý do nên dùng app role.
5. Ghi lại *Application (client) ID* và *Directory (tenant) ID* (trang Overview).

### 3. Ép MFA bằng Conditional Access

**Protection → Conditional Access → New policy**: *Users* = nhóm ICO; *Target resources* = enterprise
app ICO; *Grant* = **Require multifactor authentication** (hoặc *Require authentication strength:
Phishing-resistant MFA*); bật policy (nên chạy *Report-only* trước). App kiểm tra lại claim `amr`:

| `ENTRA_REQUIRE_MFA` | Hành vi |
|---|---|
| `if-present` (mặc định) | Từ chối nếu token có `amr` mà không có `mfa`. Token v2.0 thường không mang `amr` → dựa vào Conditional Access. |
| `strict` | Bắt buộc `amr` chứa `mfa` (chỉ dùng khi đã chắc chắn tenant phát `amr`). |
| `off` | Chỉ dựa vào Conditional Access. |

### 4. Cấu hình ICO

ConfigMap `ico-config` (giá trị lấy ở bước 2):

```yaml
  COOKIE_SECURE: "true"
  AUTH_MODE: "both"            # chạy song song để thử; ổn định rồi chuyển "entra"
  AUTH_BREAKGLASS_USERS: "admin"
  ENTRA_TENANT_ID: "<tenant id>"
  ENTRA_CLIENT_ID: "<client id>"
  ENTRA_REDIRECT_URI: "https://<external URL>/api/auth/oidc/callback"
  ENTRA_POST_LOGOUT_REDIRECT_URI: "https://<external URL>/"
```

Secret (nhập ẩn, không để lại trong history):

```bash
read -s -p "Entra client secret: " ENTRA_SECRET; echo
```

```bash
kubectl -n cattle-monitoring-system patch secret ico-secrets --type merge -p "{\"stringData\":{\"ENTRA_CLIENT_SECRET\":\"$ENTRA_SECRET\"}}"; unset ENTRA_SECRET
```

```bash
kubectl -n cattle-monitoring-system apply -f k8s/01-configmap.yaml && kubectl -n cattle-monitoring-system rollout restart deploy/ico-app
```

Pod `ico-app` phải ra được Internet tới `login.microsoftonline.com:443` (discovery, khoá ký, đổi mã
lấy token). Nếu cụm đi qua proxy, đặt `HTTPS_PROXY`/`NO_PROXY` cho pod (app dùng urllib nên tự theo
biến môi trường này; nhớ thêm `ico-postgres` và dải IP nội bộ vào `NO_PROXY`).

### 5. Vận hành

- `AUTH_MODE=entra`: form mật khẩu bị ẩn; phiên cục bộ cũ hết hiệu lực ngay. Tài khoản trong
  `AUTH_BREAKGLASS_USERS` vẫn đăng nhập được qua liên kết *Tài khoản khẩn cấp (break-glass)* — dùng
  khi Entra/App Proxy gặp sự cố (truy cập trực tiếp `http://<node>:30080` từ mạng quản trị). Đặt mật
  khẩu mạnh cho tài khoản này và giữ kín.
- User Entra được tạo tự động ở lần đăng nhập đầu (username = UPN viết thường, khớp lại theo object
  ID nếu UPN đổi). App **không** gộp vào tài khoản cục bộ trùng tên — đổi tên/xoá tài khoản cục bộ đó
  trước nếu cần.
- Đăng xuất phiên Microsoft sẽ chuyển tiếp tới trang đăng xuất của Entra.
- Lỗi đăng nhập hiển thị ngay trên màn hình đăng nhập (vd sai redirect URI, chưa được gán, thiếu MFA).
  Lỗi `AADSTS50011` = redirect URI không khớp từng ký tự với bước 2.1; `AADSTS7000215` = client secret
  sai/hết hạn.

### 6. Hai cách đăng nhập: SSO tài khoản công ty và Passkey cho tài khoản cục bộ

| Ai | Cách đăng nhập | Cấu hình |
|---|---|---|
| Nhân viên có tài khoản công ty | **Đăng nhập bằng Microsoft** (Entra ID OIDC, MFA theo Conditional Access; passkey Microsoft Authenticator / FIDO2 nếu tenant bật) | `AUTH_MODE=entra` hoặc `both` |
| Tài khoản cục bộ (đối tác, tài khoản dịch vụ, người không có tài khoản công ty) | **Đăng nhập bằng Passkey**: Face ID / Touch ID trên iPhone (lưu iCloud Keychain), Mac, Windows Hello hoặc khoá bảo mật — **không mật khẩu** | `AUTH_MODE=both` + `AUTH_LOCAL_METHOD=passkey` |
| Tài khoản khẩn cấp (`AUTH_BREAKGLASS_USERS`) | Mật khẩu (và passkey nếu muốn) — khi Entra / App Proxy gặp sự cố | luôn giữ mật khẩu |

- `AUTH_LOCAL_METHOD`: `passkey` (tài khoản cục bộ chỉ dùng passkey), `both` (mặc định, passkey hoặc mật khẩu),
  `password`.
- **Cấp tài khoản cục bộ**: Cài đặt → **Người dùng & quyền** → *Tạo tài khoản cục bộ (passkey)* → hệ thống tạo
  tài khoản **không mật khẩu** và một **link mời dùng 1 lần, hạn 72 giờ**. Gửi riêng link cho người dùng; họ mở
  trên iPhone (Safari) → *Tạo passkey và đăng nhập* → Face ID. Passkey được đồng bộ qua iCloud Keychain sang
  các thiết bị Apple khác của họ.
- **Đăng nhập trên máy tính** không có passkey: bấm *Đăng nhập bằng Passkey* → trình duyệt đề nghị *Dùng điện
  thoại* → quét mã QR bằng camera iPhone → Face ID (Bluetooth của máy tính cần bật).
- **Mất / đổi máy**: admin *Passkey… → Thu hồi* (hết tác dụng ngay) rồi *Link mời passkey* mới. Mỗi người tự quản
  lý ở biểu tượng chìa khoá (Passkey của tôi) cạnh nút Đăng xuất; nên có ≥ 2 passkey. Không xoá được passkey
  cuối cùng của tài khoản không có mật khẩu.
- Passkey gắn với **tên miền** (RP ID = host của `PUBLIC_URL`). Đặt `PUBLIC_URL` **trước** khi người dùng tạo
  passkey; đổi tên miền thì mọi người phải tạo passkey lại.
- **Khoá tài khoản cục bộ**: ở cùng trang, *Khoá* chặn mọi cách đăng nhập, đăng xuất phiên đang mở, huỷ link mời còn hạn và thu hồi
  token MCP; *Mở khoá* chỉ trả lại quyền đăng nhập. Không khoá được chính mình và tài khoản khẩn cấp (`AUTH_BREAKGLASS_USERS`).
  Link mời gửi nhầm thì bấm *Huỷ link mời*.
- Mọi lần tạo / xoá / thu hồi passkey, cấp / huỷ link mời, tạo / khoá / mở khoá tài khoản đều ghi nhật ký (`audit_log`).

### 7. Chạy sau Microsoft Entra Application Proxy (không public app ra Internet)

- `PUBLIC_URL` = *External URL* (vd `https://ico-<tenant>.msappproxy.net` hoặc `https://ico.<domain>`). Từ đó ICO
  suy ra Redirect URI (`PUBLIC_URL/api/auth/oidc/callback`, nếu không đặt `ENTRA_REDIRECT_URI`), trang về sau đăng
  xuất Microsoft, tên miền passkey, link mời, và bật cookie `Secure`. Lý do: App Proxy *Translate URLs in headers*
  gửi Host header là tên **nội bộ**, nên app không tự biết URL ngoài.
- `FORWARDED_ALLOW_IPS` = IP máy chủ connector (hoặc ingress) để uvicorn tin `X-Forwarded-For` / `-Proto` và log
  ghi đúng IP người dùng.
- **Pre-authentication**:
  - *Microsoft Entra ID*: an toàn nhất — chỉ người trong tenant tới được app. Dùng khi mọi người đều có tài khoản
    công ty; đặt `ENTRA_AUTO_REDIRECT=true` để màn đăng nhập ICO tự chuyển sang Microsoft (đã đăng nhập ở App
    Proxy nên không phải nhập lại — SSO liền mạch). Tài khoản cục bộ / passkey **không** qua được lớp này.
  - *Passthrough*: dùng khi cần cả tài khoản cục bộ đăng nhập bằng passkey; ICO tự xác thực (Entra OIDC + passkey).
- Cài đặt → **Đăng nhập & bảo mật** hiển thị cấu hình app đang thấy (URL ngoài, Redirect URI, tên miền passkey,
  Host / IP của request vừa rồi) và danh sách kiểm tra những gì còn thiếu.

## Cài đặt → Sao lưu & khôi phục cấu hình (admin)

Dùng khi chuyển ICO sang bản cài mới (máy / cụm mới, cơ sở dữ liệu trống). Tab chỉ hiện với quản trị viên.

**Gồm trong file cấu hình:** nguồn dữ liệu khai trên giao diện, người dùng và quyền, hệ thống & owner, quy tắc, cài đặt cảnh báo / kênh thông báo, hợp đồng, chi phí, kế hoạch và các cấu hình khác của ICO.
**Không gồm:** nguồn khai bằng biến môi trường (khai lại ở `.env` / Secret), passkey và API token (tạo lại), dữ liệu đồng bộ như VM, backup, số đo (tự đọc lại từ nguồn), file đính kèm của Chi phí (có gói riêng), kết quả đánh giá license, kỳ rà soát owner và trạng thái Inbox.

**Bảo mật file:** bí mật (mật khẩu nguồn, webhook, mật khẩu người dùng) được mã hoá bằng mật khẩu file (từ 12 ký tự). Phần còn lại — hợp đồng, số tiền, email… — ở dạng đọc được, nên cất file như tài liệu mật và không gửi qua kênh chung. Mất mật khẩu file là không khôi phục được các bí mật. Mỗi lần xuất, tải gói đính kèm hay khôi phục đều ghi vào nhật ký kiểm toán.

**Chuyển sang bản cài mới, từng bước**
1. Ở bản cũ: *Xuất cấu hình* (đặt mật khẩu file) → tải file. Bấm *Lấy danh sách gói* rồi tải từng gói file đính kèm.
2. Dựng bản mới (không cần cùng `SECRETS_KEY`); khai lại các nguồn bằng biến môi trường; đăng nhập bằng tài khoản admin ban đầu.
3. Vào *Sao lưu & khôi phục* → bước 1: chọn file, nhập mật khẩu, *Xem trước*. Đọc kỹ cảnh báo; nếu nơi đích đã có dữ liệu thì tick “Tôi hiểu sẽ ghi đè dữ liệu hiện có”. Bấm *Khôi phục* và xác nhận. Các pod khác cập nhật trong ≤ 1 phút; đăng nhập lại nếu quyền của bạn thay đổi.
4. Bước 2: chọn các gói đính kèm, bấm *Nạp gói*; mỗi gói báo đã nạp / đã có / bỏ qua / lỗi. Nạp lại gói bị lỗi được. Mỗi gói ≤ 25 MB và ≤ 400 file; file đơn lẻ lớn hơn 25 MB (khi `SPEND_MAX_UPLOAD_MB` đặt cao hơn) nằm trong gói riêng và gói đó vượt giới hạn tải lên 30 MB nên không nạp được qua giao diện.
5. Đợi vòng đồng bộ đầu tiên xong (VM đã hiện trong ICO), rồi bước 3: *Gán lại VM* (dùng lại file và mật khẩu ở bước 1). Ghi lại các gán tay VM → hệ thống, miễn trừ agent, cửa sổ bảo trì theo VM (cửa sổ áp dụng toàn hệ thống / theo hệ thống đã được khôi phục ở bước 1). File phải là file vừa khôi phục ở bước 1, nếu không ICO từ chối (409). Báo số khớp theo bảng, số gán tay được giữ nguyên vì VM đã có gán tay khác, số không khớp kèm vài dòng mẫu. Chạy lại bao nhiêu lần cũng an toàn; VM chưa thấy thì chạy lại sau lần đồng bộ sau.

**Lỗi thường gặp:** “mật khẩu sai” hoặc file hỏng (400) — kiểm tra đúng file và mật khẩu; đích đã có dữ liệu mà chưa tick ghi đè (409); file quá lớn (> 30 MB); số VM không khớp nhiều — chạy lại bước 3 sau khi đồng bộ xong.

## Cài đặt → Lưu trữ dữ liệu (admin)

Admin đặt thời gian giữ cho từng loại dữ liệu; quá hạn thì ICO tự xoá (mỗi ngày một lần ở pod leader; nhật ký, lịch sử job mỗi 6 giờ)
để cơ sở dữ liệu và đĩa không phình. Trang hiện số dòng, dung lượng (PostgreSQL), bản ghi cũ nhất, **số dòng sẽ bị xoá ở lần dọn
tới** và lần dọn gần nhất. Gõ giá trị mới thì số dòng sẽ xoá với giá trị đó hiện ngay (chưa lưu gì); Lưu mà sẽ xoá dữ liệu thì có
hộp xác nhận (“không khôi phục được”). Nút **Dọn ngay** chạy mọi lần dọn ở nền. Mỗi lần đổi và mỗi lần dọn tay ghi vào Nhật ký thao tác
(`retention.update`, `retention.run`).

App đếm đường đi giữa các trang (từ trang nào, đến trang nào, bằng cách nào: menu, tab, liên kết, tìm kiếm Ctrl + K, nút Back, mở thẳng) để biết mục nào ít dùng. Không lưu người dùng, địa chỉ IP hay chữ đã gõ; giữ 400 ngày, chỉnh ở mục *Đường đi giữa các trang*.

**Biến môi trường chỉ là giá trị mặc định** (ví dụ `SNAPSHOT_RETENTION_MONTHS`, `METRICS_RAW_DAYS`); giá trị đặt trên giao diện (bảng
`app_settings`, khoá `retention.<loại>`) thắng. Xoá giá trị đặt tay không có nút riêng: đặt lại đúng giá trị mặc định. Đổi thời gian lưu trữ sau khi rollout xong (khi pod cũ và mới còn chạy song song, pod cũ vẫn dọn theo giá trị cũ).
Giá trị ≤ 0 đặt bằng biến môi trường nghĩa là tắt dọn (trang hiện “Không dọn”; riêng *Lịch sử kiểm kê giữ đủ mọi lần đọc* hiện “Không thưa”). Số đo thô tối thiểu 2 ngày; biểu đồ tự chọn tầng số đo mịn nhất mà dữ liệu thật phủ được cửa sổ.

| Nhóm | Loại dữ liệu | Mặc định | Tối thiểu – tối đa |
|---|---|---|---|
| Kiểm kê & hiệu năng | Lịch sử kiểm kê vCenter / Proxmox / Nutanix (luôn giữ lần đọc tốt mới nhất mỗi nguồn) | 6 tháng | 1 – 120 tháng |
| | Số đo thô | 7 ngày | 2 – 90 ngày |
| | Lịch sử kiểm kê giữ đủ mọi lần đọc (xem *Thưa lịch sử kiểm kê*) | 14 ngày | 0 – 60 ngày (0 = không thưa) |
| | Số đo gộp theo giờ | 45 ngày | 35 – 730 ngày |
| | Số đo gộp theo ngày | 1.095 ngày | 90 – 3.650 ngày |
| | Cảnh báo phần cứng Dell OME | 13 tháng | 1 – 120 tháng |
| | Cảnh báo Sophos Central | 13 tháng | 1 – 120 tháng |
| Backup | Job / lần đồng bộ NetBackup | 183 ngày | 30 – 1.095 ngày |
| Sự kiện & đối soát (bằng chứng ISO 27001) | Sự kiện hạ tầng (sự cố giữ mãi) | 13 tháng | **12** – 120 tháng |
| | Nhật ký thay đổi | 13 tháng | **12** – 120 tháng |
| | Lịch sử IP và finding đối soát | 13 tháng | **12** – 120 tháng |
| Nhật ký hệ thống | Nhật ký ứng dụng và hiệu năng request | 30 ngày | 1 – 365 ngày |
| | Lịch sử chạy job nền | 90 ngày | 7 – 730 ngày |
| | Nhật ký thao tác (audit, ISO 27001) | 365 ngày | **365** – 3.650 ngày |
| Báo cáo & AI | Lịch sử gọi AI | 400 ngày | 30 – 1.825 ngày |
| | Kho báo cáo PDF (mỗi người tối đa 100 bản) | 400 ngày | 30 – 1.825 ngày |

Loại bằng chứng ISO bị chặn dưới mức tối thiểu (API trả 422). Nhật ký ứng dụng và bảng hiệu năng request dùng chung một thời hạn.

**Thưa lịch sử kiểm kê.** Lần đọc kiểm kê cũ hơn mốc đầu ngày (giờ VN) của *N ngày trước* (mặc định 14) chỉ giữ **một lần đọc mỗi khung
6 giờ giờ VN** (00–06, 06–12, 12–18, 18–24) cho mỗi nguồn, ưu tiên lần đọc có dữ liệu cluster; luôn giữ lần đọc tốt mới nhất và lần nhập tay.
Hệ quả: sau 14 ngày, biểu đồ lịch sử, hệ số *dùng thật* của Kế hoạch năm sau và việc chấm phiếu cấp VM (X07) chỉ còn độ mịn 6 giờ;
phần đã xoá **không lấy lại được**. Hai cách tắt: đặt 0 ở dòng này trên trang, hoặc `SNAPSHOT_FULL_DAYS=0` trong ConfigMap *trước khi*
cập nhật image. Giá trị đặt tay hỏng (không đọc được, ngoài 0 – 60) được coi là tắt. `SNAPSHOT_RETENTION_MONTHS=0` tắt luôn thưa.

**Cảnh báo dung lượng CSDL.** Mỗi ngày một lần (bước `dbsize`, ở pod leader, trước lượt dọn) ICO đo tổng dung lượng CSDL và 15 bảng lớn nhất
trên PostgreSQL; trang hiện số đo gần nhất, biểu đồ 90 ngày, bảng lớn nhất kèm % dòng chết, các cảnh báo đang mở và ngưỡng chỉnh được.
Năm điều kiện (nguồn Inbox *Cơ sở dữ liệu*, chỉ admin thấy; kênh gửi và mức tối thiểu — mặc định từ THEO DÕI — chỉnh ở Cài đặt → Cảnh báo):
1. Tổng CSDL / dung lượng volume: THEO DÕI ≥ 70 %, CẢNH BÁO ≥ 80 %, VƯỢT NGƯỠNG ≥ 90 % (ngưỡng chỉnh được). Chưa khai volume thì chỉ nhắc khai.
2. Dự báo chạm ngưỡng vượt trong < 30 ngày (CẢNH BÁO) hoặc < 90 ngày (THEO DÕI), cần ≥ 7 điểm ngày.
3. Một bảng tăng quá *Bảng tăng nhanh* % trong 7 ngày và lớn hơn *Bảng tối thiểu* MB (kèm loại lưu trữ liên quan).
4. Autovacuum chậm: bảng có > 20 % và > 1 triệu dòng chết qua 3 lần đo liên tiếp.
5. Job `retention` / `metrics` không có lần chạy thành công trong 48 giờ, hoặc lượt dọn nào trong 72 giờ qua cũng còn dữ liệu quá hạn.

Lần đo gần nhất cũ hơn 48 giờ (đo lỗi, thiếu quyền đọc `pg_stat_user_tables`) thì có thêm mục CẢNH BÁO *Không đo được dung lượng cơ sở dữ liệu*.
Bảng mới lọt vào top 15 chỉ được xét *tăng nhanh* sau khoảng 7 ngày (cần điểm gốc). Lên VƯỢT NGƯỠNG thì kênh nhận cảnh báo mới kèm “Đã hết” của mức cũ.

Dung lượng volume là số GiB dùng được mà admin khai (ô *Dung lượng volume*; để trống thì lấy biến `DB_VOLUME_GB` trong ConfigMap (Docker Compose: `.env`) — chỉ số, đã trừ
chỗ cho WAL, mẫu `19` cho PVC 20Gi). ICO không đọc được đĩa của máy chủ PostgreSQL.

**Thu nhỏ file sau khi dọn.** Xoá dòng không làm file nhỏ lại: PostgreSQL chỉ tái dùng chỗ trống. Muốn trả chỗ cho hệ điều hành, chạy tay
trong giờ thấp điểm: `kubectl -n <namespace> exec -it ico-postgres-0 -- psql -U <user> <database>` (tên user / database lấy từ ConfigMap, không dán mật khẩu vào lệnh), rồi
`VACUUM (FULL, ANALYZE) vm_snapshots;` cho từng bảng lớn. `VACUUM FULL` **khoá bảng** (ICO ghi / đọc bảng đó bị chờ) và cần chỗ trống ≈ kích thước
bảng; nếu đã cài `pg_repack` thì dùng nó (không khoá lâu). Kiểm tra dung lượng trước / sau bằng khung *Cảnh báo dung lượng CSDL*
(số đo cập nhật sau lần đo hằng ngày kế tiếp).

## Cài đặt: bật / tắt tính năng và logo màn hình đăng nhập

**Cài đặt → Tính năng**: công tắc gạt cho từng module — Backup, License, Sizing máy chủ, Quy hoạch tài
nguyên, What-if capacity. Tắt một module sẽ ẩn mục đó khỏi menu, trang và nhóm báo cáo tương ứng trong
Trung tâm báo cáo cho **mọi người dùng** (API `/api/backup/*` và `/api/sizing/*` trả 404 khi tắt).
Dữ liệu và việc thu thập (vd đồng bộ NetBackup) vẫn chạy, bật lại là có đủ lịch sử.

**Cài đặt → Logo màn hình đăng nhập**: ảnh PNG/JPEG/WEBP/SVG ≤ 2MB, hiển thị trên màn hình đăng nhập
thay cho biểu tượng mặc định. Tách biệt với logo trang bìa báo cáo PDF. SVG chứa script / liên kết ngoài
bị từ chối vì logo hiển thị cho cả người chưa đăng nhập.

Chỉ **quản trị viên** được thay đổi hai mục này (xem "Quản trị viên" bên dưới).

**Cấu hình dùng chung chỉ quản trị viên được sửa**: ngưỡng đánh giá capacity (overcommit, HT, VM idle,
bật / tắt Storage), logo báo cáo PDF, phạm vi / lịch thủ công / ngưỡng giám sát backup, rule license và
entitlement. Người dùng khác vẫn xem được, vẫn bấm **Đồng bộ**, và vẫn thử ngưỡng trên màn hình của mình
(không lưu). Báo cáo PDF chỉ nhúng ảnh dạng `data:`; liên kết `http(s)://` / `file://` trong logo SVG bị
bỏ qua khi render.

## Thư viện API (Hệ thống → Thư viện API)

Danh mục mọi API của ICO cho quản trị viên, thay cho trang `/docs` / `/redoc` / `/openapi.json` (đã đóng, trả 404).

- **Mở:** Cài đặt → **Thư viện API** (`#/settings/api`), chỉ admin. Lọc theo nhóm, tìm theo đường dẫn / mô tả / tên hàm;
  bảng cho biết method, đường dẫn, mô tả tiếng Việt, quyền tối thiểu (suy từ dependency của route), tham số và hàm JS tương ứng.
- **OpenAPI:** nút *Tải openapi.json* (hoặc `GET /api/admin/openapi.json`, admin) cho công cụ ngoài.
- **Cho lập trình viên:** frontend chỉ gọi backend qua `api.<nhóm>.<hàm>(…)` trong `frontend/js/api_client.js` — file sinh bằng
  `python backend/scripts/gen_api_client.py` (quy tắc 13 trong `CLAUDE.md`). `python backend/scripts/check_api_usage.py` báo
  chỗ còn gọi thẳng; pytest chặn khi file sinh lệch với route hoặc view gọi API ngoài thư viện.

## AI / MCP server — AI phân tích log & hiệu suất của app (chỉ đọc)

ICO có sẵn một **MCP server chỉ đọc** tại `/mcp` (Model Context Protocol, Streamable HTTP). AI client
như **Claude Code** dùng nó để đọc log và số liệu hiệu suất **của chính ứng dụng**, phân tích nguyên
nhân và đề xuất sửa code kèm bằng chứng. Quy trình thay đổi không đổi:

```
AI (Claude Code + MCP ico) ─ đọc log/hiệu suất ─▶ đề xuất + sửa code trên nhánh ─▶ Pull request
   ─▶ bạn review & merge ─▶ GitHub Actions build image ─▶ bạn Redeploy thủ công trên Rancher
```

MCP **không** có công cụ ghi / sửa / chạy lệnh. Mặc định **không** trả dữ liệu hạ tầng (VM, host, policy backup,
license…): nhóm tool dữ liệu hạ tầng chỉ xuất hiện khi admin bật công tắc **Tool dữ liệu hạ tầng** (xem dưới).
Hostname / IP nội bộ trong log được thay bằng mã `<host:a1b2c3>` / `<ip:…>` (`MCP_MASK_HOSTS`).

### Log của container: mã yêu cầu và dòng tổng kết mỗi lượt poll

- Mỗi dòng log có mã trong ngoặc vuông: `[a1b2c3d4e5f6a7b8]` là một request API (cũng trả về ở header
  `X-Request-ID`; proxy gửi sẵn `X-Request-ID` hợp lệ thì app dùng lại mã đó), `[job-poll-…]` là một lượt
  poll nền, `[-]` là log ngoài request. Lọc theo mã để xem trọn một request hoặc một lượt poll.
- Cuối mỗi lượt poll có một dòng `job=poll sources=… ok=… failed=… skipped=… duration_ms=… alerts_…=… purged_…=…`
  để đếm / vẽ biểu đồ bằng công cụ log mà không cần đọc chữ tự do.
- API nén gzip các phản hồi trên 1 KB (vd `/api/data/latest` 150 KB → 15 KB trên DEMO).
- Hỏi ICO dừng sau 120 giây tổng; mỗi pod gửi tối đa 4 yêu cầu AI cùng lúc, yêu cầu thứ 5 chờ 30 giây rồi báo
  "AI đang bận".

### Dữ liệu app tự thu thập

| Nguồn | Lưu ở đâu | Thời gian giữ |
|---|---|---|
| Log WARNING / ERROR (kèm traceback) | bảng `app_logs` | `OBS_RETENTION_DAYS` (30 ngày) |
| Log INFO | bộ nhớ (5.000 bản ghi gần nhất) | đến lần restart |
| Thời gian xử lý từng API (theo route, 5 phút/khối: số request, 4xx/5xx, histogram độ trễ, thời gian DB, số query) | `perf_buckets` | 30 ngày |
| Request chậm (> `OBS_SLOW_REQUEST_MS`) hoặc ≥ 100 SQL query (nghi N+1) | bộ nhớ | đến lần restart |
| SQL chậm (> `OBS_SLOW_QUERY_MS`), đã chuẩn hoá, **không** có tham số | bộ nhớ | đến lần restart |
| Lần đồng bộ vCenter / backup (trạng thái, thời lượng, lỗi) | bảng sẵn có | như cũ |

Mật khẩu, client secret, API key, JWT, bearer token, `password=…`, mật khẩu trong URL DB và giá trị của mọi
biến môi trường `*PASSWORD*` / `*SECRET*` / `*TOKEN*` / `*API_KEY*` được che **trước khi lưu** vào DB.
Mỗi bản ghi có `APP_VERSION` (commit của image) để gắn lỗi / chậm với từng lần deploy.

Mỗi bản ghi log cũng có **mã lần chạy** và **pod**:
- Mã lần chạy là `requestId`: header `X-Request-ID` của request, hoặc `job-<tên>-<mã>` với việc chạy nền.
- Pod là `HOSTNAME` của pod đã ghi.

Gọi `search_logs(request_id=…)` để xem mọi dòng log của một request hay một vòng đồng bộ.

Log thư viện dựng PDF được giảm bớt:
- `fontTools` chỉ ghi từ mức WARNING.
- Thông báo “HarfBuzz-Subset” của WeasyPrint chỉ ghi một lần mỗi pod.
- Image cài `libharfbuzz-subset0`, nên cắt font nhanh hơn và thông báo này không còn xuất hiện.

**Đồng bộ ngay** (thanh trên cùng, admin) chạy nền:
- Request trả ngay `202` cùng mã lần chạy; trang hỏi tiến độ mỗi 2 giây qua `GET /api/sources/sync-runs/{mã}`.
- Vì vậy một nguồn chậm không còn giữ request lâu tới mức App Proxy cắt.
- Mỗi pod chỉ chạy một lượt *Đồng bộ ngay* cùng lúc; bấm thêm khi đang chạy sẽ báo đang đồng bộ.

**Sổ lần chạy job** (`job_runs`, giữ 90 ngày) có một dòng cho mỗi việc chạy nền:
- Đồng bộ từng nguồn, thuộc mọi nhóm:
  - Ảo hoá (vCenter / Proxmox / Nutanix);
  - Backup;
  - Storage;
  - Dell OME;
  - IPAM.
- Dựng sổ CI.
- Gán owner tự động.
- Rà soát owner.
- Cảnh báo.
- Dọn dữ liệu cũ.
- Gộp số đo.
- Cả vòng poll.

Mỗi dòng ghi: kiểu chạy (theo lịch hoặc *Đồng bộ ngay*), pod, thời lượng, trạng thái (ok / error / skipped / timeout),
bộ đếm (host, VM, job, CI…) và lỗi đã che. Tool `sync_history` đọc sổ này.

Phân vị độ trễ (p50 / p95 / p99) được nội suy trong ô histogram, nên không còn làm tròn lên cận trên. Trước đây mọi
request từ 2,5 đến 5 giây đều hiện là 5.000 ms.

### Công cụ MCP

14 tool mặc định (thêm 6 tool dữ liệu hạ tầng khi bật công tắc), đều có tiền tố `ico_`, đều chỉ đọc.

Mỗi tool khai đủ:
- `title`;
- annotation `readOnlyHint` / `destructiveHint: false` / `idempotentHint` / `openWorldHint: false`;
- `outputSchema`, và trả `structuredContent` khớp schema (kèm bản text JSON).

Tên cũ không có `ico_` (vd `search_logs`) vẫn gọi được thêm một bản phát hành nhưng không còn trong `tools/list`.

**Log và hiệu năng:**

| Tool | Làm gì |
|---|---|
| `ico_app_overview` | Bắt đầu ở đây: phiên bản, pod, DB, số log, request 1 giờ / 24 giờ. |
| `ico_search_logs` | Tìm log; lọc theo `request_id`; `contains` so khớp đúng chữ. |
| `ico_error_summary` | Lỗi lặp lại, kèm pod và `sampleRequestId`. |
| `ico_endpoint_performance` | Độ trễ, lỗi, số SQL theo endpoint. |
| `ico_performance_trend` | Diễn biến theo thời gian, so giữa các phiên bản. |
| `ico_slow_requests` | Request chậm nhất (theo pod). |
| `ico_slow_queries` | SQL chậm nhất (theo pod). |

**Chạy nền và nguồn dữ liệu:**

| Tool | Làm gì |
|---|---|
| `ico_sync_history` | Từng lần chạy: lọc theo nhóm nguồn / loại việc / `status` / `key`. |
| `ico_job_runs` | Tổng theo loại việc và nguồn: số lần, lỗi, timeout, p50 / p95 thời lượng. |
| `ico_source_status` | Trạng thái mọi nguồn: ok / stale / error / never. |
| `ico_data_freshness` | Tuổi dữ liệu theo nhóm nguồn, lần dựng sổ CI gần nhất, số CI theo loại, độ phủ owner. |

**Module AI, cấu hình và lần vết:**

| Tool | Làm gì |
|---|---|
| `ico_ai_usage` | Module AI: cấu hình (không có API key); chi phí tháng; theo tác vụ: gọi / cache / bị chặn / lỗi, độ trễ, token; lỗi gần đây. Người dùng hiện dạng mã băm. |
| `ico_config_check` | Kiểm tra cờ cấu hình (PUBLIC_URL, cookie Secure, scheduler / leader, thư viện font PDF, SMTP, che host, AI, tính năng tắt). Không có giá trị bí mật. |
| `ico_trace_request` | Mọi log và lần chạy của một mã request / job, theo thời gian. |

**Tool dữ liệu hạ tầng (mặc định TẮT):**

Bật ở **Cài đặt → AI & MCP → Tool dữ liệu hạ tầng** (cần xác nhận; ghi vào Nhật ký truy cập MCP, `mcp_config` khoá `infraTools`).
Tắt thì sáu tool dưới đây không có trong `tools/list` và gọi thẳng trả lỗi tool “Bật 'Tool dữ liệu hạ tầng' ở Cài đặt → MCP”.
`ico_config_check` báo mục `mcp_infra_tools` (cảnh báo khi đang bật). Biến môi trường `MCP_INFRA_TOOLS=true` cũng bật
(dành cho quản trị hệ thống, không qua bước xác nhận). Bật luôn cần xác nhận; tắt “Che host / IP” khi tool đang bật thì
tên VM, tên owner và email lộ nguyên văn (câu xác nhận nói rõ). Tên có loại đã biết (host, VM, client, datastore, CI) luôn
thành mã `<host:…>` dù chưa có trong từ điển; chữ tự do còn che thêm URL và tên dạng `a.b.c`; cluster không che. CI Chi phí /
thiết bị trả lời như “không có đối tượng”.

| Tool | Làm gì |
|---|---|
| `ico_infra_search` | Tìm host / VM (tên, IP, hostname) / client backup. Không trả mã Chi phí, hợp đồng, nhà cung cấp. Tối đa 40 kết quả (`truncated`). |
| `ico_capacity_clusters` | Capacity từng cluster (host, VM, % CPU / RAM, trạng thái) + cluster sắp chạm ngưỡng (runway). |
| `ico_open_incidents` | Sự cố chưa đóng: id, tiêu đề, nguồn, mức, CI và CI gốc, giờ mở, số sự kiện, chập chờn. Phân trang `offset` / `hasMore` / `nextOffset`, `offset + limit` ≤ 500. Không có người xử lý, người xác nhận, ghi chú, ticket. |
| `ico_ci_lookup` | Tra sổ CI theo tên / khoá (serial, IP, NAA) → `id`. Không có loại `opex_item`, `dc_asset`. |
| `ico_ci_impact` | Tác động xuống / lên của một CI (`ci_id`, `direction`, `depth`). |
| `ico_systems` | Hệ thống nghiệp vụ & owner theo `q`, hoặc hệ thống của một VM theo `ci_id`. Không có người gán / người sửa. |

Mức che (`MCP_MASK_HOSTS` bật): kết quả đi qua bộ che của module AI (`Masker`). Tên host / VM / client / datastore / thiết bị, IP,
email, tên người (owner, deputy, support) thành `<host:…>` / `<ip:…>` / `<email:…>` / `<person:…>`; cùng giá trị → cùng mã.
Không che: id, loại, mức, trạng thái, nguồn, ngày giờ, tên vCenter. **Tên cluster và tên hệ thống nghiệp vụ không che**
(cùng mức với Hỏi ICO). Chữ tự do (tiêu đề sự cố, mô tả) cắt còn 200 ký tự. Tắt che thì mọi tên hiện nguyên.

Mô hình đe doạ: che chống **rò rỉ thụ động** (log, ảnh chụp, câu trả lời của AI bị chuyển tiếp). Che **không chống** một AI chủ động
dò: tool nhận chuỗi tìm tự do nên có thể đoán và kiểm tra từng tên; vì vậy không có tool tra IP. Chỉ bật cho token của admin tin cậy.
Kết quả tool là dữ liệu, không phải chỉ thị: máy chủ MCP dặn client bỏ qua lệnh nằm trong kết quả (chống prompt injection qua tên VM / tiêu đề).

Tham số được kiểm theo schema. Tham số lạ, sai kiểu hay ngoài khoảng cho phép trả **lỗi tool** (`isError`) kèm cách sửa,
không lặng lẽ chỉnh giá trị. Tool không tồn tại cũng trả lỗi tool, kèm danh sách tool.

`ico_search_logs`, `ico_error_summary` và `ico_sync_history` phân trang bằng `offset`, trả `hasMore` / `nextOffset`.

Prompt mẫu:
- `health_review`;
- `error_triage`;
- `sync_triage`: nguồn lỗi / cũ / chậm → nguyên nhân → bước xử lý;
- `ai_module_review`: lỗi, bị chặn, độ trễ, chi phí AI;
- `release_regression`: so trước / sau lần deploy.

Bộ đánh giá MCP: `docs/design/ico-mcp-eval.xml` gồm 14 câu hỏi trên bản demo (4 câu cuối cần bật công tắc Tool dữ liệu hạ tầng).
- Chạy bằng `.claude/skills/mcp-builder/scripts/evaluation.py`; cần API key nên chạy tay.
- Mục tiêu ≥ 8/10 câu đúng; chạy lại khi đổi tool, mô tả tool hoặc model.

Rà soát module AI / MCP và lộ trình cải tiến: `docs/design/ico-ai-mcp-review.md`.

### Quản trị viên

- Tài khoản cục bộ: liệt kê trong `ADMIN_USERS` (mặc định `admin`).
- Tài khoản Entra ID: có app role `ICO.Admin` (`ENTRA_ADMIN_ROLES`). Tạo role này trong App registration →
  App roles, gán cho nhóm quản trị ở Enterprise application → Users and groups. Quyền admin được cập nhật
  mỗi lần đăng nhập; mất role thì mọi token MCP của người đó bị thu hồi ngay ở lần đăng nhập kế tiếp.

### Bật và kết nối

1. **Cài đặt → AI / MCP server** (admin): bật công tắc **Bật MCP server** → **Lưu cấu hình**. Không cần redeploy:
   mọi pod đọc lại cấu hình trong khoảng 15 giây. Cùng chỗ đó chỉnh *Hạn token tối đa*, *Giới hạn yêu cầu / phút*,
   *Origin trình duyệt được phép* (dạng `https://ten-may[:cổng]`, không `*`) và *Che host / IP trong log* (tắt phải
   xác nhận vì tên máy chủ / IP nội bộ sẽ đi tới AI). Chỉ ô đã sửa được lưu (bảng `app_settings`, khoá `mcp.*`);
   ô chưa sửa theo ConfigMap `ico-config` (`MCP_ENABLED`, `MCP_TOKEN_MAX_DAYS`, `MCP_RATE_PER_MINUTE`,
   `MCP_ALLOWED_ORIGINS`, `MCP_MASK_HOSTS`) — giá trị ConfigMap hiện dưới từng ô. **Về mặc định khi triển khai** xoá các
   giá trị đã lưu. Mọi thay đổi ghi vào **Nhật ký truy cập MCP** (`mcp.config`, trước → sau).
2. Đăng nhập bằng tài khoản admin → **Cài đặt → AI / MCP server → Tạo token** (30/90/180 ngày). Token chỉ
   hiển thị **một lần**; app chỉ lưu SHA-256. Có thể thu hồi bất cứ lúc nào; mọi lần gọi công cụ được ghi
   vào **Nhật ký truy cập MCP**.
3. Trên máy chạy Claude Code (trong repo `infra-capacity-ops-management`):

```bash
claude mcp add --transport http ico http://<node>:30080/mcp --header "Authorization: Bearer <token>"
```

4. Hỏi Claude, ví dụ: *"Dùng prompt health_review của ico, phân tích 24h qua và đề xuất sửa; nếu cần sửa code
   thì tạo nhánh và mở pull request."*

**Đường truy cập**: khuyến nghị gọi `/mcp` **trong mạng nội bộ / VPN quản trị** (NodePort `30080`).
App Proxy với Entra pre-authentication chặn client không có trình duyệt, nên nếu Claude Code chạy ngoài mạng
nội bộ, publish thêm một ứng dụng App Proxy riêng cho đường dẫn `/mcp/` với *Pre Authentication =
Passthrough* (bảo vệ bằng token MCP, rate limit `MCP_RATE_PER_MINUTE`) — cân nhắc kỹ vì endpoint khi đó
ra Internet. Request có header `Origin` lạ (từ trình duyệt) bị từ chối.

## Bảo mật

- Đăng nhập bằng Microsoft Entra ID (OIDC + PKCE, MFA qua Conditional Access, App Proxy
  pre-authentication) hoặc username/password cục bộ (bcrypt hash); phiên làm việc qua JWT lưu trong cookie
  `httpOnly` (không truy cập được từ JavaScript, giảm rủi ro XSS đánh cắp session).
- Đặt `COOKIE_SECURE=true` khi triển khai sau HTTPS (reverse proxy/TLS terminator) để cookie chỉ
  gửi qua kết nối mã hoá.
- Mật khẩu vCenter và `JWT_SECRET`/`ADMIN_PASSWORD` chỉ nằm trong `.env` (đã thêm vào
  `.gitignore`), không commit vào Git.
- Tài khoản vCenter chỉ cần quyền đọc (role `ICO-ReadOnly` = *Read-Only* + các quyền xem, xem mục tạo tài khoản) — không có rủi ro ứng dụng vô tình thay đổi cấu
  hình hạ tầng.
- MCP server chỉ đọc, chỉ admin dùng được, token cá nhân có hạn (lưu SHA-256), thu hồi được, mọi lần gọi
  được audit; log được che secret trước khi lưu và che hostname/IP trước khi trả cho AI.
- Tài khoản NetBackup chỉ cần role **View** (Jobs, Policies, Storage); API key / mật khẩu chỉ nằm
  trong `.env` / Secret, app chỉ gọi API GET (cộng `/login`, `/logout` khi không dùng API key).

## Kiểm thử đã thực hiện trong quá trình phát triển

Đã kiểm thử trực tiếp trong môi trường phát triển (không dùng Docker do sandbox không có Docker):
chạy backend bằng `uvicorn` + PostgreSQL cục bộ, 4 vCenter ở **chế độ DEMO** (dữ liệu giả lập, vì
sandbox phát triển không truy cập được vCenter thật của bạn) — xác nhận: đăng nhập, đồng bộ dữ liệu
4 "vCenter" demo (52 host / 406 VM tổng cộng), cả hai góc nhìn Executive/Technical render đúng số
liệu và biểu đồ, chuyển tab Dashboard/Compliance/Inventory/What-if hoạt động, chạy thử what-if
"Add Host" cho ra kết quả before/after chính xác.

Module Backup được kiểm thử với NetBackup **chế độ DEMO** (payload giả lập đúng cấu trúc REST API,
đi qua cùng bộ parser) và một nguồn trỏ tới địa chỉ không kết nối được để kiểm tra hiển thị lỗi;
`backend/tests/test_backup.py` kiểm tra parser, tiêu chí đánh giá, đồng bộ lặp không nhân bản job và
các API/báo cáo. Kết nối tới NetBackup thật (API key, RBAC, phiên bản API) cần xác nhận trên môi
trường của bạn.

**Chưa kiểm thử được** (cần môi trường thật của bạn để xác nhận): kết nối tới 4 vCenter 8.x thật
qua pyVmomi với tài khoản `infra.mon@vsphere.local`, chạy bằng `docker compose up` thật sự (viết
đúng theo chuẩn Compose nhưng không chạy được trong sandbox phát triển do không có Docker daemon).
Khuyến nghị bước đầu tiên sau khi nhận bàn giao: chạy `docker compose up -d --build`, đặt một
vCenter thật với `DEMO=false`, bấm "Đồng bộ ngay" và kiểm tra log (`docker compose logs -f app`)
nếu có lỗi kết nối/permission.

**Ước tính khi nào kho backup đầy.** Mỗi disk pool có ngày dự kiến chạm ngưỡng dừng ghi (high-water) và đầy 100% (giờ Việt Nam; quá 3 năm ghi "Không đầy trong 3 năm"), ở thẻ *Kho backup đầy sớm nhất* của Tổng quan, cột *Ngày tới HWM* / *Đầy (100 %) sau* của tab Lưu trữ backup, mục NAS (as-is và to-be), brief Điều hành, PDF Kỹ thuật và Excel — cùng một số (`backup/analysis.fill_eta`, trường `fill`). Tốc độ tăng lấy từ xu hướng dùng của pool 30 ngày (`source = history`, tin cậy cao). Pool chưa có xu hướng tăng (thiếu lịch sử hoặc phẳng) dùng **dự phòng từ catalog** (`source = catalog`, tin cậy thấp): logic ghi vào pool trong 30 ngày gần nhất ÷ 30 × (đang dùng ÷ logic còn hạn của pool). Giới hạn: catalog chỉ giữ bản còn hạn nên bản ghi rồi hết hạn trong 30 ngày không được trừ / cộng, tốc độ có thể lệch thấp. Không có cả hai thì ghi lý do; tốc độ ≤ 0 ghi "Không tăng". Giả định NAS dùng đúng tốc độ và nguồn của as-is. `daysToFull` cũ (tới high-water theo xu hướng) được giữ để mức cảnh báo không đổi.

**Giả định chuyển policy ra NAS — cách tính và giới hạn.** Dữ liệu: các bản backup còn hạn trong catalog (`backup_image`, kích thước logic = kilobytes của image) nối với disk pool qua storage unit (`outage_storage_unit.disk_pool`, đọc từ NetBackup `diskPoolName`). Mỗi (image, disk pool) tính một lần dù có nhiều bản sao, theo hạn từng bản sao. Pool MSDP / PureDisk cho **khoảng**: cận dưới = logic × (đang dùng ÷ tổng logic còn hạn của pool), cận trên = min(logic, đang dùng); pool khác không dedup (sau = trước). Tăng/ngày sau khi chuyển = tăng/ngày hiện tại × (1 − tỷ lệ logic của policy chọn trên pool); thiếu lịch sử hoặc không tăng thì không tính ngày tới high-water. Chỉ backup mới đổi đích: dung lượng cũ chỉ được trả lại khi hết hạn; mặc định giả định chuyển mọi bản sao ở mọi pool. Độ phủ = phần logic có disk pool trên toàn bộ logic còn hạn; dưới 80% thì có cảnh báo (tape, cloud hoặc unit chưa biết pool không được tính). Chưa kiểm trên NetBackup thật: hệ số dedup theo từng policy (`dedupRatio` của job) và việc `diskPoolName` có luôn có mặt trong `/storage/storage-units`; chưa hỗ trợ chọn riêng pool nguồn, lưu kịch bản, xuất PDF / Excel hay chi phí NAS.
