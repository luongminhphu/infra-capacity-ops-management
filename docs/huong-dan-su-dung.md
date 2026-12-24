# Hướng dẫn sử dụng ICO

Tài liệu ngắn cho người dùng: mỗi mục là một trang trên menu, viết theo việc cần làm. Nút **Hướng dẫn sử dụng** mở đúng mục của trang đang xem.

## Bắt đầu

**Đọc mức trạng thái.** Mọi trang dùng cùng 4 mức, luôn có biểu tượng và chữ:

- **AN TOÀN**: không cần làm gì.
- **THEO DÕI**: còn dư địa nhưng đang tiến gần ngưỡng; xem lại trong tuần.
- **CẢNH BÁO**: cần lên kế hoạch xử lý.
- **VƯỢT NGƯỠNG**: xử lý ngay.

**Đọc một trang.** Đầu trang là khối kết luận: một câu nói tình hình và mức của nó. Bên dưới là số liệu chứng minh. Nút ⓘ cạnh tên trang và cạnh số liệu giải thích cách tính.

**Phạm vi.** Dải *Phạm vi* ngay dưới tab chọn vCenter, cluster, host (Backup: máy chủ backup và kỳ thống kê). Số liệu, báo cáo PDF / Excel đều theo phạm vi đang chọn. Trên điện thoại, bấm nút *Phạm vi* để mở.

**Phím tắt.** `Ctrl K` tìm host, VM, IP, serial hoặc trang; ô còn trống thì liệt kê trang đã ghim và những thẻ vừa mở. `J` / `K` chuyển dòng trong danh sách, `Enter` mở, `Esc` đóng. `G` rồi một chữ mở thẳng một trang (`G` `B` là Backup). Bấm `?` để xem đủ phím.

**Ghim trang.** Nút ghim cạnh tên trang đưa trang đang xem lên đầu menu và đầu hộp `Ctrl K`. Bấm lần nữa để bỏ ghim. Tối đa 12 trang, lưu theo tài khoản.

**Việc hay làm**

- Tìm một VM khi chỉ biết IP hoặc hostname: `Ctrl K`, gõ IP; hoặc [Tra IP](#/assets/ip).
- Biết vì sao backup lỗi đêm qua: [Chẩn đoán lỗi](#/backup/diagnose).
- Kiểm tra trước khi bảo trì một host: [Kiểm tra trước thay đổi](#/incidents/prechange), rồi khai [Cửa sổ bảo trì](#/incidents/maintenance).
- Tìm tủ còn chỗ cho máy mới: [Sơ đồ & tủ](#/dcim/racks), khung *Tìm chỗ đặt máy*.
- Lấy lại dung lượng: [Dọn rác hệ thống](#/owners/reclaim).
- Gán owner cho VM chưa có: [VM chưa có owner](#/owners/unowned).
- Xuất báo cáo cho lãnh đạo: [Trung tâm báo cáo](#/docs).

**Khi gặp lỗi.** Hộp lỗi nói nguyên nhân và có nút đi tiếp (*Thử lại*, *Tải lại trang*, về danh sách). Lỗi máy chủ kèm *Mã yêu cầu*: gửi mã này cho quản trị viên để tra nhật ký.

## Trang chủ

**Xử lý việc buổi sáng.**

1. Mở *Trang chủ → Hôm nay*. Dòng đầu nói mức cao nhất và số việc mới (hoặc nặng hơn) trong 24 giờ; hộp *Làm trước* nêu tối đa 3 việc nên làm ngay.
2. Inbox gom mọi việc cần làm của các trang (capacity, sức khoẻ, backup, cấu hình, chi phí…), nhóm theo mức. Ô *Mọi miền* và *Mọi mức* lọc danh sách theo mục menu, nguồn hoặc mức.
3. Chọn một việc (`J` / `K`): khung bên phải nói chuyện gì xảy ra, nên làm gì, và nút sang trang chi tiết.
4. Xong thì bấm *Đánh dấu xong* (`E`). Chưa xử lý được ngay thì *Ẩn 7 ngày* (`H`). Thông báo dưới màn hình có nút *Hoàn tác*. Việc gộp nhiều sự cố còn mở thì hộp thoại nêu số sự cố; *Đóng cả N sự cố* đóng hết, *Hoàn tác* mở lại hết.
5. Việc có *Sự cố #N* đang mở: đánh dấu xong sẽ hỏi trước, với 3 lựa chọn: *Chỉ đánh dấu xong* (Enter, sự cố vẫn mở cho người khác), *Đóng cả sự cố* (kèm ghi chú nguyên nhân) hoặc *Huỷ* (không đổi gì).

**Giao việc.** Bấm *Giao việc* rồi chọn người; người đó thấy việc ở chế độ xem *Giao cho tôi*.

**Điều hành.** Tab *Điều hành* tóm tắt cho quản lý: điểm sức khoẻ, dư địa capacity, chi phí, việc nặng nhất.

**Lịch hạn.** Tab *Lịch hạn* liệt kê hạn hợp đồng, thanh toán, bảo hành theo ngày.

## Capacity

**Còn đủ tài nguyên không?** Câu kết luận nói CPU / RAM đang ở mức nào so với ngưỡng overcommit (số vCPU / RAM cấp cho VM chia cho tài nguyên vật lý).

- Thanh ngang: phần tô là mức dùng; vạch mảnh là 80 % ngưỡng (bắt đầu THEO DÕI), vạch đậm là ngưỡng.
- *Phân bổ theo cluster* (bảng ngay dưới các chỉ số): cluster nào sắp đầy, còn chịu được mất một host không, thu hồi được bao nhiêu VM. *10 host dùng nhiều nhất*: host nào nóng nhất.
- Tab *Phát hiện*: danh sách host / cluster vượt ngưỡng, VM nhàn rỗi, VM tắt lâu, VM cấp dư; mỗi dòng có khuyến nghị.
- Tab *Hiệu suất VM*: VM nào đang chậm và vì sao, VM nào thiếu hoặc thừa vCPU / RAM, kế hoạch tối ưu từng VM kèm tiền; số đo CPU ready, co-stop, độ trễ disk, balloon / swap RAM.
- Tab *Xu hướng & biến động*: thay đổi theo thời gian, VM mới / bị xoá / đổi cấu hình.

Ngưỡng đổi ở *Cài đặt → Tiêu chí & ngưỡng*: ô sai giới hạn được báo ngay tại chỗ; số mới áp dụng trên màn hình của bạn trước, bấm *Lưu ngưỡng* (có hỏi lại) mới dùng cho toàn hệ thống.

## Sức khoẻ hạ tầng

Một trang cho datastore, snapshot VM, alarm vCenter, mảng lưu trữ và cảm biến host. Máy chủ Dell nằm ở *Trung tâm dữ liệu → Máy chủ*.

- **Datastore sắp đầy**: cột *Dự báo đầy* tính theo tốc độ tăng gần đây.
- **Snapshot VM**: snapshot cũ hoặc lớn làm chậm VM và tốn chỗ; xoá trên vCenter sau khi xác nhận với owner.

ICO chỉ đọc dữ liệu, không thay đổi gì trên hạ tầng.

## Backup

**Backup đêm qua có ổn không?** Câu kết luận đếm các nhóm vấn đề; 4 ô số: tỷ lệ thành công, client đạt RPO, độ phủ VM, disk pool đầy nhất.

- *Client & RPO*: client nào quá RPO (thời gian tối đa được phép mất dữ liệu). Mở một client để xem điểm khôi phục.
- *Job backup*: lọc job lỗi theo mã, xem gợi ý xử lý.
- *Tuân thủ lịch*: đêm nào thiếu backup theo lịch đã khai.
- *Độ phủ VM*: VM đang chạy chưa có bản backup thành công.

Đổi máy chủ backup và kỳ thống kê ở dải *Phạm vi*; xuất Excel / PDF ở cùng chỗ.

## Kho backup & DR

**Còn chỗ để backup không, và khôi phục được không?**

- *Lưu trữ backup*: disk pool và storage unit nào sắp đầy, policy nào ghi vào đâu.
- *Dung lượng*: dung lượng backup theo client và theo thời gian.
- *Flex Appliance*: tình trạng phần cứng thiết bị backup.
- *Giả định*: thử chuyển policy ra NAS thì giảm được bao nhiêu.
- *Khôi phục & DR*: bản khôi phục mới nhất, bản bất biến (WORM), diễn tập khôi phục.

## Sự cố & thay đổi

**Sự cố** gom các cảnh báo liên quan đến cùng một đối tượng thành một mục, tự đóng khi mọi cảnh báo hết.

1. Chọn sự cố (`J` / `K`). Khung chi tiết có diễn biến, đối tượng bị ảnh hưởng, thay đổi trong 24 giờ trước đó.
2. *Nhận xử lý* (`N`) để mọi người biết đã có người làm. Nhiều sự cố một lần: đánh dấu ô đầu dòng (hoặc phím `Space`) rồi *Nhận N sự cố đã chọn*.
3. Xử lý xong: *Đóng sự cố* (`E`), ghi ngắn nguyên nhân.
4. Bấm nhầm: thông báo dưới màn hình có *Hoàn tác*. Muộn hơn thì *Bỏ nhận*, hoặc *Mở lại* trong 7 ngày sau khi đóng (ghi chú đã lưu giữ nguyên trong diễn biến).

**Nhật ký thay đổi**: ai làm gì trên vCenter, khi nào (tạo / xoá VM, đổi cấu hình, HA restart…). Dùng để tìm nguyên nhân khi có sự cố.

## Bảo mật & tuân thủ

**Agent tiêu chuẩn**: ma trận VM × agent tiêu chuẩn (HSOC / Elastic, Sophos, Patch Mgmt, SDP), mẫu số là VM đang bật trên vCenter / Proxmox / Nutanix.

- Ô **Đạt** khi agent khớp VM và còn liên lạc; **Thiếu** / **Mất liên lạc** là việc cần làm. Nguồn lỗi hoặc chưa ghép xong thì cột hiện **Chưa xác định**, không tính %.
- VM không cài được agent (appliance): chọn VM → *Đánh dấu appliance*, hoặc admin thêm quy tắc theo tên / HĐH. Miễn trừ một agent cần lý do.
- Tab **Agent không khớp VM**: agent báo về nhưng không tìm thấy VM tương ứng (tên lệch, VM đã xoá, máy vật lý).
- Xuất Excel ngay trên trang; PDF kỹ thuật / điều hành ở Báo cáo.

**Lệch cấu hình**: host / cluster / VM khác baseline (SSH, NTP, syslog, lockdown, VMware Tools…).

1. Đọc câu kết luận, lọc theo *Quy tắc* của mục nặng nhất.
2. Mở *Cách sửa*, sửa trên vCenter (ICO chỉ đọc).
3. Chưa sửa được: *Chấp nhận có hạn*, ghi lý do và ngày (tối đa 1 năm).

**Vòng đời & bản vá**: phiên bản sắp hết hỗ trợ, bản vá bảo mật còn thiếu, chứng chỉ TLS sắp hết hạn.

1. Xem mốc hạn và ba bảng, mỗi dòng là một phiên bản hoặc một bản tin VMSA; mở dòng để xem tên máy.
2. Lên lịch vá mục quá hạn, gia hạn chứng chỉ còn dưới 60 ngày.
3. Admin cập nhật bảng EoGS / VMSA ở cuối trang.

**Quyền quản trị vCenter** (admin)

1. Thu hồi quyền thừa của tài khoản ICO nếu có.
2. Đối chiếu từng quyền với người / nhóm được phép; bấm tên phạm vi để xem đường dẫn đầy đủ.
3. Chọn dòng đã kiểm, bấm *Xác nhận đã rà soát* (hiệu lực 6 tháng, không hoàn tác được).

**Bảo vệ endpoint** (Sophos)

1. Xử lý cảnh báo chưa được chặn trước.
2. Cài agent cho *VM máy chủ chưa có agent*; bật lại chống gỡ agent.
3. Agent chưa ghép được VM: bấm *Ghép tay*.

**Sẵn sàng ransomware**

1. Chọn hệ thống yếu nhất ở đầu danh sách.
2. Xem thành phần chưa đạt (WORM, RPO, diễn tập, Sophos, bản vá, SSH) và mở *mục chưa đạt*.
3. Sửa ở trang nguồn, điểm cập nhật sau lần đồng bộ kế tiếp.

## Quy hoạch capacity

**Thêm VM mới thì cluster còn chịu được không?** Mở *Mô phỏng capacity*, nhập số VM thêm hoặc host bớt, bấm *Chạy mô phỏng*. Kết quả nói mức mới của cluster; không đổi gì trên vCenter.

**Khi nào phải mua thêm host?** Mở *Dự phóng tăng trưởng*: cluster nào chạm ngưỡng trước, ở quý nào, theo tốc độ tăng hiện tại.

**Mua bao nhiêu host cho một dự án?** Mở *Sizing máy chủ*, nhập nhu cầu và cấu hình host. Số host đã tính dự phòng N+1 (mất một host vẫn đủ).

## Nhu cầu hạ tầng

Yêu cầu cấp / đổi / thu hồi VM đọc từ ServiceDesk Plus. ICO không sửa phiếu.

**Xác nhận yêu cầu đọc chưa chắc chắn.** Tab *Yêu cầu ServiceDesk*: mở yêu cầu chờ duyệt, so bảng bên phải với phiếu gốc, sửa nếu sai rồi xác nhận. Chỉ yêu cầu đã chắc chắn mới được cộng vào nhu cầu.

**Lập nhu cầu cho năm sau.**

1. Tab *Tổng kết năm*: năm nay các phòng ban đã xin bao nhiêu, dùng thật bao nhiêu.
2. Tab *Nhu cầu năm sau*: thêm dự án đã biết, bấm *Lưu và tính lại* để ra số host cần mua.
3. Bấm *Đưa vào Kế hoạch ngân sách*: dòng mua sắm hiện ở *Ngân sách năm sau*.

## License

**Đang thiếu hay thừa license?**

1. Tab *Đánh giá & quyền sử dụng*: bấm *Nhập quyền sử dụng* để khai số license đang có.
2. Câu kết luận cho biết từng sản phẩm đủ hay thiếu bao nhiêu, tính theo số core thật của host.

**Đổi host thì license đổi thế nào?** Tab *Mô phỏng license*.

**Giữ lại kết quả để đối chiếu khi kiểm toán.** Bấm *Lưu ảnh chụp*; xem lại ở tab *Ảnh chụp đánh giá*.

## Kiểm kê

Danh sách host, VM (kèm IP), tổng hợp tài sản, thông số host, HĐH guest và đối soát dữ liệu. Bấm tên một đối tượng để mở thẻ của nó (xem mục *Thẻ đối tượng*). Ở *Tổng hợp tài sản*, bấm vào một con số để xem danh sách đối tượng được đếm.

## Thẻ đối tượng

Mỗi host, VM, cluster, máy chủ, datastore có một thẻ. Mở bằng `Ctrl K` hoặc bấm tên ở bất kỳ danh sách nào. Mọi thẻ xếp giống nhau:

1. **Đầu thẻ**: tên, mức nặng nhất của đối tượng, và một câu nói vì sao.
2. **Cần xử lý**: chỉ những phần đang có vấn đề, nặng nhất trước. Bấm *Chi tiết* để xem số liệu và khuyến nghị. Không có phần nào thì không cần làm gì.
3. **Thông tin**: cấu hình, vị trí, IP, hệ thống và owner.
4. **Các phần khác**: phần đang ổn hoặc chưa có dữ liệu, và lịch sử *Sự kiện & thay đổi*; bấm *Chi tiết* để mở.

**Vì sao thẻ báo VƯỢT NGƯỠNG?** Mức ở đầu thẻ là mức của phần nặng nhất trong *Cần xử lý*. Chưa có dữ liệu thì thẻ ghi *Chưa đủ dữ liệu*, không báo AN TOÀN.

## Trung tâm dữ liệu

Một mục cho mọi thứ về thiết bị vật lý.

- **Tổng quan**: U đã dùng, công suất, nhiệt, thiết bị dùng từ 5 năm, bảo hành phần cứng, máy lỗi phần cứng trên tủ; tủ cần chú ý và việc cần làm (thiết bị chưa đặt tủ, máy OME chưa có trong danh sách, chỗ giữ sắp hết hạn). Số tính trên mọi site.
- **Sơ đồ & tủ**: sơ đồ khu vực, mặt tủ, điện theo nhánh, tìm chỗ đặt máy. Bấm tên thiết bị trong bảng tủ để mở thiết bị.
- **Thiết bị**: danh sách nhập từ Excel, tuổi theo chính sách 5 năm, bảo hành ghép theo serial với Opex; dòng *Vị trí trong tủ* mở thẳng tủ.
- **Máy chủ**: máy chủ Dell trong OME: linh kiện lỗi, firmware lệch baseline, bảo hành sắp hết.
- **Giữ chỗ**: mọi chỗ giữ U / điện trên các tủ, hạn và trạng thái; sửa ở khung tủ.

Lỗi phần cứng máy chủ nay hiện ở nhóm *Trung tâm dữ liệu* trên Trang chủ, không còn ở *Sức khoẻ hạ tầng*.

## Hệ thống & Owner

**Mỗi VM thuộc một hệ thống, mỗi hệ thống có owner.** Mỗi 6 tháng ICO gửi kỳ rà soát để owner xác nhận VM còn dùng hay thu hồi.

**Hệ thống**

1. *Thêm hệ thống* (hoặc *Nhập Excel*), khai owner và mức quan trọng.
2. Hệ thống chưa có owner đứng đầu danh sách: mở, bấm *Sửa*, điền email owner.
3. Chuyển, bỏ gán hết VM hoặc xoá hệ thống ở nút *Khác*.

**VM chưa có owner**

1. Lọc theo tên, IP, cluster hoặc thư mục.
2. Đánh dấu VM (hoặc *Chọn cả … VM khớp lọc*), bấm *Gán vào hệ thống*.
3. Gán nhầm: bấm *Hoàn tác* ở thông báo.

**Chi phí theo hệ thống**

1. Quản trị Chi phí nhập đơn giá của năm tài chính (*Dùng giá gợi ý* để điền sẵn), bấm *Lưu đơn giá*.
2. Mục ghi *Chưa có đơn giá* chưa nằm trong tổng.
3. Gom theo hệ thống, phòng ban hoặc cluster; xuất PDF / Excel.

**Dọn rác hệ thống**

1. Tìm hoặc lọc theo loại đề xuất, xác nhận với owner.
2. VM chưa gán hệ thống: đánh dấu rồi *Gán hệ thống*.
3. Thu hồi / xoá trên vCenter; ICO tự kiểm sau 3 ngày và ghi vào *Đã dọn*.

## Ngân sách

**Năm nay đã chi bao nhiêu so với kế hoạch?** Mở *Tổng quan ngân sách*. *Opex* là chi phí định kỳ (bảo trì, license), *Capex* là dự án đầu tư.

**Khoản nào sắp hết hạn?** Hạn gia hạn và thanh toán tự hiện ở Inbox và *Lịch hạn* trên Trang chủ. Mở khoản đó rồi bấm nút *Bước tiếp:*.

**Lập ngân sách năm sau.**

1. Mở *Ngân sách năm sau*, bấm *Lập kế hoạch FY…*. ICO tự lấy các khoản Opex phải gia hạn, thiết bị cần thay và nhu cầu capacity.
2. Bỏ chọn khoản không làm, sửa số tiền, bấm *Thêm khoản* cho việc chưa có.
3. Xuất tờ trình ngay trên trang.

## Hồ sơ khoản chi

Trang một khoản Opex / Capex gom mọi việc của khoản đó, theo thứ tự từ trên xuống.

- Dải bước ở đầu cho biết khoản đang ở đâu; nút *Bước tiếp:* làm đúng việc kế tiếp.
- Mỗi khối là một phần hồ sơ, theo chuỗi: tờ trình, báo giá, hợp đồng, đợt thanh toán, chứng từ.
- Nhãn trạng thái của khối: *Xong*, *Bước hiện tại*, *Chưa tới* hoặc *Tuỳ chọn*.
- Nút bị mờ có chữ hoặc gợi ý nói rõ vì sao chưa dùng được.
- Thao tác ít dùng nằm trong menu *Khác*.

## Mua sắm

Hồ sơ nhà cung cấp, so sánh báo giá, soạn tờ trình. Trong *Xem / sửa báo giá* của một báo giá, ô *Cách hiểu bảng* đổi cách
đọc bảng (giá trên dòng nhóm, gói × N…) mà không gọi lại AI; thanh dưới cùng cho biết khớp, lệch bao nhiêu hay còn dòng thiếu số.

*Mẫu báo giá đã học*: mỗi lần bạn bấm *Xác nhận đã kiểm tra* cho một báo giá đọc từ file, ICO ghi nhớ cách hiểu bảng của nhà cung
cấp đó; báo giá sau cùng dạng sẽ tự đọc đúng. Trang cho biết tỷ lệ báo giá tự khớp không phải sửa tay. Thấy mẫu học sai thì
bấm *Quên*.

## Giải pháp & báo giá

Khu vực pre-sale: chuẩn hoá quote của hãng, sau đó là phương án giải pháp A / B / C và TCO 3–5 năm.
- *Chuẩn hoá BOM*: tải file cấu hình của hãng (Dell, Cisco, HPE…), xuất một file Excel trình bày chuẩn. Không lưu.
- *Báo giá hãng*: tải quote .xlsx và lưu lại ở dạng chuẩn (giá list / % giảm / net, loại chi phí từng dòng). Đọc lại đầu mục,
  số lượng, loại chi phí rồi bấm *Xác nhận đã kiểm tra*. Xuất Excel chuẩn hoặc PDF tóm tắt. Cần vai trò Chi phí.
- *Phương án giải pháp*: tạo hồ sơ, nhập danh sách VM (tay hoặc Excel), thêm phương án A / B / C — chọn nền tảng, tick báo giá
  hãng, chọn cấu hình host — rồi bấm *Lưu & tính lại*. Mỗi phương án cho biết đủ / thiếu bao nhiêu host, còn đủ khi mất 1 host không,
  năm nào phải mở rộng, đủ storage không và TCO 3 / 5 năm (nhập tỷ giá nếu báo giá bằng USD). Hệ thống chọn phương án rẻ nhất trong các
  phương án đủ cả kỳ; xuất PDF / Excel so sánh & TCO. Báo giá hãng nhận cả PDF có kẻ bảng.

## Hợp đồng & thanh toán

Hợp đồng, phụ lục, đợt thanh toán và hạn gia hạn. Đợt sắp đến hạn hiện ở Trang chủ.

### Hồ sơ chứng từ

Tải một file PDF scan tổng, xem ảnh từng trang, chia thành các tài liệu theo loại (đề nghị thanh toán, hợp đồng, hoá đơn, CO / CQ…)
rồi liên kết vào dự án, hợp đồng, đợt thanh toán hoặc Capex. Bấm vạch giữa hai trang để cắt hoặc nối, rồi bấm *Tách*. Các lần tách
trước nằm ở mục *Các lần tách trước*. Chi tiết trong hướng dẫn chi tiết.

## Báo cáo

**Xuất báo cáo tháng.**

1. Mở *Báo cáo → Trung tâm báo cáo*, chọn nhóm (Capacity, Backup, Chi phí…).
2. Chỉnh phạm vi ở dải *Phạm vi* hoặc trong *Tuỳ chọn* của thẻ báo cáo.
3. Bấm PDF hoặc Excel. Số liệu giống hệt trang của tính năng.

PDF đã xuất được lưu ở *Kho báo cáo* để tải lại sau.

## Ngưỡng & thông báo

Mục đầu tiên của nhóm *Cài đặt* (miền Hệ thống). Chỉ quản trị viên đổi được cài đặt.

- *Tiêu chí & ngưỡng*, *Ngưỡng backup*: từ bao nhiêu thì ICO báo THEO DÕI, CẢNH BÁO, VƯỢT NGƯỠNG.
- *Cảnh báo*: gửi tới đâu (email, Teams, Slack, Telegram, Discord) và từ mức nào.
- *Chi phí & nhắc hạn*: nhắc hạn hợp đồng, license, thanh toán.

Sửa ở Cảnh báo, Lưu trữ dữ liệu, Ngưỡng backup, AI, Quy tắc đối soát, Site mà chưa lưu: cạnh nút Lưu hiện *Có thay đổi chưa lưu*, rời trang thì ICO hỏi lại.

Cần quyền mà không có: hỏi quản trị viên ICO.

## Dữ liệu & tích hợp

Dành cho quản trị viên ICO.

- Thêm vCenter, NetBackup, storage hoặc nguồn khác: tab *Nguồn dữ liệu*. Mật khẩu được mã hoá; ICO chỉ đọc, không đổi gì trên nguồn.
- Một nguồn báo lỗi: bấm *Nguồn dữ liệu* trên thanh trên cùng để xem nguồn nào, lỗi gì, lần đọc tốt gần nhất.
- Tắt một phần không dùng: tab *Tính năng*.
- Giảm dung lượng cơ sở dữ liệu: tab *Lưu trữ dữ liệu*.
- Chuyển sang máy chủ khác hoặc phòng mất cấu hình: tab *Sao lưu & khôi phục*. File có mật khẩu riêng; mất mật khẩu thì không đọc lại được phần bí mật.

## Quy tắc owner

- VM mới tự vào đúng hệ thống: tab *Gán owner tự động*, thêm quy tắc theo tên, tag hoặc thư mục. Bấm *Chạy thử* để xem VM nào sẽ được gán trước khi áp dụng.
- Hỏi owner xem VM còn dùng không: tab *Rà soát owner*, mở kỳ. Owner nhận email và trả lời trong ICO; ICO nhắc khi gần hạn.

VM đã gán bằng tay luôn thắng quy tắc.

## Truy cập

Dành cho quản trị viên ICO.

- Thêm người dùng, đổi quyền: tab *Người dùng & quyền*.
- Đăng nhập bằng tài khoản công ty (SSO) hoặc passkey: tab *Đăng nhập & bảo mật*.
- Đổi logo trên báo cáo PDF: tab *Thương hiệu*.
